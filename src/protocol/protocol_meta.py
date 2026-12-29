from __future__ import annotations

from dataclasses import dataclass, field
from enum import Enum
from typing import Any, Callable, Dict, Mapping

from python_library.process.process import IProcess
from python_library.singleton.singleton import Singleton

from protocol.inr_protocol_matcher.inr_pair_state import E_PROTOCOL_PAIR_STATE
from protocol.message.message import IMessage
from protocol.protocol_wrapper import ProtocolWrapper

ReceiverKey = Any
FactoryFn = Callable[..., IMessage]
DecoderFn = Callable[[str], IMessage]
HandlerFn = Callable[[IProcess, ProtocolWrapper, IMessage], Any]
GroupHandlerFn = Callable[[IProcess, E_PROTOCOL_PAIR_STATE, list[IMessage]], Any]


class E_PROTOCOL_ID(Enum):
    PD_PLAYABLE_LIST_REQ = "PD_100"
    PD_PLAYABLE_LIST_REP = "PD_101"
    PLAYABLE_LIST_REQ = "100"
    PLAYABLE_LIST_REP = "101"
    INR_PLAYABLE_LIST_REQ = "-100"
    INR_PLAYABLE_LIST_REP = "-101"

    PD_PLAY_REQ = "PD_200"
    PD_PLAY_REP = "PD_201"
    PLAY_REQ = "200"
    PLAY_REP = "201"
    INR_PLAY_REQ = "-200"
    INR_PLAY_REP = "-201"
    INR_PLAY_END_NOTI = "-202"
    PD_PLAY_ERROR_NOTI = "PD_203"
    PLAY_ERROR_NOTI = "203"
    INR_PLAY_ERROR_NOTI = "-203"

    PD_PAUSE_REQ = "PD_400"
    PD_PAUSE_REP = "PD_401"
    PAUSE_REQ = "400"
    PAUSE_REP = "401"
    INR_PAUSE_REQ = "-400"
    INR_PAUSE_REP = "-401"

    PD_SEEK_REQ = "PD_500"
    PD_SEEK_REP = "PD_501"
    SEEK_REQ = "500"
    SEEK_REP = "501"
    INR_SEEK_REQ = "-500"
    INR_SEEK_REP = "-501"

    PD_CLOSE_REQ = "PD_300"
    PD_CLOSE_REP = "PD_301"
    CLOSE_REQ = "300"
    CLOSE_REP = "301"
    INR_CLOSE_REQ = "-300"
    INR_CLOSE_REP = "-301"

    PD_STOP_REQ = "PD_600"
    PD_STOP_REP = "PD_601"
    STOP_REQ = "600"
    STOP_REP = "601"
    INR_STOP_REQ = "-600"
    INR_STOP_REP = "-601"


@dataclass(frozen=True)
class ProtocolEntry:
    factory: FactoryFn
    decoder: DecoderFn
    receive_handlers: Mapping[ReceiverKey, HandlerFn] = field(default_factory=dict)
    inr_group_receive_handlers: Mapping[ReceiverKey, GroupHandlerFn] = field(default_factory=dict)


