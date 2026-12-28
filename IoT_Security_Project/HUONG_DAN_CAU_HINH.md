# Phụ lục A.4 – Cấu hình hệ thống và mã nguồn triển khai

Mẫu này dùng Raspberry Pi 5 chạy Raspberry Pi OS, camera Imou có hỗ trợ RTSP và MediaMTX 1.23.0. Các địa chỉ dưới đây thuộc mạng thử nghiệm trong Bảng 4. Khi đổi mạng, thay các giá trị tương ứng trong bản cấu hình riêng.

## 1. Đặt địa chỉ cho Raspberry Pi và camera

| Thành phần | Giá trị trong báo cáo | Nơi thiết lập |
| --- | --- | --- |
| Raspberry Pi 5 | `192.168.1.145` trên `wlan0` | Đặt trước địa chỉ DHCP trên bộ định tuyến, sau đó cập nhật `rtspAddress` |
| Camera Imou | `192.168.1.115` | Đặt trước địa chỉ DHCP, cập nhật `CAMERA_IP` và URL nguồn trong `paths.imou.source` |
| Máy chủ RTSP | `rtsp://192.168.1.145:8554/imou` | Cổng trong `rtspAddress` phải trùng với `RTSP_PORT` |
| HLS nội bộ | `http://127.0.0.1:8888/imou/index.m3u8` | `hlsAddress` trong MediaMTX và `proxy_hls` trong Flask |
| Dashboard | `http://192.168.1.145:7000` | `DASHBOARD_PORT` trong `.env` |

Trên Pi, chạy hai lệnh sau để xem địa chỉ MAC và IPv4 của giao diện Wi-Fi.

```bash
ip link show dev wlan0
ip -4 address show dev wlan0
```

Trong mục **DHCP reservation** của bộ định tuyến, ghép địa chỉ MAC của `wlan0` với địa chỉ IPv4 còn trống dành cho Pi. Làm tương tự với MAC của camera. Sau khi hai thiết bị nhận lại địa chỉ, kiểm tra danh sách thiết bị trên bộ định tuyến và chạy lại lệnh thứ hai trên Pi. Nếu dùng Ethernet, thay `wlan0` bằng tên giao diện thực tế ở cả lệnh kiểm tra và `SNIFF_INTERFACE`.

Dashboard tự đọc IPv4 trên giao diện đã chọn. Biến `CAMERA_IP` thêm camera vào nhóm địa chỉ tin cậy. MediaMTX lấy URL video từ tệp YAML riêng.

## 2. Cài đặt trên Pi

Từ thư mục gốc của kho, vào `IoT_Security_Project`. Thực hiện các bước còn lại trong thư mục đó.

```bash
cd IoT_Security_Project
sudo apt update
sudo apt install python3-venv iproute2 iptables libpcap-dev curl
python3 -m venv .venv
.venv/bin/python -m pip install -r requirements.txt
.venv/bin/python -m pip check
uname -m
```

