"""재생 중·일시정지·재생 끝에서 StreamerManager가 요청을 받거나 거절하는지 UDP 송출과 함께 검증."""
from __future__ import annotations

import json
import queue
import time
from contextlib import contextmanager
from typing import Iterator

import socketio

from tests.test_client._udp_helper import (
    UdpRateMonitor,
    get_first_sensor_stream_output,
    maybe_skip_if_not_localhost,
    udp_monitor,
)

_SERVER_URL = "http://localhost:9999"
_REPLY_TIMEOUT = 15
# conftest의 가짜 PCAP은 4초 동안 초당 패킷 10개다.
_PACKETS_PER_SECOND = 10
_PLAYBACK_SECONDS = 4


class _Client:
    def __init__(self, sio: socketio.Client, fake_pcaps, monitor: UdpRateMonitor) -> None:
        self._sio = sio
        self._pcaps = fake_pcaps
        self._replies: queue.Queue[dict] = queue.Queue()
        self.monitor = monitor
        sio.on("message", lambda data: self._replies.put(json.loads(data) if isinstance(data, str) else data))

    def request(self, protocol_id: str, reply_id: str, **payload) -> dict:
        self._sio.emit("message", json.dumps({
            "protocol_id": protocol_id, "message_direction": 0, "sender": "UI", "receiver": "REST_SERVER", **payload,
        }))
        reply = self._replies.get(timeout=_REPLY_TIMEOUT)
        assert reply["protocol_id"] == reply_id, reply
        return reply

    def play(self) -> dict:
        # Downloader는 목록 요청 뒤에만 재생 요청을 받으므로 매번 목록부터 요청한다.
        target = {"vehicle_id": self._pcaps.vehicle_id, "sensor_id_list": self._pcaps.sensor_id_list}
        listed = self.request(
            "PD_100", "PD_101", **target, start_time=self._pcaps.start_time, end_time=self._pcaps.end_time
        )
        section = listed["section_list"][0]
        return self.request(
            "PD_200", "PD_201", **target,
            section_id=section["sectionId"], start_time=section["startTime"], end_time=section["endTime"],
        )

    def pause(self) -> dict:
        return self.request("PD_400", "PD_401")

    def seek_to_start(self) -> dict:
        return self.request("PD_500", "PD_501", start_time=self._pcaps.start_time)


@contextmanager
def _client(fake_pcaps) -> Iterator[_Client]:
    ip, port, _ = get_first_sensor_stream_output(fake_pcaps)
    maybe_skip_if_not_localhost(ip)
    sio = socketio.Client()
    with udp_monitor(ip, port) as monitor:
        client = _Client(sio, fake_pcaps, monitor)
        sio.connect(_SERVER_URL, wait_timeout=10)
        try:
            yield client
        finally:
            sio.disconnect()


def test_seek_during_play_and_pause(fake_pcaps):
    with _client(fake_pcaps) as client:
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


def test_play_again_after_playback_ends(fake_pcaps):
    with _client(fake_pcaps) as client:
        assert client.play()["code"] == "OK"
        time.sleep(_PLAYBACK_SECONDS + 1)
        assert client.pause()["code"] == "INVALID_REQUEST"

        assert client.play()["code"] == "OK"
        assert client.monitor.count_in_window(2) > 0


def test_play_during_playback_is_rejected(fake_pcaps):
    with _client(fake_pcaps) as client:
        client.monitor.reset_count()
        assert client.play()["code"] == "OK"
        time.sleep(1)
        assert client.play()["code"] == "INVALID_REQUEST"

        # 거절된 재생이 송출을 시작했다면 한 번 분량보다 많이 온다.
        time.sleep(_PLAYBACK_SECONDS)
        assert client.monitor.get_count() == _PLAYBACK_SECONDS * _PACKETS_PER_SECOND
