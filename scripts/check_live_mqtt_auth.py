"""Verify live broker authentication plus AI and ESP32 MQTT messages."""

import json
import subprocess
import sys
import time
from pathlib import Path

import paho.mqtt.client as mqtt


ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))
from configs.mqtt_auth import configure_mqtt_auth


PUBLISHER = Path(r"C:\Program Files\mosquitto\mosquitto_pub.exe")
TOPICS = ("traffic/sa_ban/status", "traffic/sa_ban/timing")


def publish(*auth_args):
    result = subprocess.run(
        [str(PUBLISHER), "-h", "127.0.0.1", "-p", "1883",
         "-t", "traffic/auth_check", "-m", "ping", *auth_args],
        capture_output=True,
        timeout=5,
    )
    return result.returncode == 0


def main():
    credentials = json.loads((ROOT / "configs" / "mqtt_credentials.json").read_text(encoding="utf-8"))
    anonymous_rejected = not publish()
    wrong_password_rejected = not publish("-u", credentials["username"], "-P", "incorrect-password")
    valid_accepted = publish("-u", credentials["username"], "-P", credentials["password"])
    if not (anonymous_rejected and wrong_password_rejected and valid_accepted):
        raise SystemExit("Live broker authentication check failed.")

    received = set()
    client = mqtt.Client()
    configure_mqtt_auth(client)

    def on_connect(connected_client, _userdata, _flags, rc):
        if rc == 0:
            connected_client.subscribe([(topic, 0) for topic in TOPICS])

    def on_message(_client, _userdata, message):
        try:
            payload = json.loads(message.payload.decode("utf-8"))
        except (ValueError, UnicodeDecodeError):
            return
        if message.topic == TOPICS[0] and payload.get("mqtt") is True:
            received.add("esp32")
        if message.topic == TOPICS[1] and payload.get("source") == "AI":
            received.add("ai")

    client.on_connect = on_connect
    client.on_message = on_message
    client.connect("127.0.0.1", 1883, 5)
    client.loop_start()
    try:
        deadline = time.monotonic() + 20
        while time.monotonic() < deadline and received != {"esp32", "ai"}:
            time.sleep(0.1)
    finally:
        client.disconnect()
        client.loop_stop()

    print(f"anonymous_rejected={anonymous_rejected}")
    print(f"wrong_password_rejected={wrong_password_rejected}")
    print(f"valid_credentials_accepted={valid_accepted}")
    print(f"esp32_status_received={'esp32' in received}")
    print(f"ai_timing_received={'ai' in received}")
    if received != {"esp32", "ai"}:
        raise SystemExit(1)


if __name__ == "__main__":
    main()
