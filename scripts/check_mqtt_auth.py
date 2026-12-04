"""Check Mosquitto authentication on a temporary loopback listener."""

import json
import socket
import subprocess
import sys
import tempfile
import time
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))
from configs.mqtt_auth import configure_mqtt_auth
import paho.mqtt.client as mqtt

MOSQUITTO_DIR = Path(r"C:\Program Files\mosquitto")
PORT = 1884


def publish(*auth_args):
    result = subprocess.run(
        [
            str(MOSQUITTO_DIR / "mosquitto_pub.exe"),
            "-h", "127.0.0.1", "-p", str(PORT),
            "-t", "traffic/auth_check", "-m", "ping",
            *auth_args,
        ],
        capture_output=True,
        timeout=5,
    )
    return result.returncode == 0


def main():
    credentials = json.loads((ROOT / "configs" / "mqtt_credentials.json").read_text(encoding="utf-8"))
    password_file = ROOT / "configs" / "mosquitto.passwd"
    with tempfile.TemporaryDirectory() as temp_dir:
        config = Path(temp_dir) / "mosquitto-test.conf"
        config.write_text(
            "listener 1884 127.0.0.1\nallow_anonymous false\npassword_file "
            + password_file.as_posix() + "\n",
            encoding="utf-8",
        )
        process = subprocess.Popen(
            [str(MOSQUITTO_DIR / "mosquitto.exe"), "-c", str(config)],
            stdin=subprocess.DEVNULL,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
        )
        try:
            for _ in range(50):
                if process.poll() is not None:
                    raise RuntimeError("Test Broker không khởi động được trên cổng 1884.")
                try:
                    with socket.create_connection(("127.0.0.1", PORT), timeout=0.1):
                        break
                except OSError:
                    time.sleep(0.1)
            else:
                raise RuntimeError("Test Broker không lắng nghe trên cổng 1884.")

            anonymous_ok = publish()
            wrong_password_ok = publish("-u", credentials["username"], "-P", "incorrect-password")
            authenticated_ok = publish("-u", credentials["username"], "-P", credentials["password"])
            client = mqtt.Client()
            configure_mqtt_auth(client)
            client.connect("127.0.0.1", PORT, 5)
            client.loop_start()
            try:
                for _ in range(20):
                    if client.is_connected():
                        break
                    time.sleep(0.1)
                paho_ok = client.is_connected()
            finally:
                client.disconnect()
                client.loop_stop()
            print(f"anonymous_rejected={not anonymous_ok}")
            print(f"wrong_password_rejected={not wrong_password_ok}")
            print(f"valid_credentials_accepted={authenticated_ok}")
            print(f"python_client_authenticated={paho_ok}")
            if anonymous_ok or wrong_password_ok or not authenticated_ok or not paho_ok:
                raise SystemExit(1)
        finally:
            process.terminate()
            process.wait(timeout=5)


if __name__ == "__main__":
    main()
