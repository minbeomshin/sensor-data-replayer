from __future__ import annotations

from python_library.state import abState

from protocol.message.imdg.replay.playable_list import PlayableListReq

from app.downloader.process.manager.manager import DownloaderManager
from app.downloader.process.manager.state.state_enum import E_DOWNLOADER_MANAGER_STATE


class PlayableState(abState[DownloaderManager, E_DOWNLOADER_MANAGER_STATE]):
    def on_enter(self, owner: DownloaderManager, dto: object) -> None:
        from protocol.protocol_meta import E_PROTOCOL_ID

        if not isinstance(dto, PlayableListReq):
            raise TypeError(f"PlayableState requires PlayableListReq: {dto!r}")

        owner.add_active_sensors(dto.sensor_id_list)
        # rep_protocol_id를 함께 넘기면 broadcast 헬퍼가 자동으로 매처에 group/expected_size 등록.
        owner.broadcast_message_req_inner_queue(
            E_PROTOCOL_ID.INR_PLAYABLE_LIST_REQ,
            dto.sensor_id_list,
            dto.vehicle_id,
            dto.start_time,
            dto.end_time,
            rep_protocol_id=E_PROTOCOL_ID.INR_PLAYABLE_LIST_REP,
        )

    def on_proc_every_frame(self, owner: DownloaderManager) -> None:
        pass
