"""일시정지 중 seek하면 이전 위치에서 꺼내 둔 패킷을 보내지 않는지 검증."""
from __future__ import annotations

import socket
import time
from types import SimpleNamespace

from app.streamer.process.module.state.helper.pcap_player import PcapPlayer


class _FakeReader:
    def __init__(self, pool, packet) -> None:
        self._pool = pool
        self._packet = packet

    def start(self) -> None:
        self._pool.append(self._packet)

    def stop(self) -> None:
        pass

    def join(self) -> None:
        pass


def _packet(payload: bytes, offset: float):
    return SimpleNamespace(time=SimpleNamespace(offset_time=offset), body=SimpleNamespace(payload=payload))


def test_seek_while_paused_drops_popped_packet(monkeypatch):
    packets = {"old": _packet(b"old", 0.3), "new": _packet(b"new", 0)}
    monkeypatch.setattr(
        PcapPlayer, "_make_reader", lambda self, start_time, end_time: _FakeReader(self._pool, packets[start_time])
    )
    with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as receiver:
        receiver.bind(("127.0.0.1", 0))
        receiver.settimeout(2)
        player = PcapPlayer("", "", "", "", "old", "", "127.0.0.1", receiver.getsockname()[1], buffer_size=10)
        player.start()
        try:
            deadline = time.monotonic() + 2
            while not player.pool.is_empty and time.monotonic() < deadline:
                time.sleep(0.005)
            player.pause()
            time.sleep(0.4)

            player.seek("new")
            assert receiver.recv(64) == b"new"
        finally:
            player.stop()
