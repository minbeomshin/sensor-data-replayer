from __future__ import annotations

from python_library.state import Transition, abState

from protocol.message.process.replay.close import InrCloseReq

from app.streamer.process.module.module import StreamerModule
from app.streamer.process.module.state.state_enum import E_STREAMER_MODULE_STATE


class CloseState(abState[StreamerModule, E_STREAMER_MODULE_STATE]):
    """player 종료 + None reset. stop과 동일 동작."""

    def on_enter(self, owner: StreamerModule, dto: object) -> Transition[E_STREAMER_MODULE_STATE] | None:
        from process_category.enum_category import E_CATE
        from protocol.protocol_code import E_CODE, make_response_info
        from protocol.protocol_meta import E_PROTOCOL_ID

        if not isinstance(dto, InrCloseReq):
            raise TypeError(f"CloseState requires InrCloseReq: {dto!r}")

        player = owner.get_player()
        if player is not None:
            try:
                player.close()
            except Exception:
                pass
            owner.set_player(None)

        owner.send_message_rep_inner_queue(
            E_PROTOCOL_ID.INR_CLOSE_REP,
            E_CATE.E_STREAMER.E_COMMON.STREAMER_MANAGER,
            response=make_response_info(E_CODE.OK),
        )

        return Transition(E_STREAMER_MODULE_STATE.WAIT)

    def on_proc_every_frame(self, owner: StreamerModule) -> None:
        pass
