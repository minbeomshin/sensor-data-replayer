from __future__ import annotations

from python_library.state import Transition, abState

from protocol.message.imdg.replay.play import PlayReq
from protocol.section_element import SectionElement

from app.streamer.process.manager.manager import StreamerManager
from app.streamer.process.manager.state.state_enum import E_STREAMER_MANAGER_STATE


class PlayState(abState[StreamerManager, E_STREAMER_MANAGER_STATE]):
    def on_enter(self, owner: StreamerManager, dto: object) -> None:
        from protocol.protocol_meta import E_PROTOCOL_ID

        # seek가 끝났거나 일시정지가 실패해 돌아온 경우 — 모듈은 이미 재생 중이다.
        if dto is None:
            return
        if not isinstance(dto, PlayReq):
            raise TypeError(f"PlayState requires PlayReq: {dto!r}")

        # 후속 lifecycle(PAUSE/SEEK/CLOSE/STOP) broadcast 시 동일 sensor 집합 사용.
        owner.set_active_sensors(dto.sensor_id_list)
        owner.set_play_section(SectionElement(dto.section_id, dto.start_time, dto.end_time))

        owner.broadcast_message_req_inner_queue(
            E_PROTOCOL_ID.INR_PLAY_REQ,
            dto.sensor_id_list,
            dto.section_id,
            dto.vehicle_id,
            dto.start_time,
            dto.end_time,
            rep_protocol_id=E_PROTOCOL_ID.INR_PLAY_REP,
        )

    def on_proc_every_frame(self, owner: StreamerManager) -> Transition[E_STREAMER_MANAGER_STATE] | None:
        if owner.is_playback_ended():
            return Transition(E_STREAMER_MANAGER_STATE.WAIT)
        return None
