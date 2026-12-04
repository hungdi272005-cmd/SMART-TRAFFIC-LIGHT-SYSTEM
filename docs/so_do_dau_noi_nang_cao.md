# SƠ ĐỒ ĐẤU DÂY CHUẨN XÁC NHẤT (ESP32 DEVKIT V1 + 4 CỤM ĐÈN XE + OLED SPI)

*Sơ đồ cho firmware `traffic_light_fsm.ino`: Pha 1 / N1 = Đông - Tây; Pha 2 / N2 = Bắc - Nam. Không dùng LED đi bộ.*

---

## 1. Màn hình OLED SPI 0.96 inch (7 chân)

| Chân trên OLED | Chân trên ESP32 DevKit V1 | Vị trí trên Bo mạch |
| :--- | :--- | :--- |
| **GND** | **GND** | Hàng chân âm (-) Breadboard |
| **VCC** | **3V3** (hoặc VIN nếu màn hỗ trợ 5V) | Cấp nguồn 3.3V |
| **D0** (SCK) | **D18** (GPIO 18) | Hàng bên phải bo |
| **D1** (MOSI) | **D23** (GPIO 23) | Góc trên cùng bên phải |
| **RES** | **D4** (GPIO 4) | Hàng bên phải bo |
| **DC** | **D16** (RX2) | Hàng bên phải bo |
| **CS** | **D5** (GPIO 5) | Hàng bên phải bo |

---

## 2. 4 Cụm đèn xe ô tô (Chân GND nối chung cực âm)

| Cụm đèn giao thông | Đèn ĐỎ (Red) | Đèn VÀNG (Yellow) | Đèn XANH (Green) | Chân GND (COM) |
| :--- | :--- | :--- | :--- | :--- |
| **Cụm A: Pha 1 (Đông - Tây)** | **D13** | **D15** | **D14** | Nối vào GND chung |
| **Cụm B: Pha 1 (Đông - Tây)** | **D32** | **D33** | **D19** | Nối vào GND chung |
| **Cụm A: Pha 2 (Bắc - Nam)** | **D25** | **D26** | **D27** | Nối vào GND chung |
| **Cụm B: Pha 2 (Bắc - Nam)** | **D21** | **D22** | **D17** *(in chữ TX2 hoặc D17)* | Nối vào GND chung |

---

## 3. Lưu ý khi cắm dây:
- **Chân GND:** Cả 4 module đèn và OLED đều cắm chung vào 1 đường dài màu xanh `(-)` trên Breadboard, sau đó nối 1 sợi dây từ đường đó về chân `GND` của ESP32.
- **Chân D15:** Điều khiển đèn vàng cụm A của Pha 1, đúng theo firmware hiện tại.
