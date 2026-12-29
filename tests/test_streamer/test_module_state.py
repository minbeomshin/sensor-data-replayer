"""센서 모듈이 seek 중에 온 정지를 잃지 않는지, 송출 실패를 정상 종료가 아닌 에러로 알리는지 검증."""
from __future__ import annotations

import threading
import time
from types import SimpleNamespace
from typing import Any

import pytest

from app.streamer.process.module.module import StreamerModule
from app.streamer.process.module.state.helper.pcap_player import PcapPlayer
from app.streamer.process.module.state.state_enum import E_STREAMER_MODULE_STATE as STATE
from app.streamer.process.module.state.state_machine import StreamerModuleStateMachine
from protocol.protocol_meta import E_PROTOCOL_ID, ProtocolMeta


def _message(protocol_id, *args):
    return ProtocolMeta.instance().get_protocol_factory(protocol_id)("sender", "receiver", *args)


def test_stop_arriving_during_seek_is_not_lost(monkeypatch):
    module = StreamerModule("STREAMER", "GNSS")
    replies = []
    monkeypatch.setattr(
        module, "send_message_rep_inner_queue", lambda protocol_id, *args, **kwargs: replies.append(protocol_id)
    )
    machine = StreamerModuleStateMachine(module)
    module.set_state_machine(machine)
    listener = threading.Thread(
        target=module.handle_stop_request, args=(_message(E_PROTOCOL_ID.INR_STOP_REQ),)
    )

    def seek_while_stop_arrives(start_time: str) -> None:
        listener.start()
        listener.join(timeout=0.1)

    monkeypatch.setattr(module, "seek_player", seek_while_stop_arrives)
    machine.request(STATE.SEEK, dto=_message(E_PROTOCOL_ID.INR_SEEK_REQ, "20240101120000"))
    machine.tick()
    listener.join()
    machine.tick()
    assert replies == [E_PROTOCOL_ID.INR_SEEK_REP, E_PROTOCOL_ID.INR_STOP_REP]


@pytest.mark.filterwarnings("ignore::pytest.PytestUnhandledThreadExceptionWarning")
def test_send_failure_is_notified_as_error(monkeypatch):
    module = StreamerModule("STREAMER", "GNSS")
    notis = []
    monkeypatch.setattr(
        module, "send_message_noti_inner_queue", lambda protocol_id, receiver, *args: notis.append((protocol_id, args))
    )
    reader = SimpleNamespace(
        start=lambda: None, stop=lambda: None, join=lambda: None, get_error=lambda: None, is_finished=lambda: False
    )
    monkeypatch.setattr(PcapPlayer, "_make_reader", lambda *args: reader)
    # 0~65535를 벗어난 포트라 sendto가 실패한다.
    player = PcapPlayer("", "", "", "", "", "", "127.0.0.1", 70000, buffer_size=10)
    packet: Any = SimpleNamespace(time=SimpleNamespace(offset_time=0), body=SimpleNamespace(payload=b"x"))
    player.pool.append(packet)
    module.set_player(player)
    player.start()
    deadline = time.monotonic() + 2
    while not player.is_ended and time.monotonic() < deadline:
        time.sleep(0.005)

    module.notify_play_end()
    module.notify_play_end()
    assert notis == [(E_PROTOCOL_ID.INR_PLAY_ERROR_NOTI, (str(player.error),))]
    module.close_player()
