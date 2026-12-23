from __future__ import annotations

from typing import Optional

from python_library.state import Transition, abState

from protocol.message.process.replay.playable_list import InrPlayableListReq
from protocol.section_element import SectionElement

from app.downloader.process.module.module import DownloaderModule
from app.downloader.process.module.state.helper.lookup_thread import LookupThread
from app.downloader.process.module.state.state_enum import E_DOWNLOADER_MODULE_STATE


class PlayableState(abState[DownloaderModule, E_DOWNLOADER_MODULE_STATE]):
    def __init__(self) -> None:
        self._lookup_thread: Optional[LookupThread] = None

    def on_enter(self, owner: DownloaderModule, dto: object) -> Transition[E_DOWNLOADER_MODULE_STATE] | None:
        from sensor_category.sensor_category import SensorCategory

        if not isinstance(dto, InrPlayableListReq):
            raise TypeError(f"PlayableState requires InrPlayableListReq: {dto!r}")
        self._lookup_thread = None

        sensor_id = owner.name
        category = SensorCategory.get(sensor_id)

        if category is None:
            self.__send_invalid_request(owner, sensor_id)
            return Transition(E_DOWNLOADER_MODULE_STATE.WAIT)

        storage = owner.get_storage()
        assert storage is not None

        self._lookup_thread = LookupThread(
            storage=storage,
            storage_root=owner.get_storage_root(),
            storage_prefix=owner.get_storage_prefix(),
            vehicle_id=dto.vehicle_id,
            sensor_id=sensor_id,
            category=category,
            start_time=dto.start_time,
            end_time=dto.end_time,
        )
        self._lookup_thread.start()
        return None

    def on_leave(self, owner: DownloaderModule) -> None:
        self._lookup_thread = None

    def on_proc_every_frame(self, owner: DownloaderModule) -> Transition[E_DOWNLOADER_MODULE_STATE] | None:
        if self._lookup_thread is None:
            return None
        if self._lookup_thread.is_alive():
            return None  # lookup 진행 중

        sensor_id = owner.name
        if self._lookup_thread.get_error() is not None:
            self.__send_error(owner, sensor_id, str(self._lookup_thread.get_error()))
            return Transition(E_DOWNLOADER_MODULE_STATE.WAIT)
        else:
            self.__send_ok(owner, sensor_id, self._lookup_thread.get_sections())
            return Transition(E_DOWNLOADER_MODULE_STATE.DOWNLOAD_READY)

    def __send_ok(self, owner: DownloaderModule, sensor_id: str, sections: list[SectionElement]) -> None:
        from process_category.enum_category import E_CATE
        from protocol.protocol_code import E_CODE, make_response_info
        from protocol.protocol_meta import E_PROTOCOL_ID

        owner.send_message_rep_inner_queue(
            E_PROTOCOL_ID.INR_PLAYABLE_LIST_REP,
            E_CATE.E_DOWNLOADER.E_COMMON.DOWNLOAD_MANAGER,
            sensor_id,
            sections,
            response=make_response_info(E_CODE.OK),
        )

    def __send_invalid_request(self, owner: DownloaderModule, sensor_id: str) -> None:
        from process_category.enum_category import E_CATE
        from protocol.protocol_code import E_CODE, make_response_info
        from protocol.protocol_meta import E_PROTOCOL_ID

        owner.send_message_rep_inner_queue(
            E_PROTOCOL_ID.INR_PLAYABLE_LIST_REP,
            E_CATE.E_DOWNLOADER.E_COMMON.DOWNLOAD_MANAGER,
            sensor_id,
            [],
            response=make_response_info(E_CODE.INVALID_REQUEST),
        )

    def __send_error(self, owner: DownloaderModule, sensor_id: str, reason: str) -> None:
        from process_category.enum_category import E_CATE
        from protocol.protocol_code import E_CODE, make_response_info
        from protocol.protocol_meta import E_PROTOCOL_ID

        owner.send_message_rep_inner_queue(
            E_PROTOCOL_ID.INR_PLAYABLE_LIST_REP,
            E_CATE.E_DOWNLOADER.E_COMMON.DOWNLOAD_MANAGER,
            sensor_id,
            [],
            response=make_response_info(E_CODE.INVALID_REQUEST, reason=reason),
        )
