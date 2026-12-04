# Xác thực MQTT cho mô hình

Mosquitto cổng 1883 chỉ nhận tài khoản `traffic_group11`. AI, Dashboard và ESP32 dùng cùng tài khoản trong bộ cấu hình cục bộ. Các file chứa mật khẩu được Git bỏ qua; không dán mật khẩu vào Issue, PR hoặc ảnh chụp màn hình.

## 1. Tạo cấu hình cục bộ

Chạy tại thư mục gốc dự án trên máy Windows có Mosquitto:

```powershell
python scripts/setup_mqtt_auth.py
```

Lệnh tạo `configs/mqtt_credentials.json` cho hai chương trình Python, `firmware_esp32/traffic_light_fsm/mqtt_secrets.h` cho ESP32, `configs/mosquitto.passwd` chứa mật khẩu băm, và `configs/mosquitto-auth.conf` cho Broker. Script không ghi đè file đã tồn tại. Nếu làm thủ công, có thể sao chép hai file `.example`, đặt cùng một tài khoản/mật khẩu rồi dùng `mosquitto_passwd` tạo password file; đừng lưu mật khẩu trong `config.json` được Git theo dõi.

Có thể thử cấu hình ở cổng tạm 1884 mà không tác động đến dịch vụ cổng 1883:

```powershell
python scripts/check_mqtt_auth.py
```

## 2. Kiểm tra phần mềm và phần cứng

Nạp lại `firmware_esp32/traffic_light_fsm/traffic_light_fsm.ino` vào ESP32. Kiểm tra `MQTT_SERVER` trỏ tới địa chỉ IP máy chạy Mosquitto. Khi Broker vẫn cho phép ẩn danh, firmware mới và hai chương trình Python đã có thể gửi tài khoản; bước này giúp chuyển đổi không làm mất dữ liệu ngay lập tức.

Khởi động lại AI và Dashboard sau khi tạo file bí mật:

```powershell
python dashboard/app.py
python ai_service/main_ai_traffic.py
```

Chạy hai lệnh trong hai terminal riêng. Xác nhận MQTT ONLINE, ESP32 ONLINE, OLED và đèn vật lý hoạt động trước khi chuyển Broker.

## 3. Kích hoạt xác thực trên Broker

Mosquitto Windows service dùng `C:\Program Files\mosquitto\mosquitto.conf`. Sau khi ESP32 đã nạp firmware mới và AI/Dashboard đã khởi động lại, mở PowerShell với quyền Administrator tại thư mục dự án và chạy:

```powershell
powershell -ExecutionPolicy Bypass -File scripts/activate_mqtt_auth.ps1
```

Script cấp quyền đọc password file cho tài khoản `LocalSystem` của dịch vụ Mosquitto, sao lưu cấu hình hiện hành, thay `allow_anonymous true` bằng `allow_anonymous false`, thêm `password_file`, khởi động lại Broker và kiểm tra ba client. Nếu kiểm tra thất bại, script khôi phục cấu hình cũ. Các client sẽ tự kết nối lại; nếu đã tắt chương trình Python, chạy lại chúng. Quan sát Serial Monitor ESP32 (MQTT OK), Dashboard (MQTT ONLINE và ESP32 ONLINE), và AI (MQTT ONLINE). Nếu ESP32 không kết nối được, kiểm tra firmware đã nạp file `mqtt_secrets.h` mới, IP Broker và tài khoản trùng với password file.

## 4. Kiểm thử từ chối kết nối ẩn danh

Sau khi kích hoạt, có thể chạy lại kiểm thử trực tiếp trong PowerShell:

```powershell
python scripts/check_live_mqtt_auth.py
```

Script xác nhận Broker từ chối client ẩn danh và mật khẩu sai, chấp nhận mật khẩu đúng, đồng thời nhận được bản tin mới từ ESP32 và AI. Không nhập mật khẩu trực tiếp vào lệnh PowerShell vì nó có thể xuất hiện trong lịch sử lệnh. Tên đăng nhập/mật khẩu MQTT xác thực client; kết nối TCP cổng 1883 vẫn chưa được mã hóa TLS.
