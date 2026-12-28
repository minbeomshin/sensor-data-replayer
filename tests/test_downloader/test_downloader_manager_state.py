"""DownloaderManager가 다른 일을 처리하는 순간에 온 정지·종료를 잃지 않고, 받아 둔 목록을 지키는지 검증."""
from __future__ import annotations

import pytest

from app.downloader.process.manager.manager import DownloaderManager
from app.downloader.process.manager.state.state_enum import E_DOWNLOADER_MANAGER_STATE as STATE
from app.downloader.process.manager.state.state_machine import DownloaderManagerStateMachine
from config.project_config import ProjectConfig
from protocol.inr_protocol_matcher.inr_pair_state import E_PROTOCOL_PAIR_STATE
from protocol.protocol_meta import E_PROTOCOL_ID, ProtocolMeta

_SENSORS = ["AT128_ROOF_FRONT", "GNSS"]
_RANGE = ("20240101120000", "20240101120004")


def _message(protocol_id, *args):
    return ProtocolMeta.instance().get_protocol_factory(protocol_id)("sender", "receiver", *args)


class _Harness:
    def __init__(self, monkeypatch) -> None:
        ProjectConfig.set_config("conf/application.test.conf")
        self.broadcasts: list[tuple] = []
        self.replies: list = []
        self.manager = DownloaderManager("DOWNLOADER", "DOWNLOAD_MANAGER")
        monkeypatch.setattr(
            self.manager, "broadcast_message_req_inner_queue",
            lambda protocol_id, receivers, *args, **kwargs: self.broadcasts.append((protocol_id, receivers)),
        )
        monkeypatch.setattr(
            self.manager, "send_message_rep_imdg",
            lambda protocol_id, *args, **kwargs: self.replies.append(protocol_id),
        )
        self.machine = DownloaderManagerStateMachine(self.manager)
        self.manager.set_state_machine(self.machine)

    def list_sections(self) -> None:
        self.machine.request(STATE.PLAYABLE, dto=_message(E_PROTOCOL_ID.PLAYABLE_LIST_REQ, "vehicle", _SENSORS, *_RANGE))
        self.machine.tick()
        self.machine.request(STATE.DOWNLOAD_READY)
        self.machine.tick()

    def start_download(self) -> None:
        self.list_sections()
        self.machine.request(STATE.DOWNLOAD, dto=_message(E_PROTOCOL_ID.PLAY_REQ, 0, "vehicle", _SENSORS, *_RANGE))


@pytest.fixture
def harness(monkeypatch) -> _Harness:
    return _Harness(monkeypatch)


def test_stop_and_close_arriving_with_download_response_are_not_lost(harness):
    for handler, protocol_id, state in (
        (harness.manager.handle_stop_request, E_PROTOCOL_ID.STOP_REQ, STATE.STOP),
        (harness.manager.handle_close_request, E_PROTOCOL_ID.CLOSE_REQ, STATE.CLOSE),
    ):
        harness.start_download()
        harness.machine.tick()
        handler(_message(protocol_id))
        harness.manager.handle_play_group_response(E_PROTOCOL_PAIR_STATE.COMPLEATE, [])
        harness.machine.tick()
        assert harness.machine.current_id == state
        assert harness.broadcasts[-1][1] == _SENSORS


def test_stop_right_after_play_cancels_download(harness):
    harness.start_download()
    harness.manager.handle_stop_request(_message(E_PROTOCOL_ID.STOP_REQ))
    harness.machine.tick()
    assert harness.machine.current_id == STATE.STOP


def test_stop_keeps_listed_sections_ready(harness):
    harness.list_sections()
    harness.manager.handle_stop_request(_message(E_PROTOCOL_ID.STOP_REQ))
    harness.machine.tick()
    assert harness.machine.current_id == STATE.DOWNLOAD_READY
    assert harness.replies == [E_PROTOCOL_ID.STOP_REP]


def test_close_while_listing_answers_list_request_once(harness):
    harness.machine.request(STATE.PLAYABLE, dto=_message(E_PROTOCOL_ID.PLAYABLE_LIST_REQ, "vehicle", _SENSORS, *_RANGE))
    harness.machine.tick()
    harness.manager.handle_close_request(_message(E_PROTOCOL_ID.CLOSE_REQ))
    harness.manager.handle_playable_list_group_response(E_PROTOCOL_PAIR_STATE.ERROR, [])
    assert harness.replies == [E_PROTOCOL_ID.PLAYABLE_LIST_REP]


def test_close_after_playing_some_sensors_resets_all_listed(harness):
    harness.list_sections()
    harness.machine.request(STATE.DOWNLOAD, dto=_message(E_PROTOCOL_ID.PLAY_REQ, 0, "vehicle", _SENSORS[:1], *_RANGE))
    harness.machine.tick()
    harness.manager.handle_close_request(_message(E_PROTOCOL_ID.CLOSE_REQ))
    harness.machine.tick()
    assert harness.broadcasts[-1] == (E_PROTOCOL_ID.INR_CLOSE_REQ, _SENSORS)


def test_play_right_after_close_does_not_replace_it(harness):
    harness.list_sections()
    harness.manager.handle_close_request(_message(E_PROTOCOL_ID.CLOSE_REQ))
    harness.manager.handle_play_request(
        ProtocolMeta.instance().get_protocol_factory(E_PROTOCOL_ID.PLAY_REQ)(
            "MESSAGE_BRIDGE", "DOWNLOADER", 0, "vehicle", _SENSORS, *_RANGE
        )
    )
    harness.machine.tick()
    assert harness.machine.current_id == STATE.CLOSE
    assert harness.replies == [E_PROTOCOL_ID.PLAY_REP]


def test_stop_after_one_sensor_failed_reaches_the_rest(harness):
    harness.start_download()
    harness.machine.tick()
    harness.manager.handle_play_group_response(E_PROTOCOL_PAIR_STATE.ERROR, [])
    harness.machine.tick()
    harness.manager.handle_stop_request(_message(E_PROTOCOL_ID.STOP_REQ))
    harness.machine.tick()
    assert harness.broadcasts[-1] == (E_PROTOCOL_ID.INR_STOP_REQ, _SENSORS)


def test_close_resets_sensors_left_from_earlier_list_once(harness):
    harness.list_sections()
    harness.machine.request(
        STATE.PLAYABLE, dto=_message(E_PROTOCOL_ID.PLAYABLE_LIST_REQ, "vehicle", _SENSORS[:1], *_RANGE)
    )
    harness.machine.tick()
    for expected in (_SENSORS, None):
        harness.broadcasts.clear()
        harness.manager.handle_close_request(_message(E_PROTOCOL_ID.CLOSE_REQ))
        harness.machine.tick()
        assert harness.broadcasts == ([] if expected is None else [(E_PROTOCOL_ID.INR_CLOSE_REQ, expected)])
        if expected is not None:
            harness.manager.handle_close_group_response(E_PROTOCOL_PAIR_STATE.COMPLEATE, [])
            harness.machine.tick()
