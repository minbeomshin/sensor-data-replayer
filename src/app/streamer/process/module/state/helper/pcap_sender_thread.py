from __future__ import annotations

import socket
import threading
import time
from typing import Callable, Optional

from python_library.thread.thread import abThread

from pcaps.pool import PcapPool

ErrorCallback = Callable[[Exception], None]


class PcapSenderThread(abThread):
    """PcapPool에서 패킷 꺼내 time.offset_time 만큼 sleep 후 UDP 송출 consumer thread.

    pause_event 세팅 시 송출 일시정지 (Pool은 그대로 둠 — reader 계속 채울 수 있음).
    """

    def __init__(
        self,
        pool: PcapPool,
        target_ip: str,
        target_port: int,
        on_error: Optional[ErrorCallback] = None,
    ) -> None:
        super().__init__()
        self._pool = pool
        self._target_ip = target_ip
        self._target_port = target_port
        self._on_error = on_error
        self._socket: Optional[socket.socket] = None
        self._pause_event = threading.Event()
        self._idle_event = threading.Event()
        self._discard_count = 0

    def pause(self) -> None:
        """송출 일시정지 — pop_front 직전에 대기. reader는 영향 없음."""
        self._pause_event.set()

    def resume(self) -> None:
        self._pause_event.clear()

    def is_pause(self) -> bool:
        return self._pause_event.is_set()

    def discard_popped(self) -> None:
        """꺼냈지만 아직 보내지 않은 패킷을 버린다. pool을 비운 뒤 새 패킷을 넣기 전에 부른다."""
        self._discard_count += 1

    def is_idle(self) -> bool:
        """꺼낸 패킷을 모두 보냈고 pool이 비어 기다리는 중이다."""
        return self._idle_event.is_set()

    def action(self) -> None:
        try:
            self._send_loop()
        except Exception as exc:
            if self._on_error is not None:
                self._on_error(exc)
            raise
        finally:
            self._close_socket()

    def _send_loop(self) -> None:
        self._socket = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)

        while not self.is_stop():
            # pause 중이면 짧게 sleep 후 재확인
            if self.is_pause():
                time.sleep(0.01)
                continue

            # 꺼내기 전에 지워야, pool이 빈 것을 본 쪽이 아직 보내지 않은 패킷을 놓치지 않는다.
            self._idle_event.clear()
            discard_count = self._discard_count
            packet = self._pool.pop_front()
            if packet is None:
                self._idle_event.set()
                time.sleep(0.01)
                continue

            offset = packet.time.offset_time
            if offset > 0:
                time.sleep(offset)

            # 쉬는 동안 일시정지되면 꺼내 둔 패킷은 재개할 때 보낸다.
            while self.is_pause() and not self.is_stop():
                time.sleep(0.01)
            if self.is_stop():
                return
            if discard_count != self._discard_count:
                continue

            payload = packet.body.payload
            if payload:
                self._socket.sendto(payload, (self._target_ip, self._target_port))

    def _close_socket(self) -> None:
        if self._socket is not None:
            try:
                self._socket.close()
            except Exception:
                pass
            self._socket = None
