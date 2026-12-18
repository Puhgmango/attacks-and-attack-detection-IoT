# IoT Security Dashboard

## Cấu trúc
- `main.py`: điểm chạy duy nhất.
- `iot_security/config.py`: cấu hình hệ thống (có thể điều chỉnh bằng biến môi trường).
- `iot_security/core.py`: trạng thái dùng chung, xác thực, firewall, phát hiện gói tin và cảnh báo.
- `iot_security/web.py`: giao diện HTML/CSS/JS, đăng nhập, camera HLS proxy, API và route Flask.

## Cài đặt
```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
```

Cần cài `iptables` và quyền quản trị để thao tác firewall. Giao diện sniff gói tin cần quyền phù hợp.

## Chạy
Chạy từ thư mục gốc dự án:
```bash
sudo .venv/bin/python main.py
```
Mở `http://IP_RASPBERRY_PI:7000`.

## Lưu ý
- Đổi mật khẩu mặc định bằng các biến môi trường `ADMIN_PASSWORD`, `USER1_PASSWORD`, `USER2_PASSWORD` trước khi triển khai.
- Đặt `FLASK_SECRET_KEY` cố định và đủ ngẫu nhiên trong môi trường triển khai.
- Kiểm tra `SNIFF_INTERFACE`, `CAMERA_IP`, `TRUSTED_IPS`, `RTSP_PORT` cho đúng mạng thực tế.
- Hãy kiểm tra rule firewall trong môi trường thử nghiệm trước khi bật trên máy đang cung cấp dịch vụ.
