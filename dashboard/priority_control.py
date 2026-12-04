"""Track a one-shot ESP32 priority request until the device reports completion."""

import threading
import time
import uuid


ACTIVE_STAGES = {"QUEUED", "RUNNING"}
ACK_TIMEOUT_SECONDS = 30
RESULT_VISIBLE_SECONDS = 15


class PriorityController:
    def __init__(self, clock=time.monotonic):
        self.clock = clock
        self.lock = threading.Lock()
        self.request_id = ""
        self.axis = 0
        self.stage = "IDLE"
        self.sent_at = 0.0
        self.acknowledged = False
        self.device_id = ""
        self.device_axis = 0
        self.device_stage = "NONE"
        self.last_result = ""
        self.result_at = 0.0

    def _finish(self, message):
        self.request_id = ""
        self.axis = 0
        self.stage = "IDLE"
        self.acknowledged = False
        self.last_result = message
        self.result_at = self.clock()

    def _expire_unacknowledged(self):
        if (self.request_id and not self.acknowledged and
                self.clock() - self.sent_at > ACK_TIMEOUT_SECONDS):
            self._finish("ESP32 chưa xác nhận lệnh ưu tiên. Hãy kiểm tra kết nối rồi thử lại.")

    def reserve(self, axis):
        """Reserve one command, also excluding concurrent HTTP requests."""
        with self.lock:
            self._expire_unacknowledged()
            if self.request_id or self.device_stage in ACTIVE_STAGES:
                return None
            self.request_id = uuid.uuid4().hex[:16]
            self.axis = axis
            self.stage = "WAITING_ACK"
            self.sent_at = self.clock()
            self.acknowledged = False
            self.last_result = ""
            return self.request_id

    def publish_failed(self, request_id):
        with self.lock:
            if self.request_id == request_id:
                self._finish("Không gửi được lệnh ưu tiên tới MQTT Broker.")

    def update_device(self, payload):
        """Reconcile local HTTP request with the ESP32's status messages."""
        device_id = str(payload.get("priorityId") or "")
        device_stage = str(payload.get("priorityState") or "NONE")
        device_axis = payload.get("priorityAxis", 0)
        if device_stage not in ACTIVE_STAGES | {"NONE", "COMPLETED"}:
            device_stage = "NONE"
        if device_axis not in (1, 2):
            device_axis = 0

        with self.lock:
            self.device_id = device_id
            self.device_axis = device_axis
            self.device_stage = device_stage
            if not self.request_id:
                return
            if device_id == self.request_id:
                if device_stage in ACTIVE_STAGES:
                    self.acknowledged = True
                    self.stage = device_stage
                elif device_stage == "COMPLETED":
                    self._finish(f"Trục {self.axis} đã chạy xong 40 giây xanh ưu tiên.")
            elif self.acknowledged:
                self._finish("ESP32 đã khởi động lại hoặc mất yêu cầu ưu tiên trước khi hoàn tất.")

    def snapshot(self, esp_online):
        with self.lock:
            self._expire_unacknowledged()
            if self.request_id:
                return {"active": True, "axis": self.axis, "stage": self.stage,
                        "message": self._message(self.axis, self.stage, esp_online)}
            if esp_online and self.device_stage in ACTIVE_STAGES:
                return {"active": True, "axis": self.device_axis, "stage": self.device_stage,
                        "message": self._message(self.device_axis, self.device_stage, True)}
            if self.last_result and self.clock() - self.result_at <= RESULT_VISIBLE_SECONDS:
                return {"active": False, "axis": 0, "stage": "IDLE",
                        "message": self.last_result}
            return {"active": False, "axis": 0, "stage": "IDLE",
                    "message": "Sẵn sàng nhận yêu cầu ưu tiên."}

    @staticmethod
    def _message(axis, stage, esp_online):
        if not esp_online:
            return f"Đang giữ yêu cầu trục {axis}; chờ ESP32 kết nối lại để xác nhận."
        if stage == "WAITING_ACK":
            return f"Đã gửi ưu tiên trục {axis}; đang chờ ESP32 xác nhận."
        if stage == "QUEUED":
            return f"Ưu tiên trục {axis} đã được ESP32 nhận, chờ lượt xanh kế tiếp."
        return f"Trục {axis} đang chạy lượt xanh ưu tiên 40 giây."
