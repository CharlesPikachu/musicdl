"""Metadata-only preview for the optional Qt 6 desktop example."""

from PyQt6.QtWidgets import QPushButton

SOURCE = "NeteaseMusicClient"


def preview(source, keyword):
    query = source._constructsearchurls(keyword, rule={})[0]
    response = source.post(
        query["url"], data=dict(query["data"], limit=20), timeout=(4, 8)
    )
    response.raise_for_status()
    data = response.json()
    if data.get("code") != 200:
        raise ValueError("Search failed")
    rows = []
    for song in data["result"].get("songs", []):
        minutes, seconds = divmod((song.get("dt") or 0) // 1000, 60)
        rows.append(
            {
                "preview_id": song["id"],
                "singers": " / ".join(a["name"] for a in song["ar"]),
                "song_name": song["name"],
                "file_size": "—",
                "duration": f"{minutes}:{seconds:02}",
                "album": (song.get("al") or {}).get("name", ""),
                "source": SOURCE,
            }
        )
    return rows


def resolve(client, keyword, song_id):
    source = client.music_clients[SOURCE]
    if not getattr(source, "supports_selected_song_id", False):
        raise RuntimeError("Install musicdl from this checkout")
    source.search_size_per_source = source.search_size_per_page = 20
    client.search_rules[SOURCE] = {"selected_song_id": song_id}
    return client.search(keyword=keyword).get(SOURCE, [])


class Preview:
    def __init__(self, window):
        self.window = window
        self.ids = []
        self.keyword = None
        self.button = QPushButton("解析选中歌曲")
        self.button.clicked.connect(lambda: window.search(True))
        window.grid.addWidget(self.button, 10, 6)
        for box in window.check_boxes:
            box.toggled.connect(self.visibility)
        self.visibility()

    def visibility(self):
        self.button.setVisible(
            [
                src
                for src, cb in zip(self.window.src_names, self.window.check_boxes)
                if cb.isChecked()
            ]
            == [SOURCE]
        )

    def prepare(self, job, keyword, sources, selected):
        self.query = keyword
        self.single = sources == [SOURCE]
        self.row = None
        if not self.single:
            return lambda client, search: search
        if selected:
            chosen = self.window.results_table.selectionModel().selectedRows()
            if self.keyword != keyword or not chosen or not self.ids:
                raise ValueError("请先搜索并选中一首歌曲")
            self.row = chosen[0].row()
            song_id = self.ids[self.row]

            def operation(client, search):
                return lambda: resolve(client, keyword, song_id)
        else:

            def operation(client, search):
                return lambda: preview(client.music_clients[SOURCE], keyword)

        self.button.setEnabled(False)
        return operation

    def stop(self):
        self.button.setEnabled(True)

    def finish(self, client, rows):
        if self.row is None:
            self.ids = [r["preview_id"] for r in rows] if self.single else []
            self.keyword = self.query
            return False
        if (
            len(rows) != 1
            or (rows[0].raw_data.get("search") or {}).get("id") != self.ids[self.row]
        ):
            self.window.stop("曲目已变化，请重新搜索")
            return True
        self.window.music_client = client
        self.window.set_record(self.row, rows[0])
        self.window.stop(f"已更新第 {self.row + 1} 行")
        return True


def install(window):
    return Preview(window)
