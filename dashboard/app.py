import json
import os
import sys
import time

# Đảm bảo in tiếng Việt trên console Windows không bị lỗi UnicodeEncodeError (cp1252)
if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
if hasattr(sys.stderr, "reconfigure"):
    sys.stderr.reconfigure(encoding="utf-8", errors="replace")

import paho.mqtt.client as mqtt
from flask import Flask, jsonify, render_template, request

# Thêm thư mục gốc vào path để import database
ROOT_DIR = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
if ROOT_DIR not in sys.path:
    sys.path.insert(0, ROOT_DIR)

from database import db_manager as db
from configs.mqtt_auth import configure_mqtt_auth
from dashboard.priority_control import PriorityController

# --------------------------------------------------------------------------
# TẦNG ỨNG DỤNG (APPLICATION LAYER) - WEB DASHBOARD GIÁM SÁT GIAO THÔNG
# --------------------------------------------------------------------------

app = Flask(__name__)
app.config["TEMPLATES_AUTO_RELOAD"] = True

TOPIC_TIMING = "traffic/sa_ban/timing"
TOPIC_STATUS = "traffic/sa_ban/status"
TOPIC_PRIORITY = "traffic/sa_ban/priority"
ESP32_STATUS_TIMEOUT_SECONDS = 8
PRIORITY_GREEN_SECONDS = 40

# Trạng thái hệ thống thời gian thực
traffic_data = {
    "n1": 0,
    "n2": 0,
    "green1": 15,
    "green2": 15,
    "yellow": 3,
    "mode": "ADAPTIVE_AI",
    "mqtt_connected": False,
    "esp32_online": False,
    "esp32_state": "UNKNOWN",
    "esp32_phase": 0,
    "esp32_countdown": 0,
    "esp32_active_yellow": 3,
    "esp32_wifi": False,
    "esp32_mqtt": False,
    "esp32_mode": "UNKNOWN",
    "esp32_ip": "",
    "esp32_last_seen": "Chưa nhận trạng thái",
}

last_esp32_status_time = 0.0
priority_controller = PriorityController()

def esp32_is_online():
    return (last_esp32_status_time > 0 and
            time.monotonic() - last_esp32_status_time <= ESP32_STATUS_TIMEOUT_SECONDS)

# MQTT Client
mqtt_client = mqtt.Client()
configure_mqtt_auth(mqtt_client)

def on_connect(client, userdata, flags, rc):
    if rc == 0:
        traffic_data["mqtt_connected"] = True
        print("[DASHBOARD MQTT] Đã kết nối Broker!")
        client.subscribe([(TOPIC_TIMING, 0), (TOPIC_STATUS, 0)])
    else:
        traffic_data["mqtt_connected"] = False
        print(f"[DASHBOARD MQTT] Broker từ chối kết nối (rc={rc}). Kiểm tra tài khoản MQTT.")

def on_disconnect(client, userdata, rc):
    traffic_data["mqtt_connected"] = False

def on_message(client, userdata, msg):
    global last_esp32_status_time
    try:
        payload = json.loads(msg.payload.decode("utf-8"))

        if msg.topic == TOPIC_STATUS:
            priority_controller.update_device(payload)
            traffic_data["esp32_online"] = True
            traffic_data["esp32_state"] = payload.get("state", traffic_data["esp32_state"])
            traffic_data["esp32_phase"] = payload.get("phase", traffic_data["esp32_phase"])
            traffic_data["esp32_countdown"] = payload.get("countdown", traffic_data["esp32_countdown"])
            traffic_data["esp32_active_yellow"] = payload.get("activeYellow", traffic_data["esp32_active_yellow"])
            traffic_data["esp32_wifi"] = payload.get("wifi", traffic_data["esp32_wifi"])
            traffic_data["esp32_mqtt"] = payload.get("mqtt", traffic_data["esp32_mqtt"])
            traffic_data["esp32_mode"] = payload.get("mode", traffic_data["esp32_mode"])
            traffic_data["esp32_ip"] = payload.get("ip", traffic_data["esp32_ip"])
            last_esp32_status_time = time.monotonic()
            traffic_data["esp32_last_seen"] = time.strftime("%H:%M:%S")
            # Đây là phản hồi phần cứng, không ghi thành log AI mới.
            return

        if msg.topic != TOPIC_TIMING:
            return

        traffic_data["n1"] = payload.get("n1", traffic_data["n1"])
        traffic_data["n2"] = payload.get("n2", traffic_data["n2"])
        traffic_data["green1"] = payload.get("green1", traffic_data["green1"])
        traffic_data["green2"] = payload.get("green2", traffic_data["green2"])
        traffic_data["yellow"] = payload.get("yellow", traffic_data["yellow"])
        traffic_data["mode"] = payload.get("mode", traffic_data["mode"])

        # Lệnh điều khiển từ Dashboard đã được ghi log trực tiếp ở /api/control.
        if payload.get("source") == "DASHBOARD":
            return

        # TỰ ĐỘNG LƯU LOG VÀO DATABASE SQLITE
        db.log_traffic(
            n1=traffic_data["n1"],
            n2=traffic_data["n2"],
            green1=traffic_data["green1"],
            green2=traffic_data["green2"],
            yellow=traffic_data["yellow"],
            mode=traffic_data["mode"]
        )
    except Exception as e:
        print(f"Lỗi đọc MQTT: {e}")

