"""정지·종료가 송출부터 멈추고, 취소한 재생의 응답이 정지가 끝날 때 한 번만 나가는지 검증."""
from __future__ import annotations

from typing import Any

import pytest

from app.message_bridge.process.message_bridge_process import MessageBridgeProcess
from config.project_config import ProjectConfig
from protocol.protocol_code import E_CODE, make_response_info
from protocol.protocol_meta import E_PROTOCOL_ID, ProtocolMeta
from protocol.protocol_wrapper import ProtocolWrapper

_DOWNLOADER = "DOWNLOADER/DOWNLOAD_MANAGER"
_STREAMER = "STREAMER/STREAMER_MANAGER"


def _message(protocol_id, sender, *args, **kwargs) -> Any:
    return ProtocolMeta.instance().get_protocol_factory(protocol_id)(sender, "MESSAGE_BRIDGE", *args, **kwargs)


_REST = "REST_SERVER/REST_SERVER"
_OK = make_response_info(E_CODE.OK)
_STOP_OR_CLOSE = pytest.mark.parametrize(
    ("request_id", "reply_id", "pd_reply_id", "name"),
    [
        (E_PROTOCOL_ID.STOP_REQ, E_PROTOCOL_ID.STOP_REP, E_PROTOCOL_ID.PD_STOP_REP, "stop"),
        (E_PROTOCOL_ID.CLOSE_REQ, E_PROTOCOL_ID.CLOSE_REP, E_PROTOCOL_ID.PD_CLOSE_REP, "close"),
    ],
)


def _play_request(section_id: int) -> Any:
    return _message(
        E_PROTOCOL_ID.PLAY_REQ, _REST, section_id, "vehicle", ["GNSS"], "20240101120000", "20240101120004"
    )


@pytest.fixture
def bridge_and_sent(monkeypatch) -> tuple[MessageBridgeProcess, list[tuple[str, str]]]:
    ProjectConfig.set_config("conf/application.test.conf")
    bridge = MessageBridgeProcess("MESSAGE_BRIDGE", "MESSAGE_BRIDGE")
    sent: list[tuple[str, str]] = []

    def record(envelope: str) -> None:
        splits = ProtocolWrapper.get_split_protocol_message(envelope)
        wrapper, _ = ProtocolWrapper.decode_protocol_wrapper_with_message_protocol(envelope)
        sent.append((wrapper.protocol_id, ProtocolWrapper.get_receiver_with_splits(splits)))

    monkeypatch.setattr(bridge, "send_message_imdg", record)
    return bridge, sent


@_STOP_OR_CLOSE
def test_streamer_stops_first_and_cancelled_play_is_answered_at_the_end(
    bridge_and_sent, request_id, reply_id, pd_reply_id, name
):
    bridge, sent = bridge_and_sent
    respond = getattr(bridge, f"handle_{name}_response")
    bridge.handle_play_request(_play_request(0))
    sent.clear()

    getattr(bridge, f"handle_{name}_request")(_message(request_id, _REST))
    bridge.handle_play_response(_message(E_PROTOCOL_ID.PLAY_REP, _DOWNLOADER, response=_OK))
    assert sent == [(request_id.value, _STREAMER)]

    respond(_message(reply_id, _STREAMER, response=_OK))
    assert sent[1:] == [(request_id.value, _DOWNLOADER)]

    respond(_message(reply_id, _DOWNLOADER, response=_OK))
    assert sent[2:] == [(E_PROTOCOL_ID.PD_PLAY_REP.value, _REST), (pd_reply_id.value, _REST)]


@_STOP_OR_CLOSE
def test_requests_during_stop_run_in_order_after_it(bridge_and_sent, request_id, reply_id, pd_reply_id, name):
    bridge, sent = bridge_and_sent
    respond = getattr(bridge, f"handle_{name}_response")
    request = getattr(bridge, f"handle_{name}_request")

    request(_message(request_id, _REST))
    bridge.handle_pause_request(_message(E_PROTOCOL_ID.PAUSE_REQ, _REST))
    request(_message(request_id, _REST))
    bridge.handle_play_request(_play_request(1))
    assert sent == [(request_id.value, _STREAMER)]

    respond(_message(reply_id, _STREAMER, response=_OK))
    respond(_message(reply_id, _DOWNLOADER, response=_OK))
    assert sent[2:] == [
        (pd_reply_id.value, _REST), (E_PROTOCOL_ID.PAUSE_REQ.value, _STREAMER), (request_id.value, _STREAMER)
    ]

    respond(_message(reply_id, _STREAMER, response=_OK))
    respond(_message(reply_id, _DOWNLOADER, response=_OK))
    assert sent[6:] == [(pd_reply_id.value, _REST), (E_PROTOCOL_ID.PLAY_REQ.value, _DOWNLOADER)]


@_STOP_OR_CLOSE
@pytest.mark.parametrize("answered", [False, True])
def test_play_error_during_stop_is_forwarded_only_after_play_response(
    bridge_and_sent, monkeypatch, request_id, reply_id, pd_reply_id, name, answered
):
    bridge, _ = bridge_and_sent
    notis = []
    monkeypatch.setattr(bridge, "send_message_noti_imdg", lambda protocol_id, *args: notis.append(protocol_id))
    bridge.handle_play_request(_play_request(0))
    if answered:
        bridge.handle_play_response(_message(E_PROTOCOL_ID.PLAY_REP, _STREAMER, response=_OK))

    getattr(bridge, f"handle_{name}_request")(_message(request_id, _REST))
    bridge.handle_play_error_noti(_message(E_PROTOCOL_ID.PLAY_ERROR_NOTI, _STREAMER, "GNSS", "boom"))
    assert notis == ([E_PROTOCOL_ID.PD_PLAY_ERROR_NOTI] if answered else [])
