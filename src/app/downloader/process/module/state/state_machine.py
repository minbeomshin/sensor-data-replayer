from __future__ import annotations

from typing import ClassVar

from app.downloader.process.module.module import DownloaderModule
from app.downloader.process.module.state.close import CloseState
from app.downloader.process.module.state.download import DownloadState
from app.downloader.process.module.state.download_ready import DownloadReadyState
from app.downloader.process.module.state.playable import PlayableState
from app.downloader.process.module.state.state_enum import E_DOWNLOADER_MODULE_STATE
from app.downloader.process.module.state.stop import StopState
from app.downloader.process.module.state.wait import WaitState
from common.state.locked_state_machine import LockedStateMachine


class DownloaderModuleStateMachine(LockedStateMachine[DownloaderModule, E_DOWNLOADER_MODULE_STATE]):
    STATES: ClassVar = {
        E_DOWNLOADER_MODULE_STATE.WAIT: WaitState,
        E_DOWNLOADER_MODULE_STATE.PLAYABLE: PlayableState,
        E_DOWNLOADER_MODULE_STATE.DOWNLOAD_READY: DownloadReadyState,
        E_DOWNLOADER_MODULE_STATE.DOWNLOAD: DownloadState,
        E_DOWNLOADER_MODULE_STATE.STOP: StopState,
        E_DOWNLOADER_MODULE_STATE.CLOSE: CloseState,
    }
    INITIAL: ClassVar = E_DOWNLOADER_MODULE_STATE.WAIT

    def __init__(self, owner: DownloaderModule) -> None:
        super().__init__(owner, self.STATES, self.INITIAL)
