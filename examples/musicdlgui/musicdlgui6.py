"""
Function:
    Implementation of MusicdlGUI
Author:
    Zhenchao Jin
WeChat Official Account (微信公众号):
    Charles的皮卡丘
"""

import html
import os
import shutil
import subprocess
import sys
from pathlib import Path
from tempfile import NamedTemporaryFile
from threading import Event, Thread
from time import monotonic

import requests
from musicdl import musicdl
from pathvalidate import sanitize_filename
from PyQt6 import QtCore
from PyQt6.QtCore import QSettings, Qt, QTimer, QUrl, pyqtSignal
from PyQt6.QtGui import QCursor, QDesktopServices, QIcon
from PyQt6.QtWidgets import (
    QAbstractItemView,
    QApplication,
    QCheckBox,
    QFileDialog,
    QGridLayout,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QLineEdit,
    QMenu,
    QMessageBox,
    QProgressBar,
    QPushButton,
    QTableWidget,
    QTableWidgetItem,
    QWidget,
)


class MusicdlGUI(QWidget):
    done = pyqtSignal(int, object, list, str)
    transfer = pyqtSignal(object, int, str)
    active = None
    serial = 0
    busy = False

    def __init__(self):
        super().__init__()
        # initialize
        self.setWindowTitle("MusicdlGUI —— Charles的皮卡丘")
        self.setWindowIcon(QIcon(os.path.join(os.path.dirname(__file__), "icon.ico")))
        self.resize(1000, 680)
        self.initialize()
        # search sources
        self.src_names = [
            "QQMusicClient",
            "KuwoMusicClient",
            "MiguMusicClient",
            "QianqianMusicClient",
            "KugouMusicClient",
            "NeteaseMusicClient",
        ]
        self.label_src = QLabel("平台")
        self.check_boxes = []
        for src in self.src_names:
            cb = QCheckBox(
                ["QQ音乐", "酷我", "咪咕", "千千", "酷狗", "网易云音乐"][
                    len(self.check_boxes)
                ],
                self,
            )
            cb.setChecked(src == "NeteaseMusicClient")
            self.check_boxes.append(cb)
        # input boxes
        self.label_keyword = QLabel("关键词")
        self.lineedit_keyword = QLineEdit()
        self.button_keyword = QPushButton("搜索")
        # search results table
        self.results_table = QTableWidget()
        self.results_table.setColumnCount(7)
        self.results_table.setHorizontalHeaderLabels(
            ["序号", "歌手", "歌名", "大小", "时长", "专辑", "来源"]
        )
        self.results_table.horizontalHeader().setStyleSheet(
            "QHeaderView::section{background:skyblue;color:black;}"
        )
        self.results_table.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        self.results_table.setSelectionBehavior(
            QAbstractItemView.SelectionBehavior.SelectRows
        )
        # mouse click menu
        self.context_menu = QMenu(self)
        self.action_download = self.context_menu.addAction("下载")
        # progress bar
        self.bar_download = QProgressBar(self)
        self.label_download = QLabel("下载进度")
        # grid
        grid = QGridLayout()
        grid.addWidget(self.label_src, 0, 0, 1, 1)
        for idx, cb in enumerate(self.check_boxes):
            grid.addWidget(cb, 0, idx + 1, 1, 1)
        grid.addWidget(self.label_keyword, 1, 0, 1, 1)
        grid.addWidget(self.lineedit_keyword, 1, 1, 1, len(self.src_names) - 1)
        grid.addWidget(self.button_keyword, 1, len(self.src_names), 1, 1)
        grid.addWidget(self.label_download, 2, 0, 1, 1)
        grid.addWidget(self.bar_download, 2, 1, 1, 4)
        self.download_button = QPushButton("下载")
        grid.addWidget(self.download_button, 2, 5)
        self.results_table.setSelectionMode(
            QAbstractItemView.SelectionMode.SingleSelection
        )
        self.results_table.itemSelectionChanged.connect(self.update_download)
        self.download_button.clicked.connect(self.download)
        self.update_download()
        self.abort = QPushButton("取消下载")
        self.abort.setEnabled(False)
        self.abort.clicked.connect(self.cancel_transfer)
        self.copied.connect(self.copy_done)
        self.transfer.connect(self.display_transfer)
        grid.addWidget(self.abort, 2, 6)
        self.bar_download.setFormat("等待下载")
        self.bar_download.setValue(0)

        self.transfer_label = QLabel("")
        self.transfer_label.setWordWrap(True)
        self.transfer_label.setTextFormat(Qt.TextFormat.PlainText)
        grid.addWidget(self.transfer_label, 11, 0, 1, 7)
        self.saved_link = QLabel()
        self.saved_link.setWordWrap(True)
        self.saved_link.linkActivated.connect(self.reveal)
        self.file_row = QWidget()
        row = QHBoxLayout(self.file_row)
        row.setContentsMargins(0, 4, 0, 4)
        row.setSpacing(10)
        row.addWidget(self.saved_link, 1)
        self.open_folder = QPushButton("打开文件夹")
        self.copy_path = QPushButton("复制路径")
        self.save_as = QPushButton("另存为…")
        self.open_folder.clicked.connect(self.reveal)
        self.copy_path.clicked.connect(
            lambda: QApplication.clipboard().setText(str(self.saved_path))
        )
        self.save_as.clicked.connect(self.save_copy)
        for button in (self.open_folder, self.copy_path, self.save_as):
            button.setMinimumSize(112, 36)
            button.setCursor(Qt.CursorShape.PointingHandCursor)
            row.addWidget(button)
        grid.addWidget(self.file_row, 12, 0, 1, 7)
        self.file_row.hide()
        settings = QSettings("MusicDL", "LocalGUI")
        previous = settings.value("lastFile", "")
        if previous and Path(previous).is_file():
            self.show_saved(Path(previous))
        grid.addWidget(
            self.results_table, 3, 0, len(self.src_names), len(self.src_names) + 1
        )
        self.grid = grid
        self.setLayout(grid)
        # connect
        self.lineedit_keyword.returnPressed.connect(self.search)
        self.button_keyword.clicked.connect(
            lambda: self.stop() if self.busy else self.search()
        )
        self.clock = QTimer(self)
        self.clock.timeout.connect(self.tick)
        self.meter = QProgressBar()
        self.meter.hide()
        grid.addWidget(self.meter, 9, 0, 1, 7)
        self.done.connect(self.finish)

        self.status = QLabel("请选择平台并输入关键词")
        self.status.setTextFormat(Qt.TextFormat.PlainText)
        grid.addWidget(self.status, 10, 0, 1, 6)
        self.extensions = []
        for name in ("netease_preview", "search_timing"):
            if Path(__file__).with_name(name + ".py").is_file():
                from importlib import import_module

                self.extensions.append(import_module(name).install(self))
        self.results_table.horizontalHeader().setSectionResizeMode(
            2, QHeaderView.ResizeMode.Stretch
        )
        self.results_table.verticalHeader().hide()
        self.results_table.setColumnWidth(0, 48)
        self.results_table.setColumnWidth(1, 155)
        self.results_table.setColumnWidth(5, 160)
        self.results_table.setColumnWidth(6, 130)
        self.results_table.setContextMenuPolicy(
            QtCore.Qt.ContextMenuPolicy.CustomContextMenu
        )
        self.results_table.customContextMenuRequested.connect(self.mouseclick)
        self.action_download.triggered.connect(self.download)

    def initialize(self):
        self.music_records = {}
        self.music_client = None

    def update_download(self):
        selected = self.results_table.selectionModel().selectedRows()
        record = self.music_records.get(str(selected[0].row())) if selected else None
        hint = ""
        if self.active:
            hint = "正在下载"
        elif self.busy:
            hint = "请等待搜索结束"
        elif not record:
            hint = "请先选中一首歌曲"
        elif not self.music_client or (
            isinstance(record, dict) and "preview_id" in record
        ):
            hint = "当前为曲目预览，请点击「解析选中歌曲」"
        elif not record["download_url"]:
            hint = "此曲目暂无下载地址"
        self.download_button.setToolTip(hint or "下载选中的歌曲")
        self.download_button.setEnabled(not hint)
        self.action_download.setEnabled(not hint)

    def mouseclick(self, pos):
        if self.results_table.itemAt(pos) is None:
            return
        self.results_table.selectRow(self.results_table.rowAt(pos.y()))
        if self.busy:
            return
        self.context_menu.move(QCursor().pos())
        self.context_menu.show()

    def show_saved(self, path):
        self.saved_path = path
        QSettings("MusicDL", "LocalGUI").setValue("lastFile", str(path))
        self.saved_link.setText(
            '最近保存 · <a href="finder">' + html.escape(path.name) + "</a>"
        )
        self.saved_link.setToolTip("打开所在文件夹\n" + str(path))
        self.saved_link.show()
        self.file_row.show()

    def reveal(self, *args):
        path = self.saved_path
        if sys.platform == "darwin" and path.is_file():
            subprocess.Popen(["/usr/bin/open", "-R", str(path)])
        elif path.parent.is_dir():
            QDesktopServices.openUrl(QUrl.fromLocalFile(str(path.parent)))
        else:
            QMessageBox.warning(self, "无法定位", "文件夹已移动或删除")

    def save_copy(self):
        source = self.saved_path
        name, _ = QFileDialog.getSaveFileName(
            self, "另存为", str(Path.home() / "Downloads" / source.name)
        )
        if not name:
            return
        target = Path(name)
        if target.resolve() == source.resolve():
            return
        self.save_as.setEnabled(False)

        def copy_file():
            tmp = None
            try:
                with (
                    source.open("rb") as src,
                    NamedTemporaryFile(dir=target.parent, delete=False) as dst,
                ):
                    tmp = Path(dst.name)
                    shutil.copyfileobj(src, dst)
                tmp.replace(target)
                self.copied.emit("")
            except OSError as e:
                self.copied.emit(str(e))
            finally:
                if tmp:
                    tmp.unlink(missing_ok=True)

        Thread(target=copy_file, daemon=True).start()

    copied = pyqtSignal(str)

    def copy_done(self, error):
        self.save_as.setEnabled(True)
        if error:
            QMessageBox.warning(self, "另存失败", error)
        else:
            self.transfer_label.setText("副本已保存，原文件保留")

    def cancel_transfer(self):
        if self.active:
            self.active.set()
            self.abort.setEnabled(False)
            self.bar_download.setFormat("正在取消…")
            self.transfer_label.setText("正在取消，等待当前网络请求结束…")

    def display_transfer(self, token, value, message):
        if token is not self.active:
            return
        if value < 0:
            self.active = None
            self.abort.setEnabled(False)
            self.update_download()
            value = 100 if value == -1 else 0
            self.bar_download.setToolTip(message)
        elif token.is_set():
            return
        self.bar_download.setFormat(message)
        if message.startswith("已保存 · "):
            self.show_saved(Path(message.removeprefix("已保存 · ")))
            message = ""
        self.transfer_label.setText(message)
        self.bar_download.setValue(value)

    def download(self):
        if not self.download_button.isEnabled():
            return
        song = self.music_records.get(
            str(self.results_table.selectionModel().selectedRows()[0].row())
        )
        if not song or not song["download_url"]:
            return
        headers = dict(
            self.music_client.music_clients[song["source"]].default_download_headers
            or {}
        )
        self.active = token = Event()
        self.abort.setEnabled(True)
        self.update_download()
        self.bar_download.setToolTip("")
        self.display_transfer(token, 0, "正在连接…")

        def run():
            tmp = None
            code, msg = -2, "下载失败"
            try:
                with requests.get(
                    song["download_url"], headers=headers, stream=True, timeout=(8, 15)
                ) as resp:
                    resp.raise_for_status()
                    if resp.status_code != 200 or resp.headers.get(
                        "Content-Type", ""
                    ).startswith(("text/", "application/json")):
                        raise ValueError("返回内容无效")
                    total = (
                        int(resp.headers.get("Content-Length") or 0)
                        if not resp.headers.get("Content-Encoding")
                        else 0
                    )
                    folder = Path(song["work_dir"]).resolve()
                    folder.mkdir(parents=True, exist_ok=True)
                    name = sanitize_filename(song["song_name"] + "." + song["ext"])
                    dest = folder / name
                    size = last = 0
                    with NamedTemporaryFile(
                        dir=folder, suffix=".part", delete=False
                    ) as f:
                        tmp = Path(f.name)
                        for block in resp.iter_content(65536):
                            if token.is_set():
                                return
                            f.write(block)
                            size += len(block)
                            if monotonic() - last >= 0.15:
                                last = monotonic()
                                pct = min(99, int(100 * size / total)) if total else 0
                                self.transfer.emit(
                                    token,
                                    pct,
                                    (f"{pct}% · " if total else "")
                                    + f"已接收 {size / 1048576:.2f} MB",
                                )
                    if not size or total and size != total:
                        raise ValueError("文件不完整")
                    if token.is_set():
                        return
                    os.link(tmp, dest)
                    code, msg = -1, "已保存 · " + str(dest)
            except FileExistsError:
                msg = "已有同名文件，未覆盖"
            except requests.Timeout:
                msg = "连接或读取超时，请重试"
            except requests.HTTPError as e:
                msg = f"请求失败 HTTP {e.response.status_code}"
            except requests.RequestException:
                msg = "连接中断或读取超时，请重试"
            except (OSError, ValueError, KeyError, TypeError) as e:
                msg = "下载失败 · " + type(e).__name__
            finally:
                if tmp:
                    try:
                        tmp.unlink(missing_ok=True)
                    except OSError:
                        pass
                if token.is_set() and code != -1:
                    msg = "已取消下载"
                try:
                    self.transfer.emit(token, code, msg)
                except RuntimeError:
                    pass

        Thread(target=run, daemon=True).start()

    def tick(self):
        self.status.setText(f"搜索中 · 已用 {int(monotonic() - self.started)} 秒")

    def stop(self, msg="已取消搜索"):
        self.serial += 1
        self.clock.stop()
        self.meter.hide()
        self.busy = False
        self.update_download()
        self.button_keyword.setText("搜索")
        self.status.setText(msg)
        for ext in self.extensions:
            ext.stop()

    def search(self, resolve=False):
        if self.busy:
            return
        keyword = self.lineedit_keyword.text().strip()
        sources = [
            src for src, cb in zip(self.src_names, self.check_boxes) if cb.isChecked()
        ]
        if not keyword or not sources:
            self.status.setText("请勾选平台并输入关键词")
            return
        self.serial += 1
        job = self.serial
        try:
            operations = [
                ext.prepare(job, keyword, sources, resolve) for ext in self.extensions
            ]
        except ValueError as exc:
            self.stop(str(exc))
            return
        self.busy = True
        self.update_download()
        self.button_keyword.setText("取消")
        self.started = monotonic()
        self.meter.setRange(0, 0)
        self.meter.show()
        self.tick()
        self.clock.start(500)
        QTimer.singleShot(
            90000, lambda: self.stop("搜索超时") if self.serial == job else None
        )

        def run():
            try:
                client = musicdl.MusicClient(music_sources=sources)

                def search():
                    return [
                        item
                        for group in client.search(keyword=keyword).values()
                        for item in group
                    ]

                for operation in operations:
                    search = operation(client, search)
                rows = search()
            except Exception as exc:  # noqa: BLE001 - report provider failures to the UI thread
                self.done.emit(job, None, [], type(exc).__name__)
                return
            self.done.emit(job, client, rows, "")

        Thread(target=run, daemon=True).start()

    def set_record(self, i, record):
        self.music_records[str(i)] = record
        keys = ("singers", "song_name", "file_size", "duration", "album", "source")
        for j, val in enumerate([i + 1] + [record[k] for k in keys]):
            cell = QTableWidgetItem(str(val))
            cell.setToolTip(str(val))
            self.results_table.setItem(i, j, cell)

    def finish(self, job, client, rows, error):
        if job != self.serial:
            return
        if error or not rows:
            self.stop("搜索失败 · " + error if error else "没有找到结果，已保留原列表")
            return
        for ext in self.extensions:
            if ext.finish(client, rows):
                return
        self.music_client = client
        self.results_table.clearSelection()
        self.music_records.clear()
        self.results_table.setRowCount(len(rows))
        for i, record in enumerate(rows):
            self.set_record(i, record)
        self.stop(f"返回 {len(rows)} 条 · 用时 {monotonic() - self.started:.1f} 秒")


if __name__ == "__main__":
    app = QApplication(sys.argv)
    gui = MusicdlGUI()
    gui.show()
    sys.exit(app.exec())
