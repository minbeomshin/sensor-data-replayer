"""재생 중·일시정지·재생 끝에서 StreamerManager가 요청을 받거나 거절하는지 UDP 송출과 함께 검증."""
from __future__ import annotations

import time

from tests.test_client._replay_client import replay_client

# conftest의 가짜 PCAP은 4초 동안 초당 패킷 10개다.
_PACKETS_PER_SECOND = 10
_PLAYBACK_SECONDS = 4


def test_seek_during_play_and_pause(fake_pcaps):
    with replay_client(fake_pcaps) as client:
        assert client.play()["code"] == "OK"

        time.sleep(2)
        assert client.seek_to_start()["code"] == "OK"
        # 처음으로 돌아갔으므로 seek 전 남은 분량(2초)보다 오래 송출된다.
        assert client.monitor.count_in_window(3) > 2 * _PACKETS_PER_SECOND

        assert client.pause()["code"] == "OK"
        assert client.monitor.count_in_window(1) == 0

        assert client.seek_to_start()["code"] == "OK"
        assert client.monitor.count_in_window(2) > 0
        assert client.pause()["code"] == "OK"


def test_rejected_seek_keeps_playback(fake_pcaps):
    with replay_client(fake_pcaps) as client:
        client.monitor.reset_count()
        assert client.play()["code"] == "OK"

        for start_time, reason in (
            (fake_pcaps.end_time, "time not in playing section"),
            ("20240101115959", "time not in playing section"),
            ("2024010112000", "invalid time"),
            (None, "invalid time"),
        ):
            reply = client.seek(start_time)
            assert reply["code"] == "INVALID_REQUEST"
            assert reply["reason"].startswith(reason)

        # 거절된 seek가 재생을 끊거나 되돌렸다면 한 번 분량과 달라진다.
        time.sleep(_PLAYBACK_SECONDS + 1)
        assert client.monitor.get_count() == _PLAYBACK_SECONDS * _PACKETS_PER_SECOND


def test_play_again_after_playback_ends(fake_pcaps):
    with replay_client(fake_pcaps) as client:
        assert client.play()["code"] == "OK"
        time.sleep(_PLAYBACK_SECONDS + 1)
        assert client.pause()["code"] == "INVALID_REQUEST"

        assert client.play()["code"] == "OK"
        assert client.monitor.count_in_window(2) > 0


def test_play_during_playback_is_rejected(fake_pcaps):
    with replay_client(fake_pcaps) as client:
        client.monitor.reset_count()
        assert client.play()["code"] == "OK"
        time.sleep(1)
        assert client.play()["code"] == "INVALID_REQUEST"

        # 거절된 재생이 송출을 시작했다면 한 번 분량보다 많이 온다.
        time.sleep(_PLAYBACK_SECONDS)
        assert client.monitor.get_count() == _PLAYBACK_SECONDS * _PACKETS_PER_SECOND
