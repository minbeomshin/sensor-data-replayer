"""UI처럼 요청을 보내고 응답을 순서대로 받으며, 첫 센서의 UDP 송출을 함께 세는 클라이언트."""
from __future__ import annotations

import json
import queue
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


class ReplayClient:
    def __init__(self, sio: socketio.Client, fake_pcaps, monitor: UdpRateMonitor) -> None:
        self._sio = sio
        self._pcaps = fake_pcaps
        self._replies: queue.Queue[dict] = queue.Queue()
        self.monitor = monitor
        sio.on("message", lambda data: self._replies.put(json.loads(data) if isinstance(data, str) else data))

    def request(self, protocol_id: str, reply_id: str, **payload) -> dict:
        self.send(protocol_id, **payload)
        return self.receive(reply_id)

    def send(self, protocol_id: str, **payload) -> None:
        self._sio.emit("message", json.dumps({
            "protocol_id": protocol_id, "message_direction": 0, "sender": "UI", "receiver": "REST_SERVER", **payload,
        }))

    def receive(self, reply_id: str) -> dict:
        reply = self.receive_any(_REPLY_TIMEOUT)
        assert reply["protocol_id"] == reply_id, reply
        return reply

    def receive_any(self, timeout: float) -> dict:
        return self._replies.get(timeout=timeout)

    def play(self) -> dict:
        self.send_play()
        return self.receive("PD_201")

    def send_play(self) -> None:
        # Downloader는 목록 요청 뒤에만 재생 요청을 받으므로 매번 목록부터 요청한다.
        self.send_play_section(self.list_first_section())

    def list_first_section(self) -> dict:
        target = {"vehicle_id": self._pcaps.vehicle_id, "sensor_id_list": self._pcaps.sensor_id_list}
        listed = self.request(
            "PD_100", "PD_101", **target, start_time=self._pcaps.start_time, end_time=self._pcaps.end_time
        )
        return listed["section_list"][0]

    def send_play_section(self, section: dict) -> None:
        target = {"vehicle_id": self._pcaps.vehicle_id, "sensor_id_list": self._pcaps.sensor_id_list}
        self.send(
            "PD_200", **target,
            section_id=section["sectionId"], start_time=section["startTime"], end_time=section["endTime"],
        )

    def pause(self) -> dict:
        return self.request("PD_400", "PD_401")

    def seek_to_start(self) -> dict:
        return self.seek(self._pcaps.start_time)

    def seek(self, start_time: object) -> dict:
        return self.request("PD_500", "PD_501", start_time=start_time)


@contextmanager
def replay_client(fake_pcaps) -> Iterator[ReplayClient]:
    ip, port, _ = get_first_sensor_stream_output(fake_pcaps)
    maybe_skip_if_not_localhost(ip)
    sio = socketio.Client()
    with udp_monitor(ip, port) as monitor:
        client = ReplayClient(sio, fake_pcaps, monitor)
        sio.connect(_SERVER_URL, wait_timeout=10)
        try:
            yield client
        finally:
            sio.disconnect()
