from __future__ import annotations

from python_library.state import abState

from protocol.message.imdg.replay.stop import StopReq

from app.streamer.process.manager.manager import StreamerManager
from app.streamer.process.manager.state.state_enum import E_STREAMER_MANAGER_STATE


class StopState(abState[StreamerManager, E_STREAMER_MANAGER_STATE]):
    def on_enter(self, owner: StreamerManager, dto: object) -> None:
        from protocol.inr_protocol_matcher.inr_pair_state import E_PROTOCOL_PAIR_STATE
        from protocol.protocol_meta import E_PROTOCOL_ID

        if not isinstance(dto, StopReq):
            raise TypeError(f"StopState requires StopReq: {dto!r}")

        # 보낼 센서가 없으면 묶음 응답도 오지 않아 이 상태에 갇히므로 바로 응답한다.
        if not owner.get_active_sensors():
            owner.handle_stop_group_response(E_PROTOCOL_PAIR_STATE.COMPLEATE, [])
            return

        # 재생이 실패해 이미 멈추는 중이면 그 응답으로 정지를 끝낸다.
        if owner.is_stopping_after_error():
            return

        owner.broadcast_message_req_inner_queue(
            E_PROTOCOL_ID.INR_STOP_REQ,
            owner.get_active_sensors(),
            rep_protocol_id=E_PROTOCOL_ID.INR_STOP_REP,
        )

    def on_proc_every_frame(self, owner: StreamerManager) -> None:
        pass
