"""musicdl Windows desktop client (PySide6). Talks to the musicdl cloud API."""
from __future__ import annotations

import json
import os
import sys
from pathlib import Path

import requests
from PySide6.QtCore import QSettings, QThread, Signal, QTimer
from PySide6.QtWidgets import (
    QApplication, QCheckBox, QFileDialog, QGroupBox, QHBoxLayout, QLabel,
    QLineEdit, QListWidget, QListWidgetItem, QMainWindow, QMessageBox,
    QProgressBar, QPushButton, QTableWidget, QTableWidgetItem, QVBoxLayout,
    QWidget,
)

CONFIG_FILE = Path.home() / ".musicdl_desktop.json"


def load_config() -> dict:
    if CONFIG_FILE.exists():
        try:
            return json.loads(CONFIG_FILE.read_text(encoding="utf-8"))
        except Exception:
            pass
    return {"base": "", "token": ""}


def save_config(cfg: dict) -> None:
    CONFIG_FILE.write_text(json.dumps(cfg, ensure_ascii=False, indent=2), encoding="utf-8")


class ApiWorker(QThread):
    done = Signal(object)
    failed = Signal(str)

    def __init__(self, method: str, url: str, token: str, payload: dict | None = None):
        super().__init__()
        self.method, self.url, self.token, self.payload = method, url, token, payload

    def run(self) -> None:
        try:
            headers = {"X-API-Key": self.token} if self.token else {}
            kwargs = {"headers": headers, "timeout": 60}
            if self.payload is not None:
                kwargs["json"] = self.payload
            response = requests.request(self.method, self.url, **kwargs)
            data = response.json()
            if not response.ok:
                raise RuntimeError(str(data.get("detail", response.status_code)))
            self.done.emit(data)
        except Exception as exc:
            self.failed.emit(str(exc))


