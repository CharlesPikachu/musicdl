import unittest
from threading import Event
from unittest.mock import Mock

import requests
from search_timing import Transport


class TimingTest(unittest.TestCase):
    def test_guard_scope_and_privacy(self):
        http = Mock()
        http.get.side_effect = requests.ReadTimeout()
        events = []
        transport = Transport(http, lambda *args: events.append(args), Event())
        for path in ["a", "a", "a", "b"]:
            with self.assertRaises(requests.RequestException):
                transport.get(
                    f"https://user:secret@example.invalid/{path}?token=secret"
                )
        self.assertEqual(http.get.call_count, 3)
        self.assertEqual(events[4][-1], "本轮跳过")
        self.assertNotIn("secret", str(events))
        self.assertNotIn("/a", str(events))
        transport.cancelled.set()
        with self.assertRaises(requests.RequestException):
            transport.get("https://example.invalid/b")
        self.assertEqual(http.get.call_count, 3)

    def test_reset(self):
        http = Mock()
        http.post.side_effect = [Mock(status_code=n) for n in [502, 200, 503, 504]]
        transport = Transport(http, Mock(), Event())
        for _ in range(4):
            transport.post("https://example.invalid")
        with self.assertRaises(requests.ConnectionError):
            transport.post("https://example.invalid")
