"""Giao diện HTML, đăng nhập, API và các route Flask."""
import json
import queue
import re
from urllib.error import HTTPError, URLError
from urllib.parse import quote
from urllib.request import Request, urlopen
from flask import Response, render_template_string, jsonify, request, redirect, url_for, session
from . import core
from .core import *

CAMERA_JS = """        // HLS duoc proxy qua dashboard de may client khong can truy cap truc tiep cong 8888.
        const IMOU_HLS_URL = window.location.origin + "/hls/imou/index.m3u8";

        const imouVideo = document.getElementById("imou-video");
        const cameraStatus = document.getElementById("camera-status");
        const cameraLive = document.getElementById("camera-live");

        function setCameraStatus(message, online) {
            cameraStatus.textContent = message;
            cameraLive.textContent = online ? "● LIVE" : "● OFFLINE";
            cameraLive.classList.toggle("offline", !online);
        }

        if (imouVideo.canPlayType("application/vnd.apple.mpegurl")) {
            // Trinh duyet co ho tro HLS native.
            imouVideo.src = IMOU_HLS_URL;
            imouVideo.addEventListener("loadedmetadata", () =>
                setCameraStatus("Da nhan duoc luong HLS tu MediaMTX.", true));
            imouVideo.addEventListener("error", () =>
                setCameraStatus("Khong tai duoc HLS. Kiem tra MediaMTX va duong dan imou/index.m3u8.", false));
        } else if (window.Hls && Hls.isSupported()) {
            const imouHls = new Hls({ enableWorker: true, lowLatencyMode: true });
            imouHls.loadSource(IMOU_HLS_URL);
            imouHls.attachMedia(imouVideo);
            imouHls.on(Hls.Events.MANIFEST_PARSED, () => {
                setCameraStatus("Da ket noi MediaMTX. Dang phat camera Imou.", true);
                imouVideo.play().catch(() => {
                    cameraStatus.textContent = "Da ket noi. Nhan Play de xem video.";
                });
            });
            imouHls.on(Hls.Events.ERROR, (event, data) => {
                if (data.fatal) {
                    setCameraStatus("Loi HLS: " + data.details +
                        ". Kiem tra MediaMTX va luong HLS.", false);
                    imouHls.destroy();
                }
            });
        } else {
            setCameraStatus("Trinh duyet khong ho tro HLS. Hay dung Firefox/Chrome moi.", false);
        }

"""

