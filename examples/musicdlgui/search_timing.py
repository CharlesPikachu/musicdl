"""Optional Qt 6 diagnostics. One request monitor per search and client."""

from collections import Counter
from threading import Event, Lock
from time import monotonic
from urllib.parse import urlsplit

import requests
from PyQt6.QtCore import QObject, Qt, QTimer, pyqtSignal
from PyQt6.QtWidgets import (
    QAbstractItemView,
    QHeaderView,
    QLabel,
    QTableWidget,
    QTableWidgetItem,
)


class Transport:
    def __init__(self, http, emit, cancelled):
        self.http = http
        self.emit = emit
        self.cancelled = cancelled
        self.failures = Counter()
        self.lock = Lock()

    def get(self, url, **kwargs):
        return self.request("get", url, **kwargs)

    def post(self, url, **kwargs):
        return self.request("post", url, **kwargs)

    def request(self, method, url, **kwargs):
        if self.cancelled.is_set():
            raise requests.RequestException("Cancelled")
        parsed = urlsplit(url)
        # Never publish credentials, request parameters, path tokens or response data.
        label = method.upper() + " " + (parsed.hostname or "?")
        endpoint = (label, parsed.path)
        key = object()
        start = monotonic()
        with self.lock:
            blocked = self.failures[endpoint] >= 2
        if blocked:
            self.emit(key, label, start, start, "本轮跳过")
            raise requests.ConnectionError("Repeated network failures")
        state = "等待响应"
        self.emit(key, label, start, None, state)
        try:
            response = getattr(self.http, method)(url, **kwargs)
            state = f"HTTP {response.status_code}"
            return response
        except Exception as exc:
            state = type(exc).__name__
            raise
        finally:
            with self.lock:
                if state in {
                    "ReadTimeout",
                    "ConnectTimeout",
                    "ProxyError",
                    "HTTP 502",
                    "HTTP 503",
                    "HTTP 504",
                }:
                    self.failures[endpoint] += 1
                else:
                    self.failures[endpoint] = 0
            self.emit(key, label, start, monotonic(), state)


class Panel(QObject):
    measured = pyqtSignal(int, object, str, float, object, str)

    def __init__(self, window):
        super().__init__(window)
        self.window = window
        self.summary = QLabel("网易云解析请求耗时")
        self.summary.setTextFormat(Qt.TextFormat.PlainText)
        self.table = QTableWidget(0, 3)
        self.table.setHorizontalHeaderLabels(["请求主机", "耗时", "状态"])
        self.table.horizontalHeader().setSectionResizeMode(
            0, QHeaderView.ResizeMode.Stretch
        )
        self.table.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        self.table.setColumnWidth(2, 145)
        self.table.setMaximumHeight(180)
        window.grid.addWidget(self.summary, 13, 0, 1, 7)
        window.grid.addWidget(self.table, 14, 0, 1, 7)
        self.measured.connect(self.record)
        self.timer = QTimer(self)
        self.timer.timeout.connect(self.refresh)
        self.cancelled = Event()
        self.entries = {}

    def prepare(self, job, keyword, sources, resolve):
        self.entries.clear()
        self.table.setRowCount(0)
        self.summary.setText("网易云解析请求耗时")
        self.cancelled = cancelled = Event()
        self.timer.start(500)

        def report(*args):
            if not cancelled.is_set():
                self.measured.emit(job, *args)

        def wrap(client, search):
            source = client.music_clients.get("NeteaseMusicClient")
            if source and hasattr(source, "parser_http"):
                source.parser_http = Transport(source.parser_http, report, cancelled)
            return search

        return wrap

    def record(self, job, key, label, start, end, state):
        if job != self.window.serial:
            return
        if key not in self.entries:
            row = self.table.rowCount()
            self.table.insertRow(row)
            for i, text in enumerate([label, "", state]):
                self.table.setItem(row, i, QTableWidgetItem(text))
            self.table.scrollToBottom()
        else:
            row = self.entries[key][0]
        self.entries[key] = (row, label, start, end)
        self.table.item(row, 2).setText(state)
        self.refresh()

    def refresh(self):
        totals = Counter()
        now = monotonic()
        for row, label, start, end in self.entries.values():
            elapsed = (end or now) - start
            self.table.item(row, 1).setText(f"{elapsed:.2f} 秒")
            totals[label] += elapsed
            if end is None and self.cancelled.is_set():
                self.table.item(row, 2).setText("停止计时")
        if totals:
            host, seconds = totals.most_common(1)[0]
            self.summary.setText(f"解析请求累计最慢 · {host} · {seconds:.2f} 秒")

    def stop(self):
        self.timer.stop()
        self.cancelled.set()
        self.refresh()

    def finish(self, client, rows):
        return False


def install(window):
    return Panel(window)
