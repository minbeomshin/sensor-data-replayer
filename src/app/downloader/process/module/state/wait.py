from __future__ import annotations

from python_library.state import abState

from app.downloader.process.module.module import DownloaderModule
from app.downloader.process.module.state.state_enum import E_DOWNLOADER_MODULE_STATE


class WaitState(abState[DownloaderModule, E_DOWNLOADER_MODULE_STATE]):
    def on_proc_every_frame(self, owner: DownloaderModule) -> None:
        pass
