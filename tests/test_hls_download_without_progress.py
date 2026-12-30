from musicdl.modules.utils.hls import DownloadReport, HLSDownloader, SegmentSpec


def test_download_works_when_progress_is_none(monkeypatch, tmp_path):
    """HLSDownloader.download() declares progress=None, so that default must work."""
    downloader = HLSDownloader(output_dir=str(tmp_path / "out"))
    playlist = object()
    segments = [
        SegmentSpec(
            index=0,
            uri="https://example.test/seg0.ts",
            byterange=None,
            key=None,
            init_map=None,
            media_sequence=0,
        )
    ]
    final_path = tmp_path / "song.bin"

    monkeypatch.setattr(downloader, "loadm3u8", lambda url: playlist)
    monkeypatch.setattr(
        downloader, "resolvemediaplaylist", lambda p, u, q: (p, None)
    )
    monkeypatch.setattr(downloader, "buildsegmentplan", lambda p: segments)
    monkeypatch.setattr(downloader, "downloadsegmentpayload", lambda spec: b"payload")
    monkeypatch.setattr(
        downloader, "guesssourceextension", lambda segments, variant: ".bin"
    )
    monkeypatch.setattr(
        downloader, "guesstargetextension", lambda segments, variant, fmt: ".bin"
    )
    monkeypatch.setattr(
        downloader, "builddestinationpath", lambda requested, merged, ext: str(final_path)
    )
    monkeypatch.setattr(
        downloader,
        "finalizeoutput",
        lambda **kwargs: (str(final_path), False, ".bin"),
    )

    report = downloader.download(
        "https://example.test/media.m3u8",
        output_path=str(final_path),
        progress=None,
    )

    assert isinstance(report, DownloadReport)
    assert report.segment_count == 1
