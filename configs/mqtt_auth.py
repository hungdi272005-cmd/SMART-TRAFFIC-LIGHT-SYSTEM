"""Load local MQTT credentials shared by the AI and dashboard clients."""

import json
from pathlib import Path


CREDENTIALS_PATH = Path(__file__).with_name("mqtt_credentials.json")


def configure_mqtt_auth(client):
    """Set credentials before connecting; never log the password."""
    try:
        credentials = json.loads(CREDENTIALS_PATH.read_text(encoding="utf-8"))
    except FileNotFoundError as exc:
        raise RuntimeError(
            "Thiếu configs/mqtt_credentials.json. Xem docs/mqtt_auth.md."
        ) from exc
    except (OSError, json.JSONDecodeError) as exc:
        raise RuntimeError("Không đọc được cấu hình xác thực MQTT.") from exc

    username = credentials.get("username")
    password = credentials.get("password")
    if not isinstance(username, str) or not username or not isinstance(password, str) or not password:
        raise RuntimeError("Cấu hình MQTT cần username và password không rỗng.")
    client.username_pw_set(username, password)
