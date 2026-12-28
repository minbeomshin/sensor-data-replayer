"""센서 모듈이 응답한 직후, 전환이 적용되기 전에 온 다음 요청을 거절하지 않는지 검증."""
from __future__ import annotations

from typing import Any

from app.downloader.process.module.module import DownloaderModule
from app.downloader.process.module.state.state_enum import E_DOWNLOADER_MODULE_STATE as STATE
from app.downloader.process.module.state.state_machine import DownloaderModuleStateMachine
from config.project_config import ProjectConfig
from protocol.protocol_meta import E_PROTOCOL_ID, ProtocolMeta

_RANGE = ("20240101120000", "20240101120004")


def _message(protocol_id, *args) -> Any:
    return ProtocolMeta.instance().get_protocol_factory(protocol_id)("sender", "receiver", *args)


def test_list_request_right_after_close_reply_is_accepted(monkeypatch):
    ProjectConfig.set_config("conf/application.test.conf")
    module = DownloaderModule("DOWNLOADER", "GNSS")
    replies: list = []
    monkeypatch.setattr(
        module, "send_message_rep_inner_queue", lambda protocol_id, *args, **kwargs: replies.append(protocol_id)
    )
    machine = DownloaderModuleStateMachine(module)
    module.set_state_machine(machine)

    module.handle_close_request(_message(E_PROTOCOL_ID.INR_CLOSE_REQ))
    machine.tick()
    module.handle_playable_list_request(_message(E_PROTOCOL_ID.INR_PLAYABLE_LIST_REQ, "vehicle", *_RANGE))

    assert replies == [E_PROTOCOL_ID.INR_CLOSE_REP]
    assert machine.next_id == STATE.PLAYABLE
