from __future__ import annotations

from python_library.state import abState

from protocol.message.imdg.replay.close import CloseReq

from app.downloader.process.manager.manager import DownloaderManager
from app.downloader.process.manager.state.state_enum import E_DOWNLOADER_MANAGER_STATE


class CloseState(abState[DownloaderManager, E_DOWNLOADER_MANAGER_STATE]):
    def on_enter(self, owner: DownloaderManager, dto: object) -> None:
        from protocol.inr_protocol_matcher.inr_pair_state import E_PROTOCOL_PAIR_STATE
        from protocol.protocol_meta import E_PROTOCOL_ID

        if not isinstance(dto, CloseReq):
            raise TypeError(f"CloseState requires CloseReq: {dto!r}")

        # 보낼 센서가 없으면 묶음 응답도 오지 않아 이 상태에 갇히므로 바로 응답한다.
        if not owner.get_active_sensors():
            owner.handle_close_group_response(E_PROTOCOL_PAIR_STATE.COMPLEATE, [])
            return

        owner.broadcast_message_req_inner_queue(
            E_PROTOCOL_ID.INR_CLOSE_REQ,
            owner.get_active_sensors(),
            rep_protocol_id=E_PROTOCOL_ID.INR_CLOSE_REP,
        )

    def on_proc_every_frame(self, owner: DownloaderManager) -> None:
        pass
