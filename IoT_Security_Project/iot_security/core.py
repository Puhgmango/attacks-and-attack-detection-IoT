from flask import Flask, Response, render_template_string, jsonify, request, redirect, url_for, session, abort
from functools import wraps
from werkzeug.security import generate_password_hash, check_password_hash
from scapy.all import sniff, TCP, IP, Raw, UDP, ICMP
from collections import defaultdict
import threading
import subprocess
import time
import re
import json
import queue
import ipaddress
import os
import socket
import base64
from urllib.error import HTTPError, URLError
from urllib.parse import quote
from urllib.request import Request, urlopen

from .config import *

app = Flask(__name__)

# ======= DANG NHAP DASHBOARD - NHIEU TAI KHOAN =======
# Them tai khoan moi bang cach them mot dong vao USERS.
# Moi mat khau duoc bam (hash), khong luu dang van ban ro trong bo nho tai khoan.
# Co the doi mat khau bang bien moi truong khi chay chuong trinh.
USERS = {
    "cuong": generate_password_hash(os.getenv("ADMIN_PASSWORD", "123")),
    "duy": generate_password_hash(os.getenv("USER1_PASSWORD", "456")),
    "phung": generate_password_hash(os.getenv("USER2_PASSWORD", "789")),
}
SUBNET_EXEMPT_USERS = {"cuong", "duy", "phung"}
app.secret_key = os.getenv("FLASK_SECRET_KEY") or os.urandom(32)

# Phan quyen:
#  - admin: xem dashboard (canh bao, IP bi chan, log...) + luong video camera
#  - user : CHI xem luong video camera, khong vao duoc dashboard
# Doi/ them admin bang bien moi truong ADMIN_USERS="cuong,abc" (ngan cach bang dau phay).
ADMIN_USERS = {u.strip() for u in os.getenv("ADMIN_USERS", "cuong").split(",") if u.strip()}


def role_of(username):
    return "admin" if username in ADMIN_USERS else "user"


def login_required(view):
    """Yeu cau dang nhap (admin hoac user deu duoc)."""
    @wraps(view)
    def wrapped(*args, **kwargs):
        if not session.get("dashboard_logged_in"):
            return redirect(url_for("login", next=request.path))
        return view(*args, **kwargs)
    return wrapped


def admin_required(view):
    """Chi tai khoan quan tri vien moi duoc vao (dashboard, /stream, go chan...)."""
    @wraps(view)
    def wrapped(*args, **kwargs):
        if not session.get("dashboard_logged_in"):
            return redirect(url_for("login", next=request.path))
        if session.get("dashboard_role") != "admin":
            abort(403)
        return view(*args, **kwargs)
    return wrapped


@app.errorhandler(403)
def forbidden(_e):
    if session.get("dashboard_logged_in"):
        msg = "Tài khoản của bạn không có quyền truy cập trang này."
        link = '<a style="color:#49c5b6" href="/camera">Về trang xem camera</a>'
    else:
        msg = "Truy cập bị từ chối."
        link = '<a style="color:#49c5b6" href="/login">Quay lại đăng nhập</a>'
    return (f'<meta charset="utf-8"><body style="font-family:Arial;background:#0b1220;color:#e7ecf3;'
            f'display:grid;place-items:center;min-height:100vh;margin:0">'
            f'<div style="text-align:center"><h2>403 - Không có quyền truy cập</h2>'
            f'<p>{msg}</p>{link}</div></body>'), 403


LOGIN_PAGE = """
<!DOCTYPE html>
<html lang="vi">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>Đăng nhập - IoT Security</title>
<style>
*{box-sizing:border-box} body{margin:0;min-height:100vh;display:grid;place-items:center;
font-family:Arial,sans-serif;background:#0b1220;color:#e7ecf3;padding:20px}
.card{width:min(420px,100%);background:#10192c;border:1px solid #1f2c42;border-radius:14px;
padding:34px;box-shadow:0 20px 60px #0006}
.brand{color:#49c5b6;font-size:12px;letter-spacing:2px;font-weight:bold;margin-bottom:12px}
h1{font-size:25px;margin:0 0 8px}.sub{color:#7e8fa8;font-size:14px;margin-bottom:28px}
label{display:block;font-size:13px;color:#aab8ca;margin:16px 0 7px}
input{width:100%;padding:13px 14px;border:1px solid #30415c;border-radius:7px;
background:#0b1220;color:#fff;font-size:15px;outline:none}
input:focus{border-color:#49c5b6}
button{width:100%;margin-top:24px;padding:13px;border:0;border-radius:7px;
background:#49c5b6;color:#07151a;font-size:15px;font-weight:bold;cursor:pointer}
.error{background:#421f29;border:1px solid #813b49;color:#ff9eaa;padding:10px;
border-radius:7px;font-size:13px;margin:16px 0}
.foot{color:#65758c;font-size:11px;text-align:center;margin-top:22px}
</style>
</head>
<body><main class="card">
<div class="brand">IOTSECURITY / RASPBERRY PI</div>
<h1>Đăng nhập hệ thống</h1>
<div class="sub">Đăng nhập để xem camera. Tài khoản quản trị xem được thêm bảng điều khiển.</div>
{% if error %}<div class="error">{{ error }}</div>{% endif %}
<form method="post">
<input type="hidden" name="next" value="{{ next }}">
<label for="username">Tài khoản</label>
<input id="username" name="username" autocomplete="username" required autofocus>
<label for="password">Mật khẩu</label>
<input id="password" name="password" type="password" autocomplete="current-password" required>
<button type="submit">ĐĂNG NHẬP</button>
</form>
<div class="foot">SECURE ACCESS · IOT NETWORK MONITORING</div>
</main></body></html>
"""

