from __future__ import annotations

from typing import Optional

from python_library.state import Transition, abState

from config.project_config import ProjectConfig
from protocol.message.process.replay.play import InrPlayReq

from app.streamer.process.module.module import StreamerModule
from app.streamer.process.module.state.helper.pcap_player import PcapPlayer
from app.streamer.process.module.state.state_enum import E_STREAMER_MODULE_STATE


class PlayState(abState[StreamerModule, E_STREAMER_MODULE_STATE]):
    """Reader/Sender 2 thread + Pool buffer로 PCAP 재생.

    PcapPlayer.start() → reader가 buffer threshold 도달하면 on_ready 발화
    → INR_PLAY_REP OK 응답. sender는 background로 계속 송출.
    """

    def __init__(self) -> None:
        self._ready_fired: bool = False
        self._error: Optional[Exception] = None

    def on_enter(self, owner: StreamerModule, dto: object) -> Transition[E_STREAMER_MODULE_STATE] | None:
        if not isinstance(dto, InrPlayReq):
            raise TypeError(f"PlayState requires InrPlayReq: {dto!r}")
        # 이전 재생의 player가 남아 있으면 같은 포트로 겹쳐 송출하므로 먼저 닫는다.
        owner.close_player()
        self._ready_fired = False
        self._error = None

        sensor_id = owner.name

        try:
            config = ProjectConfig.instance()
            target_ip, target_port = config.get_stream_output(sensor_id)
        except Exception as exc:
            self.__send_invalid_request(owner, f"stream_output not configured: {exc}")
            return Transition(E_STREAMER_MODULE_STATE.WAIT)

        player = PcapPlayer(
            storage_root=owner.get_storage_root(),
            storage_prefix=owner.get_storage_prefix(),
            vehicle_id=dto.vehicle_id,
            sensor_id=sensor_id,
            start_time=dto.start_time,
            end_time=dto.end_time,
            target_ip=target_ip,
            target_port=target_port,
            buffer_size=config.player_buffer_size,
            ready_threshold_seconds=config.player_reader_buffering_time,
            file_refind_count=config.player_file_refind_count,
            file_refind_sleep_time=config.player_file_refind_sleep_time,
            on_ready=self._on_ready,
            on_error=self._on_error,
        )
        # player는 owner에 보존 — Pause/Seek/Close/Stop state에서 접근.
        owner.set_player(player)
        player.start()
        return None

    def on_proc_every_frame(self, owner: StreamerModule) -> Transition[E_STREAMER_MODULE_STATE] | None:
        from process_category.enum_category import E_CATE
        from protocol.protocol_code import E_CODE, make_response_info
        from protocol.protocol_meta import E_PROTOCOL_ID

        # error 발생 시 INVALID_REQUEST 응답
        if self._error is not None:
            self.__send_invalid_request(owner, str(self._error))
            self._error = None
            owner.close_player()
            return Transition(E_STREAMER_MODULE_STATE.WAIT)

        # ready 발화 시 OK 응답 + WAIT 복귀 (sender는 background에서 계속)
        if self._ready_fired:
            self._ready_fired = False
            owner.send_message_rep_inner_queue(
                E_PROTOCOL_ID.INR_PLAY_REP,
                E_CATE.E_STREAMER.E_COMMON.STREAMER_MANAGER,
                response=make_response_info(E_CODE.OK),
            )
            return Transition(E_STREAMER_MODULE_STATE.WAIT)
        return None

    def _on_ready(self, first_packet_time: float) -> None:
        """reader thread에서 호출 — main loop frame에서 처리하도록 flag만 세팅."""
        self._ready_fired = True

    def _on_error(self, exc: Exception) -> None:
        """reader/sender thread에서 호출 — main loop frame에서 처리."""
        self._error = exc

    def __send_invalid_request(self, owner: StreamerModule, reason: str) -> None:
        from process_category.enum_category import E_CATE
        from protocol.protocol_code import E_CODE, make_response_info
        from protocol.protocol_meta import E_PROTOCOL_ID

        owner.send_message_rep_inner_queue(
            E_PROTOCOL_ID.INR_PLAY_REP,
            E_CATE.E_STREAMER.E_COMMON.STREAMER_MANAGER,
            response=make_response_info(E_CODE.INVALID_REQUEST, reason=reason),
        )
