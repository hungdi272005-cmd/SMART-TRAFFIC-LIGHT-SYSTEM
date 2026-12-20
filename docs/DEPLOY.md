# Hướng dẫn cài đặt và triển khai mô hình

Tài liệu này hướng dẫn chạy hệ thống trên mạng nội bộ với máy tính Windows làm máy chủ Mosquitto, AI, Flask Dashboard và SQLite. ESP32 và điện thoại DroidCam kết nối qua cùng mạng nội bộ hoặc qua mạng cho phép các thiết bị truy cập lẫn nhau. Hệ thống hiện không cần đưa Dashboard lên Internet.

## 1. Thành phần cần chuẩn bị

- Máy tính Windows có Python, Arduino IDE và Mosquitto Broker.
- ESP32 DevKit đã lắp với bốn cụm đèn và OLED theo [sơ đồ đấu nối](so_do_dau_noi.md).
- Điện thoại cài DroidCam và DroidCam Client trên máy tính.
- Máy tính, ESP32 và điện thoại có kết nối mạng nội bộ phù hợp.

Cài Arduino IDE, ESP32 board package và các thư viện firmware: PubSubClient, ArduinoJson, Adafruit GFX Library và Adafruit SSD1306. Trong Arduino IDE chọn đúng bo mạch ESP32 và cổng COM đang kết nối.

## 2. Kết nối mạng và cấu hình địa chỉ

| Thiết bị/thành phần | Kết nối tới | Cấu hình ở đâu |
|---|---|---|
| Python AI | Mosquitto trên cùng máy tính | [config.json](../configs/config.json), mục mqtt.broker và mqtt.port |
| Python AI | Video DroidCam trên điện thoại | [config.json](../configs/config.json), mục camera.source |
| ESP32 | Wi-Fi và Mosquitto trên máy tính | WIFI_SSID, WIFI_PASSWORD, MQTT_SERVER trong firmware |
| Dashboard trên trình duyệt | Flask trên máy tính | http://localhost:5000 |

### 2.1. Chọn mạng

Để trình diễn bằng hotspot 4G, bật điểm phát sóng trên điện thoại rồi kết nối máy tính và ESP32 vào hotspot đó. DroidCam cũng có thể truyền video qua hotspot. Mạng trường có trang đăng nhập hoặc WPA2-Enterprise có thể không tương thích với cấu hình Wi-Fi thông thường của firmware; hotspot hoặc router Wi-Fi riêng là phương án đơn giản hơn.

Các thiết bị phải được phép truy cập lẫn nhau trong mạng. Một số Wi-Fi công cộng bật client isolation, khiến ESP32 hoặc máy tính không truy cập được thiết bị còn lại dù cùng tên Wi-Fi.

### 2.2. Cập nhật địa chỉ camera và Broker

1. Mở DroidCam trên điện thoại và lấy IP cùng port đang hiển thị. Cập nhật nguồn camera trong config.json, ví dụ:

   ~~~json
   {
     "camera": {
       "source": "http://<IP_DIEN_THOAI>:4747/video",
       "width": 1280,
       "height": 720
     }
   }
   ~~~

2. Trên máy tính, chạy ipconfig và tìm IPv4 Address của adapter đang kết nối với mạng dùng cho demo. Địa chỉ này là IP máy chạy Mosquitto, không phải Default Gateway.

3. Trong traffic_light_fsm.ino, đặt MQTT_SERVER bằng IP máy tính đó. Điền SSID và mật khẩu Wi-Fi cho ESP32. Nếu đổi một trong các giá trị Wi-Fi hoặc IP Broker sau khi nạp, phải nạp firmware lại.

4. Python AI và Dashboard chạy trên cùng máy tính với Mosquitto nên mqtt.broker trong config.json thường để localhost, cổng 1883. MQTT_SERVER của ESP32 lại phải là IP LAN của máy tính để ESP32 kết nối được từ thiết bị khác.