failed_attempts = defaultdict(list)
distributed_auth_attempts = []  # (timestamp, source_ip) - moi IP nguon gui Authorization
distributed_attack_alerted = False
last_login_attempt = {}  # src_ip -> (user, password) giai ma tu header Authorization gan nhat
authorized_login_ips = set()  # IP da dang nhap DUNG user/pass - duoc mien chan (ca le va ca subnet)
subnet_exempt_ips = set()  # IP cua cac tai khoan dashboard duoc bao ve khoi chan subnet
# IP da do DUNG user/pass trong LUC dang bi nghi tan cong brute-force (don le
# hoac phan tan nhieu IP) - KHONG duoc mien chan, van bi coi la ke tan cong.
cracked_during_attack_ips = set()
# Dang nhap SAI vao trang web dashboard: ip -> [timestamp,...] trong WEB_LOGIN_WINDOW giay.
web_failed_logins = defaultdict(list)
# MOI lan POST /login (ca dung lan sai) tu BAT KY IP nao: (timestamp, ip) -
# dung de phat hien brute-force phan tan (nhieu IP khac nhau) vao dashboard.
web_distributed_attempts = []
web_distributed_alerted = False
# Danh sach hien thi tren dashboard: (nguon, ip, user) -> thoi gian. nguon = "RTSP" hoac "Web".
login_sessions = {}
login_sessions_lock = threading.Lock()
saved_login_ips = {user: set() for user in SUBNET_EXEMPT_USERS}
login_ip_store_lock = threading.Lock()
already_alerted = set()  # IP da bi chan boi bat ky loai tan cong nao
attack_alerted = set()   # (IP, ly do) de tranh lap canh bao moi goi tin
syn_activity_last_emit = defaultdict(float)  # Gioi han log SYN: toi da 1 ban tin/giay/IP
LOCAL_IPV4S = set()
packet_windows = defaultdict(lambda: {"all": [], "syn": [], "udp": [], "icmp": []})
global_packet_times = []

# Luu cac TCP SYN den PC C trong cua so DDOS_WINDOW giay: (timestamp, source_ip).
global_syn_sources = []
distributed_syn_alerted = False
clients = []
clients_lock = threading.Lock()
blocked_ips = {}
blocked_subnets = {}  # CIDR string -> timestamp, chan ca dai subnet
block_lock = threading.Lock()
# IP nguon va thoi diem goi tin gan nhat den Raspberry Pi.
# Dashboard chi dem IP co hoat dong trong ACTIVE_IP_WINDOW giay gan nhat.
active_ip_last_seen = {}
active_ip_lock = threading.Lock()

stats = {
    "total_alerts": 0,
    "total_packets": 0, "dos_alerts": 0, "ddos_alerts": 0,
}


def _record_active_ip(ip, now=None):
    """Cap nhat lan cuoi nhin thay IP nguon gui goi den may chu."""
    seen_at = time.time() if now is None else now
    with active_ip_lock:
        active_ip_last_seen[ip] = seen_at


def active_ip_count(now=None):
    """So IP nguon co goi tin trong cua so ACTIVE_IP_WINDOW gan nhat."""
    current_time = time.time() if now is None else now
    cutoff = current_time - ACTIVE_IP_WINDOW
    with active_ip_lock:
        expired = [ip for ip, seen_at in active_ip_last_seen.items() if seen_at < cutoff]
        for ip in expired:
            active_ip_last_seen.pop(ip, None)
        return len(active_ip_last_seen)


def publish_active_ip_count():
    """Cap nhat bo dem tren dashboard dinh ky de IP het han tu bien mat."""
    last_count = None
    while True:
        count = active_ip_count()
        if count != last_count:
            broadcast("ip_count", {
                "unique_ips": count,
                "window": ACTIVE_IP_WINDOW,
            })
            last_count = count
        time.sleep(1)


def load_saved_login_ips():
    """Nap IP da dang nhap thanh cong truoc day de khoi phuc ngoai le subnet."""
    try:
        with open(LOGIN_IPS_FILE, "r", encoding="utf-8") as ip_file:
            data = json.load(ip_file)
    except FileNotFoundError:
        return
    except (OSError, json.JSONDecodeError) as e:
        print(f"[ERROR] Khong the doc danh sach IP dang nhap {LOGIN_IPS_FILE}: {e}")
        return

    if not isinstance(data, dict):
        print(f"[ERROR] Du lieu IP dang nhap trong {LOGIN_IPS_FILE} khong hop le.")
        return

    for user in SUBNET_EXEMPT_USERS:
        addresses = data.get(user, [])
        if not isinstance(addresses, list):
            print(f"[WARN] Bo qua danh sach IP khong hop le cua tai khoan '{user}'.")
            continue
        for address in addresses:
            try:
                ip = _valid_ipv4(address)
            except (ValueError, TypeError):
                print(f"[WARN] Bo qua IP khong hop le cua tai khoan '{user}': {address}")
                continue
            saved_login_ips[user].add(ip)
            subnet_exempt_ips.add(ip)
            authorized_login_ips.add(ip)

    print(f"[LOGIN IP] Da nap {len(subnet_exempt_ips)} IP duoc bao ve khoi chan subnet.")


def save_login_ip(ip, user):
    """Luu IP cua tai khoan dashboard vao file de giu ngoai le qua cac lan chay."""
    if user not in SUBNET_EXEMPT_USERS:
        return
    try:
        ip = _valid_ipv4(ip)
    except ValueError as e:
        print(f"[ERROR] Khong the luu IP dang nhap: {e}")
        return

    with login_ip_store_lock:
        saved_login_ips[user].add(ip)
        try:
            temporary_path = LOGIN_IPS_FILE + ".tmp"
            with open(temporary_path, "w", encoding="utf-8") as ip_file:
                json.dump(
                    {name: sorted(addresses) for name, addresses in saved_login_ips.items()},
                    ip_file,
                    indent=2,
                )
                ip_file.write("\n")
            os.replace(temporary_path, LOGIN_IPS_FILE)
        except OSError as e:
            print(f"[ERROR] Khong the luu IP dang nhap vao {LOGIN_IPS_FILE}: {e}")
        else:
            print(f"[LOGIN IP] Da luu IP {ip} cho tai khoan '{user}'.")


