from __future__ import annotations

from python_library.state import Transition, abState

from protocol.message.imdg.replay.pause import PauseReq

from app.streamer.process.manager.manager import StreamerManager
from app.streamer.process.manager.state.state_enum import E_STREAMER_MANAGER_STATE


class PauseState(abState[StreamerManager, E_STREAMER_MANAGER_STATE]):
    def on_enter(self, owner: StreamerManager, dto: object) -> None:
        from protocol.inr_protocol_matcher.inr_pair_state import E_PROTOCOL_PAIR_STATE
        from protocol.protocol_meta import E_PROTOCOL_ID

        if not isinstance(dto, PauseReq):
            raise TypeError(f"PauseState requires PauseReq: {dto!r}")

        # 전환을 예약한 뒤 재생이 실패했다. 모듈에 보내면 정지를 덮어쓴다.
        if owner.has_failed():
            owner.handle_pause_group_response(E_PROTOCOL_PAIR_STATE.ERROR, [])
            return

        owner.broadcast_message_req_inner_queue(
            E_PROTOCOL_ID.INR_PAUSE_REQ,
            owner.get_active_sensors(),
            rep_protocol_id=E_PROTOCOL_ID.INR_PAUSE_REP,
        )

    def on_proc_every_frame(self, owner: StreamerManager) -> Transition[E_STREAMER_MANAGER_STATE] | None:
        # 재생이 끝나는 순간 일시정지되면 남은 송출이 없으므로 새 재생을 받을 수 있게 돌아간다.
        if owner.is_playback_ended():
            return Transition(E_STREAMER_MANAGER_STATE.WAIT)
        return None
