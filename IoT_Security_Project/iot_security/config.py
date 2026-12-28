"""Cấu hình hệ thống IoT Security Dashboard."""
import os
from pathlib import Path as _Path

from dotenv import load_dotenv as _load_dotenv


# Chỉ đọc cấu hình của dự án. Biến đã đặt trong môi trường được ưu tiên.
_env_file = _Path(__file__).resolve().parents[1] / ".env"
if _env_file.is_file():
    _load_dotenv(_env_file, override=False, interpolate=False)
    _required = ("ADMIN_PASSWORD", "USER1_PASSWORD", "USER2_PASSWORD", "FLASK_SECRET_KEY")
    _missing = [key for key in _required if not os.getenv(key, "").strip()]
    if _missing:
        raise ValueError("Cần điền các biến trong .env trước khi chạy: " + ", ".join(_missing))

# Laptop A kiểm thử DoS/DDoS. Laptop B kiểm thử xác thực web và RTSP.
# Raspberry Pi 5 (PC C) chạy MediaMTX và dashboard giám sát.
THRESHOLD = int(os.getenv("BRUTE_FORCE_LIMIT", "5"))
TIME_WINDOW = int(os.getenv("BRUTE_FORCE_WINDOW", "10"))
# Tuy chon: gioi han bo dem "nhieu nguon" chi theo danh sach IP alias biet truoc.
# De trong (mac dinh) de bo dem ap dung cho MOI IP nguon, khong can biet truoc
# dai IP cua ke tan cong - day la cach phat hien thuc te hon cho IDS/IPS.
BRUTE_FORCE_ALIAS_IPS = {
    ip.strip() for ip in os.getenv("BRUTE_FORCE_ALIAS_IPS", "").split(",") if ip.strip()
}
# Brute-force phan tan: nhieu IP nguon KHAC NHAU cung gui Authorization den
# cung mot target trong TIME_WINDOW giay, moi IP co the chi thu 1 lan nen
# khong bao gio vuot THRESHOLD rieng le (vd ky thuat IP alias/Sybil).
DISTINCT_IP_THRESHOLD = int(os.getenv("BRUTE_FORCE_DISTINCT_IP_THRESHOLD", "5"))
# Khi vuot nguong phan tan, chan CA DAI SUBNET (CIDR) chua cac IP da thay,
# thay vi chi chan tung IP da quan sat duoc - nho vay IP moi (chua tung
# gui goi tin) trong cung subnet cung bi DROP ngay tu kernel, khong can
# doi toi khi no xuat hien de chan rieng le.
BRUTE_FORCE_SUBNET_PREFIX = int(os.getenv("BRUTE_FORCE_SUBNET_PREFIX", "28"))
TARGET_PORT = int(os.getenv("RTSP_PORT", "8554"))
INTERFACE = os.getenv("SNIFF_INTERFACE", "wlan0")
DASHBOARD_PORT = int(os.getenv("DASHBOARD_PORT", "7000"))
AUTO_UNBLOCK_SECONDS = int(os.getenv("AUTO_UNBLOCK_SECONDS", "60"))  # 0 = khong tu dong go chan

# Nguong DoS theo tung IP trong cua so DDOS_WINDOW giay.
DDOS_WINDOW = int(os.getenv("DDOS_WINDOW", "5"))
DDOS_PACKET_LIMIT = int(os.getenv("DDOS_PACKET_LIMIT", "1200"))
DDOS_SYN_LIMIT = int(os.getenv("DDOS_SYN_LIMIT", "150"))
DDOS_UDP_LIMIT = int(os.getenv("DDOS_UDP_LIMIT", "300"))
DDOS_ICMP_LIMIT = int(os.getenv("DDOS_ICMP_LIMIT", "100"))
# Nguong tong de nhan biet dau hieu DDoS phan tan. Chi canh bao, khong chan hang loat.
DDOS_GLOBAL_LIMIT = int(os.getenv("DDOS_GLOBAL_LIMIT", "4000"))

# Cua so de hien thi so IP nguon dang hoat dong tren dashboard.
ACTIVE_IP_WINDOW = max(1.0, float(os.getenv("ACTIVE_IP_WINDOW", "5")))

# Nguong phat hien SYN-flood phan tan: nhieu IP cung gui TCP SYN den PC C
# trong DDOS_WINDOW giay. Day la canh bao DDoS, khong tu dong chan IP nguon.
DDOS_DISTRIBUTED_SYN_LIMIT = int(os.getenv("DDOS_DISTRIBUTED_SYN_LIMIT", "100"))
DDOS_DISTINCT_SOURCE_LIMIT = int(os.getenv("DDOS_DISTINCT_SOURCE_LIMIT", "10"))

# Neu >= so IP nguon KHAC NHAU nay cung gui Authorization den RTSP trong
# TIME_WINDOW giay, 1 lan dang nhap DUNG trong nhom nay KHONG duoc coi la
# hop le nua (vd tan cong Sybil/IP alias nhu fakeip_rtsp.py) - se bi chan
# thay vi duoc mien chan. Nho de thap (>=2) de bat duoc ca khi ke tan cong
# do trung mat khau rat som, truoc khi dat DISTINCT_IP_THRESHOLD day du.
SUSPICIOUS_LOGIN_DISTINCT_IPS = int(os.getenv("SUSPICIOUS_LOGIN_DISTINCT_IPS", "2"))

# Chong brute-force vao CHINH TRANG DANG NHAP DASHBOARD (giao dien web).
WEB_LOGIN_LIMIT = int(os.getenv("WEB_LOGIN_LIMIT", "5"))
WEB_LOGIN_WINDOW = int(os.getenv("WEB_LOGIN_WINDOW", "30"))
# Brute-force PHAN TAN vao trang dang nhap WEB: nhieu IP nguon KHAC NHAU cung
# POST /login trong WEB_LOGIN_WINDOW giay, moi IP co the chi thu 1 lan nen
# khong bao gio vuot WEB_LOGIN_LIMIT rieng le (vd ky thuat IP alias/Sybil,
# giong fakeip_rtsp.py nhung nham vao chinh dashboard thay vi RTSP).
WEB_DISTINCT_IP_THRESHOLD = int(os.getenv("WEB_LOGIN_DISTINCT_IP_THRESHOLD", "5"))
# Neu dang co >= so IP nay cung POST /login gan day, 1 lan dang nhap DUNG
# trong nhom nay KHONG duoc tin la hop le - se bi chan thay vi cho vao.
WEB_SUSPICIOUS_LOGIN_DISTINCT_IPS = int(os.getenv("WEB_SUSPICIOUS_LOGIN_DISTINCT_IPS", "2"))

FW_INPUT_CHAIN = "IOT_GUARD_INPUT"  # PC C la dich; chi can chain INPUT
LOGIN_IPS_FILE = os.getenv(
    "DASHBOARD_LOGIN_IPS_FILE",
    os.path.join(os.path.dirname(os.path.abspath(__file__)), "dashboard_login_ips.json"),
)
# Camera publisher: khong de IDS tu dong chan luong video hop le.
CAMERA_IP = os.getenv("CAMERA_IP", "192.168.1.115").strip()
TRUSTED_IPS = {x.strip() for x in os.getenv("TRUSTED_IPS", "").split(",") if x.strip()}
if CAMERA_IP:
    TRUSTED_IPS.add(CAMERA_IP)

