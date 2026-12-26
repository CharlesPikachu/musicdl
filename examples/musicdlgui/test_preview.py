import unittest
from unittest.mock import Mock, patch

from musicdl.modules.sources import netease
from netease_preview import preview


class SelectionTest(unittest.TestCase):
    def setUp(self):
        self.src = netease.NeteaseMusicClient()
        self.src.post = Mock()
        self.songs = [{"id": i, "name": "same", "ar": [], "al": {}} for i in range(20)]

    def test_metadata_only(self):
        self.src.post.return_value.json.return_value = {
            "code": 200,
            "result": {"songs": self.songs},
        }
        self.assertEqual(
            [x["preview_id"] for x in preview(self.src, "same")], list(range(20))
        )

    def test_same_name_and_missing_id(self):
        for song_id in (17, 99):
            rule = {"selected_song_id": song_id}
            page = self.src._constructsearchurls("same", rule)[0]
            self.assertNotIn("selected_song_id", page["data"])
            self.assertEqual(rule, {"selected_song_id": song_id})
            with (
                patch.object(
                    netease, "resp2json", return_value={"result": {"songs": self.songs}}
                ),
                patch.object(self.src, "_parsewiththirdpartapis") as parser,
                patch.object(self.src, "_parsewithofficialapiv1"),
            ):
                self.src._search("same", page, {}, [], Mock())
                self.assertEqual(
                    [c.kwargs["search_result"]["id"] for c in parser.call_args_list],
                    [17] if song_id == 17 else [],
                )