HTML_PAGE = """
<!DOCTYPE html>
<html lang="vi">
<head>
    <meta charset="utf-8">
    <title>Giam sat IoT - Raspberry Pi 5</title>
    <meta name="viewport" content="width=device-width, initial-scale=1">
    <script src="https://cdn.jsdelivr.net/npm/hls.js@1"></script>
    <link rel="preconnect" href="https://fonts.googleapis.com">
    <link rel="preconnect" href="https://fonts.gstatic.com" crossorigin>
    <link href="https://fonts.googleapis.com/css2?family=IBM+Plex+Mono:wght@400;500;600&family=IBM+Plex+Sans:wght@400;500;600&display=swap" rel="stylesheet">
    <style>
        :root {
            --bg: #0b1220;
            --panel: #10192c;
            --panel-alt: #0d1626;
            --border: #1f2c42;
            --text: #e7ecf3;
            --text-muted: #7e8fa8;
            --cyan: #49c5b6;
            --amber: #e3a008;
            --red: #d1483b;
        }
        * { box-sizing: border-box; }
        body {
            font-family: 'IBM Plex Sans', sans-serif;
            background: var(--bg);
            color: var(--text);
            margin: 0;
            padding: 32px 40px 60px;
            line-height: 1.5;
        }
        header { margin-bottom: 28px; }
        .eyebrow {
            display: flex; align-items: center; gap: 8px;
            font-family: 'IBM Plex Mono', monospace;
            font-size: 12.5px; color: var(--cyan); margin-bottom: 10px;
        }
        .dot {
            width: 8px; height: 8px; border-radius: 50%; background: var(--cyan);
            box-shadow: 0 0 0 0 rgba(73,197,182,.5);
            animation: pulse 2s infinite;
        }
        @keyframes pulse {
            0%   { box-shadow: 0 0 0 0 rgba(73,197,182,.45); }
            70%  { box-shadow: 0 0 0 8px rgba(73,197,182,0); }
            100% { box-shadow: 0 0 0 0 rgba(73,197,182,0); }
        }
        h1 {
            font-family: 'IBM Plex Mono', monospace;
            font-weight: 600; font-size: 26px; margin: 0 0 6px;
            letter-spacing: -0.2px;
        }
        .subtitle { color: var(--text-muted); font-size: 14.5px; max-width: 640px; }

        .statusbar {
            display: flex; flex-wrap: wrap;
            background: var(--panel);
            border: 1px solid var(--border);
            border-radius: 10px;
            margin: 24px 0 28px;
        }
        .stat {
            flex: 1; min-width: 180px;
            padding: 18px 24px;
            border-right: 1px solid var(--border);
        }
        .stat:last-child { border-right: none; }
        .stat .num {
            font-family: 'IBM Plex Mono', monospace;
            font-size: 30px; font-weight: 600;
        }
        .stat .label { color: var(--text-muted); font-size: 13px; margin-top: 2px; }
        #total-alerts { color: var(--text); }
        #unique-ips { color: var(--cyan); }
        .stat.danger .num { color: var(--red); }
        .stat.blocked .num { color: var(--amber); }

        .layout { display: grid; grid-template-columns: 320px 1fr; gap: 24px; align-items: start; }
        .side-stack { display: flex; flex-direction: column; gap: 24px; }
        @media (max-width: 860px) { .layout { grid-template-columns: 1fr; } }

        .panel {
            background: var(--panel);
            border: 1px solid var(--border);
            border-radius: 10px;
            overflow: hidden;
        }
        .panel h2 {
            font-size: 13.5px; font-weight: 600; color: var(--text-muted);
            margin: 0; padding: 14px 18px; border-bottom: 1px solid var(--border);
        }

        #alerts { max-height: 560px; overflow-y: auto; }
        .alert-row {
            padding: 13px 18px; border-bottom: 1px solid var(--border);
            border-left: 3px solid var(--red);
            font-size: 13.5px;
        }
        .alert-row:last-child { border-bottom: none; }
        .alert-row .ip {
            font-family: 'IBM Plex Mono', monospace; font-weight: 600; color: var(--red);
        }
        .alert-row .meta { color: var(--text-muted); font-size: 12px; margin-top: 3px; }
        .alert-enter { animation: slidein .35s ease-out; }
        @keyframes slidein {
            from { opacity: 0; transform: translateY(-6px); }
            to   { opacity: 1; transform: translateY(0); }
        }

        .block-row {
            display: flex; align-items: center; justify-content: space-between;
            padding: 12px 18px; border-bottom: 1px solid var(--border);
            border-left: 3px solid var(--amber);
            font-size: 13.5px;
        }
        .block-row:last-child { border-bottom: none; }
        .block-row .ip { font-family: 'IBM Plex Mono', monospace; font-weight: 600; color: var(--amber); }
        .block-row .meta { color: var(--text-muted); font-size: 12px; margin-top: 2px; }
        .unblock-btn {
            font-family: 'IBM Plex Sans', sans-serif; font-size: 12.5px;
            background: transparent; color: var(--text-muted);
            border: 1px solid var(--border); border-radius: 6px;
            padding: 6px 12px; cursor: pointer;
        }
        .unblock-btn:hover { color: var(--text); border-color: var(--text-muted); }
        .unblock-btn:disabled { opacity: .5; cursor: default; }

        table { width: 100%; border-collapse: collapse; font-size: 13.5px; }
        th, td { padding: 10px 18px; text-align: left; }
        th {
            font-family: 'IBM Plex Mono', monospace;
            font-weight: 500; font-size: 11.5px; color: var(--text-muted);
            border-bottom: 1px solid var(--border);
        }
        td { border-bottom: 1px solid var(--border); font-family: 'IBM Plex Mono', monospace; }
        td.ip { color: var(--cyan); }
        tbody tr:last-child td { border-bottom: none; }

        .camera-panel { margin: 0 0 24px; }
        .camera-toolbar {
            display: flex; justify-content: space-between; align-items: center;
            gap: 12px; flex-wrap: wrap; padding: 12px 18px;
            color: var(--text-muted); font-size: 12.5px;
        }
        .camera-live { color: var(--cyan); font-family: 'IBM Plex Mono', monospace; }
        .camera-live.offline { color: var(--red); }
        #imou-video {
            display: block; width: 100%; max-height: 520px;
            aspect-ratio: 16 / 9; background: #05080d; object-fit: contain;
        }
        #camera-status {
            padding: 10px 18px; color: var(--text-muted); font-size: 12.5px;
            border-top: 1px solid var(--border);
        }
        .empty { color: var(--text-muted); padding: 26px 18px; text-align: center; font-size: 13.5px; }
    </style>
</head>
<body>
    <header>
        <div class="eyebrow"><span class="dot" id="live-dot"></span><span id="live-label">Dang giam sat</span></div>
        <h1>Giam sat tan cong IoT</h1>
        <div class="subtitle">Raspberry Pi (PC C) giam sat hoat dong dang nhap va luu luong mang de phat hien tan cong.</div>
        <form action="/logout" method="post" style="margin-top:14px">
            <span style="color:var(--text-muted);font-size:13px;margin-right:10px">{{ user }} (quản trị viên)</span>
            <button type="submit" style="background:transparent;color:var(--text-muted);border:1px solid var(--border);border-radius:6px;padding:7px 14px;cursor:pointer">Đăng xuất</button>
        </form>
    </header>

    <div class="statusbar">
        <div class="stat"><div class="num" id="unique-ips">0</div><div class="label">IP nguon hoat dong (5 giay gan nhat)</div></div>
        <div class="stat danger"><div class="num" id="total-alerts">0</div><div class="label">Tong canh bao tan cong</div></div>
        <div class="stat blocked"><div class="num" id="blocked-count">0</div><div class="label">IP dang bi chan</div></div>
        <div class="stat"><div class="num" id="distinct-window">0</div><div class="label">IP dang nhap khac nhau / cua so</div></div>
        <div class="stat"><div class="num" id="auth-count" style="color:var(--cyan)">0</div><div class="label">So nguoi dang nhap dung</div></div>
    </div>

    <section class="panel camera-panel">
        <h2>CAMERA MONITOR - IMOU</h2>
        <div class="camera-toolbar">
            <span>Camera IP | Nguon: MediaMTX / HLS</span>
            <span id="camera-live" class="camera-live">● CONNECTING</span>
        </div>
        <video id="imou-video" controls autoplay muted playsinline></video>
        <div id="camera-status">Dang ket noi den luong camera...</div>
    </section>

    <div class="layout">
        <div class="side-stack">
            <div class="panel">
                <h2>Canh bao gan day</h2>
                <div id="alerts"><div class="empty">Chua co canh bao nao</div></div>
            </div>

            <div class="panel">
                <h2>IP dang bi chan</h2>
                <div id="blocked-list"><div class="empty">Chua chan IP nao</div></div>
            </div>

            <div class="panel">
                <h2>Subnet dang bi chan (brute-force phan tan)</h2>
                <div id="blocked-subnet-list"><div class="empty">Chua chan subnet nao</div></div>
            </div>

            <div class="panel">
                <h2>Da dang nhap dung (<span id="auth-count-title">0</span> nguoi)</h2>
                <div id="authorized-list"><div class="empty">Chua co ai dang nhap dung</div></div>
            </div>
        </div>

        <div class="panel">
            <h2>Log hoat dong</h2>
            <table>
                <thead><tr><th>Thoi gian</th><th>Dia chi IP</th><th>Hoat dong</th></tr></thead>
                <tbody id="log-body"><tr><td colspan="3" class="empty">Dang cho du lieu...</td></tr></tbody>
            </table>
        </div>
    </div>

    <script>
        /*__CAMERA_JS__*/
        const evtSource = new EventSource("/stream");
        const logBody = document.getElementById("log-body");
        const alertsDiv = document.getElementById("alerts");
        const blockedList = document.getElementById("blocked-list");
        const blockedSubnetList = document.getElementById("blocked-subnet-list");
        const authorizedList = document.getElementById("authorized-list");
        const liveDot = document.getElementById("live-dot");
        const liveLabel = document.getElementById("live-label");
        let firstRow = true;
        let firstAlert = true;

        function renderBlockedList(ips) {
            document.getElementById("blocked-count").innerText = ips.length;
            if (ips.length === 0) {
                blockedList.innerHTML = '<div class="empty">Chua chan IP nao</div>';
                return;
            }
            blockedList.innerHTML = "";
            ips.forEach(ip => {
                const row = document.createElement("div");
                row.className = "block-row";
                row.innerHTML = `
                    <div><div class="ip">${ip}</div><div class="meta">Dang bi chan</div></div>
                    <button class="unblock-btn" data-ip="${ip}">Go chan</button>`;
                blockedList.appendChild(row);
            });
        }

        function renderBlockedSubnetList(subnets) {
            if (subnets.length === 0) {
                blockedSubnetList.innerHTML = '<div class="empty">Chua chan subnet nao</div>';
                return;
            }
            blockedSubnetList.innerHTML = "";
            subnets.forEach(cidr => {
                const row = document.createElement("div");
                row.className = "block-row";
                row.innerHTML = `
                    <div><div class="ip">${cidr}</div><div class="meta">Chan ca dai subnet</div></div>
                    <button class="unblock-subnet-btn" data-subnet="${cidr}">Go chan</button>`;
                blockedSubnetList.appendChild(row);
            });
        }

        function esc(v) {
            const d = document.createElement("div");
            d.textContent = String(v);
            return d.innerHTML;
        }

        function addActivityRow(time, ip, activity) {
            if (firstRow) { logBody.innerHTML = ""; firstRow = false; }
            const row = document.createElement("tr");
            const timeCell = document.createElement("td");
            const ipCell = document.createElement("td");
            const activityCell = document.createElement("td");
            timeCell.textContent = time || "";
            ipCell.className = "ip";
            ipCell.textContent = ip || "";
            activityCell.textContent = activity || "";
            row.append(timeCell, ipCell, activityCell);
            logBody.prepend(row);
            while (logBody.rows.length > 20) logBody.deleteRow(-1);
        }

        function renderAuthorizedList(logins, count) {
            document.getElementById("auth-count").innerText = count;
            document.getElementById("auth-count-title").innerText = count;
            if (!logins || logins.length === 0) {
                authorizedList.innerHTML = '<div class="empty">Chua co ai dang nhap dung</div>';
                return;
            }
            authorizedList.innerHTML = "";
            logins.forEach(l => {
                const row = document.createElement("div");
                row.className = "block-row";
                row.innerHTML = `<div><div class="ip">${esc(l.ip)}</div>
                    <div class="meta">user: ${esc(l.user)} | ${esc(l.source)} | ${esc(l.time)}</div></div>`;
                authorizedList.appendChild(row);
            });
        }

        blockedSubnetList.addEventListener("click", function(e) {
            if (!e.target.classList.contains("unblock-subnet-btn")) return;
            const cidr = e.target.dataset.subnet;
            e.target.disabled = true;
            e.target.innerText = "Dang go...";
            fetch(`/unblock_subnet/${cidr}`, { method: "POST" }).catch(() => {
                e.target.disabled = false;
                e.target.innerText = "Go chan";
            });
        });

        blockedList.addEventListener("click", function(e) {
            if (!e.target.classList.contains("unblock-btn")) return;
            const ip = e.target.dataset.ip;
            e.target.disabled = true;
            e.target.innerText = "Dang go...";
            fetch(`/unblock/${ip}`, { method: "POST" }).catch(() => {
                e.target.disabled = false;
                e.target.innerText = "Go chan";
            });
        });

        // Nap san danh sach nguoi dang nhap dung khi mo dashboard.
        fetch("/api/logins").then(r => r.json())
            .then(d => renderAuthorizedList(d.logins, d.count)).catch(() => {});

        evtSource.onopen = function() {
            liveDot.style.background = "var(--cyan)";
            liveLabel.textContent = "Dang giam sat";
        };
        evtSource.onerror = function() {
            liveDot.style.background = "var(--red)";
            liveLabel.textContent = "Mat ket noi - dang thu lai...";
        };

        evtSource.onmessage = function(e) {
            const msg = JSON.parse(e.data);
            if (msg.type === "connection") {
                addActivityRow(msg.data.time, msg.data.ip, `TCP SYN den cong ${msg.data.port}`);
                document.getElementById("unique-ips").innerText = msg.data.unique_ips;
            } else if (msg.type === "ip_count") {
                document.getElementById("unique-ips").innerText = msg.data.unique_ips;
            } else if (msg.type === "activity") {
                const sources = msg.data.source_ips && msg.data.source_ips.length
                    ? ` | IP nguon: ${msg.data.source_ips.join(", ")}` : "";
                const details = `${msg.data.activity} | ${msg.data.count} lan/${msg.data.window}s | ${msg.data.reason}${sources}`;
                addActivityRow(msg.data.time, msg.data.ip, details);
            } else if (msg.type === "alert") {
                if ((msg.data.attack || "").toLowerCase().includes("rtsp")) return;
                if (firstAlert) { alertsDiv.innerHTML = ""; firstAlert = false; }
                const row = document.createElement("div");
                row.className = "alert-row alert-enter";
                row.innerHTML = `<div class="ip">${msg.data.attack || "Tan cong"} - ${msg.data.ip}</div><div class="meta">${msg.data.reason || ""} | ${msg.data.count} lan trong ${msg.data.window}s - ${msg.data.time}</div>`;
                alertsDiv.prepend(row);
                while (alertsDiv.children.length > 15) alertsDiv.removeChild(alertsDiv.lastChild);
                document.getElementById("total-alerts").innerText = msg.data.total_alerts;
            } else if (msg.type === "blocked" || msg.type === "unblocked") {
                renderBlockedList(msg.data.blocked_ips);
            } else if (msg.type === "blocked_subnet" || msg.type === "unblocked_subnet") {
                renderBlockedSubnetList(msg.data.blocked_subnets);
            } else if (msg.type === "login_update") {
                renderAuthorizedList(msg.data.logins, msg.data.count);
            } else if (msg.type === "login_success") {
                renderAuthorizedList(msg.data.logins, msg.data.count);
                if (firstAlert) { alertsDiv.innerHTML = ""; firstAlert = false; }
                const row = document.createElement("div");
                row.className = "alert-row alert-enter";
                row.innerHTML = `<div class="ip">Dang nhap DUNG - ${esc(msg.data.ip)}</div><div class="meta">user: ${esc(msg.data.user)} | ${esc(msg.data.source)} | ${esc(msg.data.time)}</div>`;
                alertsDiv.prepend(row);
                while (alertsDiv.children.length > 15) alertsDiv.removeChild(alertsDiv.lastChild);

                addActivityRow(msg.data.time, msg.data.ip,
                    `Dang nhap thanh cong - user: ${msg.data.user} (${msg.data.source})`);
            } else if (msg.type === "distributed_status") {
                document.getElementById("distinct-window").innerText =
                    `${msg.data.distinct_ips}/${msg.data.threshold}`;
            }
        };
    </script>
</body>
</html>
"""

