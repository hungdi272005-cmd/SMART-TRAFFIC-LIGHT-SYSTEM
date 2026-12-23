"""Theo dõi một yêu cầu ưu tiên gửi xuống ESP32 cho tới khi thiết bị báo hoàn tất."""

import threading
import time
import uuid

GREEN_SECONDS = 40          # Độ dài lượt xanh ưu tiên
ACK_TIMEOUT = 30            # Quá thời gian này mà ESP32 chưa xác nhận thì huỷ yêu cầu
NOTICE_TTL = 15             # Thời gian giữ thông báo kết quả trên giao diện
BUSY_STAGES = ("QUEUED", "RUNNING")
KNOWN_STAGES = BUSY_STAGES + ("NONE", "COMPLETED")
READY_TEXT = "Sẵn sàng nhận yêu cầu ưu tiên."


class PriorityTracker:
    """Mỗi lần chỉ giữ một yêu cầu; mở khoá khi ESP32 báo COMPLETED, mất yêu cầu hoặc quá hạn."""

    def __init__(self, clock=time.monotonic):
        self._now = clock
        self._lock = threading.Lock()
        self._pending = None                                   # Yêu cầu do Dashboard này gửi
        self._device = {"id": "", "axis": 0, "stage": "NONE"}  # Trạng thái ESP32 báo về gần nhất
        self._notice = ("", 0.0)                               # (nội dung, thời điểm)

    # ------------------------------------------------------------------ nội bộ
    def _close(self, text):
        self._pending = None
        self._notice = (text, self._now())

    def _drop_if_ack_late(self):
        job = self._pending
        if job and not job["acked"] and self._now() - job["sent_at"] > ACK_TIMEOUT:
            self._close("ESP32 chưa xác nhận lệnh ưu tiên. Hãy kiểm tra kết nối rồi thử lại.")

    @staticmethod
    def _busy_view(axis, stage, esp_online):
        if not esp_online:
            text = f"Đang giữ yêu cầu trục {axis}; chờ ESP32 kết nối lại để xác nhận."
        elif stage == "WAITING_ACK":
            text = f"Đã gửi ưu tiên trục {axis}; đang chờ ESP32 xác nhận."
        elif stage == "QUEUED":
            text = f"Ưu tiên trục {axis} đã được ESP32 nhận, chờ lượt xanh kế tiếp."
        else:
            text = f"Trục {axis} đang chạy lượt xanh ưu tiên {GREEN_SECONDS} giây."
        return {"active": True, "axis": axis, "stage": stage, "message": text}

    # ------------------------------------------------------------------ công khai
    def try_start(self, axis):
        """Giữ chỗ cho một lệnh mới; trả về request_id, hoặc None nếu đang bận."""
        with self._lock:
            self._drop_if_ack_late()
            if self._pending or self._device["stage"] in BUSY_STAGES:
                return None
            request_id = uuid.uuid4().hex[:16]
            self._pending = {"id": request_id, "axis": axis, "stage": "WAITING_ACK",
                             "sent_at": self._now(), "acked": False}
            self._notice = ("", 0.0)
            return request_id

    def mark_send_failed(self, request_id):
        with self._lock:
            if self._pending and self._pending["id"] == request_id:
                self._close("Không gửi được lệnh ưu tiên tới MQTT Broker.")

    def on_device_report(self, payload):
        """Đối chiếu gói status của ESP32 với yêu cầu đang giữ."""
        report_id = str(payload.get("priorityId") or "")
        stage = str(payload.get("priorityState") or "NONE")
        axis = payload.get("priorityAxis", 0)
        stage = stage if stage in KNOWN_STAGES else "NONE"
        axis = axis if axis in (1, 2) else 0

        with self._lock:
            self._device = {"id": report_id, "axis": axis, "stage": stage}
            job = self._pending
            if job is None:
                return
            if report_id != job["id"]:
                if job["acked"]:
                    self._close("ESP32 đã khởi động lại hoặc mất yêu cầu ưu tiên trước khi hoàn tất.")
            elif stage in BUSY_STAGES:
                job["acked"] = True
                job["stage"] = stage
            elif stage == "COMPLETED":
                self._close(f"Trục {job['axis']} đã chạy xong {GREEN_SECONDS} giây xanh ưu tiên.")

    def view(self, esp_online):
        """Trạng thái hiển thị cho giao diện."""
        with self._lock:
            self._drop_if_ack_late()
            job, device = self._pending, self._device
            if job:
                return self._busy_view(job["axis"], job["stage"], esp_online)
            if esp_online and device["stage"] in BUSY_STAGES:
                return self._busy_view(device["axis"], device["stage"], True)
            text, shown_at = self._notice
            if not text or self._now() - shown_at > NOTICE_TTL:
                text = READY_TEXT
            return {"active": False, "axis": 0, "stage": "IDLE", "message": text}
