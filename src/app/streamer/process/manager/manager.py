from __future__ import annotations

from typing import TYPE_CHECKING, Optional

from common.process.imdg_bus_process import ImdgBusProcess
from common.state.locked_state_machine import LockedStateMachine
from protocol.inr_protocol_matcher.inr_pair_state import E_PROTOCOL_PAIR_STATE
from protocol.message.imdg.replay.close import CloseReq
from protocol.message.imdg.replay.pause import PauseReq
from protocol.message.imdg.replay.play import PlayReq
from protocol.message.imdg.replay.seek import SeekReq
from protocol.message.imdg.replay.stop import StopReq
from protocol.message.message import IMessage
from protocol.message.process.replay.play import InrPlayEndNoti, InrPlayErrorNoti
from protocol.message.process.replay.seek import InrSeekRep
from protocol.section_element import SectionElement, SectionElementContainer

from app.streamer.process.manager.state.state_enum import E_STREAMER_MANAGER_STATE

if TYPE_CHECKING:
    from protocol.protocol_meta import E_PROTOCOL_ID


class StreamerManager(ImdgBusProcess):
    def __init__(self, app_name, process_name):
        super().__init__(app_name, process_name)
        self.enable_inr_matcher()
        # PLAY 시점에 저장 — PAUSE/SEEK/CLOSE/STOP broadcast 시 동일 sensor 집합 사용.
        self._active_sensors: list[str] = []
        self._play_section: Optional[SectionElement] = None
        self._ended_sensors: set[str] = set()
        self._play_failed: bool = False
        # 재생 도중 난 에러. 모든 센서가 멈추면 클라이언트에 알리고 비운다.
        self._stopping_error: Optional[InrPlayErrorNoti] = None

    def set_active_sensors(self, sensors: list[str]) -> None:
        from protocol.protocol_meta import E_PROTOCOL_ID

        self._active_sensors = sensors
        self._ended_sensors.clear()
        self._play_failed = False
        self._stopping_error = None
        # 이전 재생에서 정지가 덮어쓴 요청은 응답이 다 모이지 않아 남는다. 이번 재생의 요청으로 보지 않게 지운다.
        self.__close_response_group(E_PROTOCOL_ID.INR_PAUSE_REP)
        self.__close_response_group(E_PROTOCOL_ID.INR_SEEK_REP)

    def get_active_sensors(self) -> list[str]:
        return self._active_sensors

    def set_play_section(self, section: SectionElement) -> None:
        self._play_section = section

    def __seek_reject_reason(self, start_time: object) -> Optional[str]:
        """재생 구간에는 모든 센서의 데이터가 있으므로, 구간 안이면 센서에 묻지 않고도 이동할 수 있다고 본다."""
        assert self._play_section is not None
        if not SectionElementContainer.is_valid_time(start_time):
            return f"invalid time: expected YYYYMMDDHHMMSS, got {start_time!r}"
        section = self._play_section
        # 재생은 end_time 직전까지 송출하므로 end_time으로 이동하면 보낼 데이터가 없다.
        if not section.start_time <= start_time < section.end_time:
            return f"time not in playing section: {start_time} not in {section.start_time} ~ {section.end_time}"
        return None

    def has_failed(self) -> bool:
        """재생이 실패해 센서를 멈추는 중이거나 멈췄다. 이때 보낸 요청은 모듈의 예약된 정지를 덮어쓴다."""
        return self._play_failed or self._stopping_error is not None

    def is_stopping_after_error(self) -> bool:
        return self._stopping_error is not None

    def cancel_stop_after_error(self) -> None:
        from protocol.protocol_meta import E_PROTOCOL_ID

        self._stopping_error = None
        self.__close_response_group(E_PROTOCOL_ID.INR_STOP_REP)

    def is_playback_ended(self) -> bool:
        # 멈추기 전에 새 재생을 받으면 아직 정지 중인 모듈이 거절한다.
        if self._stopping_error is not None:
            return False
        return self._play_failed or self._ended_sensors.issuperset(self._active_sensors)

    def on_init(self):
        # 상태 클래스가 StreamerManager를 import하므로 맨 위에서 import하면 순환 import가 된다
        from app.streamer.process.manager.state.state_machine import StreamerManagerStateMachine

        # super().on_init()이 리스너를 시작하므로, 요청을 받기 전에 상태 머신이 준비돼 있어야 한다
        self.set_state_machine(StreamerManagerStateMachine(self))
        super().on_init()

    def get_current_state_id(self) -> Optional[E_STREAMER_MANAGER_STATE]:
        if self._state_machine is None:
            return None
        current = self._state_machine.current_id
        if current is None:
            return None
        assert isinstance(current, E_STREAMER_MANAGER_STATE)
        return current

    def __request_from(self, expected: E_STREAMER_MANAGER_STATE, target: E_STREAMER_MANAGER_STATE) -> None:
        """응답을 기다리는 사이 들어온 Stop/Close를 덮어쓰지 않고 전환한다."""
        assert isinstance(self._state_machine, LockedStateMachine)
        self._state_machine.request_from(expected, target)

    def handle_play_request(self, packet: PlayReq) -> None:
        from process_category.enum_category import E_CATE
        from protocol.protocol_code import E_CODE, make_response_info
        from protocol.protocol_meta import E_PROTOCOL_ID
        from protocol.protocol_owner import ProtocolOwner

        # BRIDGE-orchestrated 흐름만 처리. REST 직접 broadcast나 타 receiver 무시.
        if not ProtocolOwner.is_owner(packet.sender, E_CATE.MESSAGE_BRIDGE):
            return
        if not ProtocolOwner.is_owner(packet.receiver, E_CATE.STREAMER):
            return

        if self.get_current_state_id() != E_STREAMER_MANAGER_STATE.WAIT:
            self.send_message_rep_imdg(
                E_PROTOCOL_ID.PLAY_REP,
                ProtocolOwner.build(E_CATE.MESSAGE_BRIDGE, E_CATE.E_MESSAGE_BRIDGE.E_COMMON.MESSAGE_BRIDGE),
                response=make_response_info(E_CODE.INVALID_REQUEST),
            )
            return

        if self._state_machine is not None:
            self._state_machine.request(E_STREAMER_MANAGER_STATE.PLAY, dto=packet)

    def handle_play_response(self, packet) -> None:
        # 매처 경로(handle_play_group_response)가 후처리 — 개별 handler는 no-op.
        pass

    def handle_play_group_response(self, pair_state: E_PROTOCOL_PAIR_STATE, packets: list[IMessage]) -> None:
        from process_category.enum_category import E_CATE
        from protocol.protocol_code import E_CODE, make_response_info
        from protocol.protocol_meta import E_PROTOCOL_ID
        from protocol.protocol_owner import ProtocolOwner

        bridge = ProtocolOwner.build(
            E_CATE.MESSAGE_BRIDGE, E_CATE.E_MESSAGE_BRIDGE.E_COMMON.MESSAGE_BRIDGE
        )

        if pair_state == E_PROTOCOL_PAIR_STATE.ERROR:
            # 일부 센서만 실패하면 나머지는 이미 송출 중이다. 그대로 두면 다음 재생과 겹쳐 송출된다.
            self.broadcast_message_req_inner_queue(E_PROTOCOL_ID.INR_STOP_REQ, self.get_active_sensors())
            # 응답 전에 온 일시정지·seek로 이미 PLAY가 아닐 수 있어, 전환은 각 상태가 재생 종료를 보고 한다.
            self._play_failed = True
            self.send_message_rep_imdg(
                E_PROTOCOL_ID.PLAY_REP, bridge,
                response=make_response_info(E_CODE.INVALID_REQUEST, "module error"),
            )
        else:
            self.send_message_rep_imdg(
                E_PROTOCOL_ID.PLAY_REP, bridge,
                response=make_response_info(E_CODE.OK),
            )

    def handle_play_end_noti(self, packet: InrPlayEndNoti) -> None:
        from protocol.protocol_owner import ProtocolOwner

        self._ended_sensors.add(ProtocolOwner.get_process_name(packet.sender))

    def handle_play_error_noti(self, packet: InrPlayErrorNoti) -> None:
        """센서 하나라도 실패하면 전체를 멈춘다. 다 멈추면 handle_stop_group_response가 클라이언트에 한 번 알린다."""
        from protocol.protocol_meta import E_PROTOCOL_ID

        if self.has_failed() or not self.__is_playing():
            return

        # 다른 센서가 아직 준비 중이면 재생 시작 전이므로 NOTI 대신 재생 응답으로 알린다.
        if self.__close_response_group(E_PROTOCOL_ID.INR_PLAY_REP):
            self.handle_play_group_response(E_PROTOCOL_PAIR_STATE.ERROR, [])
        else:
            self._stopping_error = packet
            self.broadcast_message_req_inner_queue(
                E_PROTOCOL_ID.INR_STOP_REQ,
                self.get_active_sensors(),
                rep_protocol_id=E_PROTOCOL_ID.INR_STOP_REP,
            )

        # 모듈에서 정지가 아직 처리하지 않은 일시정지·seek를 덮어쓰면 응답이 오지 않으므로 여기서 끝낸다.
        if self.__close_response_group(E_PROTOCOL_ID.INR_PAUSE_REP):
            self.handle_pause_group_response(E_PROTOCOL_PAIR_STATE.ERROR, [])
        if self.__close_response_group(E_PROTOCOL_ID.INR_SEEK_REP):
            self.handle_seek_group_response(E_PROTOCOL_PAIR_STATE.ERROR, [])

    def __is_playing(self) -> bool:
        assert isinstance(self._state_machine, LockedStateMachine)
        stopping = (E_STREAMER_MANAGER_STATE.STOP, E_STREAMER_MANAGER_STATE.CLOSE)
        return (
            self.get_current_state_id() not in (E_STREAMER_MANAGER_STATE.WAIT, *stopping)
            and self._state_machine.next_id not in stopping
        )

    def __close_response_group(self, rep_protocol_id: E_PROTOCOL_ID) -> bool:
        """응답을 모으는 중이면 그만 모으고 True를 돌려준다."""
        assert self._inr_matcher is not None
        if not self._inr_matcher.has_group(rep_protocol_id.value):
            return False
        self._inr_matcher.clear(rep_protocol_id.value)
        return True

    def handle_pause_request(self, packet: PauseReq) -> None:
        from process_category.enum_category import E_CATE
        from protocol.protocol_code import E_CODE, make_response_info
        from protocol.protocol_meta import E_PROTOCOL_ID
        from protocol.protocol_owner import ProtocolOwner

        if self.get_current_state_id() != E_STREAMER_MANAGER_STATE.PLAY or self.has_failed():
            self.send_message_rep_imdg(
                E_PROTOCOL_ID.PAUSE_REP,
                ProtocolOwner.build(E_CATE.MESSAGE_BRIDGE, E_CATE.E_MESSAGE_BRIDGE.E_COMMON.MESSAGE_BRIDGE),
                response=make_response_info(E_CODE.INVALID_REQUEST),
            )
            return

        if self._state_machine is not None:
            self._state_machine.request(E_STREAMER_MANAGER_STATE.PAUSE, dto=packet)

    def handle_pause_response(self, packet) -> None:
        # 매처 경로(handle_pause_group_response)가 후처리 — 개별 handler는 no-op.
        pass

    def handle_pause_group_response(self, pair_state: E_PROTOCOL_PAIR_STATE, packets: list[IMessage]) -> None:
        from process_category.enum_category import E_CATE
        from protocol.protocol_code import E_CODE, make_response_info
        from protocol.protocol_meta import E_PROTOCOL_ID
        from protocol.protocol_owner import ProtocolOwner

        bridge = ProtocolOwner.build(
            E_CATE.MESSAGE_BRIDGE, E_CATE.E_MESSAGE_BRIDGE.E_COMMON.MESSAGE_BRIDGE
        )

        if pair_state == E_PROTOCOL_PAIR_STATE.ERROR:
            self.__request_from(E_STREAMER_MANAGER_STATE.PAUSE, E_STREAMER_MANAGER_STATE.PLAY)
            self.send_message_rep_imdg(
                E_PROTOCOL_ID.PAUSE_REP, bridge,
                response=make_response_info(E_CODE.INVALID_REQUEST, "module error"),
            )
        else:
            self.send_message_rep_imdg(
                E_PROTOCOL_ID.PAUSE_REP, bridge,
                response=make_response_info(E_CODE.OK),
            )

    def handle_seek_request(self, packet: SeekReq) -> None:
        from process_category.enum_category import E_CATE
        from protocol.protocol_code import E_CODE, make_response_info
        from protocol.protocol_meta import E_PROTOCOL_ID
        from protocol.protocol_owner import ProtocolOwner

        # Seek은 PLAY 또는 PAUSE 중에 의미 있음 — WAIT일 때는 INVALID_REQUEST.
        current = self.get_current_state_id()
        if current not in (E_STREAMER_MANAGER_STATE.PLAY, E_STREAMER_MANAGER_STATE.PAUSE) or self.has_failed():
            self.send_message_rep_imdg(
                E_PROTOCOL_ID.SEEK_REP,
                ProtocolOwner.build(E_CATE.MESSAGE_BRIDGE, E_CATE.E_MESSAGE_BRIDGE.E_COMMON.MESSAGE_BRIDGE),
                response=make_response_info(E_CODE.INVALID_REQUEST),
            )
            return

        # 모듈은 기존 재생을 끊고 이동하므로, 이동할 수 없는 시각은 모듈에 보내기 전에 거절한다.
        reject_reason = self.__seek_reject_reason(packet.start_time)
        if reject_reason is not None:
            self.send_message_rep_imdg(
                E_PROTOCOL_ID.SEEK_REP,
                ProtocolOwner.build(E_CATE.MESSAGE_BRIDGE, E_CATE.E_MESSAGE_BRIDGE.E_COMMON.MESSAGE_BRIDGE),
                response=make_response_info(E_CODE.INVALID_REQUEST, reject_reason),
            )
            return

        if self._state_machine is not None:
            self._state_machine.request(E_STREAMER_MANAGER_STATE.SEEK, dto=packet)

    def handle_seek_response(self, packet: InrSeekRep) -> None:
        # 먼저 끝난 센서도 seek하면 다시 송출한다. 센서별 메시지는 순서대로 오므로, 응답마다 지워야
        # seek 전에 온 종료 알림만 지우고 seek 뒤에 온 것은 남긴다.
        from protocol.protocol_owner import ProtocolOwner

        if packet.response is not None and packet.response.code == "OK":
            self._ended_sensors.discard(ProtocolOwner.get_process_name(packet.sender))

    def handle_seek_group_response(self, pair_state: E_PROTOCOL_PAIR_STATE, packets: list[IMessage]) -> None:
        from process_category.enum_category import E_CATE
        from protocol.protocol_code import E_CODE, make_response_info
        from protocol.protocol_meta import E_PROTOCOL_ID
        from protocol.protocol_owner import ProtocolOwner

        bridge = ProtocolOwner.build(
            E_CATE.MESSAGE_BRIDGE, E_CATE.E_MESSAGE_BRIDGE.E_COMMON.MESSAGE_BRIDGE
        )

        # 모듈은 seek하면 일시정지도 풀고 송출하므로, 일시정지 중에 받은 seek도 PLAY로 간다.
        # 응답을 보고 바로 온 요청이 거절되지 않게 응답보다 먼저 전환한다.
        self.__request_from(E_STREAMER_MANAGER_STATE.SEEK, E_STREAMER_MANAGER_STATE.PLAY)

        if pair_state == E_PROTOCOL_PAIR_STATE.ERROR:
            self.send_message_rep_imdg(
                E_PROTOCOL_ID.SEEK_REP, bridge,
                response=make_response_info(E_CODE.INVALID_REQUEST, "module error"),
            )
        else:
            self.send_message_rep_imdg(
                E_PROTOCOL_ID.SEEK_REP, bridge,
                response=make_response_info(E_CODE.OK),
            )

    def handle_close_request(self, packet: CloseReq) -> None:
        # Close는 어떤 state에서든 의미 있음(현재 활성 흐름 종료) — state 체크 생략하고 일단 CLOSE 진입.
        if self._state_machine is not None:
            self._state_machine.request(E_STREAMER_MANAGER_STATE.CLOSE, dto=packet)

    def handle_close_response(self, packet) -> None:
        # 매처 경로(handle_close_group_response)가 후처리 — 개별 handler는 no-op.
        pass

    def handle_close_group_response(self, pair_state: E_PROTOCOL_PAIR_STATE, packets: list[IMessage]) -> None:
        from process_category.enum_category import E_CATE
        from protocol.protocol_code import E_CODE, make_response_info
        from protocol.protocol_meta import E_PROTOCOL_ID
        from protocol.protocol_owner import ProtocolOwner

        bridge = ProtocolOwner.build(
            E_CATE.MESSAGE_BRIDGE, E_CATE.E_MESSAGE_BRIDGE.E_COMMON.MESSAGE_BRIDGE
        )

        if pair_state == E_PROTOCOL_PAIR_STATE.ERROR:
            self.send_message_rep_imdg(
                E_PROTOCOL_ID.CLOSE_REP, bridge,
                response=make_response_info(E_CODE.INVALID_REQUEST, "module error"),
            )
        else:
            self.send_message_rep_imdg(
                E_PROTOCOL_ID.CLOSE_REP, bridge,
                response=make_response_info(E_CODE.OK),
            )

        if self._state_machine is not None:
            self._state_machine.request(E_STREAMER_MANAGER_STATE.WAIT)

    def handle_stop_request(self, packet: StopReq) -> None:
        # Stop은 어떤 state에서든 의미 있음(현재 활성 흐름 종료) — state 체크 생략하고 일단 STOP 진입.
        if self._state_machine is not None:
            self._state_machine.request(E_STREAMER_MANAGER_STATE.STOP, dto=packet)

    def handle_stop_response(self, packet) -> None:
        # 매처 경로(handle_stop_group_response)가 후처리 — 개별 handler는 no-op.
        pass

    def handle_stop_group_response(self, pair_state: E_PROTOCOL_PAIR_STATE, packets: list[IMessage]) -> None:
        from process_category.enum_category import E_CATE
        from protocol.protocol_code import E_CODE, make_response_info
        from protocol.protocol_meta import E_PROTOCOL_ID
        from protocol.protocol_owner import ProtocolOwner

        bridge = ProtocolOwner.build(
            E_CATE.MESSAGE_BRIDGE, E_CATE.E_MESSAGE_BRIDGE.E_COMMON.MESSAGE_BRIDGE
        )

        error, self._stopping_error = self._stopping_error, None
        if error is not None and self.get_current_state_id() != E_STREAMER_MANAGER_STATE.STOP:
            self._play_failed = True
            self.send_message_noti_imdg(
                E_PROTOCOL_ID.PLAY_ERROR_NOTI, bridge, ProtocolOwner.get_process_name(error.sender), error.reason
            )
            return

        if pair_state == E_PROTOCOL_PAIR_STATE.ERROR:
            self.send_message_rep_imdg(
                E_PROTOCOL_ID.STOP_REP, bridge,
                response=make_response_info(E_CODE.INVALID_REQUEST, "module error"),
            )
        else:
            self.send_message_rep_imdg(
                E_PROTOCOL_ID.STOP_REP, bridge,
                response=make_response_info(E_CODE.OK),
            )

        if self._state_machine is not None:
            self._state_machine.request(E_STREAMER_MANAGER_STATE.WAIT)
