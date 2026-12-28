from __future__ import annotations

from typing import ClassVar

from app.downloader.process.manager.manager import DownloaderManager
from app.downloader.process.manager.state.close import CloseState
from app.downloader.process.manager.state.download import DownloadState
from app.downloader.process.manager.state.download_ready import DownloadReadyState
from app.downloader.process.manager.state.playable import PlayableState
from app.downloader.process.manager.state.state_enum import E_DOWNLOADER_MANAGER_STATE
from app.downloader.process.manager.state.stop import StopState
from app.downloader.process.manager.state.wait import WaitState
from common.state.locked_state_machine import LockedStateMachine


class DownloaderManagerStateMachine(LockedStateMachine[DownloaderManager, E_DOWNLOADER_MANAGER_STATE]):
    STATES: ClassVar = {
        E_DOWNLOADER_MANAGER_STATE.WAIT: WaitState,
        E_DOWNLOADER_MANAGER_STATE.PLAYABLE: PlayableState,
        E_DOWNLOADER_MANAGER_STATE.DOWNLOAD_READY: DownloadReadyState,
        E_DOWNLOADER_MANAGER_STATE.DOWNLOAD: DownloadState,
        E_DOWNLOADER_MANAGER_STATE.STOP: StopState,
        E_DOWNLOADER_MANAGER_STATE.CLOSE: CloseState,
    }
    INITIAL: ClassVar = E_DOWNLOADER_MANAGER_STATE.WAIT

    def __init__(self, owner: DownloaderManager) -> None:
        super().__init__(owner, self.STATES, self.INITIAL)