class MainWindow(QMainWindow):
    def __init__(self) -> None:
        super().__init__()
        self.setWindowTitle("musicdl 客户端")
        self.resize(900, 720)
        self.cfg = load_config()
        self.search_id = ""
        self.workers: list[ApiWorker] = []
        self._build_ui()
        self._load_config_ui()
        QTimer.singleShot(100, self.init_config)

    # ---------------- UI ----------------
    def _build_ui(self) -> None:
        root = QWidget()
        self.setCentralWidget(root)
        layout = QVBoxLayout(root)

        settings = QGroupBox("服务器设置")
        sl = QHBoxLayout(settings)
        self.base_edit = QLineEdit()
        self.base_edit.setPlaceholderText("http://服务器IP:8765")
        self.token_edit = QLineEdit()
        self.token_edit.setPlaceholderText("API Token（可选）")
        self.token_edit.setEchoMode(QLineEdit.Password)
        save_btn = QPushButton("保存")
        save_btn.clicked.connect(self.save_settings)
        sl.addWidget(QLabel("地址"))
        sl.addWidget(self.base_edit, 2)
        sl.addWidget(QLabel("Token"))
        sl.addWidget(self.token_edit, 1)
        sl.addWidget(save_btn)
        layout.addWidget(settings)

        search_box = QGroupBox("搜索")
        sbl = QVBoxLayout(search_box)
        row = QHBoxLayout()
        self.keyword = QLineEdit()
        self.keyword.setPlaceholderText("歌曲名 / 歌手，回车搜索")
        self.keyword.returnPressed.connect(self.do_search)
        search_btn = QPushButton("搜索")
        search_btn.clicked.connect(self.do_search)
        row.addWidget(self.keyword, 3)
        row.addWidget(search_btn, 1)
        sbl.addLayout(row)
        sbl.addWidget(QLabel("音源（不选=使用服务器默认）"))
        self.sources = QListWidget()
        self.sources.setMaximumHeight(84)
        sbl.addWidget(self.sources)
        pl_row = QHBoxLayout()
        self.playlist_url = QLineEdit()
        self.playlist_url.setPlaceholderText("或粘贴歌单链接")
        pl_btn = QPushButton("下载歌单")
        pl_btn.clicked.connect(self.do_playlist)
        pl_row.addWidget(self.playlist_url, 3)
        pl_row.addWidget(pl_btn, 1)
        sbl.addLayout(pl_row)
        layout.addWidget(search_box)

        result_box = QGroupBox("搜索结果")
        rbl = QVBoxLayout(result_box)
        self.table = QTableWidget(0, 5)
        self.table.setHorizontalHeaderLabels(["选", "来源", "标题", "歌手", "专辑"])
        self.table.horizontalHeader().setStretchLastSection(True)
        self.table.itemChanged.connect(self.update_selection)
        rbl.addWidget(self.table)
        dl_row = QHBoxLayout()
        self.selected_label = QLabel("已选 0 首")
        self.download_btn = QPushButton("下载选中")
        self.download_btn.setEnabled(False)
        self.download_btn.clicked.connect(self.do_download)
        dl_row.addWidget(self.selected_label)
        dl_row.addStretch()
        dl_row.addWidget(self.download_btn)
        rbl.addLayout(dl_row)
        layout.addWidget(result_box)

        task_box = QGroupBox("下载任务")
        tbl = QVBoxLayout(task_box)
        self.task_list = QListWidget()
        tbl.addWidget(self.task_list)
        task_row = QHBoxLayout()
        refresh_btn = QPushButton("刷新任务")
        refresh_btn.clicked.connect(self.load_tasks)
        file_btn = QPushButton("打开文件目录")
        file_btn.clicked.connect(self.open_folder)
        task_row.addWidget(refresh_btn)
        task_row.addWidget(file_btn)
        task_row.addStretch()
        tbl.addLayout(task_row)
        layout.addWidget(task_box)

        self.status = QLabel("未连接")
        layout.addWidget(self.status)

        self.timer = QTimer(self)
        self.timer.timeout.connect(self.load_tasks)
        self.timer.start(5000)

    def _load_config_ui(self) -> None:
        self.base_edit.setText(self.cfg.get("base", ""))
        self.token_edit.setText(self.cfg.get("token", ""))

    # ---------------- helpers ----------------
    def base(self) -> str:
        return self.cfg.get("base", "").strip().rstrip("/")

    def url(self, path: str) -> str:
        return self.base() + path

    def api(self, path: str) -> str:
        token = self.cfg.get("token", "").strip()
        if not token:
            return self.url(path)
        sep = "&" if "?" in path else "?"
        return self.url(path) + sep + "token=" + requests.utils.quote(token)

    def run_api(self, method: str, path: str, payload: dict | None, on_done, on_error=None) -> None:
        worker = ApiWorker(method, self.api(path), self.cfg.get("token", "").strip(), payload)
        worker.done.connect(on_done)
        worker.failed.connect(on_error or (lambda msg: self.status.setText("错误: " + msg)))
        self.workers.append(worker)
        worker.finished.connect(lambda w=worker: self.workers.remove(w) if w in self.workers else None)
        worker.start()

    def selected_sources(self) -> list[str]:
        return [i.text() for i in self.sources.selectedItems()]

    # ---------------- actions ----------------
    def save_settings(self) -> None:
        self.cfg = {"base": self.base_edit.text().strip().rstrip("/"), "token": self.token_edit.text().strip()}
        save_config(self.cfg)
        self.status.setText("设置已保存")
        self.init_config()

    def init_config(self) -> None:
        if not self.base():
            self.status.setText("请先填写服务器地址")
            return
        self.run_api("GET", "/api/config", None, self.on_config)

    def on_config(self, cfg: dict) -> None:
        self.status.setText("已连接 " + self.base())
        current = set(self.selected_sources())
        self.sources.clear()
        for name in cfg.get("sources", []):
            item = QListWidgetItem(name)
            item.setFlags(item.flags() | 0x00000020)  # ItemIsUserCheckable
            item.setCheckState(2 if (not current and name in cfg.get("sources", [])[:5]) or name in current else 0)
            self.sources.addItem(item)
        self.load_tasks()

    def do_search(self) -> None:
        keyword = self.keyword.text().strip()
        if not keyword:
            QMessageBox.information(self, "提示", "请输入关键词")
            return
        self.status.setText("搜索中...")
        self.run_api("POST", "/api/search", {"keyword": keyword, "sources": self.selected_sources()}, self.on_search)

    def on_search(self, data: dict) -> None:
        self.search_id = data.get("search_id", "")
        self.table.setRowCount(0)
        for source, songs in (data.get("groups") or {}).items():
            for song in songs:
                row = self.table.rowCount()
                self.table.insertRow(row)
                check = QTableWidgetItem()
                check.setFlags(check.flags() | 0x00000020)
                check.setCheckState(0)
                self.table.setItem(row, 0, check)
                source_item = QTableWidgetItem(source.replace("MusicClient", ""))
                source_item.setData(0x0100, source)  # Qt.UserRole: keep full client name
                self.table.setItem(row, 1, source_item)
                self.table.setItem(row, 2, QTableWidgetItem(str(song.get("title") or song.get("song_name") or song.get("name") or song.get("songname") or "")))
                singers = song.get("singer") or song.get("singers") or song.get("artist") or ""
                if isinstance(singers, list):
                    singers = ", ".join(str(x) for x in singers)
                self.table.setItem(row, 3, QTableWidgetItem(str(singers)))
                self.table.setItem(row, 4, QTableWidgetItem(str(song.get("album") or "")))
        self.status.setText(f"搜索完成，共 {self.table.rowCount()} 首")

    def update_selection(self) -> None:
        count = sum(1 for r in range(self.table.rowCount()) if self.table.item(r, 0).checkState() == 2)
        self.selected_label.setText(f"已选 {count} 首")
        self.download_btn.setEnabled(count > 0 and bool(self.search_id))

    def do_download(self) -> None:
        selections: dict[str, list[int]] = {}
        # index within each source group, matching server ordering
        counters: dict[str, int] = {}
        for row in range(self.table.rowCount()):
            if self.table.item(row, 0).checkState() != 2:
                continue
            source = self.table.item(row, 1).data(0x0100) or self.table.item(row, 1).text()
            idx = counters.get(source, 0)
            counters[source] = idx + 1
            selections.setdefault(source, []).append(idx)
        self.run_api("POST", "/api/download", {
            "search_id": self.search_id,
            "selections": selections,
        }, lambda _: (self.status.setText("任务已提交"), self.load_tasks()))

    def do_playlist(self) -> None:
        url = self.playlist_url.text().strip()
        if not url:
            QMessageBox.information(self, "提示", "请输入歌单链接")
            return
        self.run_api("POST", "/api/download-playlist", {
            "playlist_url": url,
            "sources": self.selected_sources(),
        }, lambda _: (self.status.setText("歌单任务已提交"), self.load_tasks()))

    def load_tasks(self) -> None:
        if not self.base():
            return
        self.run_api("GET", "/api/tasks", None, self.on_tasks)

    def on_tasks(self, data: dict) -> None:
        self.task_list.clear()
        for task in data.get("tasks", []):
            self.task_list.addItem(
                f"[{task['status']}] {task.get('message','')}  ({task.get('succeeded',0)}/{task.get('total',0)})"
            )

    def open_folder(self) -> None:
        folder = QFileDialog.getExistingDirectory(self, "打开下载目录")
        if folder:
            os.startfile(folder)  # noqa: S606 - Windows desktop client


if __name__ == "__main__":
    app = QApplication(sys.argv)
    window = MainWindow()
    window.show()
    sys.exit(app.exec())
