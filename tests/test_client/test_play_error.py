"""재생 도중 난 읽기 에러가 클라이언트에 한 번 도착하고, 정상 종료에서는 오지 않으며, 그 뒤 다시 재생되는지 검증."""
from __future__ import annotations

import queue
import time
from pathlib import Path

import pytest

from tests.test_client._replay_client import ReplayClient, replay_client

_PLAYBACK_SECONDS = 4
_FAILED_SENSOR = "GNSS"
# 재생 응답은 2초 분량을 읽으면 나가므로(READER_BUFFERING_TIME) 마지막 1초가 깨지면 응답 뒤에 실패한다.
_BROKEN = "20240101120003"


@pytest.fixture
def broken_source(fake_pcaps):
    """목록을 받은 뒤 한 센서의 원본을 깨뜨리는 함수를 주고, 끝나면 되돌린다. 앞 테스트가 남긴 캐시도 지운다."""
    def find(root: Path, prefix: str) -> list[Path]:
        return list((root / prefix / fake_pcaps.vehicle_id).rglob(f"{_FAILED_SENSOR}_{_BROKEN}.pcap"))

    [source] = find(fake_pcaps.raw_root, fake_pcaps.raw_prefix)
    original = source.read_bytes()

    def break_source(content: bytes | None) -> None:
        for cached in find(fake_pcaps.cache_root, fake_pcaps.cache_prefix):
            cached.unlink()
        if content is None:
            source.unlink()
        else:
            source.write_bytes(content)

    yield break_source
    source.write_bytes(original)


def _assert_no_more_messages(client: ReplayClient, seconds: float) -> None:
    with pytest.raises(queue.Empty):
        client.receive_any(seconds)


@pytest.mark.parametrize("content", [None, b"\xff" * 200], ids=["missing", "corrupted"])
def test_read_failure_during_play_is_notified_once(fake_pcaps, broken_source, content):
    with replay_client(fake_pcaps) as client:
        section = client.list_first_section()
        broken_source(content)
        client.send_play_section(section)
        assert client.receive("PD_201")["code"] == "OK"

        # 깨진 구간에 닿기 전에 seek하면 이어서 재생하고, 다시 닿으면 알린다.
        time.sleep(1)
        assert client.seek_to_start()["code"] == "OK"

        error = client.receive("PD_203")
        assert error["sensor_id"] == _FAILED_SENSOR
        assert f"{_FAILED_SENSOR}_{_BROKEN}.pcap" in error["reason"]
        assert str(fake_pcaps.cache_root) not in error["reason"]
        # 송출을 세는 센서는 멀쩡한 쪽이다. 1초 분량이 남았어도 알림을 받을 때는 이미 멈춰 있다.
        assert client.monitor.count_in_window(1) == 0
        _assert_no_more_messages(client, 1)
        assert client.pause()["code"] == "INVALID_REQUEST"

        assert client.play()["code"] == "OK"
        assert client.monitor.count_in_window(1) > 0


def test_normal_end_is_not_notified_as_error(fake_pcaps):
    with replay_client(fake_pcaps) as client:
        assert client.play()["code"] == "OK"
        _assert_no_more_messages(client, _PLAYBACK_SECONDS + 2)
