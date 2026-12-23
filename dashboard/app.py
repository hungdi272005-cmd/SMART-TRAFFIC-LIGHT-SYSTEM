"""Tầng ứng dụng: Web Dashboard giám sát và điều khiển đèn giao thông."""

import json
import os
import sys
import time

# In tiếng Việt trên console Windows không bị UnicodeEncodeError (cp1252)
for _stream in (sys.stdout, sys.stderr):
    if hasattr(_stream, "reconfigure"):
        _stream.reconfigure(encoding="utf-8", errors="replace")

import paho.mqtt.client as mqtt
from flask import Flask, jsonify, render_template, request

ROOT_DIR = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
if ROOT_DIR not in sys.path:
    sys.path.insert(0, ROOT_DIR)

from configs.mqtt_auth import configure_mqtt_auth
from dashboard.priority_control import GREEN_SECONDS, PriorityTracker
from database import db_manager as db

# ----------------------------------------------------------------- cấu hình
TOPIC_TIMING = "traffic/sa_ban/timing"
TOPIC_STATUS = "traffic/sa_ban/status"
TOPIC_PRIORITY = "traffic/sa_ban/priority"
CONFIG_PATH = os.path.join(ROOT_DIR, "configs", "config.json")
ESP32_TIMEOUT = 8          # Quá số giây này không có status thì coi ESP32 mất tín hiệu
HISTORY_LIMIT = 25
PRIORITY_MODES = {"EMERGENCY_P1": 1, "EMERGENCY_P2": 2}
BUSY_TEXT = "ESP32 đang xử lý một yêu cầu ưu tiên."

# Gói timing từ AI: các trường được chép thẳng vào trạng thái và ghi DB
TIMING_FIELDS = ("n1", "n2", "green1", "green2", "yellow", "mode")
# Gói status từ ESP32: tên trường trong gói -> tên trong trạng thái Dashboard
DEVICE_FIELDS = {
    "state": "esp32_state", "phase": "esp32_phase", "countdown": "esp32_countdown",
    "activeYellow": "esp32_active_yellow", "wifi": "esp32_wifi", "mqtt": "esp32_mqtt",
    "mode": "esp32_mode", "ip": "esp32_ip",
}

# ----------------------------------------------------------------- trạng thái
state = {
    "n1": 0, "n2": 0, "green1": 15, "green2": 15, "yellow": 3, "mode": "ADAPTIVE_AI",
    "mqtt_connected": False,
    "esp32_online": False, "esp32_state": "UNKNOWN", "esp32_phase": 0,
    "esp32_countdown": 0, "esp32_active_yellow": 3, "esp32_wifi": False,
    "esp32_mqtt": False, "esp32_mode": "UNKNOWN", "esp32_ip": "",
    "esp32_last_seen": "Chưa nhận trạng thái",
}
last_report_at = 0.0
tracker = PriorityTracker()


def device_online():
    return last_report_at > 0 and time.monotonic() - last_report_at <= ESP32_TIMEOUT


# ----------------------------------------------------------------- MQTT
def new_mqtt_client():
    api = getattr(mqtt, "CallbackAPIVersion", None)   # Chỉ có từ paho-mqtt 2.0
    return mqtt.Client(api.VERSION2) if api else mqtt.Client()


def read_broker_address():
    try:
        with open(CONFIG_PATH, encoding="utf-8") as file:
            broker = json.load(file).get("mqtt", {})
    except (OSError, ValueError):
        broker = {}
    return broker.get("broker", "localhost"), int(broker.get("port", 1883))


def record_device_report(payload):
    global last_report_at
    tracker.on_device_report(payload)
    for src, dst in DEVICE_FIELDS.items():
        state[dst] = payload.get(src, state[dst])
    last_report_at = time.monotonic()
    state["esp32_last_seen"] = time.strftime("%H:%M:%S")
    # Đây là phản hồi phần cứng, không ghi thành log AI mới.


def record_ai_timing(payload):
    for key in TIMING_FIELDS:
        state[key] = payload.get(key, state[key])
    # Lệnh từ Dashboard đã được ghi log ở /api/control.
    if payload.get("source") != "DASHBOARD":
        db.save_record(**{key: state[key] for key in TIMING_FIELDS})


