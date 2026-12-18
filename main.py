"""Điểm khởi chạy duy nhất của hệ thống."""
import threading
import subprocess

from iot_security import core
from iot_security import web  # đăng ký các route Flask


def main():
    try:
        core.setup_firewall()
    except (subprocess.CalledProcessError, FileNotFoundError) as exc:
        raise SystemExit(
            f"Không thể khởi tạo firewall: {exc}. "
            "Hãy cài iptables và chạy chương trình bằng sudo."
        )

    threading.Thread(target=core.start_sniffer, daemon=True).start()
    threading.Thread(target=core.publish_active_ip_count, daemon=True).start()

    print(f"Dashboard đang chạy tại http://0.0.0.0:{core.DASHBOARD_PORT}")
    print("[!] Cần quyền sudo để sniff gói tin và quản lý iptables.")
    try:
        core.app.run(host="0.0.0.0", port=core.DASHBOARD_PORT, threaded=True)
    except KeyboardInterrupt:
        pass
    finally:
        print("\\n[*] Đang gỡ chặn tất cả IP trước khi thoát...")
        for ip in list(core.blocked_ips.keys()):
            core.unblock_ip(ip, reason="shutdown")


if __name__ == "__main__":
    main()
