"""seek를 처리하는 사이 온 정지를 센서 모듈이 잃지 않는지 검증. 잃으면 송출이 계속되고 응답도 가지 않는다."""
from __future__ import annotations

import threading

from app.streamer.process.module.module import StreamerModule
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
