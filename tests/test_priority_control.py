import json
import time
import unittest
from types import SimpleNamespace
from unittest.mock import patch

import paho.mqtt.client as mqtt

from dashboard.priority_control import PriorityTracker


def report(request_id, axis, stage):
    return {"priorityId": request_id, "priorityAxis": axis, "priorityState": stage}


class PriorityTrackerTests(unittest.TestCase):
    def setUp(self):
        self.now = 100.0
        self.tracker = PriorityTracker(clock=lambda: self.now)

    def test_one_shot_request_unlocks_only_after_device_completion(self):
        request_id = self.tracker.try_start(1)
        self.assertIsNotNone(request_id)
        self.assertIsNone(self.tracker.try_start(2))

        self.tracker.on_device_report(report(request_id, 1, "QUEUED"))
        self.assertEqual(self.tracker.view(True)["stage"], "QUEUED")
        self.tracker.on_device_report(report(request_id, 1, "RUNNING"))
        self.now += 40
        self.assertTrue(self.tracker.view(True)["active"])
        self.assertIsNone(self.tracker.try_start(2))

        self.tracker.on_device_report(report(request_id, 1, "COMPLETED"))
        self.assertFalse(self.tracker.view(True)["active"])
        self.assertIsNotNone(self.tracker.try_start(2))

    def test_missing_ack_expires_and_device_restart_unlocks(self):
        self.tracker.try_start(2)
        self.now += 31
        self.assertFalse(self.tracker.view(True)["active"])
        request_id = self.tracker.try_start(2)
        self.tracker.on_device_report(report(request_id, 2, "QUEUED"))
        self.tracker.on_device_report(report("", 0, "NONE"))
        self.assertFalse(self.tracker.view(True)["active"])

    def test_new_dashboard_recovers_active_device_request(self):
        self.tracker.on_device_report(report("other-session", 2, "RUNNING"))
        self.assertTrue(self.tracker.view(True)["active"])
        self.assertIsNone(self.tracker.try_start(1))
        self.tracker.on_device_report(report("other-session", 2, "COMPLETED"))
        self.assertIsNotNone(self.tracker.try_start(1))

    def test_send_failure_releases_request(self):
        request_id = self.tracker.try_start(1)
        self.tracker.mark_send_failed(request_id)
        self.assertFalse(self.tracker.view(True)["active"])
        self.assertIsNotNone(self.tracker.try_start(2))


class PriorityApiTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        from dashboard import app as dashboard_app   # Import không tự kết nối MQTT
        cls.web = dashboard_app

    def setUp(self):
        self.web.tracker = PriorityTracker()
        self.web.state["mqtt_connected"] = True
        self.web.last_report_at = time.monotonic()
        self.client = self.web.app.test_client()
        for target, name, kwargs in (
            (self.web.mqtt_client, "publish", {"return_value": SimpleNamespace(rc=mqtt.MQTT_ERR_SUCCESS)}),
            (self.web.mqtt_client, "is_connected", {"return_value": True}),
            (self.web.db, "save_record", {}),
        ):
            patcher = patch.object(target, name, **kwargs)
            patcher.start()
            self.addCleanup(patcher.stop)

    def send_device_state(self, request_id, axis, stage):
        payload = {**report(request_id, axis, stage), "state": "PHASE1_GREEN", "countdown": 40}
        message = SimpleNamespace(topic=self.web.TOPIC_STATUS, payload=json.dumps(payload).encode("utf-8"))
        self.web.handle_message(None, None, message)

    def test_priority_post_and_status_lifecycle(self):
        response = self.client.post("/api/control", json={"mode": "EMERGENCY_P1"})
        self.assertEqual(response.status_code, 202)
        request_id = response.json["request_id"]
        topic, raw_payload = self.web.mqtt_client.publish.call_args.args
        self.assertEqual(topic, self.web.TOPIC_PRIORITY)
        self.assertEqual(json.loads(raw_payload), {"request_id": request_id, "axis": 1, "duration": 40})
        self.assertTrue(self.client.get("/api/status").json["priority"]["active"])
        self.send_device_state(request_id, 1, "QUEUED")
        self.send_device_state(request_id, 1, "RUNNING")
        self.assertEqual(self.client.post("/api/control", json={"mode": "EMERGENCY_P2"}).status_code, 409)
        self.send_device_state(request_id, 1, "COMPLETED")
        self.assertFalse(self.client.get("/api/status").json["priority"]["active"])
        self.assertEqual(self.client.post("/api/control", json={"mode": "EMERGENCY_P2"}).status_code, 202)

    def test_offline_device_rejects_priority(self):
        self.web.last_report_at = time.monotonic() - 9
        response = self.client.post("/api/control", json={"mode": "EMERGENCY_P1"})
        self.assertEqual(response.status_code, 503)
        self.web.mqtt_client.publish.assert_not_called()

    def test_invalid_mode_rejected(self):
        self.assertEqual(self.client.post("/api/control", json={"mode": "HACK"}).status_code, 400)

    def test_ai_timing_is_logged_but_dashboard_echo_is_not(self):
        def timing(extra):
            body = json.dumps({"n1": 4, "n2": 2, "green1": 20, "green2": 12, **extra}).encode("utf-8")
            self.web.handle_message(None, None, SimpleNamespace(topic=self.web.TOPIC_TIMING, payload=body))
        timing({})
        timing({"source": "DASHBOARD"})
        self.assertEqual(self.web.db.save_record.call_count, 1)
        self.assertEqual(self.web.state["n1"], 4)


if __name__ == "__main__":
    unittest.main()