Nếu vị trí hoặc góc camera thay đổi, kiểm tra lại ROI. Có thể chạy:

~~~powershell
python ai_service/roi_selector.py
~~~

để chọn và lưu lại vùng quan sát; không cần chạy công cụ này nếu bố trí camera và tọa độ ROI vẫn phù hợp.

## 3. Cài thư viện Python

Mở PowerShell tại thư mục gốc dự án. Nếu PowerShell đang ở nơi khác, chuyển tới thư mục bạn đã lưu repo trước khi chạy các lệnh:

~~~powershell
py -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install --upgrade pip
pip install -r requirements.txt
~~~

Nếu PowerShell chặn kích hoạt môi trường, chỉ cho phép script trong cửa sổ hiện tại rồi kích hoạt lại:

~~~powershell
Set-ExecutionPolicy -Scope Process Bypass
.\.venv\Scripts\Activate.ps1
~~~

Lần đầu chạy AI, Ultralytics có thể cần tải trọng số YOLOv8n yolov8n.pt. Hãy chuẩn bị kết nối Internet cho lần tải đầu hoặc bảo đảm file trọng số đã có sẵn.

## 4. Cấu hình xác thực MQTT

AI, Dashboard và ESP32 phải dùng cùng tài khoản MQTT với Mosquitto. Tạo các tệp bí mật cục bộ một lần:

~~~powershell
python scripts/setup_mqtt_auth.py
~~~

Lệnh tạo thông tin đăng nhập Python, header bí mật cho ESP32 và password file cho Mosquitto. Các tệp này được Git bỏ qua; không đưa chúng vào kho mã nguồn hoặc gói nộp công khai.

Sau đó:

1. Nạp firmware có mqtt_secrets.h vào ESP32.
2. Chạy lại AI và Dashboard bằng tài khoản mới.
3. Nếu Mosquitto trên máy chưa được chuyển sang xác thực, làm theo đầy đủ các bước trong [hướng dẫn MQTT](mqtt_auth.md). Việc kích hoạt Broker cần PowerShell chạy với quyền Administrator.

Nếu xác thực MQTT đã được thiết lập trước đó trên máy, giữ lại các tệp bí mật hiện có; không chạy lại lệnh tạo để ghi đè.

## 5. Nạp firmware ESP32

1. Mở firmware_esp32/traffic_light_fsm/traffic_light_fsm.ino bằng Arduino IDE.
2. Kiểm tra SSID, mật khẩu Wi-Fi, IP máy chạy Mosquitto trong MQTT_SERVER và file MQTT secrets cục bộ.
3. Chọn board ESP32 và cổng COM đúng, rồi Upload.
4. Mở Serial Monitor ở tốc độ 115200 baud để xem kết nối Wi-Fi và MQTT.
5. Kiểm tra OLED và bốn cụm đèn bắt đầu chạy chu kỳ.

Firmware dùng các topic traffic/sa_ban/timing, traffic/sa_ban/status và traffic/sa_ban/priority. AI chỉ gửi timing; Dashboard và ESP32 trao đổi yêu cầu ưu tiên qua priority.

## 6. Khởi động hệ thống

### 6.1. Khởi động Mosquitto

Kiểm tra dịch vụ Mosquitto trong PowerShell:

~~~powershell
Get-Service mosquitto
~~~

Nếu dịch vụ đã cài nhưng đang dừng, mở PowerShell với quyền phù hợp và chạy:

~~~powershell
Start-Service mosquitto
~~~

Cho phép kết nối TCP vào cổng 1883 qua Windows Firewall trên mạng cục bộ nếu ESP32 không kết nối được. Không mở cổng Broker ra Internet cho buổi demo nội bộ.

### 6.2. Chạy Dashboard

Mở PowerShell thứ nhất tại thư mục dự án, kích hoạt môi trường Python nếu chưa kích hoạt, rồi chạy:

~~~powershell
python dashboard/app.py
~~~

