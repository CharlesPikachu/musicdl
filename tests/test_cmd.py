import importlib.util
import sys
from pathlib import Path

CMD_PY = Path(__file__).resolve().parents[1] / "musicdl" / "modules" / "utils" / "cmd.py"
spec = importlib.util.spec_from_file_location("musicdl_cmd_utils", CMD_PY)
cmd_utils = importlib.util.module_from_spec(spec)
sys.modules[spec.name] = cmd_utils
spec.loader.exec_module(cmd_utils)


def test_nm3u8dlre_build_creates_nested_parent_dirs(tmp_path):
    download_path = tmp_path / "nested" / "album" / "track.mp4"
    log_path = tmp_path / "nested" / "album" / "download.log"
    command = cmd_utils.NM3U8DLREDownloadCommand().build(
        "https://example.test/stream.m3u8", download_path, log_path
    )
    assert download_path.parent.is_dir()
    assert str(download_path.parent) in command