def _remove_saved_login_ip(ip):
    """Xoa IP khoi danh sach mien chan de brute-force co the chan IP da tung hop le."""
    changed = False
    with login_ip_store_lock:
        for addresses in saved_login_ips.values():
            if ip in addresses:
                addresses.discard(ip)
                changed = True
        if changed:
            try:
                temporary_path = LOGIN_IPS_FILE + ".tmp"
                with open(temporary_path, "w", encoding="utf-8") as ip_file:
                    json.dump(
                        {name: sorted(addresses) for name, addresses in saved_login_ips.items()},
                        ip_file,
                        indent=2,
                    )
                    ip_file.write("\n")
                os.replace(temporary_path, LOGIN_IPS_FILE)
            except OSError as e:
                print(f"[ERROR] Khong the cap nhat danh sach IP dang nhap {LOGIN_IPS_FILE}: {e}")

    authorized_login_ips.discard(ip)
    subnet_exempt_ips.discard(ip)
    for exceptions in subnet_exceptions.values():
        exceptions.discard(ip)
    try:
        # Xoa ACCEPT-exception cu de rule DROP cua IP co hieu luc ca sau khi khoi dong lai.
        _delete_accept_rules(FW_INPUT_CHAIN, ip)
    except (subprocess.CalledProcessError, FileNotFoundError) as e:
        print(f"[WARN] Khong the xoa ACCEPT-exception cua IP {ip}: {e}")


def _run_firewall(args, check=True):
    """Chay iptables voi lock (-w), tranh xung dot voi tien trinh firewall khac."""
    return subprocess.run(
        ["iptables", "-w", *args],
        check=check,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
    )


def _valid_ipv4(ip):
    """Chi chap nhan IPv4 hop le; khong dua chuoi tuy y vao lenh firewall."""
    try:
        return str(ipaddress.IPv4Address(ip))
    except ipaddress.AddressValueError:
        raise ValueError(f"Dia chi IPv4 khong hop le: {ip}")


def _ensure_chain(chain):
    result = _run_firewall(["-nL", chain], check=False)
    if result.returncode != 0:
        _run_firewall(["-N", chain])


def _ensure_jump(parent, child):
    result = _run_firewall(["-C", parent, "-j", child], check=False)
    if result.returncode != 0:
        _run_firewall(["-I", parent, "1", "-j", child])


def setup_firewall():
    """Tao chain rieng trong INPUT de bao ve chinh Raspberry Pi (PC C)."""
    _ensure_chain(FW_INPUT_CHAIN)
    _ensure_jump("INPUT", FW_INPUT_CHAIN)

    restored = set()
    restored_subnets = set()
    existing_accepts = set()
    result = _run_firewall(["-S", FW_INPUT_CHAIN], check=False)
    if result.returncode == 0:
        for line in result.stdout.splitlines():
            match = re.search(r"(?:^| )-s (\S+) -j (DROP|ACCEPT)(?: |$)", line)
            if match:
                source, action = match.groups()
                try:
                    network = ipaddress.ip_network(source, strict=False)
                except ValueError:
                    continue
                if network.version != 4:
                    continue
                if action == "DROP" and network.prefixlen == 32:
                    restored.add(str(network.network_address))
                elif action == "DROP":
                    restored_subnets.add(str(network))
                elif network.prefixlen == 32:
                    existing_accepts.add(str(network.network_address))

    # Don cac rule DROP cu neu camera/host tin cay tung bi chan truoc do.
    for trusted_ip in TRUSTED_IPS | subnet_exempt_ips | existing_accepts:
        try:
            trusted_ip = _valid_ipv4(trusted_ip)
            _delete_drop_rules(FW_INPUT_CHAIN, trusted_ip)
            restored.discard(trusted_ip)
        except (ValueError, subprocess.CalledProcessError, FileNotFoundError) as e:
            print(f"[WARN] Khong the don rule cho IP tin cay {trusted_ip}: {e}")

    subnet_exempt_ips.update(existing_accepts)
    authorized_login_ips.update(existing_accepts)
    with block_lock:
        for ip in restored:
            blocked_ips.setdefault(ip, "restored_from_firewall")
        for cidr in restored_subnets:
            blocked_subnets.setdefault(cidr, "restored_from_firewall")
            network = ipaddress.ip_network(cidr)
            exceptions = {
                ip for ip in existing_accepts | subnet_exempt_ips
                if ipaddress.ip_address(ip) in network
            }
            for ip in exceptions:
                _ensure_accept_rule(FW_INPUT_CHAIN, ip)
            subnet_exceptions[cidr].update(exceptions)
    print(f"[FIREWALL] INPUT san sang. Khoi phuc {len(restored)} IP dang bi chan.")
    print(f"[FIREWALL] Khoi phuc {len(restored_subnets)} subnet dang bi chan.")
    print(f"[SAFEGUARD] IP camera/tin cay duoc mien chan: {sorted(TRUSTED_IPS)}")


def _ensure_drop_rule(chain, ip):
    result = _run_firewall(["-C", chain, "-s", ip, "-j", "DROP"], check=False)
    if result.returncode != 0:
        _run_firewall(["-I", chain, "1", "-s", ip, "-j", "DROP"])


def _delete_drop_rules(chain, ip):
    # Xoa tat ca rule trung lap neu truoc day da duoc them nhieu lan.
    while _run_firewall(["-C", chain, "-s", ip, "-j", "DROP"], check=False).returncode == 0:
        _run_firewall(["-D", chain, "-s", ip, "-j", "DROP"])


def _ensure_accept_rule(chain, ip):
    """Chen 1 rule ACCEPT rieng cho IP nay. Vi duoc chen o vi tri dau (-I 1)
    SAU KHI rule DROP cua subnet da ton tai, rule ACCEPT nay nam PHIA TREN
    rule DROP trong chain - iptables xet tu tren xuong nen goi tin tu IP nay
    duoc ACCEPT truoc khi cham toi rule DROP ca dai subnet."""
    result = _run_firewall(["-C", chain, "-s", ip, "-j", "ACCEPT"], check=False)
    if result.returncode != 0:
        _run_firewall(["-I", chain, "1", "-s", ip, "-j", "ACCEPT"])


