"""재생 상태가 바뀌는 순간에 겹쳐 온 요청·응답을 StreamerManager가 잃거나 상태에 갇히지 않는지 검증."""
from __future__ import annotations

import threading

import pytest

from app.streamer.process.manager.manager import StreamerManager
from app.streamer.process.manager.state.state_enum import E_STREAMER_MANAGER_STATE as STATE
from app.streamer.process.manager.state.state_machine import StreamerManagerStateMachine
from config.project_config import ProjectConfig
from protocol.inr_protocol_matcher.inr_pair_state import E_PROTOCOL_PAIR_STATE
from protocol.message.imdg.replay.close import CloseReq
from protocol.message.imdg.replay.pause import PauseReq
from protocol.message.imdg.replay.play import PlayReq
from protocol.message.imdg.replay.seek import SeekReq
from protocol.message.imdg.replay.stop import StopReq
from protocol.protocol_meta import E_PROTOCOL_ID, ProtocolMeta
from protocol.protocol_owner import ProtocolOwner

_SENSORS = ["AT128_ROOF_FRONT", "GNSS"]


def _play_error(sensor: str):
    return ProtocolMeta.instance().get_protocol_factory(E_PROTOCOL_ID.INR_PLAY_ERROR_NOTI)(
        ProtocolOwner.build("STREAMER", sensor), "receiver", "boom"
    )


@pytest.fixture
def sent(machine_and_manager, monkeypatch) -> list[tuple]:
    """Manager가 보낸 메시지를 (protocol_id, 내용)으로 모은다. 묶음 응답 등록은 실제와 같이 한다."""
    _, manager = machine_and_manager
    messages: list[tuple] = []

    def broadcast(protocol_id, receivers, *args, rep_protocol_id=None):
        if rep_protocol_id is not None:
            manager.inr_matcher_register_broadcast(rep_protocol_id.value, len(receivers))
        messages.append((protocol_id, receivers))

    monkeypatch.setattr(manager, "broadcast_message_req_inner_queue", broadcast)
    monkeypatch.setattr(
        manager, "send_message_rep_imdg",
        lambda protocol_id, receiver, response: messages.append((protocol_id, response.code)),
    )
    monkeypatch.setattr(
        manager, "send_message_noti_imdg", lambda protocol_id, receiver, *args: messages.append((protocol_id, args))
    )
    return messages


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


def test_play_error_stops_all_sensors_and_is_notified_once(machine_and_manager, sent):
    machine, manager = machine_and_manager
    for sensor in _SENSORS:
        manager.handle_play_error_noti(_play_error(sensor))
    machine.tick()
    machine.tick()
    # 센서가 멈추기 전에 알리거나 WAIT로 가면, 바로 온 재생을 정지 중인 모듈이 거절한다.
    assert sent == [(E_PROTOCOL_ID.INR_STOP_REQ, _SENSORS)]
    assert machine.current_id == STATE.PLAY

    manager.handle_stop_group_response(E_PROTOCOL_PAIR_STATE.COMPLEATE, [])
    machine.tick()
    machine.tick()
    assert sent[1:] == [(E_PROTOCOL_ID.PLAY_ERROR_NOTI, (_SENSORS[0], "boom"))]
    assert machine.current_id == STATE.WAIT


def test_play_error_before_all_sensors_are_ready_is_answered_by_play_response(machine_and_manager, sent):
    _, manager = machine_and_manager
    manager.inr_matcher_register_broadcast(E_PROTOCOL_ID.INR_PLAY_REP.value, len(_SENSORS))
    manager.handle_play_error_noti(_play_error(_SENSORS[0]))
    assert sent == [
        (E_PROTOCOL_ID.INR_STOP_REQ, _SENSORS),
        (E_PROTOCOL_ID.PLAY_REP, "INVALID_REQUEST"),
    ]


_PAUSE_OR_SEEK = pytest.mark.parametrize(
    ("state", "request_id", "request_type", "reply_id"),
    [
        (STATE.PAUSE, E_PROTOCOL_ID.PAUSE_REQ, PauseReq, E_PROTOCOL_ID.PAUSE_REP),
        (STATE.SEEK, E_PROTOCOL_ID.SEEK_REQ, SeekReq, E_PROTOCOL_ID.SEEK_REP),
    ],
)


@_PAUSE_OR_SEEK
def test_play_error_answers_pending_request(machine_and_manager, sent, state, request_id, request_type, reply_id):
    machine, manager = machine_and_manager
    machine.request(state, dto=_message(request_id, request_type))
    machine.tick()
    sent.clear()

    manager.handle_play_error_noti(_play_error(_SENSORS[0]))
    assert sent == [
        (E_PROTOCOL_ID.INR_STOP_REQ, _SENSORS),
        (reply_id, "INVALID_REQUEST"),
    ]
    manager.handle_stop_group_response(E_PROTOCOL_PAIR_STATE.COMPLEATE, [])
    for _ in range(3):
        machine.tick()
    assert machine.current_id == STATE.WAIT


