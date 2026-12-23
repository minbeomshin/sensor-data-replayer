from __future__ import annotations

from typing import Optional

from python_library.state import Transition, abState

from protocol.message.process.replay.play import InrPlayReq

from app.downloader.process.module.module import DownloaderModule
from app.downloader.process.module.state.helper.download_thread import DownloadThread
from app.downloader.process.module.state.state_enum import E_DOWNLOADER_MODULE_STATE


class DownloadState(abState[DownloaderModule, E_DOWNLOADER_MODULE_STATE]):
    """InrPlayReq 수신 후 source storage → cache storage로 파일 전송.

    on_enter: DownloadThread 시작 (source read → cache write)
    on_proc_every_frame: thread 완료 polling → INR_PLAY_REP + WAIT 복귀
    """

    def __init__(self) -> None:
        self._thread: Optional[DownloadThread] = None

    def on_enter(self, owner: DownloaderModule, dto: object) -> Transition[E_DOWNLOADER_MODULE_STATE] | None:
        from sensor_category.sensor_category import SensorCategory

        if not isinstance(dto, InrPlayReq):
            raise TypeError(f"DownloadState requires InrPlayReq: {dto!r}")
        self._thread = None

        sensor_id = owner.name
        category = SensorCategory.get(sensor_id)

        if category is None:
            self.__send_invalid_request(owner, f"unknown sensor: {sensor_id}")
            return Transition(E_DOWNLOADER_MODULE_STATE.WAIT)

        source_storage = owner.get_storage()
        cache_storage = owner.get_cache_storage()
        assert source_storage is not None
        assert cache_storage is not None

        self._thread = DownloadThread(
            source_storage=source_storage,
            cache_storage=cache_storage,
            source_root=owner.get_storage_root(),
            source_prefix=owner.get_storage_prefix(),
            cache_root=owner.get_cache_storage_root(),
            cache_prefix=owner.get_cache_storage_prefix(),
            vehicle_id=dto.vehicle_id,
            sensor_id=sensor_id,
            category=category,
            start_time=dto.start_time,
            end_time=dto.end_time,
        )
        # CLOSE/STOP state가 진행 중 thread를 정지시킬 수 있도록 owner에 등록.
        owner.set_download_thread(self._thread)
        self._thread.start()
        return None

    def on_leave(self, owner: DownloaderModule) -> None:
        self._thread = None

    def on_proc_every_frame(self, owner: DownloaderModule) -> Transition[E_DOWNLOADER_MODULE_STATE] | None:
        if self._thread is None:
            return None
        if self._thread.is_alive():
            return None

        if self._thread.get_error() is not None:
            self.__send_invalid_request(owner, str(self._thread.get_error()))
        else:
            self.__send_ok(owner)
        # 정상 완료 또는 에러로 thread가 끝나면 owner 등록 해제.
        owner.set_download_thread(None)
        return Transition(E_DOWNLOADER_MODULE_STATE.WAIT)

    def __send_ok(self, owner: DownloaderModule) -> None:
        from process_category.enum_category import E_CATE
        from protocol.protocol_code import E_CODE, make_response_info
        from protocol.protocol_meta import E_PROTOCOL_ID

        owner.send_message_rep_inner_queue(
            E_PROTOCOL_ID.INR_PLAY_REP,
            E_CATE.E_DOWNLOADER.E_COMMON.DOWNLOAD_MANAGER,
            response=make_response_info(E_CODE.OK),
        )

    def __send_invalid_request(self, owner: DownloaderModule, reason: str) -> None:
        from process_category.enum_category import E_CATE
        from protocol.protocol_code import E_CODE, make_response_info
        from protocol.protocol_meta import E_PROTOCOL_ID

        owner.send_message_rep_inner_queue(
            E_PROTOCOL_ID.INR_PLAY_REP,
            E_CATE.E_DOWNLOADER.E_COMMON.DOWNLOAD_MANAGER,
            response=make_response_info(E_CODE.INVALID_REQUEST, reason=reason),
        )
