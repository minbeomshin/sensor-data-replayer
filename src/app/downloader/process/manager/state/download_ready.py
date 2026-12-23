from __future__ import annotations

from python_library.state import abState

from app.downloader.process.manager.manager import DownloaderManager
from app.downloader.process.manager.state.state_enum import E_DOWNLOADER_MANAGER_STATE


class DownloadReadyState(abState[DownloaderManager, E_DOWNLOADER_MANAGER_STATE]):
    def on_proc_every_frame(self, owner: DownloaderManager) -> None:
        pass
