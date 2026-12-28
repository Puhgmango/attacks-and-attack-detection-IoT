# IoT Security Dashboard

Dashboard chạy trên Raspberry Pi 5, nhận video HLS từ MediaMTX và hiển thị cảnh báo về lưu lượng IPv4 cũng như hoạt động xác thực web và RTSP.

**[Hướng dẫn cài đặt, cấu hình và kiểm tra](HUONG_DAN_CAU_HINH.md)** · [Biến môi trường mẫu](.env.example) · [Cấu hình MediaMTX mẫu](mediamtx.example.yml) · [Thư viện Python](requirements.txt)

## Đối chiếu với phụ lục A

Báo cáo trích dẫn phiên bản một tệp `dashboard_uib.py` tại tài liệu [10]. Trong kho này, nhóm đã tách các chức năng của phiên bản đó thành các mô-đun. Khởi chạy dashboard bằng [main.py](main.py).

| Mục | Chức năng | Vị trí hiện tại |
| --- | --- | --- |
| A.1 | Giữ các mẫu còn trong cửa sổ thời gian | [core.py](iot_security/core.py), hàm `_trim_times` |
| A.2 | Kiểm tra IP máy chủ và các IP tin cậy | [core.py](iot_security/core.py), hàm `_is_protected_local_ip` |
| A.3 | Kiểm tra đồng thời số gói SYN và số IP nguồn | [core.py](iot_security/core.py), điều kiện `distributed_syn_condition` trong `detect_packet` |
| A.4 | Đọc biến môi trường, cổng và ngưỡng phát hiện | [config.py](iot_security/config.py) |
| A.4 | Đăng nhập, phân quyền và chuyển tiếp video HLS | [web.py](iot_security/web.py), hàm `login` và `proxy_hls` |

## Vai trò thiết bị

Laptop A kiểm thử khả năng phát hiện DoS/DDoS. Laptop B kiểm thử xác thực web và RTSP. Raspberry Pi 5 (PC C) nhận luồng từ camera Imou, chạy MediaMTX, giám sát lưu lượng và thực thi quy tắc chặn bằng `iptables`.

Chỉ sử dụng dashboard trong mạng thử nghiệm mà nhóm được phép quản trị. Trước khi khởi chạy, đặt mật khẩu riêng cho từng tài khoản và kiểm tra địa chỉ camera, giao diện mạng cùng các ngoại lệ chặn.
