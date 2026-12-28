"""재생 전이나 내려받는 중에 보낸 정지·종료가 듣고, 그 뒤에 다시 재생할 수 있는지 검증."""
from __future__ import annotations

import os
import shutil
import threading
import time
from contextlib import contextmanager
from pathlib import Path
from typing import Iterator

import pytest

from tests.test_client._replay_client import ReplayClient, replay_client

_STOP_OR_CLOSE = [("PD_600", "PD_601"), ("PD_300", "PD_301")]
_BLOCKED_FILE = "GNSS_20240101120002.pcap"
_NEXT_FILE = "GNSS_20240101120003.pcap"


@contextmanager
def _download_blocked(source: Path) -> Iterator[threading.Event]:
    """원본 파일을 named pipe로 바꿔, 읽기 시작한 내려받기를 블록이 끝날 때까지 붙잡는다.

    넘겨준 이벤트는 내려받기가 이 파일에서 멈추면 켜진다.
    """
    backup = source.with_suffix(".bak")
    source.rename(backup)
    os.mkfifo(source)
    reached, release = threading.Event(), threading.Event()

    def hold() -> None:
        with source.open("wb") as pipe:  # Downloader가 읽으려고 열 때까지 기다린다
            reached.set()
            release.wait()
            pipe.write(backup.read_bytes())

    holder = threading.Thread(target=hold, daemon=True)
    holder.start()
    try:
        yield reached
    finally:
        release.set()
        if reached.is_set():
            holder.join()
        source.unlink()
        backup.rename(source)


def _cancel_download(client: ReplayClient, pcaps, request_id: str, reply_id: str) -> None:
    cache = pcaps.cache_root / pcaps.cache_prefix / pcaps.vehicle_id
    shutil.rmtree(cache, ignore_errors=True)
    source = next((pcaps.raw_root / pcaps.raw_prefix / pcaps.vehicle_id).rglob(_BLOCKED_FILE))
    with _download_blocked(source) as reached:
        client.send_play()
        assert reached.wait(timeout=10)
        client.monitor.reset_count()
        client.send(request_id)
        # 정지가 센서 모듈까지 닿은 뒤에 붙잡은 파일을 놓아준다. 프로세스를 여러 번 거쳐 1초를 넘기도 한다.
        time.sleep(4)
    cancelled = client.receive("PD_201")
    assert (cancelled["code"], cancelled["reason"]) == ("INVALID_REQUEST", "cancelled by stop or close")
    assert client.receive(reply_id)["code"] == "OK"

    assert client.monitor.count_in_window(3) == 0
    assert not list(cache.rglob(_NEXT_FILE))


@pytest.mark.parametrize(("request_id", "reply_id"), _STOP_OR_CLOSE)
def test_download_is_cancelled(fake_pcaps, request_id, reply_id):
    with replay_client(fake_pcaps) as client:
        _cancel_download(client, fake_pcaps, request_id, reply_id)

        assert client.play()["code"] == "OK"
        assert client.monitor.count_in_window(1) > 0
        assert client.request(request_id, reply_id)["code"] == "OK"

        # 재생한 적이 있으면 Streamer가 정지할 센서를 알고 있어 첫 재생과 다른 길을 탄다.
        _cancel_download(client, fake_pcaps, request_id, reply_id)


@pytest.mark.parametrize(("request_id", "reply_id"), _STOP_OR_CLOSE)
def test_request_before_first_play_is_answered(fake_pcaps, request_id, reply_id):
    with replay_client(fake_pcaps) as client:
        assert client.request(request_id, reply_id)["code"] == "OK"
        assert client.play()["code"] == "OK"
        assert client.monitor.count_in_window(1) > 0


def test_play_sent_without_waiting_for_stop_reply(fake_pcaps):
    with replay_client(fake_pcaps) as client:
        assert client.play()["code"] == "OK"
        next_section = client.list_first_section()

        client.send("PD_600")
        client.send_play_section(next_section)
        assert client.receive("PD_601")["code"] == "OK"
        assert client.receive("PD_201")["code"] == "OK"
        assert client.monitor.count_in_window(1) > 0
