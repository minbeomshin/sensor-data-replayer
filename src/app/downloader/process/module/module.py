from __future__ import annotations

from typing import Optional

from python_library.storage.local.local_storage_factory import LocalStorageFactory
from python_library.storage.local.local_storage_info_factory import LocalStorageInfoFactory
from python_library.storage.s3.s3_storage_factory import S3StorageFactory
from python_library.storage.s3.s3_storage_info_factory import S3StorageInfoFactory
from python_library.storage.storage import IStorage

from common.process.queue_control_process import QueueControlProcess
from common.state.locked_state_machine import LockedStateMachine
from config.project_config import E_STORAGE_TYPE, ProjectConfig
from protocol.message.process.replay.close import InrCloseReq
from protocol.message.process.replay.play import InrPlayReq
from protocol.message.process.replay.playable_list import InrPlayableListReq
from protocol.message.process.replay.stop import InrStopReq

from app.downloader.process.module.state.state_enum import E_DOWNLOADER_MODULE_STATE
from app.downloader.process.module.state.helper.download_thread import DownloadThread


class DownloaderModule(QueueControlProcess):
    def __init__(self, app_name, process_name):
        super().__init__(app_name, process_name)
        self._storage: Optional[IStorage] = None
        self._storage_root: str = ""
        self._storage_prefix: str = ""
        self._cache_storage: Optional[IStorage] = None
        self._cache_storage_root: str = ""
        self._cache_storage_prefix: str = ""
        # 진행 중 DownloadThread 참조. CLOSE/STOP state에서 정지 신호 발신용.
        self._download_thread: Optional[DownloadThread] = None

    def on_init(self):
        # 상태 클래스가 DownloaderModule를 import하므로 맨 위에서 import하면 순환 import가 된다
        from app.downloader.process.module.state.state_machine import DownloaderModuleStateMachine

        # super().on_init()이 리스너를 시작하므로, 요청을 받기 전에 상태 머신이 준비돼 있어야 한다
        self.set_state_machine(DownloaderModuleStateMachine(self))
        super().on_init()
        config = ProjectConfig.instance()
        self._storage_root = (config.storage_root or "").rstrip("/")
        self._storage_prefix = (config.storage_prefix or "").strip("/")
        self._storage = self.__create_source_storage(config.storage_type)
        self._storage.connect()

        self._cache_storage_root = (config.cache_storage_root or "").rstrip("/")
        self._cache_storage_prefix = (config.cache_storage_prefix or "").strip("/")
        self._cache_storage = LocalStorageFactory(LocalStorageInfoFactory()).create_storage()
        self._cache_storage.connect()

    @staticmethod
    def __create_source_storage(storage_type: E_STORAGE_TYPE) -> IStorage:
        if storage_type == E_STORAGE_TYPE.LOCAL:
            return LocalStorageFactory(LocalStorageInfoFactory()).create_storage()
        return S3StorageFactory(S3StorageInfoFactory()).create_storage()

    def __next_state_id(self) -> Optional[E_DOWNLOADER_MODULE_STATE]:
        """아직 적용되지 않은 전환까지 반영한 상태. 응답은 전환보다 한 tick 먼저 나가서, 응답을 보고 온 요청이 거절될 수 있다."""
        assert isinstance(self._state_machine, LockedStateMachine)
        return self._state_machine.next_id

    def get_storage(self) -> Optional[IStorage]:
        return self._storage

    def get_storage_root(self) -> str:
        return self._storage_root

    def get_storage_prefix(self) -> str:
        return self._storage_prefix

    def get_cache_storage(self) -> Optional[IStorage]:
        return self._cache_storage

    def get_cache_storage_root(self) -> str:
        return self._cache_storage_root

    def get_cache_storage_prefix(self) -> str:
        return self._cache_storage_prefix

    def get_download_thread(self) -> Optional[DownloadThread]:
        return self._download_thread

    def set_download_thread(self, thread: Optional[DownloadThread]) -> None:
        self._download_thread = thread

    def handle_playable_list_request(self, packet: InrPlayableListReq) -> None:
        from process_category.enum_category import E_CATE
        from protocol.protocol_code import E_CODE, make_response_info
        from protocol.protocol_meta import E_PROTOCOL_ID

        # 앞선 목록에 있었지만 재생하지 않은 센서는 Manager가 WAIT로 돌아가도 DOWNLOAD_READY에 남는다
        listable = (E_DOWNLOADER_MODULE_STATE.WAIT, E_DOWNLOADER_MODULE_STATE.DOWNLOAD_READY)
        if self.__next_state_id() not in listable:
            self.send_message_rep_inner_queue(
                E_PROTOCOL_ID.INR_PLAYABLE_LIST_REP,
                E_CATE.E_DOWNLOADER.E_COMMON.DOWNLOAD_MANAGER,
                self.name,
                [],
                response=make_response_info(E_CODE.INVALID_REQUEST),
            )
            return

        if self._state_machine is not None:
            self._state_machine.request(
                E_DOWNLOADER_MODULE_STATE.PLAYABLE,
                dto=packet,
            )

    def handle_play_request(self, packet: InrPlayReq) -> None:
        from process_category.enum_category import E_CATE
        from protocol.protocol_code import E_CODE, make_response_info
        from protocol.protocol_meta import E_PROTOCOL_ID

        if self.__next_state_id() != E_DOWNLOADER_MODULE_STATE.DOWNLOAD_READY:
            self.send_message_rep_inner_queue(
                E_PROTOCOL_ID.INR_PLAY_REP,
                E_CATE.E_DOWNLOADER.E_COMMON.DOWNLOAD_MANAGER,
                response=make_response_info(E_CODE.INVALID_REQUEST),
            )
            return

        if self._state_machine is not None:
            self._state_machine.request(
                E_DOWNLOADER_MODULE_STATE.DOWNLOAD,
                dto=packet,
            )

    def handle_close_request(self, packet: InrCloseReq) -> None:
        # 어느 state에서든 진입 허용 (streamer pattern 동일).
        if self._state_machine is not None:
            self._state_machine.request(
                E_DOWNLOADER_MODULE_STATE.CLOSE,
                dto=packet,
            )

    def handle_stop_request(self, packet: InrStopReq) -> None:
        # 어느 state에서든 진입 허용 (streamer pattern 동일).
        if self._state_machine is not None:
            self._state_machine.request(
                E_DOWNLOADER_MODULE_STATE.STOP,
                dto=packet,
            )
