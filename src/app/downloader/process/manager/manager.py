from __future__ import annotations

from typing import Optional

from common.process.imdg_bus_process import ImdgBusProcess
from common.state.locked_state_machine import LockedStateMachine
from protocol.inr_protocol_matcher.inr_pair_state import E_PROTOCOL_PAIR_STATE
from protocol.message.imdg.replay.close import CloseReq
from protocol.message.imdg.replay.play import PlayReq
from protocol.message.imdg.replay.playable_list import PlayableListReq
from protocol.message.process.replay.playable_list import InrPlayableListRep
from protocol.message.imdg.replay.stop import StopReq
from protocol.message.message import IMessage
from protocol.section_element import SectionElementContainer
from sensor_category.sensor_category import SensorCategory

from app.downloader.process.manager.playable_listing import PlayableListing
from app.downloader.process.manager.state.state_enum import E_DOWNLOADER_MANAGER_STATE


class DownloaderManager(ImdgBusProcess):
    def __init__(self, app_name, process_name):
        super().__init__(app_name, process_name)
        # broadcast scatter-gather 응답 누적 매처 활성화
        # 매처가 발화한 group handler에서 후처리 일괄 수행 — PlayableState는 broadcast만.
        self.enable_inr_matcher()
        # 목록을 요청한 뒤 아직 Stop/Close로 초기화하지 않은 센서. 일부만 재생하거나 하나가 실패해도 나머지는
        # DOWNLOAD_READY나 DOWNLOAD에 남으므로, 다음 목록이 와도 지우지 않고 모아 둔다.
        self._active_sensors: list[str] = []
        self._playable_listing = PlayableListing()

    def add_active_sensors(self, sensors: list[str]) -> None:
        self._active_sensors = list(dict.fromkeys([*self._active_sensors, *sensors]))

    def get_active_sensors(self) -> list[str]:
        return self._active_sensors

    def on_init(self):
        # 상태 클래스가 DownloaderManager를 import하므로 맨 위에서 import하면 순환 import가 된다
        from app.downloader.process.manager.state.state_machine import DownloaderManagerStateMachine

        # super().on_init()이 리스너를 시작하므로, 요청을 받기 전에 상태 머신이 준비돼 있어야 한다
        self.set_state_machine(DownloaderManagerStateMachine(self))
        super().on_init()

    def __next_state_id(self) -> Optional[E_DOWNLOADER_MANAGER_STATE]:
        """아직 적용되지 않은 요청까지 반영한 상태. 현재 상태만 보면 방금 받은 Stop/Close를 다음 요청이 덮어쓴다."""
        assert isinstance(self._state_machine, LockedStateMachine)
        return self._state_machine.next_id

    def __request_from(self, expected: E_DOWNLOADER_MANAGER_STATE, target: E_DOWNLOADER_MANAGER_STATE) -> bool:
        """응답을 기다리는 사이 들어온 Stop/Close를 덮어쓰지 않고 전환한다."""
        assert isinstance(self._state_machine, LockedStateMachine)
        return self._state_machine.request_from(expected, target)

    def __finish_reset(self, state_id: E_DOWNLOADER_MANAGER_STATE, pair_state: E_PROTOCOL_PAIR_STATE) -> None:
        if self.__request_from(state_id, E_DOWNLOADER_MANAGER_STATE.WAIT) and pair_state != E_PROTOCOL_PAIR_STATE.ERROR:
            self._active_sensors = []

    @staticmethod
    def __unknown_sensor_reason(sensor_ids: list[str]) -> Optional[str]:
        """등록되지 않은 센서에는 보낼 큐가 없어, 상태를 바꾼 뒤 메인 루프에서 보내면 KeyError로 프로세스가 끝난다."""
        # 요청을 파싱할 때 타입은 검사하지 않아, 목록이 아니거나 문자열이 아닌 값도 들어온다
        # 빈 목록을 받으면 응답할 센서가 없어 끝없이 기다린다. 재생 요청의 null은 전달되면서 빈 목록으로 바뀐다
        if not isinstance(sensor_ids, list) or not sensor_ids:
            return f"unknown sensor: sensor_id_list must be a non-empty list, got {sensor_ids!r}"
        unknown = [
            str(sensor_id) for sensor_id in sensor_ids
            if not isinstance(sensor_id, str) or not SensorCategory.has(sensor_id)
        ]
        return f"unknown sensor: {', '.join(unknown)}" if unknown else None

    def handle_playable_list_request(self, packet: PlayableListReq) -> None:
        from process_category.enum_category import E_CATE
        from protocol.protocol_meta import E_PROTOCOL_ID
        from protocol.protocol_owner import ProtocolOwner
        from protocol.protocol_code import E_CODE, make_response_info

        unknown_sensor_reason = self.__unknown_sensor_reason(packet.sensor_id_list)
        # 목록만 받고 재생하지 않을 수 있으므로, 받아 둔 목록이 있어도 새 목록으로 바꿀 수 있게 한다
        listable = (E_DOWNLOADER_MANAGER_STATE.WAIT, E_DOWNLOADER_MANAGER_STATE.DOWNLOAD_READY)
        if self.__next_state_id() not in listable or unknown_sensor_reason:
            self.send_message_rep_imdg(
                E_PROTOCOL_ID.PLAYABLE_LIST_REP,
                ProtocolOwner.build(E_CATE.MESSAGE_BRIDGE, E_CATE.E_MESSAGE_BRIDGE.E_COMMON.MESSAGE_BRIDGE),
                None,
                None,
                response=make_response_info(E_CODE.INVALID_REQUEST, unknown_sensor_reason),
            )
            return

        if self._state_machine is not None:
            self._state_machine.request(E_DOWNLOADER_MANAGER_STATE.PLAYABLE, dto=packet)

    def handle_playable_list_response(self, packet: InrPlayableListRep) -> None:
        # 매처 경로(handle_playable_list_group_response)가 후처리 담당 — 개별 handler는 no-op.
        pass

    def handle_playable_list_group_response(self, pair_state: E_PROTOCOL_PAIR_STATE, packets: list[IMessage]) -> None:
        """모든 모듈의 INR_PLAYABLE_LIST_REP 도착 시 매처 인프라가 발화.

        교집합 계산 + PLAYABLE_LIST_REP 송신 + DOWNLOAD_READY 전이를 한 곳에서 수행.
        InnerQueueListener thread에서 실행되지만:
          - send_message_rep_imdg → redis-py thread-safe
          - request → 다음 메인 loop frame에 적용되는 reservation
        """
        from process_category.enum_category import E_CATE
        from protocol.message.process.replay.playable_list import InrPlayableListRep
        from protocol.protocol_code import E_CODE, make_response_info
        from protocol.protocol_meta import E_PROTOCOL_ID
        from protocol.protocol_owner import ProtocolOwner

        bridge = ProtocolOwner.build(
            E_CATE.MESSAGE_BRIDGE, E_CATE.E_MESSAGE_BRIDGE.E_COMMON.MESSAGE_BRIDGE
        )

        # 1) ERROR — INVALID_REQUEST 응답 후 WAIT 복귀
        if pair_state == E_PROTOCOL_PAIR_STATE.ERROR:
            # Close가 먼저 왔으면 이미 취소로 응답했다.
            if not self.__request_from(E_DOWNLOADER_MANAGER_STATE.PLAYABLE, E_DOWNLOADER_MANAGER_STATE.WAIT):
                return
            self.send_message_rep_imdg(
                E_PROTOCOL_ID.PLAYABLE_LIST_REP, bridge, None, None,
                response=make_response_info(E_CODE.INVALID_REQUEST, "module error"),
            )
            return

        # 2) COMPLEATE — packets에서 sensor별 sections를 1초 grid로 펼치기 + N-way 교집합.
        # base 직렬화 helper가 from_json 시점에 section_list를 list[SectionElement]로 복원하므로
        # 더이상 dict 분기 필요 없음.
        one_dim_lists: list[list[str]] = []
        sensor_ids: list[str] = []
        for packet in packets:
            assert isinstance(packet, InrPlayableListRep)
            sensor_ids.append(packet.sensor_id)
            one_dim_lists.append(
                SectionElementContainer(packet.section_list).convert_one_dimensional_list()
            )

        playable_list = SectionElementContainer.calculate_intersection(*one_dim_lists)

        # 3) DOWNLOAD_READY 전이 (reservation — 다음 메인 frame에 적용됨). Close가 먼저 왔으면 이미 취소로 응답했다.
        # 재생 요청은 다른 스레드에서 오므로, DOWNLOAD_READY가 보이기 전에 새 목록으로 바뀌어 있도록 함께 잠근다.
        assert isinstance(self._state_machine, LockedStateMachine)
        with self._state_machine.lock:
            if not self.__request_from(E_DOWNLOADER_MANAGER_STATE.PLAYABLE, E_DOWNLOADER_MANAGER_STATE.DOWNLOAD_READY):
                return
            self._playable_listing = PlayableListing(sensor_ids, playable_list)

        # 4) PLAYABLE_LIST_REP 송신
        self.send_message_rep_imdg(
            E_PROTOCOL_ID.PLAYABLE_LIST_REP,
            bridge,
            sensor_ids,
            playable_list,
            response=make_response_info(E_CODE.OK),
        )

    def handle_play_request(self, packet: PlayReq) -> None:
        from process_category.enum_category import E_CATE
        from protocol.protocol_code import E_CODE, make_response_info
        from protocol.protocol_meta import E_PROTOCOL_ID
        from protocol.protocol_owner import ProtocolOwner

        # BRIDGE-orchestrated 흐름만 처리. REST 직접 broadcast나 타 receiver 무시.
        if not ProtocolOwner.is_owner(packet.sender, E_CATE.MESSAGE_BRIDGE):
            return
        if not ProtocolOwner.is_owner(packet.receiver, E_CATE.DOWNLOADER):
            return

        is_ready = self.__next_state_id() == E_DOWNLOADER_MANAGER_STATE.DOWNLOAD_READY
        reject_reason = self.__unknown_sensor_reason(packet.sensor_id_list)
        if is_ready and reject_reason is None:
            reject_reason = self._playable_listing.reject_reason(packet)
        if not is_ready or reject_reason:
            self.send_message_rep_imdg(
                E_PROTOCOL_ID.PLAY_REP,
                ProtocolOwner.build(E_CATE.MESSAGE_BRIDGE, E_CATE.E_MESSAGE_BRIDGE.E_COMMON.MESSAGE_BRIDGE),
                response=make_response_info(E_CODE.INVALID_REQUEST, reject_reason),
            )
            return

        if self._state_machine is not None:
            self._state_machine.request(E_DOWNLOADER_MANAGER_STATE.DOWNLOAD, dto=packet)

    def handle_play_response(self, packet) -> None:
        # 매처 경로(handle_play_group_response)가 후처리 — 개별 handler는 no-op.
        pass

    def handle_play_group_response(self, pair_state: E_PROTOCOL_PAIR_STATE, packets: list[IMessage]) -> None:
        """모든 모듈의 INR_PLAY_REP 도착 시 매처 인프라가 발화.

        PLAY_REP 송신 + WAIT 복귀를 한 곳에서 수행.
        InnerQueueListener thread에서 실행되지만:
          - send_message_rep_imdg → redis-py thread-safe
          - request → 다음 메인 loop frame에 적용되는 reservation
        """
        from process_category.enum_category import E_CATE
        from protocol.protocol_code import E_CODE, make_response_info
        from protocol.protocol_meta import E_PROTOCOL_ID
        from protocol.protocol_owner import ProtocolOwner

        bridge = ProtocolOwner.build(
            E_CATE.MESSAGE_BRIDGE, E_CATE.E_MESSAGE_BRIDGE.E_COMMON.MESSAGE_BRIDGE
        )

        self.__request_from(E_DOWNLOADER_MANAGER_STATE.DOWNLOAD, E_DOWNLOADER_MANAGER_STATE.WAIT)

        if pair_state == E_PROTOCOL_PAIR_STATE.ERROR:
            self.send_message_rep_imdg(
                E_PROTOCOL_ID.PLAY_REP, bridge,
                response=make_response_info(E_CODE.INVALID_REQUEST, "module error"),
            )
        else:
            self.send_message_rep_imdg(
                E_PROTOCOL_ID.PLAY_REP, bridge,
                response=make_response_info(E_CODE.OK),
            )

    def handle_close_request(self, packet: CloseReq) -> None:
        from process_category.enum_category import E_CATE
        from protocol.protocol_code import E_CODE, make_response_info
        from protocol.protocol_meta import E_PROTOCOL_ID
        from protocol.protocol_owner import ProtocolOwner

        # Close는 어떤 state에서든 의미 있음(현재 활성 흐름 종료) — state 체크 생략하고 일단 CLOSE 진입.
        # 찾던 목록은 버려지므로 기다리는 쪽에 취소를 알린다.
        if self.__next_state_id() == E_DOWNLOADER_MANAGER_STATE.PLAYABLE:
            self.send_message_rep_imdg(
                E_PROTOCOL_ID.PLAYABLE_LIST_REP,
                ProtocolOwner.build(E_CATE.MESSAGE_BRIDGE, E_CATE.E_MESSAGE_BRIDGE.E_COMMON.MESSAGE_BRIDGE),
                None,
                None,
                response=make_response_info(E_CODE.INVALID_REQUEST, "cancelled by close"),
            )
        if self._state_machine is not None:
            self._state_machine.request(E_DOWNLOADER_MANAGER_STATE.CLOSE, dto=packet)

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

        self.__finish_reset(E_DOWNLOADER_MANAGER_STATE.CLOSE, pair_state)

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

    def handle_stop_request(self, packet: StopReq) -> None:
        # 센서 하나가 실패하면 Manager는 WAIT로 돌아오지만 나머지 센서는 계속 내려받으므로 WAIT에서도 정지를 보낸다.
        stoppable = (E_DOWNLOADER_MANAGER_STATE.DOWNLOAD, E_DOWNLOADER_MANAGER_STATE.WAIT)
        if self.__next_state_id() in stoppable and self._state_machine is not None:
            self._state_machine.request(E_DOWNLOADER_MANAGER_STATE.STOP, dto=packet)
            return
        # 재생 중에 다음 목록을 받아 두고 정지한 뒤 재생할 수 있게, 목록을 찾거나 받아 둔 상태는 바꾸지 않는다.
        self.handle_stop_group_response(E_PROTOCOL_PAIR_STATE.COMPLEATE, [])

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

        self.__finish_reset(E_DOWNLOADER_MANAGER_STATE.STOP, pair_state)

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