Cài [MediaMTX 1.23.0](https://github.com/bluenviron/mediamtx/releases/tag/v1.23.0) theo [hướng dẫn chính thức](https://mediamtx.org/docs/kickoff/install). Chọn bản Linux ARM64 nếu `uname -m` trả về `aarch64`. Kiểm tra bằng `mediamtx --version`. Các lệnh dưới đây giả định chương trình có trong `PATH`. Nếu dùng bản giải nén, chỉ chép tệp thực thi vào thư mục dự án rồi gọi `./mediamtx`. Tệp `mediamtx.yml` đi kèm bản phát hành dùng cấu hình chung, khác với mẫu của nhóm.

## 3. Tạo bản cấu hình riêng

```bash
umask 077
cp -n .env.example .env
cp -n mediamtx.example.yml mediamtx.yml
chmod 600 .env mediamtx.yml
```

Tùy chọn `-n` giữ lại tệp đã có. Nếu trước đó Pi đã chạy MediaMTX, sao lưu cấu hình riêng và đối chiếu với mẫu trước khi áp dụng. Hai tệp riêng và nhật ký IP đăng nhập nằm trong [danh sách loại trừ của Git](.gitignore). Chỉ chia sẻ các bản mẫu. Tránh đưa URL camera có thông tin đăng nhập vào ảnh chụp hoặc nhật ký công khai.

### Dashboard

Các mật khẩu mặc định của phiên bản cũ đã xuất hiện trong mã nguồn công khai. Hãy thay chúng trước khi đưa dashboard lên mạng. Mở `.env` bằng trình soạn thảo trên Pi. Đặt mật khẩu riêng cho `ADMIN_PASSWORD`, `USER1_PASSWORD` và `USER2_PASSWORD`, tương ứng với ba tài khoản web `cuong`, `duy` và `phung`. Mặc định `cuong` có quyền quản trị. Tạo một khóa phiên ngẫu nhiên trên Pi bằng lệnh dưới đây và điền kết quả vào `FLASK_SECRET_KEY`.

```bash
.venv/bin/python -c 'import secrets; print(secrets.token_hex(32))'
```

Dùng dấu nháy đơn bao quanh giá trị có khoảng trắng hoặc ký tự `#`. [config.py](iot_security/config.py) đọc `.env` lúc khởi động và ưu tiên biến đã có trong môi trường của tiến trình. Khi có tệp `.env`, dashboard sẽ báo tên các mục còn thiếu nếu một trong bốn giá trị trên để trống. Khởi động lại dashboard sau khi sửa.

### Camera Imou và MediaMTX

1. Bật RTSP trên camera nếu thiết bị yêu cầu. Lấy URL RTSP đúng với mẫu camera, kênh và luồng hình đã chọn. Ưu tiên luồng H.264 để xem trên trình duyệt.
2. Trong `mediamtx.yml`, thay toàn bộ URL ở `paths.imou.source` bằng URL thật của camera. Cổng `554` và phần đường dẫn trong tệp mẫu chỉ để minh họa. Nếu camera yêu cầu xác thực, dùng tài khoản có quyền xem và mã hóa phần tên, mật khẩu theo quy tắc URL khi có ký tự đặc biệt. Giữ tên luồng đầu ra là `imou` vì dashboard dùng tên này.
3. Sửa `rtspAddress` theo IPv4 của Pi. Giữ `hlsAddress` ở `127.0.0.1:8888`. Flask kiểm tra phiên đăng nhập trước khi chuyển tiếp video cho trình duyệt. Với `sourceOnDemand: true`, MediaMTX kết nối camera khi có yêu cầu xem.
4. Để máy khách RTSP trong LAN xem được như mô hình báo cáo, thay `THAY_MAT_KHAU_DOC_RTSP` bằng mật khẩu riêng và điều chỉnh dải `192.168.1.0/24` theo mạng được phép. Bỏ tiền tố `# ` của sáu dòng từ `- user: imou_reader` đến `path: imou`, giữ nguyên độ thụt dòng YAML. Tài khoản này chỉ được đọc luồng `imou`. Nếu giữ nguyên chú thích, chỉ tiến trình cục bộ trên Pi được đọc luồng.

Tách biệt mật khẩu camera, tài khoản đọc RTSP và tài khoản web. Mẫu dùng HTTP và RTSP Basic trong mạng thử nghiệm riêng. Không chuyển tiếp các cổng dịch vụ ra Internet.

## 4. Kiểm tra và khởi chạy

Trong cửa sổ dòng lệnh thứ nhất, xác thực cấu trúc YAML rồi chạy MediaMTX. Nếu đã có dịch vụ MediaMTX đang chạy, dùng một phiên duy nhất với đúng tệp cấu hình.

```bash
mediamtx --validate-conf=mediamtx.yml
mediamtx mediamtx.yml
```

Trong cửa sổ thứ hai, vào cùng thư mục `IoT_Security_Project` rồi kiểm tra danh sách phát. Kết quả hợp lệ bắt đầu bằng `#EXTM3U`. Việc kiểm tra cú pháp YAML chưa xác nhận camera đã kết nối được.

```bash
curl -fsS --max-time 20 http://127.0.0.1:8888/imou/index.m3u8 | head -n 1
```

Kiểm tra địa chỉ quản trị và các ngoại lệ trong `TRUSTED_IPS` trước khi khởi động dashboard. Chương trình cần quyền thu thập gói tin và quản lý chuỗi `IOT_GUARD_INPUT` của `iptables`. Chỉ chạy bản mã đã kiểm tra trên Pi dùng cho thí nghiệm.

```bash
sudo .venv/bin/python main.py
```

| Bước xác nhận | Kết quả mong đợi |
| --- | --- |
| Mở trang chủ trong cửa sổ riêng tư | Trình duyệt chuyển tới `/login` |
| Đăng nhập bằng tài khoản quản trị | Thấy dashboard và luồng camera |
| Đăng nhập bằng tài khoản người dùng | Thấy trang `/camera` và video, không có thao tác quản trị |
| Mở URL RTSP đầu ra trong VLC từ máy được phép | Sau khi bật mục đọc qua LAN và xác thực, VLC phát luồng `imou` qua TCP |

Nếu HLS nội bộ lỗi, kiểm tra địa chỉ camera, URL nguồn, thông tin xác thực và trạng thái MediaMTX trước. Nếu HLS nội bộ hoạt động nhưng web mất hình, kiểm tra phiên Flask và yêu cầu `/hls/imou/index.m3u8` trong trình duyệt.

## 5. Đối chiếu ngưỡng mặc định với Bảng 5 và Bảng 6

| Phạm vi | Điều kiện trong bản mẫu |
| --- | --- |
| Lưu lượng theo IP | Trong 5 giây, đạt 1.200 gói IPv4, 150 gói TCP SYN, 300 gói UDP hoặc 100 gói ICMP. Xét riêng từng bộ đếm. |
| Tổng lưu lượng | Từ 4.000 gói IPv4 trong 5 giây. Chỉ cảnh báo tổng hợp. |
| SYN phân tán | Đồng thời có ít nhất 100 gói SYN và 10 IP nguồn khác nhau trong 5 giây. Chỉ cảnh báo DDoS SYN. |
| Đăng nhập web | 5 lần sai từ một IP trong 30 giây. Bộ đếm phân tán xét 5 IP khác nhau có lần đăng nhập sai và thuộc diện theo dõi trong cùng cửa sổ. |
| Xác thực RTSP | 5 yêu cầu có trường `Authorization` từ một IP trong 10 giây, hoặc yêu cầu xác thực từ 5 IP khác nhau trong 10 giây. Số yêu cầu có thể khác số lần nhập sai. |
| Gỡ chặn | `AUTO_UNBLOCK_SECONDS=60` tương ứng 60 giây. Giá trị `0` yêu cầu gỡ thủ công. |

Các ngưỡng này là tham số cảnh báo của mô hình. Để xác định giới hạn chịu tải của phần cứng cần có phép đo riêng.

Tham khảo [đặt địa chỉ DHCP cho Raspberry Pi](https://www.raspberrypi.com/documentation/computers/configuration.html), [cấu hình MediaMTX](https://mediamtx.org/docs/references/configuration-file) và [quyền truy cập luồng](https://mediamtx.org/docs/features/authentication).
