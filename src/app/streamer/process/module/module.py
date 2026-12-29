from __future__ import annotations

from typing import Optional

from python_library.storage.local.local_storage_factory import LocalStorageFactory
from python_library.storage.local.local_storage_info_factory import LocalStorageInfoFactory
from python_library.storage.storage import IStorage

from common.process.queue_control_process import QueueControlProcess
from config.project_config import ProjectConfig
from protocol.message.process.replay.close import InrCloseReq
from protocol.message.process.replay.pause import InrPauseReq
from protocol.message.process.replay.play import InrPlayReq
from protocol.message.process.replay.seek import InrSeekReq
from protocol.message.process.replay.stop import InrStopReq

from app.streamer.process.module.state.state_enum import E_STREAMER_MODULE_STATE
from app.streamer.process.module.state.helper.pcap_player import PcapPlayer


class StreamerModule(QueueControlProcess):
    def __init__(self, app_name, process_name):
        super().__init__(app_name, process_name)
        self._storage: Optional[IStorage] = None
        self._storage_root: str = ""
        self._storage_prefix: str = ""
        self._player: Optional[PcapPlayer] = None
        self._end_notified: bool = False

    def get_player(self) -> Optional[PcapPlayer]:
        return self._player

    def set_player(self, player: Optional[PcapPlayer]) -> None:
        self._player = player
        self._end_notified = False

    def close_player(self) -> None:
        if self._player is not None:
            self._player.close()
        self.set_player(None)

    def seek_player(self, start_time: str) -> None:
        if self._player is None:
            raise RuntimeError("player not active")
        self._player.seek(start_time)
        self._end_notified = False

    def notify_play_end(self) -> None:
        """재생이 끝났으면 정상 종료인지 오류인지 Manager에 한 번 알린다. player는 seek로 다시 재생할 수 있게 남겨 둔다.

        읽기 오류는 그 전까지 읽어 둔 패킷을 다 보낸 뒤에 알린다. 끊긴 지점에 닿기 전에 seek하면 계속 재생할 수 있다.
        """
        from process_category.enum_category import E_CATE
        from protocol.protocol_meta import E_PROTOCOL_ID

        if self._player is None or self._end_notified or not self._player.is_ended:
            return
        self._end_notified = True
        error = self._player.error
        if error is not None:
            self.send_message_noti_inner_queue(
                E_PROTOCOL_ID.INR_PLAY_ERROR_NOTI,
                E_CATE.E_STREAMER.E_COMMON.STREAMER_MANAGER,
                str(error),
            )
            return
        self.send_message_noti_inner_queue(
            E_PROTOCOL_ID.INR_PLAY_END_NOTI,
            E_CATE.E_STREAMER.E_COMMON.STREAMER_MANAGER,
        )

    def on_init(self):
        # 상태 클래스가 StreamerModule를 import하므로 맨 위에서 import하면 순환 import가 된다
        from app.streamer.process.module.state.state_machine import StreamerModuleStateMachine

        # super().on_init()이 리스너를 시작하므로, 요청을 받기 전에 상태 머신이 준비돼 있어야 한다
        self.set_state_machine(StreamerModuleStateMachine(self))
        super().on_init()
        config = ProjectConfig.instance()
        # Streamer는 downloader가 채운 cache storage를 읽음.
        # raw(원격)는 downloader만 접근하고, streamer는 항상 로컬 cache만 본다.
        self._storage_root = (config.cache_storage_root or "").rstrip("/")
        self._storage_prefix = (config.cache_storage_prefix or "").strip("/")
        self._storage = LocalStorageFactory(LocalStorageInfoFactory()).create_storage()
        self._storage.connect()

    def get_storage(self) -> Optional[IStorage]:
        return self._storage

    def get_storage_root(self) -> str:
        return self._storage_root

    def get_storage_prefix(self) -> str:
        return self._storage_prefix

    def get_current_state_id(self) -> Optional[E_STREAMER_MODULE_STATE]:
        if self._state_machine is None:
            return None
        current = self._state_machine.current_id
        if current is None:
            return None
        assert isinstance(current, E_STREAMER_MODULE_STATE)
        return current

    def handle_play_request(self, packet: InrPlayReq) -> None:
        from process_category.enum_category import E_CATE
        from protocol.protocol_code import E_CODE, make_response_info
        from protocol.protocol_meta import E_PROTOCOL_ID

        if self.get_current_state_id() != E_STREAMER_MODULE_STATE.WAIT:
            self.send_message_rep_inner_queue(
                E_PROTOCOL_ID.INR_PLAY_REP,
                E_CATE.E_STREAMER.E_COMMON.STREAMER_MANAGER,
                response=make_response_info(E_CODE.INVALID_REQUEST),
            )
            return

        if self._state_machine is not None:
            self._state_machine.request(
                E_STREAMER_MODULE_STATE.PLAY,
                dto=packet,
            )

    def handle_pause_request(self, packet: InrPauseReq) -> None:
        # 어느 state에서든 PAUSE 진입 허용.
        if self._state_machine is not None:
            self._state_machine.request(
                E_STREAMER_MODULE_STATE.PAUSE,
                dto=packet,
            )

    def handle_seek_request(self, packet: InrSeekReq) -> None:
        # 어느 state에서든 SEEK 진입 허용.
        if self._state_machine is not None:
            self._state_machine.request(
                E_STREAMER_MODULE_STATE.SEEK,
                dto=packet,
            )

    def handle_close_request(self, packet: InrCloseReq) -> None:
        # 어느 state에서든 CLOSE 진입 허용.
        if self._state_machine is not None:
            self._state_machine.request(
                E_STREAMER_MODULE_STATE.CLOSE,
                dto=packet,
            )

    def handle_stop_request(self, packet: InrStopReq) -> None:
        # 어느 state에서든 STOP 진입 허용.
        if self._state_machine is not None:
            self._state_machine.request(
                E_STREAMER_MODULE_STATE.STOP,
                dto=packet,
            )