mqtt_client.on_connect = on_connect
mqtt_client.on_disconnect = on_disconnect
mqtt_client.on_message = on_message

try:
    mqtt_client.connect("localhost", 1883, 60)
    mqtt_client.loop_start()
except Exception as e:
    print(f"[DASHBOARD] Chưa kết nối được MQTT Broker: {e}")

@app.route("/")
def index():
    return render_template("index.html")

@app.route("/api/status")
def status():
    age = time.monotonic() - last_esp32_status_time if last_esp32_status_time else None
    esp_online = esp32_is_online()
    return jsonify({
        **traffic_data,
        "esp32_online": esp_online,
        "esp32_status_age": round(age, 1) if age is not None else None,
        "priority": priority_controller.snapshot(esp_online),
    })

@app.route("/api/history")
def history():
    """API trả về dữ liệu lịch sử để vẽ biểu đồ và bảng thống kê"""
    logs = db.get_recent_logs(limit=25)
    stats = db.get_stats()
    return jsonify({"history": logs, "stats": stats})

@app.route("/api/control", methods=["POST"])
def control():
    body = request.get_json(silent=True) or {}
    mode = body.get("mode", "AUTO")
    if mode not in {"AUTO", "EMERGENCY_P1", "EMERGENCY_P2"}:
        return jsonify({"status": "error", "message": "Mode không hợp lệ"}), 400
    if priority_controller.snapshot(esp32_is_online())["active"]:
        return jsonify({"status": "error", "message": "ESP32 đang xử lý một yêu cầu ưu tiên."}), 409
    if mode == "AUTO":
        return jsonify({"status": "success", "message": "AI đang điều khiển các lượt xanh tiếp theo."})
    if not traffic_data["mqtt_connected"] or not mqtt_client.is_connected():
        return jsonify({"status": "error", "message": "Dashboard chưa kết nối MQTT Broker."}), 503
    if not esp32_is_online():
        return jsonify({"status": "error", "message": "ESP32 chưa gửi trạng thái mới; không thể xác nhận lệnh ưu tiên."}), 503

    axis = 1 if mode == "EMERGENCY_P1" else 2
    request_id = priority_controller.reserve(axis)
    if request_id is None:
        return jsonify({"status": "error", "message": "ESP32 đang xử lý một yêu cầu ưu tiên."}), 409

    try:
        packet = mqtt_client.publish(TOPIC_PRIORITY, json.dumps({
            "request_id": request_id,
            "axis": axis,
            "duration": PRIORITY_GREEN_SECONDS,
        }))
        if packet.rc != mqtt.MQTT_ERR_SUCCESS:
            raise RuntimeError(f"MQTT publish failed: {packet.rc}")
    except Exception as exc:
        print(f"[DASHBOARD] Không gửi được lệnh ưu tiên: {exc}")
        priority_controller.publish_failed(request_id)
        return jsonify({"status": "error", "message": "Không gửi được lệnh ưu tiên tới MQTT Broker."}), 503

    # Ghi nhận sự kiện yêu cầu. Thời gian AI đề xuất vẫn lấy từ gói timing.
    db.log_traffic(
        n1=traffic_data["n1"],
        n2=traffic_data["n2"],
        green1=PRIORITY_GREEN_SECONDS if axis == 1 else traffic_data["green1"],
        green2=PRIORITY_GREEN_SECONDS if axis == 2 else traffic_data["green2"],
        yellow=3,
        mode=mode
    )
    return jsonify({"status": "accepted", "mode": mode, "request_id": request_id,
                    "priority": priority_controller.snapshot(esp32_is_online())}), 202

if __name__ == "__main__":
    print("\n" + "="*50)
    print(">> WEB DASHBOARD & DATABASE ĐANG CHẠY TẠI: http://localhost:5000")
    print("="*50 + "\n")
    app.run(host="0.0.0.0", port=5000, debug=False)