CAMERA_PAGE = """
<!DOCTYPE html>
<html lang="vi">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>Camera - IoT Security</title>
<script src="https://cdn.jsdelivr.net/npm/hls.js@1"></script>
<style>
*{box-sizing:border-box} body{margin:0;font-family:Arial,sans-serif;background:#0b1220;color:#e7ecf3;padding:24px}
.wrap{max-width:960px;margin:0 auto}
.top{display:flex;justify-content:space-between;align-items:center;gap:12px;flex-wrap:wrap;margin-bottom:18px}
.brand{color:#49c5b6;font-size:12px;letter-spacing:2px;font-weight:bold}
h1{font-size:22px;margin:6px 0 0}
.who{color:#7e8fa8;font-size:13px;margin-right:10px}
.panel{background:#10192c;border:1px solid #1f2c42;border-radius:12px;overflow:hidden}
.panel h2{font-size:13.5px;color:#7e8fa8;margin:0;padding:14px 18px;border-bottom:1px solid #1f2c42}
.camera-toolbar{display:flex;justify-content:space-between;padding:12px 18px;color:#7e8fa8;font-size:12.5px}
.camera-live{color:#49c5b6;font-family:monospace}.camera-live.offline{color:#d1483b}
#imou-video{display:block;width:100%;aspect-ratio:16/9;background:#05080d;object-fit:contain}
#camera-status{padding:10px 18px;color:#7e8fa8;font-size:12.5px;border-top:1px solid #1f2c42}
button{background:transparent;color:#7e8fa8;border:1px solid #1f2c42;border-radius:6px;padding:7px 14px;cursor:pointer}
</style>
</head>
<body><div class="wrap">
<div class="top">
  <div><div class="brand">IOTSECURITY / RASPBERRY PI</div><h1>Xem camera</h1></div>
  <form action="/logout" method="post"><span class="who">{{ user }}</span><button type="submit">Đăng xuất</button></form>
</div>
<section class="panel">
  <h2>CAMERA MONITOR - IMOU</h2>
  <div class="camera-toolbar"><span>Nguon: MediaMTX / HLS</span><span id="camera-live" class="camera-live">● CONNECTING</span></div>
  <video id="imou-video" controls autoplay muted playsinline></video>
  <div id="camera-status">Dang ket noi den luong camera...</div>
</section>
</div>
<script>
/*__CAMERA_JS__*/
</script>
</body></html>
"""