def _delete_accept_rules(chain, ip):
    while _run_firewall(["-C", chain, "-s", ip, "-j", "ACCEPT"], check=False).returncode == 0:
        _run_firewall(["-D", chain, "-s", ip, "-j", "ACCEPT"])


def block_ip(ip: str, reason: str = "attack_threshold_exceeded", force: bool = False):
    """Chan IP truy cap vao chinh PC C bang chain INPUT.

    force=True chi dung cho nguong brute-force dashboard: IP da dang nhap hop le
    truoc day van bi chan neu tiep tuc nhap sai du so lan quy dinh. IP noi bo va
    IP camera tin cay van luon duoc bao ve de khong lam gian doan dich vu.
    """
    try:
        ip = _valid_ipv4(ip)
    except ValueError as e:
        print(f"[ERROR] {e}")
        return False

    local_ips = {x[4][0] for x in socket.getaddrinfo(socket.gethostname(), None, socket.AF_INET)}
    if (ip in local_ips or ip in TRUSTED_IPS
            or ip in {"127.0.0.1", "0.0.0.0", "255.255.255.255"}):
        print(f"[SAFEGUARD] Bo qua chan IP noi bo/IP camera tin cay: {ip}")
        return False
    if not force and (ip in authorized_login_ips or ip in subnet_exempt_ips):
        print(f"[SAFEGUARD] Bo qua chan IP da dang nhap hop le: {ip}")
        return False

    with block_lock:
        if ip in blocked_ips:
            return True
        try:
            if force:
                # Huy whitelist cu: neu khong, rule ACCEPT co the vo hieu hoa DROP
                # hoac duoc khoi phuc lai thanh mien chan sau lan khoi dong tiep theo.
                _remove_saved_login_ip(ip)
            _ensure_drop_rule(FW_INPUT_CHAIN, ip)
            # conntrack chi la tuy chon; thieu cong cu nay van giu rule DROP.
            try:
                subprocess.run(["conntrack", "-D", "-s", ip], check=False,
                               stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
            except FileNotFoundError:
                print("[INFO] Chua cai conntrack; cac ket noi hien tai khong bi xoa, rule DROP van co hieu luc.")
        except (subprocess.CalledProcessError, FileNotFoundError) as e:
            try:
                _delete_drop_rules(FW_INPUT_CHAIN, ip)
            except Exception:
                pass
            print(f"[ERROR] Khong the chan IP {ip}: {e}")
            return False

        timestamp = time.strftime("%Y-%m-%d %H:%M:%S")
        blocked_ips[ip] = timestamp
        print(f"[BLOCK] Da chan IP {ip} tren INPUT ({reason})")
        broadcast("blocked", {"ip": ip, "time": timestamp, "reason": reason,
                               "blocked_ips": list(blocked_ips.keys())})
        if AUTO_UNBLOCK_SECONDS > 0:
            timer = threading.Timer(AUTO_UNBLOCK_SECONDS, unblock_ip,
                                    args=[ip, "auto_unblock_timeout"])
            timer.daemon = True
            timer.start()
    return True


def unblock_ip(ip: str, reason: str = "manual"):
    """Go rule DROP cua IP do dashboard quan ly trong INPUT."""
    try:
        ip = _valid_ipv4(ip)
    except ValueError as e:
        print(f"[ERROR] {e}")
        return False
    with block_lock:
        if ip not in blocked_ips:
            return False
        try:
            _delete_drop_rules(FW_INPUT_CHAIN, ip)
        except (subprocess.CalledProcessError, FileNotFoundError) as e:
            print(f"[ERROR] Khong the go chan IP {ip}: {e}")
            return False
        del blocked_ips[ip]
        already_alerted.discard(ip)
        cracked_during_attack_ips.discard(ip)
        web_failed_logins.pop(ip, None)
        global web_distributed_alerted
        web_distributed_attempts[:] = [(t, i) for t, i in web_distributed_attempts if i != ip]
        if len({i for _, i in web_distributed_attempts}) < WEB_DISTINCT_IP_THRESHOLD:
            web_distributed_alerted = False
        global distributed_attack_alerted
        distributed_auth_attempts[:] = [
            (t, i) for t, i in distributed_auth_attempts if i != ip
        ]
        if len({i for _, i in distributed_auth_attempts}) < DISTINCT_IP_THRESHOLD:
            distributed_attack_alerted = False
        attack_alerted_copy = {item for item in attack_alerted if item[0] != ip}
        attack_alerted.clear()
        attack_alerted.update(attack_alerted_copy)
        failed_attempts.pop(ip, None)
        packet_windows.pop(ip, None)
        timestamp = time.strftime("%Y-%m-%d %H:%M:%S")
        print(f"[UNBLOCK] Da go chan IP {ip} ({reason})")
        broadcast("unblocked", {"ip": ip, "time": timestamp, "reason": reason,
                                 "blocked_ips": list(blocked_ips.keys())})
    return True


# cidr -> tap cac IP da duoc chen rule ACCEPT rieng de "tru ra" khoi lenh
# chan ca dai subnet do (vd IP da tung dang nhap dung, nam trong dai bi chan).
subnet_exceptions = defaultdict(set)
load_saved_login_ips()


def block_subnet(ip: str, prefix: int = None, reason: str = "attack_threshold_exceeded"):
    """Chan ca mot dai subnet (CIDR) chua IP nay bang 1 rule iptables duy nhat.
    Nho vay cac IP MOI trong cung subnet (chua tung gui goi tin nao) cung bi
    DROP ngay tu kernel, khong can cho den khi tung IP xuat hien de chan le.
    Cac IP da dang nhap DUNG (authorized_login_ips) hoac IP tin cay/noi bo
    nam trong dai nay KHONG bi bo qua ca subnet nua - ma van chan subnet,
    chi "tru rieng" cac IP do ra bang 1 rule ACCEPT, de khong anh huong
    nguoi dung that trong khi van chan duoc toan bo dai IP tan cong."""
    prefix = BRUTE_FORCE_SUBNET_PREFIX if prefix is None else prefix
    try:
        network = ipaddress.ip_network(f"{_valid_ipv4(ip)}/{prefix}", strict=False)
    except ValueError as e:
        print(f"[ERROR] Khong tinh duoc subnet cho {ip}/{prefix}: {e}")
        return False
    cidr = str(network)

    # Nhung IP KHONG duoc chan du nam trong dai nay: chinh may chu, IP tin
    # cay (vd camera), hoac IP DA dang nhap dung user/pass truoc do.
    local_ips = {x[4][0] for x in socket.getaddrinfo(socket.gethostname(), None, socket.AF_INET)}
    guarded = (TRUSTED_IPS | authorized_login_ips | subnet_exempt_ips
               | local_ips | {"127.0.0.1"})
    exceptions_in_range = set()
    for g in guarded:
        try:
            if ipaddress.ip_address(g) in network:
                exceptions_in_range.add(g)
        except ValueError:
            pass

    with block_lock:
        already_blocked = cidr in blocked_subnets
        if not already_blocked:
            try:
                _ensure_drop_rule(FW_INPUT_CHAIN, cidr)
            except (subprocess.CalledProcessError, FileNotFoundError) as e:
                print(f"[ERROR] Khong the chan subnet {cidr}: {e}")
                return False
            timestamp = time.strftime("%Y-%m-%d %H:%M:%S")
            blocked_subnets[cidr] = timestamp
            print(f"[BLOCK SUBNET] Da chan ca dai {cidr} tren INPUT ({reason})")

        # Chen rule ACCEPT (tru ra) cho tung IP tin cay/da dang nhap dung
        # nam trong dai nay, kem viec vua chen DROP de ACCEPT nam PHIA TREN.
        new_exceptions = exceptions_in_range - subnet_exceptions[cidr]
        for g in new_exceptions:
            _ensure_accept_rule(FW_INPUT_CHAIN, g)
            subnet_exceptions[cidr].add(g)
        if new_exceptions:
            print(f"[SUBNET EXCEPTION] {cidr} van bi chan, nhung tru rieng cac IP tin cay/"
                  f"da dang nhap dung: {sorted(new_exceptions)}")

        if not already_blocked:
            broadcast("blocked_subnet", {"subnet": cidr, "time": timestamp, "reason": reason,
                                          "blocked_subnets": list(blocked_subnets.keys()),
                                          "exceptions": sorted(subnet_exceptions[cidr])})
            if AUTO_UNBLOCK_SECONDS > 0:
                timer = threading.Timer(AUTO_UNBLOCK_SECONDS, unblock_subnet,
                                        args=[cidr, "auto_unblock_timeout"])
                timer.daemon = True
                timer.start()
    return True


def _exempt_ip_from_blocked_subnets(ip):
    """Goi khi 1 IP vua duoc xac nhan la dang nhap DUNG: neu IP nay dang nam
    trong 1 dai subnet DANG bi chan (vi truoc do bi cuon vao tan cong phan
    tan), chen ngay 1 rule ACCEPT de "cuu" rieng IP nay ra khoi lenh chan ca
    dai, ma khong phai go chan toan bo subnet (van chan duoc nhung IP khac)."""
    try:
        addr = ipaddress.ip_address(ip)
    except ValueError:
        return
    with block_lock:
        for cidr in list(blocked_subnets.keys()):
            if ip in subnet_exceptions[cidr]:
                continue
            try:
                if addr in ipaddress.ip_network(cidr):
                    _ensure_accept_rule(FW_INPUT_CHAIN, ip)
                    subnet_exceptions[cidr].add(ip)
                    print(f"[SUBNET EXCEPTION] {ip} vua dang nhap dung - tru ra khoi lenh "
                          f"chan dai {cidr} (van chan cac IP khac trong dai).")
            except ValueError:
                pass


def unblock_subnet(cidr: str, reason: str = "manual"):
    """Go rule DROP cua ca dai subnet, kem tat ca rule ACCEPT-exception di kem."""
    with block_lock:
        if cidr not in blocked_subnets:
            return False
        try:
            _delete_drop_rules(FW_INPUT_CHAIN, cidr)
            for g in subnet_exceptions.pop(cidr, set()):
                _delete_accept_rules(FW_INPUT_CHAIN, g)
        except (subprocess.CalledProcessError, FileNotFoundError) as e:
            print(f"[ERROR] Khong the go chan subnet {cidr}: {e}")
            return False
        del blocked_subnets[cidr]
        timestamp = time.strftime("%Y-%m-%d %H:%M:%S")
        print(f"[UNBLOCK SUBNET] Da go chan {cidr} ({reason})")
        broadcast("unblocked_subnet", {"subnet": cidr, "time": timestamp, "reason": reason,
                                        "blocked_subnets": list(blocked_subnets.keys())})
    return True


def broadcast(event_type, data):
    """Gui du lieu toi tat ca trinh duyet dang mo dashboard"""
    message = json.dumps({"type": event_type, "data": data})
    with clients_lock:
        for q in clients:
            q.put(message)


def login_snapshot():
    """Danh sach nguoi dang nhap dung + so luong IP khac nhau."""
    with login_sessions_lock:
        items = [{"ip": ip, "user": user, "source": source, "time": ts}
                 for (source, ip, user), ts in login_sessions.items() if source == "Web"]
    items.sort(key=lambda x: x["time"], reverse=True)
    return {"logins": items, "count": len({i["ip"] for i in items})}


def register_login(ip, user, source):
    """Ghi nhan 1 lan dang nhap DUNG (RTSP hoac Web) va day len dashboard.
    Luu IP nay vao danh sach "da dang nhap dung" (ca nguon RTSP lan Web) de
    tu nay ve sau no khong bi cuon vao bat ky lenh chan subnet nao nua, va
    neu no dang nam trong 1 dai subnet DANG bi chan thi tru rieng no ra ngay."""
    authorized_login_ips.add(ip)
    if source == "Web" and user in SUBNET_EXEMPT_USERS:
        save_login_ip(ip, user)
        subnet_exempt_ips.add(ip)
    _exempt_ip_from_blocked_subnets(ip)
    ts = time.strftime("%Y-%m-%d %H:%M:%S")
    with login_sessions_lock:
        login_sessions[(source, ip, user)] = ts
    if source == "Web":
        broadcast("login_success", {"time": ts, "ip": ip, "user": user, "source": source,
                                    **login_snapshot()})


def unregister_login(ip, user, source="Web"):
    with login_sessions_lock:
        removed = login_sessions.pop((source, ip, user), None)
    if removed:
        broadcast("login_update", login_snapshot())


def _trim_times(values, now, window):
    values[:] = [t for t in values if now - t <= window]


def _is_protected_local_ip(ip):
    return ip in LOCAL_IPV4S or ip in TRUSTED_IPS


def _load_local_ipv4s():
    """Lay IPv4 tren interface giam sat de chi xu ly goi tin gui den PC C."""
    addresses = {"127.0.0.1"}
    try:
        result = subprocess.run(["ip", "-o", "-4", "addr", "show", "dev", INTERFACE],
                                capture_output=True, text=True, check=False)
        for line in result.stdout.splitlines():
            match = re.search(r"inet\s+([0-9.]+)/", line)
            if match:
                addresses.add(match.group(1))
    except FileNotFoundError:
        pass
    try:
        addresses.update(x[4][0] for x in socket.getaddrinfo(socket.gethostname(), None, socket.AF_INET))
    except OSError:
        pass
    return addresses


def _raise_attack_alert(src_ip, attack_type, count, window, reason, global_event=False,
                       source_ips=None):
    alert_key = (src_ip, reason)
    if not global_event and alert_key in attack_alerted:
        return
    if not global_event:
        attack_alerted.add(alert_key)
    timestamp = time.strftime("%Y-%m-%d %H:%M:%S")
    stats["total_alerts"] += 1
    if attack_type == "DDoS":
        stats["ddos_alerts"] += 1
    else:
        stats["dos_alerts"] += 1
    payload = {"time": timestamp, "ip": src_ip, "attack": attack_type,
               "count": count, "window": window, "reason": reason,
               "total_alerts": stats["total_alerts"],
               "dos_alerts": stats["dos_alerts"], "ddos_alerts": stats["ddos_alerts"]}
    print(f"[ALERT] {attack_type}: {reason}; IP={src_ip}; {count} packets/{window}s")
    broadcast("alert", payload)
    if attack_type.startswith("Brute-force Dashboard"):
        broadcast("activity", {
            "time": timestamp,
            "ip": src_ip,
            "activity": attack_type,
            "count": count,
            "window": window,
            "reason": reason,
            "source_ips": source_ips or [],
        })
    if not global_event and src_ip:
        first_alert = src_ip not in already_alerted
        already_alerted.add(src_ip)
        # Neu dat nguong sai mat khau web, bat buoc DROP ca IP tung duoc whitelist,
        # ke ca IP da co canh bao tu loai tan cong khac truoc do.
        if first_alert or reason == "web_login_threshold":
            block_ip(src_ip, reason=reason, force=(reason == "web_login_threshold"))


def _handle_login_response(packet):
    """Bat goi RTSP response DI RA tu PC C (vd MediaMTX) de biet dang nhap
    dung hay sai. Neu la 200 OK, IP khach hang (dich cua goi response nay)
    duoc danh dau la user hop le va duoc MIEN chan - TRU KHI IP (hoac nhom
    IP phan tan ma no thuoc ve) dang co dau hieu brute-force: luc do day la
    ke tan cong VUA DO DUNG mat khau, khong phai nguoi dung that, nen van
    phai bi chan thay vi duoc mien chan vinh vien (sua loi tu dong whitelist)."""
    tcp = packet[TCP]
    if tcp.sport != TARGET_PORT or not packet.haslayer(Raw):
        return
    payload = packet[Raw].load.decode(errors="ignore")
    if not payload.startswith("RTSP/1.0"):
        return
    client_ip = packet[IP].dst
    if payload.startswith("RTSP/1.0 200"):
        if client_ip in authorized_login_ips or client_ip in cracked_during_attack_ips:
            return
        user, pw = last_login_attempt.get(client_ip, ("?", "?"))
        now = time.time()
        _trim_times(failed_attempts[client_ip], now, TIME_WINDOW)
        prior_attempts = len(failed_attempts[client_ip])
        recent_ips = {ip for t, ip in distributed_auth_attempts if now - t <= TIME_WINDOW}
        is_attack_login = (
            client_ip in blocked_ips
            or client_ip in already_alerted
            or prior_attempts > 1
            or distributed_attack_alerted
            or len(recent_ips) >= SUSPICIOUS_LOGIN_DISTINCT_IPS
        )
        if is_attack_login:
            cracked_during_attack_ips.add(client_ip)
            print(f"[SECURITY] {client_ip} do DUNG user='{user}' pass='{pw}' nhung dang trong luc "
                  f"co dau hieu brute-force ({prior_attempts} lan tu IP nay, "
                  f"{len(recent_ips)} IP khac nhau trong {TIME_WINDOW}s) -> "
                  f"KHONG mien chan, coi la ke tan cong va tien hanh chan.")
            _raise_attack_alert(client_ip, "Brute-force RTSP",
                                max(prior_attempts, len(recent_ips)), TIME_WINDOW,
                                "rtsp_login_success_during_attack")
            # Neu la mot phan cua tan cong phan tan (nhieu IP khac nhau cung
            # gui Authorization gan day), chan luon ca nhom IP do - khong chi
            # rieng IP vua do trung mat khau.
            if len(recent_ips) >= SUSPICIOUS_LOGIN_DISTINCT_IPS:
                for other_ip in recent_ips:
                    if other_ip == client_ip:
                        continue
                    if not block_subnet(other_ip, reason="rtsp_login_success_during_attack"):
                        block_ip(other_ip, reason="rtsp_login_success_during_attack")
            return
        authorized_login_ips.add(client_ip)
        timestamp = time.strftime("%Y-%m-%d %H:%M:%S")
        print(f"[LOGIN OK] {client_ip} dang nhap DUNG voi user='{user}' pass='{pw}' "
              f"-> mien chan IP nay tu nay ve sau.")
        register_login(client_ip, user, "RTSP")
    elif payload.startswith("RTSP/1.0 401"):
        # Dang nhap sai: khong lam gi them, da duoc dem o nhanh request phia tren.
        pass


def detect_packet(packet):
    """Phan tich brute-force RTSP va luong TCP SYN/UDP/ICMP den PC C."""
    if not packet.haslayer(IP):
        return
    # Goi RTSP response DI RA tu chinh PC C (dich la client, khong phai PC C):
    # dung de phat hien dang nhap dung/sai, roi thoat - day khong phai traffic
    # tan cong den PC C nen khong chay tiep cac buoc dem ben duoi.
    if packet[IP].src in LOCAL_IPV4S and packet.haslayer(TCP):
        _handle_login_response(packet)
    # Chi dem goi tin co dich la dia chi IPv4 cua PC C, khong dem traffic di ra.
    if packet[IP].dst not in LOCAL_IPV4S:
        return
    src_ip = packet[IP].src
    now = time.time()
    # Bo dem IP hoat dong bao gom ca IP tin cay; bo dem nay chi phan anh
    # luu luong den may chu, khong phai bo dem IP tan cong.
    _record_active_ip(src_ip, now)
    if src_ip in blocked_ips or _is_protected_local_ip(src_ip):
        return

    timestamp = time.strftime("%Y-%m-%d %H:%M:%S")
    stats["total_packets"] += 1
    global_packet_times.append(now)
    _trim_times(global_packet_times, now, DDOS_WINDOW)

    entry = packet_windows[src_ip]
    entry["all"].append(now)
    _trim_times(entry["all"], now, DDOS_WINDOW)

    proto = None
    if packet.haslayer(TCP):
        tcp = packet[TCP]
        # SYN moi, khong tinh SYN-ACK cua phan hoi. Dem SYN toi BAT KY cong nao
        # cua PC C (RTSP, dashboard web, ...) de phat hien ca SYN-flood nham
        # vao giao dien dashboard, khong chi rieng cong RTSP.
        if (int(tcp.flags) & 0x02) and not (int(tcp.flags) & 0x10):
            proto = "syn"
            entry["syn"].append(now)
            _trim_times(entry["syn"], now, DDOS_WINDOW)

            # Dem SYN tu nhieu nguon trong cung cua so thoi gian de phat hien
            # DDoS phan tan; khong phu thuoc vao mot IP vuot nguong DoS rieng le.
            global_syn_sources.append((now, src_ip))
            global_syn_sources[:] = [
                (t, ip) for t, ip in global_syn_sources if now - t <= DDOS_WINDOW
            ]

            if tcp.dport == DASHBOARD_PORT and now - syn_activity_last_emit[src_ip] >= 1.0:
                syn_activity_last_emit[src_ip] = now
                broadcast("connection", {
                    "time": timestamp,
                    "ip": src_ip,
                    "port": DASHBOARD_PORT,
                    "count": len(entry["syn"]),
                    "window": DDOS_WINDOW,
                    "unique_ips": active_ip_count(now)
                })
        # Phat hien brute-force RTSP tu PC A (cac request co Authorization).
        if tcp.dport == TARGET_PORT and packet.haslayer(Raw):
            payload = packet[Raw].load.decode(errors="ignore")
            if re.search(r"(DESCRIBE|SETUP|PLAY|OPTIONS|ANNOUNCE|TEARDOWN) .* RTSP/1\.0", payload) and "Authorization:" in payload:
                # Giai ma user/pass dang thu de, neu response sau do la 200 OK,
                # biet duoc chinh xac IP nay dang nhap dung voi cap nao.
                auth_match = re.search(r"Authorization:\s*Basic\s+(\S+)", payload)
                if auth_match:
                    try:
                        decoded = base64.b64decode(auth_match.group(1)).decode(errors="ignore")
                        user, _, pw = decoded.partition(":")
                        last_login_attempt[src_ip] = (user, pw)
                    except (ValueError, UnicodeDecodeError):
                        pass
                failed_attempts[src_ip].append(now)
                _trim_times(failed_attempts[src_ip], now, TIME_WINDOW)
                count = len(failed_attempts[src_ip])
                if count >= THRESHOLD and (src_ip, "rtsp_auth_request_threshold") not in attack_alerted:
                    _raise_attack_alert(src_ip, "Brute-force RTSP", count, TIME_WINDOW,
                                        "rtsp_auth_request_threshold")
                    failed_attempts[src_ip].clear()
                # Phat hien brute-force PHAN TAN: ke tan cong dung nhieu IP nguon
                # (vd IP alias tren cung may Kali), moi IP chi gui 1-2 lan nen
                # khong bao gio cham THRESHOLD rieng le. Thay vi doi hoi biet
                # truoc dai IP (BRUTE_FORCE_ALIAS_IPS), dem SO IP KHAC NHAU da
                # gui Authorization toi cung target trong TIME_WINDOW giay -
                # day la dau hieu dang tin cay du khong biet truoc IP ke tan cong.
                global distributed_attack_alerted
                if not BRUTE_FORCE_ALIAS_IPS or src_ip in BRUTE_FORCE_ALIAS_IPS:
                    distributed_auth_attempts.append((now, src_ip))
                    distributed_auth_attempts[:] = [
                        (t, ip) for t, ip in distributed_auth_attempts
                        if now - t <= TIME_WINDOW
                    ]
                    involved_ips = sorted({ip for _, ip in distributed_auth_attempts})

                    if len(involved_ips) >= DISTINCT_IP_THRESHOLD and not distributed_attack_alerted:
                        distributed_attack_alerted = True
                        _raise_attack_alert(
                            "MULTIPLE SOURCES", "Brute-force RTSP phan tan",
                            len(involved_ips), TIME_WINDOW,
                            "rtsp_distributed_multi_ip", global_event=True
                        )
                        print(f"[DISTRIBUTED DETECT] So IP khac nhau: {len(involved_ips)}; nguon: {involved_ips}")
                        # Chan ca dai subnet cua TUNG IP da thay - 1 lan chan cho
                        # moi subnet la du de chi tat ca ca dai alias, ke ca
                        # nhung IP chua tung xuat hien. Neu subnet trung an toan
                        # (chua IP tin cay) bi bo qua, van chan rieng le IP do.
                        blocked_any_subnet = False
                        for other_ip in involved_ips:
                            if block_subnet(other_ip, reason="rtsp_distributed_multi_ip"):
                                blocked_any_subnet = True
                            else:
                                block_ip(other_ip, reason="rtsp_distributed_multi_ip")
                        if not blocked_any_subnet:
                            print("[DISTRIBUTED DETECT] Khong subnet nao duoc chan (an toan); "
                                  "da chan rieng le tung IP quan sat duoc thay the.")
                    elif distributed_attack_alerted:
                        # Phong truong hop subnet bi an toan bo qua: van chan ngay
                        # IP moi tiep tuc xuat hien gui Authorization toi target.
                        block_ip(src_ip, reason="rtsp_distributed_multi_ip")

    elif packet.haslayer(UDP):
        proto = "udp"
        entry["udp"].append(now)
        _trim_times(entry["udp"], now, DDOS_WINDOW)
    elif packet.haslayer(ICMP):
        proto = "icmp"
        entry["icmp"].append(now)
        _trim_times(entry["icmp"], now, DDOS_WINDOW)

    # Nguong theo tung nguon: tu dong block chi IP vuot nguong rieng.
    if len(entry["all"]) >= DDOS_PACKET_LIMIT:
        _raise_attack_alert(src_ip, "DoS", len(entry["all"]), DDOS_WINDOW,
                            "packet_rate_per_source")
    elif len(entry["syn"]) >= DDOS_SYN_LIMIT:
        _raise_attack_alert(src_ip, "DoS", len(entry["syn"]), DDOS_WINDOW,
                            "tcp_syn_flood")
    elif len(entry["udp"]) >= DDOS_UDP_LIMIT:
        _raise_attack_alert(src_ip, "DoS", len(entry["udp"]), DDOS_WINDOW,
                            "udp_flood")
    elif len(entry["icmp"]) >= DDOS_ICMP_LIMIT:
        _raise_attack_alert(src_ip, "DoS", len(entry["icmp"]), DDOS_WINDOW,
                            "icmp_flood")

    # DDoS SYN phan tan: can ca tong so SYN va so IP nguon khac nhau dat nguong.
    # global_event=True giup chi phat canh bao, khong goi block_ip() cho nguon.
    global distributed_syn_alerted
    recent_syn_count = len(global_syn_sources)
    recent_syn_ips = {ip for _, ip in global_syn_sources}
    distributed_syn_condition = (
        recent_syn_count >= DDOS_DISTRIBUTED_SYN_LIMIT
        and len(recent_syn_ips) >= DDOS_DISTINCT_SOURCE_LIMIT
    )
    if distributed_syn_condition and not distributed_syn_alerted:
        distributed_syn_alerted = True
        reason = f"distributed_syn_flood_{len(recent_syn_ips)}_source_ips"
        _raise_attack_alert(
            "MULTIPLE SOURCES", "DDoS", recent_syn_count,
            DDOS_WINDOW, reason, global_event=True
        )
        print(
            f"[DDoS SYN DETECT] {recent_syn_count} TCP SYN trong {DDOS_WINDOW}s; "
            f"{len(recent_syn_ips)} IP nguon: {sorted(recent_syn_ips)}"
        )
    elif not distributed_syn_condition:
        distributed_syn_alerted = False

    # Nguong tong nhieu nguon: canh bao DDoS phan tan; khong block tat ca IP.
    if len(global_packet_times) >= DDOS_GLOBAL_LIMIT:
        _raise_attack_alert("MULTIPLE SOURCES", "DDoS", len(global_packet_times),
                            DDOS_WINDOW, "global_packet_rate_multiple_sources", global_event=True)
        global_packet_times.clear()


def start_sniffer():
    LOCAL_IPV4S.update(_load_local_ipv4s())
    print(f"[Sniffer] Giam sat IPv4 den PC C tren {INTERFACE}: {sorted(LOCAL_IPV4S)}; RTSP TCP/{TARGET_PORT}.")
    # Loc IPv4; detect_packet chi dem packet co dich la dia chi cua PC C.
    sniff(filter="ip", prn=detect_packet, store=False, iface=INTERFACE)



def _web_login_group_block(involved_ips, reason):
    """Chan ca nhom IP da tham gia brute-force phan tan vao dashboard,
    giong co che chan subnet cua RTSP: uu tien chan ca dai CIDR, IP nao
    khong chan duoc subnet (vd trung IP tin cay) thi chan rieng le."""
    blocked_any_subnet = False
    for ip in involved_ips:
        if block_subnet(ip, reason=reason):
            blocked_any_subnet = True
        else:
            block_ip(ip, reason=reason)
    return blocked_any_subnet


def _is_ip_blocked(ip):
    """Kiem tra ca DROP tung IP va DROP subnet, ke ca request tren ket noi cu."""
    try:
        address = ipaddress.ip_address(ip)
    except ValueError:
        return False

    normalized_ip = str(address)
    with block_lock:
        if normalized_ip in blocked_ips:
            return True
        for cidr in blocked_subnets:
            # IP duoc ACCEPT-exception trong subnet van duoc phep truy cap.
            if normalized_ip in subnet_exceptions.get(cidr, set()):
                continue
            try:
                network = ipaddress.ip_network(cidr, strict=False)
                if address.version == network.version and address in network:
                    return True
            except ValueError:
                continue
    return False
