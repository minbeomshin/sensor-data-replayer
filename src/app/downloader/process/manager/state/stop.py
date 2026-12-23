from __future__ import annotations

from python_library.state import abState

from protocol.message.imdg.replay.stop import StopReq

from app.downloader.process.manager.manager import DownloaderManager
from app.downloader.process.manager.state.state_enum import E_DOWNLOADER_MANAGER_STATE


class StopState(abState[DownloaderManager, E_DOWNLOADER_MANAGER_STATE]):
    def on_enter(self, owner: DownloaderManager, dto: object) -> None:
        from protocol.protocol_meta import E_PROTOCOL_ID

        if not isinstance(dto, StopReq):
            raise TypeError(f"StopState requires StopReq: {dto!r}")

        # 활성 sensor module list 추적은 후속 작업 — placeholder는 빈 리스트.
        receivers: list[str] = []

        owner.broadcast_message_req_inner_queue(
            E_PROTOCOL_ID.INR_STOP_REQ,
            receivers,
            rep_protocol_id=E_PROTOCOL_ID.INR_STOP_REP,
        )

    def on_proc_every_frame(self, owner: DownloaderManager) -> None:
        pass
