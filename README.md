# Giám sát an ninh camera IoT trên Raspberry Pi 5

Camera Imou gửi video đến MediaMTX. Raspberry Pi 5 chạy dashboard Flask để hiển thị video, ghi nhận hoạt động đăng nhập và cảnh báo lưu lượng bất thường.

## Phụ lục A.4 – Cấu hình hệ thống và mã nguồn triển khai

[Hướng dẫn cấu hình Raspberry Pi, camera và dashboard](IoT_Security_Project/HUONG_DAN_CAU_HINH.md) trình bày các bước triển khai và cách kiểm tra từng dịch vụ.

| Nội dung đối chiếu với báo cáo | Tệp trong kho |
| --- | --- |
| Mạng, RTSP và HLS (Bảng 4) | [mediamtx.example.yml](IoT_Security_Project/mediamtx.example.yml) |
| Cổng, giao diện mạng, ngưỡng phát hiện và thời gian gỡ chặn (Bảng 4–6) | [.env.example](IoT_Security_Project/.env.example) và [config.py](IoT_Security_Project/iot_security/config.py) |
| Thuật toán A.1–A.3 và các thành phần của dashboard | [Cấu trúc mã nguồn](IoT_Security_Project/README.md) |

Các tệp mẫu để trống thông tin đăng nhập. Chỉ điền thông tin thật trong bản cấu hình riêng trên Raspberry Pi.