class ProtocolMeta(Singleton):
    """Protocol registry singleton.

    Usage:
      ProtocolMeta.instance().get_receive_handler(E_PROTOCOL_ID.PLAYABLE_LIST_REQ, E_CATE.DOWNLOADER)
    """

    def __init__(self) -> None:
        self.table: Dict[E_PROTOCOL_ID, ProtocolEntry] = {}
        self._register_protocols()

    # ---------------------------
    # Register (private)
    # ---------------------------
    def _register(self, protocol_id: E_PROTOCOL_ID, entry: ProtocolEntry) -> None:
        if protocol_id in self.table:
            raise KeyError(f"Protocol already registered: {protocol_id}")
        self.table[protocol_id] = entry

    def _register_protocols(self) -> None:
        from process_category.enum_category import E_CATE
        from protocol.message.external.replay.close import PDCloseReq, PDCloseRep
        from protocol.message.external.replay.pause import PDPauseReq, PDPauseRep
        from protocol.message.external.replay.play import PDPlayReq, PDPlayRep, PDPlayErrorNoti
        from protocol.message.external.replay.playable_list import PDPlayableListReq, PDPlayableListRep
        from protocol.message.external.replay.seek import PDSeekReq, PDSeekRep
        from protocol.message.external.replay.stop import PDStopReq, PDStopRep
        from protocol.message.imdg.replay.close import CloseReq, CloseRep
        from protocol.message.imdg.replay.pause import PauseReq, PauseRep
        from protocol.message.imdg.replay.play import PlayReq, PlayRep, PlayErrorNoti
        from protocol.message.imdg.replay.playable_list import PlayableListReq, PlayableListRep
        from protocol.message.imdg.replay.seek import SeekReq, SeekRep
        from protocol.message.imdg.replay.stop import StopReq, StopRep
        from protocol.message.process.replay.close import InrCloseReq, InrCloseRep
        from protocol.message.process.replay.pause import InrPauseReq, InrPauseRep
        from protocol.message.process.replay.play import InrPlayReq, InrPlayRep, InrPlayEndNoti, InrPlayErrorNoti
        from protocol.message.process.replay.playable_list import InrPlayableListReq, InrPlayableListRep
        from protocol.message.process.replay.seek import InrSeekReq, InrSeekRep
        from protocol.message.process.replay.stop import InrStopReq, InrStopRep
        from protocol.protocol_handler import ProtocolHandler

        # ===== PlayableList 3계층 =====

        # PD_PLAYABLE_LIST_REQ → REST_SERVER
        self._register(
            E_PROTOCOL_ID.PD_PLAYABLE_LIST_REQ,
            ProtocolEntry(
                factory=lambda sender, receiver, vehicle_id, sensor_id_list, start_time, end_time: PDPlayableListReq(
                    protocol_id=E_PROTOCOL_ID.PD_PLAYABLE_LIST_REQ.value,
                    sender=sender,
                    receiver=receiver,
                    vehicle_id=vehicle_id,
                    sensor_id_list=sensor_id_list,
                    start_time=start_time,
                    end_time=end_time,
                ),
                decoder=PDPlayableListReq.from_json,
                receive_handlers={
                    E_CATE.REST_SERVER: ProtocolHandler.pd_playable_list_request,
                },
            ),
        )

        # PD_PLAYABLE_LIST_REP → REST_SERVER (socket.io broadcast)
        self._register(
            E_PROTOCOL_ID.PD_PLAYABLE_LIST_REP,
            ProtocolEntry(
                factory=lambda sender, receiver, sensor_id_list, section_list, code, code_nm, reason: PDPlayableListRep(
                    protocol_id=E_PROTOCOL_ID.PD_PLAYABLE_LIST_REP.value,
                    sender=sender,
                    receiver=receiver,
                    sensor_id_list=sensor_id_list if sensor_id_list is not None else [],
                    section_list=section_list if section_list is not None else [],
                    code=code,
                    code_nm=code_nm,
                    reason=reason,
                ),
                decoder=PDPlayableListRep.from_json,
                receive_handlers={
                    E_CATE.REST_SERVER: ProtocolHandler.pd_playable_list_response,
                },
            ),
        )

        # PLAYABLE_LIST_REQ → MESSAGE_BRIDGE / DOWNLOADER
        self._register(
            E_PROTOCOL_ID.PLAYABLE_LIST_REQ,
            ProtocolEntry(
                factory=lambda sender, receiver, vehicle_id, sensor_id_list, start_time, end_time: PlayableListReq(
                    protocol_id=E_PROTOCOL_ID.PLAYABLE_LIST_REQ.value,
                    sender=sender,
                    receiver=receiver,
                    vehicle_id=vehicle_id,
                    sensor_id_list=sensor_id_list,
                    start_time=start_time,
                    end_time=end_time,
                ),
                decoder=PlayableListReq.from_json,
                receive_handlers={
                    E_CATE.MESSAGE_BRIDGE: ProtocolHandler.bridge_playable_list_request,
                    E_CATE.DOWNLOADER: ProtocolHandler.downloader_playable_list_request,
                },
            ),
        )

        # PLAYABLE_LIST_REP → MESSAGE_BRIDGE
        self._register(
            E_PROTOCOL_ID.PLAYABLE_LIST_REP,
            ProtocolEntry(
                factory=lambda sender, receiver, sensor_id_list, section_list, response: PlayableListRep(
                    protocol_id=E_PROTOCOL_ID.PLAYABLE_LIST_REP.value,
                    sender=sender,
                    receiver=receiver,
                    sensor_id_list=sensor_id_list if sensor_id_list is not None else [],
                    section_list=section_list if section_list is not None else [],
                    response=response,
                ),
                decoder=PlayableListRep.from_json,
                receive_handlers={
                    E_CATE.MESSAGE_BRIDGE: ProtocolHandler.bridge_playable_list_response,
                },
            ),
        )

        # INR_PLAYABLE_LIST_REQ → DOWNLOADER (Module)
        self._register(
            E_PROTOCOL_ID.INR_PLAYABLE_LIST_REQ,
            ProtocolEntry(
                factory=lambda sender, receiver, vehicle_id, start_time, end_time: InrPlayableListReq(
                    protocol_id=E_PROTOCOL_ID.INR_PLAYABLE_LIST_REQ.value,
                    sender=sender,
                    receiver=receiver,
                    vehicle_id=vehicle_id,
                    start_time=start_time,
                    end_time=end_time,
                ),
                decoder=InrPlayableListReq.from_json,
                receive_handlers={
                    E_CATE.DOWNLOADER: ProtocolHandler.inr_downloader_playable_list_request,
                },
            ),
        )

        # INR_PLAYABLE_LIST_REP → DOWNLOADER (Manager) + group
        self._register(
            E_PROTOCOL_ID.INR_PLAYABLE_LIST_REP,
            ProtocolEntry(
                factory=lambda sender, receiver, sensor_id, section_list, response: InrPlayableListRep(
                    protocol_id=E_PROTOCOL_ID.INR_PLAYABLE_LIST_REP.value,
                    sender=sender,
                    receiver=receiver,
                    sensor_id=sensor_id,
                    section_list=section_list if section_list is not None else [],
                    response=response,
                ),
                decoder=InrPlayableListRep.from_json,
                receive_handlers={
                    E_CATE.DOWNLOADER: ProtocolHandler.inr_downloader_playable_list_response,
                },
                inr_group_receive_handlers={
                    E_CATE.DOWNLOADER: ProtocolHandler.inr_downloader_playable_list_response_group,
                },
            ),
        )

        # ===== Play 3계층 =====

        # PD_PLAY_REQ → REST_SERVER
        self._register(
            E_PROTOCOL_ID.PD_PLAY_REQ,
            ProtocolEntry(
                factory=lambda sender, receiver, section_id, vehicle_id, sensor_id_list, start_time, end_time: PDPlayReq(
                    protocol_id=E_PROTOCOL_ID.PD_PLAY_REQ.value,
                    sender=sender,
                    receiver=receiver,
                    section_id=section_id,
                    vehicle_id=vehicle_id,
                    sensor_id_list=sensor_id_list if sensor_id_list is not None else [],
                    start_time=start_time,
                    end_time=end_time,
                ),
                decoder=PDPlayReq.from_json,
                receive_handlers={
                    E_CATE.REST_SERVER: ProtocolHandler.pd_play_request,
                },
            ),
        )

        # PD_PLAY_REP → REST_SERVER (socket.io broadcast)
        self._register(
            E_PROTOCOL_ID.PD_PLAY_REP,
            ProtocolEntry(
                factory=lambda sender, receiver, code, code_nm, reason: PDPlayRep(
                    protocol_id=E_PROTOCOL_ID.PD_PLAY_REP.value,
                    sender=sender,
                    receiver=receiver,
                    code=code,
                    code_nm=code_nm,
                    reason=reason,
                ),
                decoder=PDPlayRep.from_json,
                receive_handlers={
                    E_CATE.REST_SERVER: ProtocolHandler.pd_play_response,
                },
            ),
        )

        # PLAY_REQ → BRIDGE / STREAMER / DOWNLOADER (broadcast dispatch — BRIDGE 외엔 sender filter로 차단)
        self._register(
            E_PROTOCOL_ID.PLAY_REQ,
            ProtocolEntry(
                factory=lambda sender, receiver, section_id, vehicle_id, sensor_id_list, start_time, end_time: PlayReq(
                    protocol_id=E_PROTOCOL_ID.PLAY_REQ.value,
                    sender=sender,
                    receiver=receiver,
                    section_id=section_id,
                    vehicle_id=vehicle_id,
                    sensor_id_list=sensor_id_list if sensor_id_list is not None else [],
                    start_time=start_time,
                    end_time=end_time,
                ),
                decoder=PlayReq.from_json,
                receive_handlers={
                    E_CATE.MESSAGE_BRIDGE: ProtocolHandler.bridge_play_request,
                    E_CATE.STREAMER: ProtocolHandler.streamer_play_request,
                    E_CATE.DOWNLOADER: ProtocolHandler.downloader_play_request,
                },
            ),
        )

        # PLAY_REP → MESSAGE_BRIDGE
        self._register(
            E_PROTOCOL_ID.PLAY_REP,
            ProtocolEntry(
                factory=lambda sender, receiver, response=None: PlayRep(
                    protocol_id=E_PROTOCOL_ID.PLAY_REP.value,
                    sender=sender,
                    receiver=receiver,
                    response=response,
                ),
                decoder=PlayRep.from_json,
                receive_handlers={
                    E_CATE.MESSAGE_BRIDGE: ProtocolHandler.bridge_play_response,
                },
            ),
        )

        # INR_PLAY_REQ → STREAMER (Module) / DOWNLOADER (Module)
        self._register(
            E_PROTOCOL_ID.INR_PLAY_REQ,
            ProtocolEntry(
                factory=lambda sender, receiver, section_id, vehicle_id, start_time, end_time: InrPlayReq(
                    protocol_id=E_PROTOCOL_ID.INR_PLAY_REQ.value,
                    sender=sender,
                    receiver=receiver,
                    section_id=section_id,
                    vehicle_id=vehicle_id,
                    start_time=start_time,
                    end_time=end_time,
                ),
                decoder=InrPlayReq.from_json,
                receive_handlers={
                    E_CATE.STREAMER: ProtocolHandler.inr_streamer_play_request,
                    E_CATE.DOWNLOADER: ProtocolHandler.inr_downloader_play_request,
                },
            ),
        )

        # INR_PLAY_REP → STREAMER (Manager) / DOWNLOADER (Manager) + group
        self._register(
            E_PROTOCOL_ID.INR_PLAY_REP,
            ProtocolEntry(
                factory=lambda sender, receiver, response=None: InrPlayRep(
                    protocol_id=E_PROTOCOL_ID.INR_PLAY_REP.value,
                    sender=sender,
                    receiver=receiver,
                    response=response,
                ),
                decoder=InrPlayRep.from_json,
                receive_handlers={
                    E_CATE.STREAMER: ProtocolHandler.inr_streamer_play_response,
                    E_CATE.DOWNLOADER: ProtocolHandler.inr_downloader_play_response,
                },
                inr_group_receive_handlers={
                    E_CATE.STREAMER: ProtocolHandler.inr_streamer_play_response_group,
                    E_CATE.DOWNLOADER: ProtocolHandler.inr_downloader_play_response_group,
                },
            ),
        )

        # INR_PLAY_END_NOTI → STREAMER (Manager)
        self._register(
            E_PROTOCOL_ID.INR_PLAY_END_NOTI,
            ProtocolEntry(
                factory=lambda sender, receiver: InrPlayEndNoti(
                    protocol_id=E_PROTOCOL_ID.INR_PLAY_END_NOTI.value,
                    sender=sender,
                    receiver=receiver,
                ),
                decoder=InrPlayEndNoti.from_json,
                receive_handlers={
                    E_CATE.STREAMER: ProtocolHandler.inr_streamer_play_end_noti,
                },
            ),
        )

        # PD_PLAY_ERROR_NOTI → REST_SERVER (socket.io broadcast)
        self._register(
            E_PROTOCOL_ID.PD_PLAY_ERROR_NOTI,
            ProtocolEntry(
                factory=lambda sender, receiver, sensor_id, reason: PDPlayErrorNoti(
                    protocol_id=E_PROTOCOL_ID.PD_PLAY_ERROR_NOTI.value,
                    sender=sender,
                    receiver=receiver,
                    sensor_id=sensor_id,
                    reason=reason,
                ),
                decoder=PDPlayErrorNoti.from_json,
                receive_handlers={
                    E_CATE.REST_SERVER: ProtocolHandler.pd_play_error_noti,
                },
            ),
        )

        # PLAY_ERROR_NOTI → MESSAGE_BRIDGE
        self._register(
            E_PROTOCOL_ID.PLAY_ERROR_NOTI,
            ProtocolEntry(
                factory=lambda sender, receiver, sensor_id, reason: PlayErrorNoti(
                    protocol_id=E_PROTOCOL_ID.PLAY_ERROR_NOTI.value,
                    sender=sender,
                    receiver=receiver,
                    sensor_id=sensor_id,
                    reason=reason,
                ),
                decoder=PlayErrorNoti.from_json,
                receive_handlers={
                    E_CATE.MESSAGE_BRIDGE: ProtocolHandler.bridge_play_error_noti,
                },
            ),
        )

        # INR_PLAY_ERROR_NOTI → STREAMER (Manager)
        self._register(
            E_PROTOCOL_ID.INR_PLAY_ERROR_NOTI,
            ProtocolEntry(
                factory=lambda sender, receiver, reason: InrPlayErrorNoti(
                    protocol_id=E_PROTOCOL_ID.INR_PLAY_ERROR_NOTI.value,
                    sender=sender,
                    receiver=receiver,
                    reason=reason,
                ),
                decoder=InrPlayErrorNoti.from_json,
                receive_handlers={
                    E_CATE.STREAMER: ProtocolHandler.inr_streamer_play_error_noti,
                },
            ),
        )

        # ===== Pause 3계층 =====

        # PD_PAUSE_REQ → REST_SERVER
        self._register(
            E_PROTOCOL_ID.PD_PAUSE_REQ,
            ProtocolEntry(
                factory=lambda sender, receiver: PDPauseReq(
                    protocol_id=E_PROTOCOL_ID.PD_PAUSE_REQ.value,
                    sender=sender,
                    receiver=receiver,
                ),
                decoder=PDPauseReq.from_json,
                receive_handlers={
                    E_CATE.REST_SERVER: ProtocolHandler.pd_pause_request,
                },
            ),
        )

        # PD_PAUSE_REP → REST_SERVER (socket.io broadcast)
        self._register(
            E_PROTOCOL_ID.PD_PAUSE_REP,
            ProtocolEntry(
                factory=lambda sender, receiver, code, code_nm, reason: PDPauseRep(
                    protocol_id=E_PROTOCOL_ID.PD_PAUSE_REP.value,
                    sender=sender,
                    receiver=receiver,
                    code=code,
                    code_nm=code_nm,
                    reason=reason,
                ),
                decoder=PDPauseRep.from_json,
                receive_handlers={
                    E_CATE.REST_SERVER: ProtocolHandler.pd_pause_response,
                },
            ),
        )

        # PAUSE_REQ → BRIDGE / STREAMER (DOWNLOADER 무관 — 재생 흐름 전용)
        self._register(
            E_PROTOCOL_ID.PAUSE_REQ,
            ProtocolEntry(
                factory=lambda sender, receiver: PauseReq(
                    protocol_id=E_PROTOCOL_ID.PAUSE_REQ.value,
                    sender=sender,
                    receiver=receiver,
                ),
                decoder=PauseReq.from_json,
                receive_handlers={
                    E_CATE.MESSAGE_BRIDGE: ProtocolHandler.bridge_pause_request,
                    E_CATE.STREAMER: ProtocolHandler.streamer_pause_request,
                },
            ),
        )

        # PAUSE_REP → MESSAGE_BRIDGE
        self._register(
            E_PROTOCOL_ID.PAUSE_REP,
            ProtocolEntry(
                factory=lambda sender, receiver, response=None: PauseRep(
                    protocol_id=E_PROTOCOL_ID.PAUSE_REP.value,
                    sender=sender,
                    receiver=receiver,
                    response=response,
                ),
                decoder=PauseRep.from_json,
                receive_handlers={
                    E_CATE.MESSAGE_BRIDGE: ProtocolHandler.bridge_pause_response,
                },
            ),
        )

        # INR_PAUSE_REQ → STREAMER (Module) — DOWNLOADER 무관 (재생 흐름 전용)
        self._register(
            E_PROTOCOL_ID.INR_PAUSE_REQ,
            ProtocolEntry(
                factory=lambda sender, receiver: InrPauseReq(
                    protocol_id=E_PROTOCOL_ID.INR_PAUSE_REQ.value,
                    sender=sender,
                    receiver=receiver,
                ),
                decoder=InrPauseReq.from_json,
                receive_handlers={
                    E_CATE.STREAMER: ProtocolHandler.inr_streamer_pause_request,
                },
            ),
        )

        # INR_PAUSE_REP → STREAMER (Manager) / DOWNLOADER (Manager) + group
        self._register(
            E_PROTOCOL_ID.INR_PAUSE_REP,
            ProtocolEntry(
                factory=lambda sender, receiver, response=None: InrPauseRep(
                    protocol_id=E_PROTOCOL_ID.INR_PAUSE_REP.value,
                    sender=sender,
                    receiver=receiver,
                    response=response,
                ),
                decoder=InrPauseRep.from_json,
                receive_handlers={
                    E_CATE.STREAMER: ProtocolHandler.inr_streamer_pause_response,
                },
                inr_group_receive_handlers={
                    E_CATE.STREAMER: ProtocolHandler.inr_streamer_pause_response_group,
                },
            ),
        )

        # ===== Seek 3계층 =====

        # PD_SEEK_REQ → REST_SERVER
        self._register(
            E_PROTOCOL_ID.PD_SEEK_REQ,
            ProtocolEntry(
                factory=lambda sender, receiver, start_time: PDSeekReq(
                    protocol_id=E_PROTOCOL_ID.PD_SEEK_REQ.value,
                    sender=sender,
                    receiver=receiver,
                    start_time=start_time,
                ),
                decoder=PDSeekReq.from_json,
                receive_handlers={
                    E_CATE.REST_SERVER: ProtocolHandler.pd_seek_request,
                },
            ),
        )

        # PD_SEEK_REP → REST_SERVER (socket.io broadcast)
        self._register(
            E_PROTOCOL_ID.PD_SEEK_REP,
            ProtocolEntry(
                factory=lambda sender, receiver, code, code_nm, reason: PDSeekRep(
                    protocol_id=E_PROTOCOL_ID.PD_SEEK_REP.value,
                    sender=sender,
                    receiver=receiver,
                    code=code,
                    code_nm=code_nm,
                    reason=reason,
                ),
                decoder=PDSeekRep.from_json,
                receive_handlers={
                    E_CATE.REST_SERVER: ProtocolHandler.pd_seek_response,
                },
            ),
        )

        # SEEK_REQ → BRIDGE / STREAMER (DOWNLOADER 무관 — 재생 흐름 전용)
        self._register(
            E_PROTOCOL_ID.SEEK_REQ,
            ProtocolEntry(
                factory=lambda sender, receiver, start_time: SeekReq(
                    protocol_id=E_PROTOCOL_ID.SEEK_REQ.value,
                    sender=sender,
                    receiver=receiver,
                    start_time=start_time,
                ),
                decoder=SeekReq.from_json,
                receive_handlers={
                    E_CATE.MESSAGE_BRIDGE: ProtocolHandler.bridge_seek_request,
                    E_CATE.STREAMER: ProtocolHandler.streamer_seek_request,
                },
            ),
        )

        # SEEK_REP → MESSAGE_BRIDGE
        self._register(
            E_PROTOCOL_ID.SEEK_REP,
            ProtocolEntry(
                factory=lambda sender, receiver, response=None: SeekRep(
                    protocol_id=E_PROTOCOL_ID.SEEK_REP.value,
                    sender=sender,
                    receiver=receiver,
                    response=response,
                ),
                decoder=SeekRep.from_json,
                receive_handlers={
                    E_CATE.MESSAGE_BRIDGE: ProtocolHandler.bridge_seek_response,
                },
            ),
        )

        # INR_SEEK_REQ → STREAMER (Module) — DOWNLOADER 무관 (재생 흐름 전용)
        self._register(
            E_PROTOCOL_ID.INR_SEEK_REQ,
            ProtocolEntry(
                factory=lambda sender, receiver, start_time: InrSeekReq(
                    protocol_id=E_PROTOCOL_ID.INR_SEEK_REQ.value,
                    sender=sender,
                    receiver=receiver,
                    start_time=start_time,
                ),
                decoder=InrSeekReq.from_json,
                receive_handlers={
                    E_CATE.STREAMER: ProtocolHandler.inr_streamer_seek_request,
                },
            ),
        )

        # INR_SEEK_REP → STREAMER (Manager) / DOWNLOADER (Manager) + group
        self._register(
            E_PROTOCOL_ID.INR_SEEK_REP,
            ProtocolEntry(
                factory=lambda sender, receiver, response=None: InrSeekRep(
                    protocol_id=E_PROTOCOL_ID.INR_SEEK_REP.value,
                    sender=sender,
                    receiver=receiver,
                    response=response,
                ),
                decoder=InrSeekRep.from_json,
                receive_handlers={
                    E_CATE.STREAMER: ProtocolHandler.inr_streamer_seek_response,
                },
                inr_group_receive_handlers={
                    E_CATE.STREAMER: ProtocolHandler.inr_streamer_seek_response_group,
                },
            ),
        )

        # ===== Close 3계층 =====

        # PD_CLOSE_REQ → REST_SERVER
        self._register(
            E_PROTOCOL_ID.PD_CLOSE_REQ,
            ProtocolEntry(
                factory=lambda sender, receiver: PDCloseReq(
                    protocol_id=E_PROTOCOL_ID.PD_CLOSE_REQ.value,
                    sender=sender,
                    receiver=receiver,
                ),
                decoder=PDCloseReq.from_json,
                receive_handlers={
                    E_CATE.REST_SERVER: ProtocolHandler.pd_close_request,
                },
            ),
        )

        # PD_CLOSE_REP → REST_SERVER (socket.io broadcast)
        self._register(
            E_PROTOCOL_ID.PD_CLOSE_REP,
            ProtocolEntry(
                factory=lambda sender, receiver, code, code_nm, reason: PDCloseRep(
                    protocol_id=E_PROTOCOL_ID.PD_CLOSE_REP.value,
                    sender=sender,
                    receiver=receiver,
                    code=code,
                    code_nm=code_nm,
                    reason=reason,
                ),
                decoder=PDCloseRep.from_json,
                receive_handlers={
                    E_CATE.REST_SERVER: ProtocolHandler.pd_close_response,
                },
            ),
        )

        # CLOSE_REQ → BRIDGE / STREAMER / DOWNLOADER
        self._register(
            E_PROTOCOL_ID.CLOSE_REQ,
            ProtocolEntry(
                factory=lambda sender, receiver: CloseReq(
                    protocol_id=E_PROTOCOL_ID.CLOSE_REQ.value,
                    sender=sender,
                    receiver=receiver,
                ),
                decoder=CloseReq.from_json,
                receive_handlers={
                    E_CATE.MESSAGE_BRIDGE: ProtocolHandler.bridge_close_request,
                    E_CATE.STREAMER: ProtocolHandler.streamer_close_request,
                    E_CATE.DOWNLOADER: ProtocolHandler.downloader_close_request,
                },
            ),
        )

        # CLOSE_REP → MESSAGE_BRIDGE
        self._register(
            E_PROTOCOL_ID.CLOSE_REP,
            ProtocolEntry(
                factory=lambda sender, receiver, response=None: CloseRep(
                    protocol_id=E_PROTOCOL_ID.CLOSE_REP.value,
                    sender=sender,
                    receiver=receiver,
                    response=response,
                ),
                decoder=CloseRep.from_json,
                receive_handlers={
                    E_CATE.MESSAGE_BRIDGE: ProtocolHandler.bridge_close_response,
                },
            ),
        )

        # INR_CLOSE_REQ → STREAMER (Module) / DOWNLOADER (Module)
        self._register(
            E_PROTOCOL_ID.INR_CLOSE_REQ,
            ProtocolEntry(
                factory=lambda sender, receiver: InrCloseReq(
                    protocol_id=E_PROTOCOL_ID.INR_CLOSE_REQ.value,
                    sender=sender,
                    receiver=receiver,
                ),
                decoder=InrCloseReq.from_json,
                receive_handlers={
                    E_CATE.STREAMER: ProtocolHandler.inr_streamer_close_request,
                    E_CATE.DOWNLOADER: ProtocolHandler.inr_downloader_close_request,
                },
            ),
        )

        # INR_CLOSE_REP → STREAMER (Manager) / DOWNLOADER (Manager) + group
        self._register(
            E_PROTOCOL_ID.INR_CLOSE_REP,
            ProtocolEntry(
                factory=lambda sender, receiver, response=None: InrCloseRep(
                    protocol_id=E_PROTOCOL_ID.INR_CLOSE_REP.value,
                    sender=sender,
                    receiver=receiver,
                    response=response,
                ),
                decoder=InrCloseRep.from_json,
                receive_handlers={
                    E_CATE.STREAMER: ProtocolHandler.inr_streamer_close_response,
                    E_CATE.DOWNLOADER: ProtocolHandler.inr_downloader_close_response,
                },
                inr_group_receive_handlers={
                    E_CATE.STREAMER: ProtocolHandler.inr_streamer_close_response_group,
                    E_CATE.DOWNLOADER: ProtocolHandler.inr_downloader_close_response_group,
                },
            ),
        )

        # ===== Stop 3계층 =====

        # PD_STOP_REQ → REST_SERVER
        self._register(
            E_PROTOCOL_ID.PD_STOP_REQ,
            ProtocolEntry(
                factory=lambda sender, receiver: PDStopReq(
                    protocol_id=E_PROTOCOL_ID.PD_STOP_REQ.value,
                    sender=sender,
                    receiver=receiver,
                ),
                decoder=PDStopReq.from_json,
                receive_handlers={
                    E_CATE.REST_SERVER: ProtocolHandler.pd_stop_request,
                },
            ),
        )

        # PD_STOP_REP → REST_SERVER (socket.io broadcast)
        self._register(
            E_PROTOCOL_ID.PD_STOP_REP,
            ProtocolEntry(
                factory=lambda sender, receiver, code, code_nm, reason: PDStopRep(
                    protocol_id=E_PROTOCOL_ID.PD_STOP_REP.value,
                    sender=sender,
                    receiver=receiver,
                    code=code,
                    code_nm=code_nm,
                    reason=reason,
                ),
                decoder=PDStopRep.from_json,
                receive_handlers={
                    E_CATE.REST_SERVER: ProtocolHandler.pd_stop_response,
                },
            ),
        )

        # STOP_REQ → BRIDGE / STREAMER / DOWNLOADER
        self._register(
            E_PROTOCOL_ID.STOP_REQ,
            ProtocolEntry(
                factory=lambda sender, receiver: StopReq(
                    protocol_id=E_PROTOCOL_ID.STOP_REQ.value,
                    sender=sender,
                    receiver=receiver,
                ),
                decoder=StopReq.from_json,
                receive_handlers={
                    E_CATE.MESSAGE_BRIDGE: ProtocolHandler.bridge_stop_request,
                    E_CATE.STREAMER: ProtocolHandler.streamer_stop_request,
                    E_CATE.DOWNLOADER: ProtocolHandler.downloader_stop_request,
                },
            ),
        )

        # STOP_REP → MESSAGE_BRIDGE
        self._register(
            E_PROTOCOL_ID.STOP_REP,
            ProtocolEntry(
                factory=lambda sender, receiver, response=None: StopRep(
                    protocol_id=E_PROTOCOL_ID.STOP_REP.value,
                    sender=sender,
                    receiver=receiver,
                    response=response,
                ),
                decoder=StopRep.from_json,
                receive_handlers={
                    E_CATE.MESSAGE_BRIDGE: ProtocolHandler.bridge_stop_response,
                },
            ),
        )

        # INR_STOP_REQ → STREAMER (Module) / DOWNLOADER (Module)
        self._register(
            E_PROTOCOL_ID.INR_STOP_REQ,
            ProtocolEntry(
                factory=lambda sender, receiver: InrStopReq(
                    protocol_id=E_PROTOCOL_ID.INR_STOP_REQ.value,
                    sender=sender,
                    receiver=receiver,
                ),
                decoder=InrStopReq.from_json,
                receive_handlers={
                    E_CATE.STREAMER: ProtocolHandler.inr_streamer_stop_request,
                    E_CATE.DOWNLOADER: ProtocolHandler.inr_downloader_stop_request,
                },
            ),
        )

        # INR_STOP_REP → STREAMER (Manager) / DOWNLOADER (Manager) + group
        self._register(
            E_PROTOCOL_ID.INR_STOP_REP,
            ProtocolEntry(
                factory=lambda sender, receiver, response=None: InrStopRep(
                    protocol_id=E_PROTOCOL_ID.INR_STOP_REP.value,
                    sender=sender,
                    receiver=receiver,
                    response=response,
                ),
                decoder=InrStopRep.from_json,
                receive_handlers={
                    E_CATE.STREAMER: ProtocolHandler.inr_streamer_stop_response,
                    E_CATE.DOWNLOADER: ProtocolHandler.inr_downloader_stop_response,
                },
                inr_group_receive_handlers={
                    E_CATE.STREAMER: ProtocolHandler.inr_streamer_stop_response_group,
                    E_CATE.DOWNLOADER: ProtocolHandler.inr_downloader_stop_response_group,
                },
            ),
        )

    # ---------------------------
    # Conversion helper
    # ---------------------------
    @staticmethod
    def _to_enum(protocol_id: E_PROTOCOL_ID | str) -> E_PROTOCOL_ID:
        if isinstance(protocol_id, E_PROTOCOL_ID):
            return protocol_id
        try:
            # Enum(value) 패턴: E_PROTOCOL_ID("PD_100") -> E_PROTOCOL_ID.PD_PLAYABLE_LIST_REQ
            return E_PROTOCOL_ID(protocol_id)
        except ValueError as e:
            raise KeyError(f"Unknown protocol_id: {protocol_id}") from e

    # ---------------------------
    # Public API
    # ---------------------------
    def get_receive_handler(self, protocol_id: E_PROTOCOL_ID | str, receiver: ReceiverKey) -> HandlerFn:
        pid = self._to_enum(protocol_id)
        from protocol.protocol_owner import ProtocolOwner
        app_name = ProtocolOwner.get_app_name(receiver) if isinstance(receiver, str) else receiver
        return self.table[pid].receive_handlers[app_name]

    def get_inr_group_receive_handler(
        self, protocol_id: E_PROTOCOL_ID | str, receiver: ReceiverKey
    ) -> GroupHandlerFn | None:
        """매칭되는 group handler가 없으면 None 반환 (기본은 dead — 폴링이 처리)."""
        pid = self._to_enum(protocol_id)
        return self.table[pid].inr_group_receive_handlers.get(receiver)

    def get_protocol_factory(self, protocol_id: E_PROTOCOL_ID | str) -> FactoryFn:
        pid = self._to_enum(protocol_id)
        return self.table[pid].factory

    def get_json_decoder(self, protocol_id: E_PROTOCOL_ID | str) -> DecoderFn:
        pid = self._to_enum(protocol_id)
        return self.table[pid].decoder
