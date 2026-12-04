import json
import time
import unittest
from types import SimpleNamespace
from unittest.mock import patch

import paho.mqtt.client as mqtt

from dashboard.priority_control import PriorityController


class PriorityControllerTests(unittest.TestCase):
    def setUp(self):
        self.now = 100.0
        self.controller = PriorityController(clock=lambda: self.now)

    def test_one_shot_request_unlocks_only_after_device_completion(self):
        request_id = self.controller.reserve(1)
        self.assertIsNotNone(request_id)
        self.assertIsNone(self.controller.reserve(2))

        self.controller.update_device({"priorityId": request_id, "priorityAxis": 1,
                                       "priorityState": "QUEUED"})
        self.assertEqual(self.controller.snapshot(True)["stage"], "QUEUED")
        self.controller.update_device({"priorityId": request_id, "priorityAxis": 1,
                                       "priorityState": "RUNNING"})
        self.now += 40
        self.assertTrue(self.controller.snapshot(True)["active"])
        self.assertIsNone(self.controller.reserve(2))

        self.controller.update_device({"priorityId": request_id, "priorityAxis": 1,
                                       "priorityState": "COMPLETED"})
        self.assertFalse(self.controller.snapshot(True)["active"])
        self.assertIsNotNone(self.controller.reserve(2))

    def test_missing_ack_expires_and_device_restart_unlocks(self):
        request_id = self.controller.reserve(2)
        self.now += 31
        self.assertFalse(self.controller.snapshot(True)["active"])
        request_id = self.controller.reserve(2)
        self.controller.update_device({"priorityId": request_id, "priorityAxis": 2,
                                       "priorityState": "QUEUED"})
        self.controller.update_device({"priorityId": "", "priorityAxis": 0,
                                       "priorityState": "NONE"})
        self.assertFalse(self.controller.snapshot(True)["active"])

    def test_new_dashboard_recovers_active_device_request(self):
        self.controller.update_device({"priorityId": "other-session", "priorityAxis": 2,
                                       "priorityState": "RUNNING"})
        self.assertTrue(self.controller.snapshot(True)["active"])
        self.assertIsNone(self.controller.reserve(1))
        self.controller.update_device({"priorityId": "other-session", "priorityAxis": 2,
                                       "priorityState": "COMPLETED"})
        self.assertIsNotNone(self.controller.reserve(1))


class PriorityApiTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        with patch.object(mqtt.Client, "connect"), patch.object(mqtt.Client, "loop_start"):
            from dashboard import app as dashboard_app
        cls.web = dashboard_app

    def setUp(self):
        self.web.priority_controller = PriorityController()
        self.web.traffic_data["mqtt_connected"] = True
        self.web.last_esp32_status_time = time.monotonic()
        self.client = self.web.app.test_client()
        self.publish = patch.object(self.web.mqtt_client, "publish",
                                    return_value=SimpleNamespace(rc=mqtt.MQTT_ERR_SUCCESS))
        self.connected = patch.object(self.web.mqtt_client, "is_connected", return_value=True)
        self.log = patch.object(self.web.db, "log_traffic")
        self.publish.start()
        self.connected.start()
        self.log.start()
        self.addCleanup(self.publish.stop)
        self.addCleanup(self.connected.stop)
        self.addCleanup(self.log.stop)

    def send_device_state(self, request_id, axis, stage):
        payload = {"priorityId": request_id, "priorityAxis": axis,
                   "priorityState": stage, "state": "PHASE1_GREEN", "countdown": 40}
        message = SimpleNamespace(topic=self.web.TOPIC_STATUS,
                                  payload=json.dumps(payload).encode("utf-8"))
        self.web.on_message(None, None, message)

    def test_priority_post_and_status_lifecycle(self):
        response = self.client.post("/api/control", json={"mode": "EMERGENCY_P1"})
        self.assertEqual(response.status_code, 202)
        request_id = response.json["request_id"]
        topic, raw_payload = self.web.mqtt_client.publish.call_args.args
        self.assertEqual(topic, self.web.TOPIC_PRIORITY)
        self.assertEqual(json.loads(raw_payload), {"request_id": request_id,
                                                   "axis": 1, "duration": 40})
        self.assertTrue(self.client.get("/api/status").json["priority"]["active"])
        self.send_device_state(request_id, 1, "QUEUED")
        self.send_device_state(request_id, 1, "RUNNING")
        self.assertEqual(self.client.post("/api/control", json={"mode": "EMERGENCY_P2"}).status_code, 409)
        self.send_device_state(request_id, 1, "COMPLETED")
        self.assertFalse(self.client.get("/api/status").json["priority"]["active"])
        self.assertEqual(self.client.post("/api/control", json={"mode": "EMERGENCY_P2"}).status_code, 202)

    def test_offline_device_rejects_priority(self):
        self.web.last_esp32_status_time = time.monotonic() - 9
        response = self.client.post("/api/control", json={"mode": "EMERGENCY_P1"})
        self.assertEqual(response.status_code, 503)
        self.web.mqtt_client.publish.assert_not_called()


if __name__ == "__main__":
    unittest.main()
