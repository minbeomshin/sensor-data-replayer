from __future__ import annotations

from python_library.state import abState

from app.downloader.process.module.module import DownloaderModule
from app.downloader.process.module.state.state_enum import E_DOWNLOADER_MODULE_STATE


class DownloadReadyState(abState[DownloaderModule, E_DOWNLOADER_MODULE_STATE]):
    """PlayableList 성공 후 다음 명령(InrPlayReq)을 기다리는 상태.

    후속 명령 라우팅은 module.handle_play_request에서 DOWNLOAD state로 전이.
    """

    def on_proc_every_frame(self, owner: DownloaderModule) -> None:
        pass
