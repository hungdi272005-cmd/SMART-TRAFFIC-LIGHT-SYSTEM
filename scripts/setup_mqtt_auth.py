"""Create ignored local MQTT secrets for the PC, ESP32 and Mosquitto."""

import json
import secrets
import subprocess
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
CONFIGS = ROOT / "configs"
FIRMWARE = ROOT / "firmware_esp32" / "traffic_light_fsm"
USERNAME = "traffic_group11"
PASSWORD_TOOL = Path(r"C:\Program Files\mosquitto\mosquitto_passwd.exe")


def main():
    credentials_path = CONFIGS / "mqtt_credentials.json"
    header_path = FIRMWARE / "mqtt_secrets.h"
    password_file = CONFIGS / "mosquitto.passwd"
    broker_config = CONFIGS / "mosquitto-auth.conf"
    targets = (credentials_path, header_path, password_file, broker_config)
    existing = [str(path.relative_to(ROOT)) for path in targets if path.exists()]
    if len(existing) == len(targets):
        print("Local MQTT authentication files already exist; nothing was overwritten.")
        return
    if existing:
        raise SystemExit("Partial MQTT setup exists: " + ", ".join(existing) + ". Nothing was overwritten.")
    if not PASSWORD_TOOL.is_file():
        raise SystemExit("Không tìm thấy mosquitto_passwd.exe trong C:\\Program Files\\mosquitto")

    password = secrets.token_urlsafe(32)
    credentials_path.write_text(
        json.dumps({"username": USERNAME, "password": password}, indent=2) + "\n",
        encoding="utf-8",
    )
    header_path.write_text(
        '#pragma once\n\n#define MQTT_USERNAME "' + USERNAME + '"\n'
        + '#define MQTT_PASSWORD "' + password + '"\n',
        encoding="utf-8",
    )
    try:
        subprocess.run(
            [str(PASSWORD_TOOL), "-c", "-b", str(password_file), USERNAME, password],
            check=True,
            capture_output=True,
        )
        # The Windows Mosquitto service runs as LocalSystem and must read this file.
        subprocess.run(
            ["icacls", str(password_file), "/grant:r", "*S-1-5-18:(R)"],
            check=True,
            capture_output=True,
        )
    except (OSError, subprocess.CalledProcessError) as exc:
        credentials_path.unlink(missing_ok=True)
        header_path.unlink(missing_ok=True)
        password_file.unlink(missing_ok=True)
        raise SystemExit("Không tạo được Mosquitto password file.") from exc

    broker_config.write_text(
        "listener 1883\nallow_anonymous false\npassword_file "
        + password_file.as_posix() + "\n",
        encoding="utf-8",
    )
    print("Created 4 local, Git-ignored MQTT authentication files.")
    print("See docs/mqtt_auth.md for testing, ESP32 flashing and broker activation.")


if __name__ == "__main__":
    main()
