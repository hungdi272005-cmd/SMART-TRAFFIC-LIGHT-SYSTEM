# SMART TRAFFIC LIGHT SYSTEM (HỆ THỐNG ĐÈN GIAO THÔNG THÍCH ỨNG DÙNG AI & IOT)

**Nhóm 11 - Đề tài nghiên cứu ứng dụng**

* Nguyễn Ngọc Sơn (20235415)
* Tô Huy Thông (20235435)
* Nguyễn Đức Bảo Minh (20235378)
* Nguyễn Mạnh Hùng (20235339)

Quy ước sa bàn: **Trục 1 / N1 / Pha 1 = Bắc - Nam (ROI2)**; **Trục 2 / N2 / Pha 2 = Đông - Tây (ROI1)**.

---

## 📁 Cấu trúc thư mục dự án

```text
SMART-TRAFFIC-LIGHT-SYSTEM/
│
├── ai_service/                 # Tầng Middleware / AI Engine
│   ├── test_cam_yolo.py        # Script test nhanh camera & phát hiện xe đồ chơi
│   ├── roi_selector.py         # Công cụ vẽ & lưu tọa độ 2 vùng ROI (Bắc-Nam & Đông-Tây)
│   ├── traffic_optimizer.py    # Thuật toán co giãn thời gian xanh theo mật độ N1, N2
│   └── main_ai_traffic.py      # Script chính chạy luồng khép kín (Camera -> YOLO -> MQTT)
│
├── firmware_esp32/             # Tầng Sensing & Actuation (Lập trình ESP32)
│   └── traffic_light_fsm/
│       └── traffic_light_fsm.ino # Code Arduino IDE (FSM 4 pha, Double Buffering, Failsafe)
│
├── dashboard/                  # Tầng Application Layer (Giao diện Web giám sát)
│   └── app.py                  # Web Dashboard và nút ưu tiên một lượt xanh
│
├── configs/                    # Thư mục cấu hình tập trung
│   ├── config.json             # Cấu hình IP camera, MQTT Broker, T_min, T_max...
│   └── roi_points.json         # Tọa độ vùng nhận diện (được tạo tự động từ roi_selector)
│
├── docs/                       # Báo cáo, sơ đồ đấu nối phần cứng, slide bảo vệ
│
├── requirements.txt            # Thư viện Python cần cài
├── .gitignore
└── README.md
```

---

## 🚀 Hướng dẫn bắt đầu nhanh

### 1. Cài đặt thư viện Python
```bash
pip install -r requirements.txt
```

### 2. Cấu hình Camera & MQTT
Mở file `configs/config.json` để chỉnh sửa nguồn camera (`0`, `1` hoặc link Wi-Fi `http://...`) và địa chỉ Mosquitto MQTT Broker.

Thiết lập tên đăng nhập, mật khẩu MQTT cho AI, Dashboard, ESP32 và Broker theo [hướng dẫn xác thực MQTT](docs/mqtt_auth.md) trước khi chạy hoặc nạp firmware.

Quy trình cài đặt và chạy đầy đủ trên Windows được mô tả trong [hướng dẫn triển khai](docs/DEPLOY.md).

## Ưu tiên một lượt xanh từ Dashboard

Nạp lại `firmware_esp32/traffic_light_fsm/traffic_light_fsm.ino` và khởi động lại `dashboard/app.py` sau khi cập nhật mã. Khi nhấn **Ưu tiên Trục 1** hoặc **Ưu tiên Trục 2**, Dashboard gửi yêu cầu lên topic `traffic/sa_ban/priority`. ESP32 xác nhận yêu cầu, chờ đến lượt xanh kế tiếp của trục đó, rồi cho cả hai cụm đèn trong trục xanh đúng **40 giây**. Gói thời gian AI trên `traffic/sa_ban/timing` vẫn được nhận nhưng không thay thế lượt ưu tiên đang chờ hoặc đang chạy.

Dashboard làm mờ các nút điều khiển trong thời gian chờ và khi ESP32 chạy lượt ưu tiên. Nút sáng lại sau khi ESP32 gửi trạng thái `COMPLETED` trên `traffic/sa_ban/status`. Mỗi lần chỉ xử lý một yêu cầu; nếu mất kết nối trước khi ESP32 xác nhận, Dashboard sẽ báo lỗi thay vì hiển thị lệnh như đã hoàn thành. Sau lượt ưu tiên, các lượt tiếp theo trở về thời gian AI đề xuất.