Giữ cửa sổ này mở. Mở trình duyệt tới http://localhost:5000.

### 6.3. Chạy AI

Mở PowerShell thứ hai tại thư mục dự án và chạy:

~~~powershell
python ai_service/main_ai_traffic.py
~~~

Nếu AI không mở camera, kiểm tra URL DroidCam, IP/port và mạng; kiểm tra configs/roi_points.json tồn tại. Cửa sổ AI cần tiếp tục chạy để phát hiện xe và gửi thời gian xanh lên MQTT.

## 7. Kiểm tra trước khi trình diễn

- Cửa sổ AI báo đã nạp cấu hình, camera đọc được hình và MQTT kết nối Broker.
- Dashboard hiển thị MQTT: ONLINE và ESP32: ONLINE.
- Số xe và thời gian AI đề xuất cập nhật trên Dashboard.
- Màu đèn thực tế và đếm ngược trên Dashboard khớp với ESP32/OLED.
- Nhấn ưu tiên một trục: nút bị khóa trong lúc ESP32 chờ lượt xanh và chạy 40 giây; ESP32 báo hoàn tất thì nút mở lại.
- SQLite được tạo tại database/traffic_history.db; các bản tin trạng thái ESP32 mỗi giây không được ghi thành từng dòng lịch sử.

Màu đèn và đếm ngược thực tế lấy từ bản tin ESP32 trên traffic/sa_ban/status. Thời gian xanh AI đề xuất là dữ liệu riêng từ traffic/sa_ban/timing; hai giá trị có thể khác nhau khi một pha đã bắt đầu hoặc khi lượt ưu tiên đang chờ/chạy.

## 8. Dừng hệ thống

Nhấn Ctrl+C trong từng cửa sổ PowerShell đang chạy AI và Dashboard. Có thể tắt nguồn sa bàn sau khi hai chương trình đã dừng. Mosquitto có thể tiếp tục chạy dưới dạng Windows service.

## 9. Xử lý lỗi thường gặp

| Hiện tượng | Kiểm tra và xử lý |
|---|---|
| AI không mở được camera | Kiểm tra DroidCam đang chạy, IP/port mới trong camera.source và máy tính có truy cập điện thoại qua mạng không. |
| ESP32 không lên ONLINE | Kiểm tra Serial Monitor, SSID/mật khẩu, IP máy tính trong MQTT_SERVER, Mosquitto, MQTT secrets và Firewall TCP 1883. |
| Dashboard báo MQTT offline | Kiểm tra dịch vụ Mosquitto, cấu hình broker localhost:1883, tệp MQTT credentials và log cửa sổ Dashboard. |
| ESP32 online nhưng số xe/thời gian không đổi | Kiểm tra AI còn chạy, camera còn hình và AI publish MQTT thành công. |
| Không có file ROI | Chạy python ai_service/roi_selector.py, chọn hai vùng đúng theo vị trí camera rồi lưu. |
| ESP32 chạy chu kỳ dự phòng | Firmware quay về xanh 15 giây mỗi pha và vàng 3 giây nếu quá 15 giây không nhận timing; kiểm tra AI và MQTT. |
| Nút ưu tiên bị mờ lâu | Xem trạng thái MQTT/ESP32 và tiến trình ưu tiên trên Dashboard. ESP32 phải gửi QUEUED, RUNNING, rồi COMPLETED; kiểm tra firmware mới đã nạp nếu không thấy các trạng thái này. |

## 10. Phạm vi triển khai

Đây là triển khai cục bộ trên máy tính chạy Mosquitto, AI, Dashboard và SQLite. Dashboard được mở từ trình duyệt trên máy đó qua localhost:5000. Máy khác trong cùng mạng có thể dùng http://<IP_MAY_TINH>:5000 nếu Windows Firewall cho phép cổng Flask. Không cần cấu hình hosting/cloud cho mô hình hiện tại.

