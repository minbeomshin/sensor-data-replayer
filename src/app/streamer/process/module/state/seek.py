from __future__ import annotations

from python_library.state import Transition, abState

from protocol.message.process.replay.seek import InrSeekReq

from app.streamer.process.module.module import StreamerModule
from app.streamer.process.module.state.state_enum import E_STREAMER_MODULE_STATE


class SeekState(abState[StreamerModule, E_STREAMER_MODULE_STATE]):
    """reader cursor 재설정 — pool clear + 새 reader 시작. player 유지."""

    def on_enter(self, owner: StreamerModule, dto: object) -> Transition[E_STREAMER_MODULE_STATE] | None:
        from process_category.enum_category import E_CATE
        from protocol.protocol_code import E_CODE, make_response_info
        from protocol.protocol_meta import E_PROTOCOL_ID

        if not isinstance(dto, InrSeekReq):
            raise TypeError(f"SeekState requires InrSeekReq: {dto!r}")

        player = owner.get_player()
        if player is None:
            self.__send_invalid_request(owner, "player not active")
            return Transition(E_STREAMER_MODULE_STATE.WAIT)

        try:
            player.seek(dto.start_time)
        except Exception as exc:
            self.__send_invalid_request(owner, str(exc))
            return Transition(E_STREAMER_MODULE_STATE.WAIT)

        owner.send_message_rep_inner_queue(
            E_PROTOCOL_ID.INR_SEEK_REP,
            E_CATE.E_STREAMER.E_COMMON.STREAMER_MANAGER,
            response=make_response_info(E_CODE.OK),
        )
        return Transition(E_STREAMER_MODULE_STATE.WAIT)

    def on_proc_every_frame(self, owner: StreamerModule) -> None:
        pass

    def __send_invalid_request(self, owner: StreamerModule, reason: str) -> None:
        from process_category.enum_category import E_CATE
        from protocol.protocol_code import E_CODE, make_response_info
        from protocol.protocol_meta import E_PROTOCOL_ID

        owner.send_message_rep_inner_queue(
            E_PROTOCOL_ID.INR_SEEK_REP,
            E_CATE.E_STREAMER.E_COMMON.STREAMER_MANAGER,
            response=make_response_info(E_CODE.INVALID_REQUEST, reason=reason),
        )