def handle_connect(client, userdata, flags, reason_code, properties=None):
    state["mqtt_connected"] = reason_code == 0
    if reason_code == 0:
        print("[DASHBOARD MQTT] Đã kết nối Broker!")
        client.subscribe([(TOPIC_TIMING, 0), (TOPIC_STATUS, 0)])
    else:
        print(f"[DASHBOARD MQTT] Broker từ chối kết nối (rc={reason_code}). Kiểm tra tài khoản MQTT.")


def handle_disconnect(client, *args):
    state["mqtt_connected"] = False


def handle_message(client, userdata, msg):
    try:
        payload = json.loads(msg.payload.decode("utf-8"))
        if not isinstance(payload, dict):
            return
        if msg.topic == TOPIC_STATUS:
            record_device_report(payload)
        elif msg.topic == TOPIC_TIMING:
            record_ai_timing(payload)
    except Exception as exc:   # Không để một gói lỗi làm dừng luồng MQTT
        print(f"Lỗi đọc MQTT: {exc}")


mqtt_client = new_mqtt_client()
mqtt_client.on_connect = handle_connect
mqtt_client.on_disconnect = handle_disconnect
mqtt_client.on_message = handle_message


def start_mqtt():
    """connect_async + loop_start: paho tự thử lại nếu Broker chưa chạy hoặc bị ngắt."""
    configure_mqtt_auth(mqtt_client)
    host, port = read_broker_address()
    mqtt_client.connect_async(host, port, 60)
    mqtt_client.loop_start()
    print(f"[DASHBOARD MQTT] Đang kết nối {host}:{port}...")


# ----------------------------------------------------------------- Web API
app = Flask(__name__)
app.config["TEMPLATES_AUTO_RELOAD"] = True


def error_response(message, code):
    return jsonify({"status": "error", "message": message}), code


@app.get("/")
def home():
    return render_template("index.html")


@app.get("/api/status")
def api_status():
    online = device_online()
    age = round(time.monotonic() - last_report_at, 1) if last_report_at else None
    return jsonify({**state, "esp32_online": online, "esp32_status_age": age,
                    "priority": tracker.view(online)})


@app.get("/api/history")
def api_history():
    """Dữ liệu lịch sử cho biểu đồ, bảng và ô thống kê."""
    return jsonify({"history": db.fetch_latest(limit=HISTORY_LIMIT), "stats": db.summary()})


@app.post("/api/control")
def api_control():
    mode = (request.get_json(silent=True) or {}).get("mode", "AUTO")
    if mode != "AUTO" and mode not in PRIORITY_MODES:
        return error_response("Mode không hợp lệ", 400)
    online = device_online()
    if tracker.view(online)["active"]:
        return error_response(BUSY_TEXT, 409)
    if mode == "AUTO":
        return jsonify({"status": "success", "message": "AI đang điều khiển các lượt xanh tiếp theo."})
    if not (state["mqtt_connected"] and mqtt_client.is_connected()):
        return error_response("Dashboard chưa kết nối MQTT Broker.", 503)
    if not online:
        return error_response("ESP32 chưa gửi trạng thái mới; không thể xác nhận lệnh ưu tiên.", 503)

    axis = PRIORITY_MODES[mode]
    request_id = tracker.try_start(axis)
    if request_id is None:
        return error_response(BUSY_TEXT, 409)

    command = json.dumps({"request_id": request_id, "axis": axis, "duration": GREEN_SECONDS})
    try:
        sent = mqtt_client.publish(TOPIC_PRIORITY, command).rc == mqtt.MQTT_ERR_SUCCESS
    except Exception as exc:
        print(f"[DASHBOARD] Không gửi được lệnh ưu tiên: {exc}")
        sent = False
    if not sent:
        tracker.mark_send_failed(request_id)
        return error_response("Không gửi được lệnh ưu tiên tới MQTT Broker.", 503)

    # Ghi nhận sự kiện yêu cầu; thời gian AI đề xuất vẫn lấy từ gói timing.
    greens = {f"green{a}": GREEN_SECONDS if a == axis else state[f"green{a}"] for a in (1, 2)}
    db.save_record(n1=state["n1"], n2=state["n2"], yellow=state["yellow"], mode=mode, **greens)
    return jsonify({"status": "accepted", "mode": mode, "request_id": request_id,
                    "priority": tracker.view(device_online())}), 202


if __name__ == "__main__":
    start_mqtt()
    print("\n" + "=" * 50)
    print(">> WEB DASHBOARD & DATABASE ĐANG CHẠY TẠI: http://localhost:5000")
    print("=" * 50 + "\n")
    app.run(host="0.0.0.0", port=5000, debug=False)