HTML_PAGE = HTML_PAGE.replace("/*__CAMERA_JS__*/", CAMERA_JS)
CAMERA_PAGE = CAMERA_PAGE.replace("/*__CAMERA_JS__*/", CAMERA_JS)


@app.route("/login", methods=["GET", "POST"])
def login():
    client_ip = request.remote_addr or "0.0.0.0"
    # Kiem tra block truoc ca session dang nhap san: IP da bi chan khong duoc
    # tiep tuc vao he thong hoac dang nhap lai bang mat khau dung.
    if core._is_ip_blocked(client_ip):
        abort(403)
    if session.get("dashboard_logged_in"):
        return redirect(url_for("index"))
    error = None
    next_url = request.args.get("next") or request.form.get("next") or "/"
    # Chi chap nhan redirect noi bo, tranh open redirect ra website khac.
    if not next_url.startswith("/") or next_url.startswith("//"):
        next_url = "/"
    if request.method == "POST":
        now = time.time()
        is_saved_login_ip = client_ip in subnet_exempt_ips
        core._trim_times(web_failed_logins[client_ip], now, WEB_LOGIN_WINDOW)
        username = request.form.get("username", "")
        password = request.form.get("password", "")
        credentials_ok = (username in USERS and
                           check_password_hash(USERS[username], password))
        if len(web_failed_logins[client_ip]) >= WEB_LOGIN_LIMIT:
            # Da du 5 lan sai trong cua so thoi gian: khong cho phep bo qua
            # nguong chi vi IP nay tung dang nhap thanh cong truoc day.
            core._raise_attack_alert(client_ip, "Brute-force Dashboard",
                                     len(web_failed_logins[client_ip]), WEB_LOGIN_WINDOW,
                                     "web_login_threshold")
            abort(403)

        # Chi dem cac lan dang nhap SAI de phat hien brute-force phan tan.
        # Request nhap dung ngay lan dau khong duoc tinh la mot dau hieu tan cong.
        if not credentials_ok and not is_saved_login_ip:
            web_distributed_attempts.append((now, client_ip))
        web_distributed_attempts[:] = [
            (t, ip) for t, ip in web_distributed_attempts
            if now - t <= WEB_LOGIN_WINDOW and ip not in subnet_exempt_ips
        ]
        involved_ips = sorted({ip for _, ip in web_distributed_attempts})
        if len(involved_ips) < WEB_DISTINCT_IP_THRESHOLD:
            # Het cua so tan cong phan tan: khong de co canh bao cu khoa dang nhap moi.
            core.web_distributed_alerted = False
        broadcast("distributed_status", {
            "distinct_ips": len(involved_ips),
            "window": WEB_LOGIN_WINDOW,
            "threshold": WEB_DISTINCT_IP_THRESHOLD,
        })

        # Chi coi la dang nhap trung trong dot tan cong phan tan khi IP hien tai
        # da co lan dang nhap SAI trong cua so va nhom co dau hieu tan cong.
        # Cac IP dang nhap dung ngay lan dau khong bi khoa boi hoat dong cua IP khac.
        is_suspicious = not is_saved_login_ip and client_ip in involved_ips and (
            core.web_distributed_alerted
            or client_ip in already_alerted
            or len(involved_ips) >= WEB_SUSPICIOUS_LOGIN_DISTINCT_IPS
        )

        if credentials_ok and is_suspicious:
            # Do DUNG mat khau nhung dang trong luc co dau hieu tan cong
            # (don le hoac phan tan nhieu IP) -> KHONG cho dang nhap, coi la
            # ke tan cong va chan ngay (ca nhom IP neu la phan tan).
            print(f"[SECURITY] {client_ip} do DUNG tai khoan '{username}' vao dashboard nhung dang "
                  f"trong luc co dau hieu brute-force ({len(involved_ips)} IP khac nhau trong "
                  f"{WEB_LOGIN_WINDOW}s) -> KHONG cho dang nhap, tien hanh chan.")
            core._raise_attack_alert(client_ip, "Brute-force Dashboard",
                                     max(len(web_failed_logins[client_ip]), len(involved_ips)),
                                     WEB_LOGIN_WINDOW, "web_login_success_during_attack")
            if len(involved_ips) >= WEB_SUSPICIOUS_LOGIN_DISTINCT_IPS:
                core._web_login_group_block(involved_ips, reason="web_login_distributed_multi_ip")
            abort(403)

        if credentials_ok:
            web_failed_logins.pop(client_ip, None)
            # Dang nhap thanh cong sau toi da 4 lan sai: xoa IP khoi nhom dem sai,
            # de nhung lan thu tiep theo khong bi anh huong boi lich su cu.
            web_distributed_attempts[:] = [
                (t, ip) for t, ip in web_distributed_attempts if ip != client_ip
            ]
            remaining_ips = {ip for _, ip in web_distributed_attempts}
            if len(remaining_ips) < WEB_DISTINCT_IP_THRESHOLD:
                core.web_distributed_alerted = False
            session.clear()
            session["dashboard_logged_in"] = True
            session["dashboard_user"] = username
            session["dashboard_role"] = role_of(username)
            register_login(client_ip, username, "Web")
            # User thuong chi duoc vao trang camera; admin vao dashboard.
            if session["dashboard_role"] != "admin" and not next_url.startswith("/camera"):
                next_url = url_for("camera")
            return redirect(next_url)

        # Dang nhap sai: ghi nhan va kiem tra nguong brute-force dashboard
        # (theo tung IP rieng le truoc).
        web_failed_logins[client_ip].append(now)
        count = len(web_failed_logins[client_ip])
        if count >= WEB_LOGIN_LIMIT:
            core._raise_attack_alert(client_ip, "Brute-force Dashboard", count, WEB_LOGIN_WINDOW,
                                     "web_login_threshold")
            abort(403)

        # Kiem tra nguong PHAN TAN: nhieu IP khac nhau cung dang nhap sai.
        if len(involved_ips) >= WEB_DISTINCT_IP_THRESHOLD and not core.web_distributed_alerted:
            core.web_distributed_alerted = True
            core._raise_attack_alert("MULTIPLE SOURCES", "Brute-force Dashboard phan tan",
                                     len(involved_ips), WEB_LOGIN_WINDOW,
                                     "web_login_distributed_multi_ip", global_event=True,
                                     source_ips=involved_ips)
            print(f"[DISTRIBUTED DETECT] Dashboard: {len(involved_ips)} IP khac nhau; "
                  f"nguon: {involved_ips}")
            core._web_login_group_block(involved_ips, reason="web_login_distributed_multi_ip")
        elif core.web_distributed_alerted and not is_saved_login_ip:
            # Da canh bao roi: chan luon IP moi tiep tuc xuat hien.
            block_ip(client_ip, reason="web_login_distributed_multi_ip")

        error = "Tài khoản hoặc mật khẩu không chính xác."
    return render_template_string(LOGIN_PAGE, error=error, next=next_url)


