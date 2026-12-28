"""한 리스너가 메시지를 처리하는 도중 다른 리스너의 메시지가 끼어들지 않는지 검증.

응답을 보내는 순간 다른 스레드로 다음 메시지를 넣는다. 끼어들 수 있으면 그 메시지가 먼저 처리된다.
"""
from __future__ import annotations

import threading
from collections.abc import Callable
from typing import Any
from unittest.mock import MagicMock

import pytest
from python_library.logger.app_logger import AppLogger

from app.downloader.process.manager.manager import DownloaderManager
from app.downloader.process.manager.state.state_enum import E_DOWNLOADER_MANAGER_STATE
from app.downloader.process.manager.state.state_machine import DownloaderManagerStateMachine
from app.streamer.process.manager.manager import StreamerManager
from app.streamer.process.manager.state.state_enum import E_STREAMER_MANAGER_STATE
from app.streamer.process.manager.state.state_machine import StreamerManagerStateMachine
from common.event_bus.listener.imdg_listener import ImdgListener
from common.event_bus.listener.inner_queue_listener import InnerQueueListener
from config.project_config import ProjectConfig
from protocol.protocol_code import E_CODE, make_response_info
from protocol.protocol_meta import E_PROTOCOL_ID, ProtocolMeta
from protocol.protocol_wrapper import ProtocolWrapper

_BRIDGE = "MESSAGE_BRIDGE/MESSAGE_BRIDGE"
_RANGE = ("20240101120000", "20240101120004")
_LIST_ARGS = ("vehicle", ["GNSS"], *_RANGE)
_PLAY_ARGS = (0, "vehicle", ["GNSS"], *_RANGE)


class _PubSub:
    def __init__(self, envelope: str) -> None:
        self._envelope = envelope

    def listen(self):
        yield {"type": "message", "data": self._envelope.encode()}


class _Harness:
    def __init__(self, monkeypatch, manager: Any, machine_type: Any) -> None:
        self._manager = manager
        self._monkeypatch = monkeypatch
        self._owner = f"{manager.get_app_name()}/{manager.name}"
        self._interruption: threading.Thread | None = None
        self.replies: list = []
        self.machine = machine_type(manager)
        manager.set_state_machine(self.machine)
        monkeypatch.setattr(manager, "send_message_rep_imdg", self._reply)
        monkeypatch.setattr(manager, "broadcast_message_req_inner_queue", self._broadcast)

    def _broadcast(self, protocol_id, receivers, *args, rep_protocol_id) -> None:
        self._manager.inr_matcher_register_broadcast(rep_protocol_id.value, len(receivers))

    def _reply(self, protocol_id, *args, **kwargs) -> None:
        interruption, self._interruption = self._interruption, None
        if interruption is not None:
            interruption.start()
            interruption.join(timeout=0.2)
        self.replies.append(protocol_id)

    def interrupt_next_reply(self, *actions: Callable[[], None]) -> threading.Thread:
        self._interruption = threading.Thread(target=lambda: [action() for action in actions])
        return self._interruption

    def enter(self, state, protocol_id=None, *args) -> None:
        self.machine.request(state, dto=None if protocol_id is None else self._message(protocol_id, _BRIDGE, *args))
        self.machine.tick()
        assert self.machine.current_id == state

    def _message(self, protocol_id, sender, *args, **kwargs):
        return ProtocolMeta.instance().get_protocol_factory(protocol_id)(sender, self._owner, *args, **kwargs)

    def _envelope(self, *args, **kwargs) -> str:
        return ProtocolWrapper.get_protocol_wrapper(self._message(*args, **kwargs)).get_protocol_packet_message()

    def receive_imdg(self, protocol_id, *args) -> None:
        pubsub: Any = _PubSub(self._envelope(protocol_id, _BRIDGE, *args))
        ImdgListener(self._manager, pubsub).action()

    def receive_inner(self, protocol_id, *args, code: E_CODE = E_CODE.OK) -> None:
        envelope = self._envelope(
            protocol_id, f"{self._manager.get_app_name()}/GNSS", *args, response=make_response_info(code)
        )
        self._monkeypatch.setattr(self._manager, "pop_shared_queue", lambda name: envelope)
        InnerQueueListener(self._manager).action()


