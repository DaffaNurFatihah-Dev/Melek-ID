import unittest
from unittest.mock import Mock

import requests

from esp32_alarm.serial_bridge import command_for, demo_command, read_command


class ESP32Bridge(unittest.TestCase):
    def setUp(self):
        self.status = {"running": True, "status": "NGANTUK",
                       "alarm": {"alarm_enabled": True, "alarm_volume": 70}}

    def test_only_active_drowsiness_enables_buzzer(self):
        self.assertEqual(command_for(self.status), "ALARM")
        for change in ({"status": "NORMAL"}, {"status": "MENGUAP"}, {"running": False},
                       {"alarm": {"alarm_enabled": False, "alarm_volume": 70}},
                       {"alarm": {"alarm_enabled": True, "alarm_volume": 0}}):
            with self.subTest(change=change):
                self.assertEqual(command_for(self.status | change), "IDLE")

    def test_lost_connection_and_invalid_status_are_offline(self):
        session = Mock()
        session.get.side_effect = requests.Timeout
        self.assertEqual(read_command(session, "http://127.0.0.1:5000/api/status"), "OFFLINE")
        self.assertEqual(command_for({"running": True}), "OFFLINE")

    def test_demo_repeats_all_states(self):
        for time, expected in ((0, "IDLE"), (4, "ALARM"), (8, "OFFLINE"), (11, "IDLE")):
            with self.subTest(time=time):
                self.assertEqual(demo_command(time), expected)
