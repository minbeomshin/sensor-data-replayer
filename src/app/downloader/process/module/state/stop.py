from __future__ import annotations

from python_library.state import Transition, abState

from protocol.message.process.replay.stop import InrStopReq

from app.downloader.process.module.module import DownloaderModule
from app.downloader.process.module.state.state_enum import E_DOWNLOADER_MODULE_STATE


class StopState(abState[DownloaderModule, E_DOWNLOADER_MODULE_STATE]):
    """진행 중 DownloadThread 정지 + None reset. Close와 동일 동작."""

    def on_enter(self, owner: DownloaderModule, dto: object) -> Transition[E_DOWNLOADER_MODULE_STATE] | None:
        from process_category.enum_category import E_CATE
        from protocol.protocol_code import E_CODE, make_response_info
        from protocol.protocol_meta import E_PROTOCOL_ID

        if not isinstance(dto, InrStopReq):
            raise TypeError(f"StopState requires InrStopReq: {dto!r}")

        thread = owner.get_download_thread()
        if thread is not None:
            try:
                thread.stop()
                thread.join()
            except Exception:
                pass
            owner.set_download_thread(None)

        owner.send_message_rep_inner_queue(
            E_PROTOCOL_ID.INR_STOP_REP,
            E_CATE.E_DOWNLOADER.E_COMMON.DOWNLOAD_MANAGER,
            response=make_response_info(E_CODE.OK),
        )

        return Transition(E_DOWNLOADER_MODULE_STATE.WAIT)

    def on_proc_every_frame(self, owner: DownloaderModule) -> None:
        pass
