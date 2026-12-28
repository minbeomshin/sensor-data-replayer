"""재생 상태가 바뀌는 순간에 겹쳐 온 요청·응답을 StreamerManager가 잃거나 상태에 갇히지 않는지 검증."""
from __future__ import annotations

import threading

import pytest

from app.streamer.process.manager.manager import StreamerManager
from app.streamer.process.manager.state.state_enum import E_STREAMER_MANAGER_STATE as STATE
from app.streamer.process.manager.state.state_machine import StreamerManagerStateMachine
from config.project_config import ProjectConfig
from protocol.inr_protocol_matcher.inr_pair_state import E_PROTOCOL_PAIR_STATE
from protocol.message.imdg.replay.pause import PauseReq
from protocol.message.imdg.replay.play import PlayReq
from protocol.message.imdg.replay.seek import SeekReq
from protocol.message.imdg.replay.stop import StopReq
from protocol.protocol_meta import E_PROTOCOL_ID, ProtocolMeta
from protocol.protocol_owner import ProtocolOwner

_SENSORS = ["AT128_ROOF_FRONT", "GNSS"]


@pytest.fixture
def machine_and_manager(monkeypatch):
    ProjectConfig.set_config("conf/application.test.conf")
    manager = StreamerManager("STREAMER", "STREAMER_MANAGER")
    monkeypatch.setattr(manager, "broadcast_message_req_inner_queue", lambda *args, **kwargs: None)
    monkeypatch.setattr(manager, "send_message_rep_imdg", lambda *args, **kwargs: None)
    machine = StreamerManagerStateMachine(manager)
    manager.set_state_machine(machine)
    machine.request(STATE.PLAY, dto=_message(E_PROTOCOL_ID.PLAY_REQ, PlayReq))
    machine.tick()
    assert machine.current_id == STATE.PLAY
    return machine, manager


def _message(protocol_id, message_type):
    args = {
        PlayReq: (0, "vehicle", _SENSORS, "20240101120000", "20240101120004"),
        SeekReq: ("20240101120000",),
    }.get(message_type, ())
    message = ProtocolMeta.instance().get_protocol_factory(protocol_id)("sender", "receiver", *args)
    assert isinstance(message, message_type)
    return message


def test_stop_arriving_as_playback_ends_is_not_lost(machine_and_manager, monkeypatch):
    machine, manager = machine_and_manager
    listener = threading.Thread(
        target=machine.request, args=(STATE.STOP,), kwargs={"dto": _message(E_PROTOCOL_ID.STOP_REQ, StopReq)}
    )

    def ended_while_stop_arrives() -> bool:
        listener.start()
        listener.join(timeout=0.1)
        return True

    monkeypatch.setattr(manager, "is_playback_ended", ended_while_stop_arrives)
    machine.tick()
    listener.join()
    machine.tick()
    assert machine.current_id == STATE.STOP


def test_stop_arriving_before_seek_response_is_not_lost(machine_and_manager):
    machine, manager = machine_and_manager
    machine.request(STATE.SEEK, dto=_message(E_PROTOCOL_ID.SEEK_REQ, SeekReq))
    machine.tick()

    machine.request(STATE.STOP, dto=_message(E_PROTOCOL_ID.STOP_REQ, StopReq))
    manager.handle_seek_group_response(E_PROTOCOL_PAIR_STATE.COMPLEATE, [])
    machine.tick()
    assert machine.current_id == STATE.STOP


def test_play_failure_after_pause_returns_to_wait(machine_and_manager):
    machine, manager = machine_and_manager
    machine.request(STATE.PAUSE, dto=_message(E_PROTOCOL_ID.PAUSE_REQ, PauseReq))
    machine.tick()

    manager.handle_play_group_response(E_PROTOCOL_PAIR_STATE.ERROR, [])
    machine.tick()
    machine.tick()
    assert machine.current_id == STATE.WAIT


def test_playback_ending_while_paused_returns_to_wait(machine_and_manager):
    machine, manager = machine_and_manager
    machine.request(STATE.PAUSE, dto=_message(E_PROTOCOL_ID.PAUSE_REQ, PauseReq))
    machine.tick()

    for sensor in _SENSORS:
        manager.handle_play_end_noti(
            ProtocolMeta.instance().get_protocol_factory(E_PROTOCOL_ID.INR_PLAY_END_NOTI)(
                ProtocolOwner.build("STREAMER", sensor), "receiver"
            )
        )
    machine.tick()
    machine.tick()
    assert machine.current_id == STATE.WAIT