@pytest.fixture(autouse=True)
def _logger(monkeypatch) -> None:
    monkeypatch.setattr(AppLogger, "instance", MagicMock())


@pytest.fixture
def downloader(monkeypatch) -> _Harness:
    ProjectConfig.set_config("conf/application.test.conf")
    return _Harness(monkeypatch, DownloaderManager("DOWNLOADER", "DOWNLOAD_MANAGER"), DownloaderManagerStateMachine)


@pytest.fixture
def streamer(monkeypatch) -> _Harness:
    ProjectConfig.set_config("conf/application.test.conf")
    return _Harness(monkeypatch, StreamerManager("STREAMER", "STREAMER_MANAGER"), StreamerManagerStateMachine)


def test_stop_reply_does_not_overtake_download_reply(downloader):
    downloader.enter(E_DOWNLOADER_MANAGER_STATE.DOWNLOAD, E_PROTOCOL_ID.PLAY_REQ, *_PLAY_ARGS)
    stop = downloader.interrupt_next_reply(
        lambda: downloader.receive_imdg(E_PROTOCOL_ID.STOP_REQ), downloader.machine.tick
    )

    downloader.receive_inner(E_PROTOCOL_ID.INR_PLAY_REP)
    stop.join()
    assert downloader.replies == [E_PROTOCOL_ID.PLAY_REP, E_PROTOCOL_ID.STOP_REP]


def test_list_result_during_close_is_not_answered_again(downloader):
    downloader.enter(E_DOWNLOADER_MANAGER_STATE.PLAYABLE, E_PROTOCOL_ID.PLAYABLE_LIST_REQ, *_LIST_ARGS)
    result = downloader.interrupt_next_reply(
        lambda: downloader.receive_inner(E_PROTOCOL_ID.INR_PLAYABLE_LIST_REP, "GNSS", [])
    )

    downloader.receive_imdg(E_PROTOCOL_ID.CLOSE_REQ)
    result.join()
    assert downloader.replies == [E_PROTOCOL_ID.PLAYABLE_LIST_REP]
    assert downloader.machine.next_id == E_DOWNLOADER_MANAGER_STATE.CLOSE


def test_retry_right_after_failed_list_is_answered(downloader):
    downloader.enter(E_DOWNLOADER_MANAGER_STATE.PLAYABLE, E_PROTOCOL_ID.PLAYABLE_LIST_REQ, *_LIST_ARGS)
    retry = downloader.interrupt_next_reply(
        lambda: downloader.receive_imdg(E_PROTOCOL_ID.PLAYABLE_LIST_REQ, *_LIST_ARGS), downloader.machine.tick
    )

    downloader.receive_inner(E_PROTOCOL_ID.INR_PLAYABLE_LIST_REP, "GNSS", [], code=E_CODE.INVALID_REQUEST)
    retry.join()
    downloader.receive_inner(E_PROTOCOL_ID.INR_PLAYABLE_LIST_REP, "GNSS", [])
    assert downloader.replies == [E_PROTOCOL_ID.PLAYABLE_LIST_REP] * 2


def test_stop_right_after_stop_reply_is_not_lost(streamer):
    streamer.enter(E_STREAMER_MANAGER_STATE.PLAY, E_PROTOCOL_ID.PLAY_REQ, *_PLAY_ARGS)
    streamer.enter(E_STREAMER_MANAGER_STATE.STOP, E_PROTOCOL_ID.STOP_REQ)
    second_stop = streamer.interrupt_next_reply(lambda: streamer.receive_imdg(E_PROTOCOL_ID.STOP_REQ))

    streamer.receive_inner(E_PROTOCOL_ID.INR_STOP_REP)
    second_stop.join()
    assert streamer.machine.next_id == E_STREAMER_MANAGER_STATE.STOP