def test_play_error_while_stopping_is_ignored(machine_and_manager, sent):
    machine, manager = machine_and_manager
    machine.request(STATE.STOP, dto=_message(E_PROTOCOL_ID.STOP_REQ, StopReq))
    manager.handle_play_error_noti(_play_error(_SENSORS[0]))
    assert sent == []


@_PAUSE_OR_SEEK
def test_request_reserved_before_play_error_does_not_reach_modules(
    machine_and_manager, sent, state, request_id, request_type, reply_id
):
    machine, manager = machine_and_manager
    machine.request(state, dto=_message(request_id, request_type))
    manager.handle_play_error_noti(_play_error(_SENSORS[0]))
    machine.tick()
    assert sent == [(E_PROTOCOL_ID.INR_STOP_REQ, _SENSORS), (reply_id, "INVALID_REQUEST")]


@_PAUSE_OR_SEEK
def test_request_left_by_previous_play_is_not_answered(
    machine_and_manager, sent, state, request_id, request_type, reply_id
):
    machine, manager = machine_and_manager
    machine.request(state, dto=_message(request_id, request_type))
    machine.tick()
    machine.request(STATE.STOP, dto=_message(E_PROTOCOL_ID.STOP_REQ, StopReq))
    machine.tick()
    manager.handle_stop_group_response(E_PROTOCOL_PAIR_STATE.COMPLEATE, [])
    machine.tick()

    manager.set_active_sensors(_SENSORS)
    machine.request(STATE.PLAY)
    machine.tick()
    sent.clear()
    manager.handle_play_error_noti(_play_error(_SENSORS[0]))
    assert sent == [(E_PROTOCOL_ID.INR_STOP_REQ, _SENSORS)]


def test_stop_during_error_stop_is_answered_once(machine_and_manager, sent):
    machine, manager = machine_and_manager
    manager.handle_play_error_noti(_play_error(_SENSORS[0]))
    machine.request(STATE.STOP, dto=_message(E_PROTOCOL_ID.STOP_REQ, StopReq))
    machine.tick()
    manager.handle_stop_group_response(E_PROTOCOL_PAIR_STATE.COMPLEATE, [])
    machine.tick()
    assert sent == [(E_PROTOCOL_ID.INR_STOP_REQ, _SENSORS), (E_PROTOCOL_ID.STOP_REP, "OK")]
    assert machine.current_id == STATE.WAIT


def test_stop_after_close_during_error_stop_is_answered(machine_and_manager, sent):
    machine, manager = machine_and_manager
    manager.handle_play_error_noti(_play_error(_SENSORS[0]))
    machine.request(STATE.CLOSE, dto=_message(E_PROTOCOL_ID.CLOSE_REQ, CloseReq))
    machine.tick()
    manager.handle_close_group_response(E_PROTOCOL_PAIR_STATE.COMPLEATE, [])
    machine.tick()
    sent.clear()

    machine.request(STATE.STOP, dto=_message(E_PROTOCOL_ID.STOP_REQ, StopReq))
    machine.tick()
    assert sent == [(E_PROTOCOL_ID.INR_STOP_REQ, _SENSORS)]


def test_rejected_seek_keeps_pause(machine_and_manager, sent):
    machine, manager = machine_and_manager
    machine.request(STATE.PAUSE, dto=_message(E_PROTOCOL_ID.PAUSE_REQ, PauseReq))
    machine.tick()
    sent.clear()

    seek = _message(E_PROTOCOL_ID.SEEK_REQ, SeekReq)
    assert isinstance(seek, SeekReq)
    seek.start_time = "20240101120004"
    manager.handle_seek_request(seek)
    machine.tick()
    assert sent == [(E_PROTOCOL_ID.SEEK_REP, "INVALID_REQUEST")]
    assert machine.current_id == STATE.PAUSE


def test_seek_failed_by_dead_sensor_accepts_requests_until_error_stops_all(machine_and_manager, sent):
    """송출이 멈춘 센서의 seek 실패 응답이 그 센서의 에러 알림보다 먼저 온 경우."""
    machine, manager = machine_and_manager
    manager.handle_seek_request(_message(E_PROTOCOL_ID.SEEK_REQ, SeekReq))
    machine.tick()
    manager.handle_seek_group_response(E_PROTOCOL_PAIR_STATE.ERROR, [])
    machine.tick()
    manager.handle_pause_request(_message(E_PROTOCOL_ID.PAUSE_REQ, PauseReq))
    machine.tick()
    assert sent == [
        (E_PROTOCOL_ID.INR_SEEK_REQ, _SENSORS),
        (E_PROTOCOL_ID.SEEK_REP, "INVALID_REQUEST"),
        (E_PROTOCOL_ID.INR_PAUSE_REQ, _SENSORS),
    ]
    sent.clear()

    manager.handle_play_error_noti(_play_error(_SENSORS[0]))
    manager.handle_stop_group_response(E_PROTOCOL_PAIR_STATE.COMPLEATE, [])
    for _ in range(3):
        machine.tick()
    assert (E_PROTOCOL_ID.INR_STOP_REQ, _SENSORS) in sent
    assert sent[-1] == (E_PROTOCOL_ID.PLAY_ERROR_NOTI, (_SENSORS[0], "boom"))
    assert machine.current_id == STATE.WAIT