@app.route("/logout", methods=["POST"])
@login_required
def logout():
    unregister_login(request.remote_addr or "?", session.get("dashboard_user"), "Web")
    session.clear()
    return redirect(url_for("login"))


@app.route("/")
@login_required
def index():
    if session.get("dashboard_role") != "admin":
        return redirect(url_for("camera"))
    return render_template_string(HTML_PAGE, user=session.get("dashboard_user", ""))


@app.route("/camera")
@login_required
def camera():
    """Trang chi co luong camera - admin va user deu xem duoc."""
    return render_template_string(CAMERA_PAGE, user=session.get("dashboard_user", ""))


@app.route("/hls/<path:resource>")
@login_required
def proxy_hls(resource):
    """Proxy luong HLS qua session dashboard de may khach khong can mo cong 8888."""
    parts = resource.split("/")
    if not resource.startswith("imou/") or any(part in {"", ".", ".."} for part in parts):
        abort(404)

    upstream_url = f"http://127.0.0.1:8888/{quote(resource, safe='/')}"
    if request.query_string:
        upstream_url += "?" + request.query_string.decode("ascii")
    headers = {}
    if request.headers.get("Range"):
        headers["Range"] = request.headers["Range"]
    upstream_request = Request(upstream_url, headers=headers)

    try:
        upstream = urlopen(upstream_request, timeout=10)
    except HTTPError as e:
        upstream = e
    except URLError as e:
        app.logger.error("MediaMTX HLS proxy failed for %s: %s", resource, e.reason)
        return Response("MediaMTX HLS stream is unavailable.", status=502, mimetype="text/plain")

    with upstream:
        body = upstream.read()
        content_type = upstream.headers.get("Content-Type", "application/octet-stream")
        if resource.lower().endswith(".m3u8") or "mpegurl" in content_type.lower():
            manifest = body.decode("utf-8", errors="replace")
            manifest = re.sub(r"https?://[^/\s\"']+:8888/", "/hls/", manifest, flags=re.IGNORECASE)
            manifest = re.sub(r'(?<![A-Za-z0-9+.-])/(imou/)', r"/hls/\1", manifest)
            body = manifest.encode("utf-8")

        status = getattr(upstream, "status", getattr(upstream, "code", 200))
        response = Response(body, status=status, content_type=content_type)
        for header in ("Accept-Ranges", "Cache-Control", "Content-Range", "ETag", "Last-Modified"):
            if upstream.headers.get(header):
                response.headers[header] = upstream.headers[header]
        return response


@app.route("/api/logins")
@admin_required
def api_logins():
    return jsonify(login_snapshot())


@app.route("/unblock/<ip>", methods=["POST"])
@admin_required
def manual_unblock(ip):
    unblock_ip(ip, reason="manual")
    return jsonify({"ok": True, "ip": ip})


@app.route("/unblock_subnet/<path:cidr>", methods=["POST"])
@admin_required
def manual_unblock_subnet(cidr):
    unblock_subnet(cidr, reason="manual")
    return jsonify({"ok": True, "subnet": cidr})


@app.route("/stream")
@admin_required
def stream():
    def event_stream():
        q = queue.Queue()
        initial_count = active_ip_count()
        with clients_lock:
            clients.append(q)
            q.put(json.dumps({
                "type": "ip_count",
                "data": {"unique_ips": initial_count, "window": ACTIVE_IP_WINDOW},
            }))
        try:
            while True:
                message = q.get()
                yield f"data: {message}\n\n"
        finally:
            with clients_lock:
                clients.remove(q)

    return Response(event_stream(), mimetype="text/event-stream")
