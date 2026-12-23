from __future__ import annotations

from python_library.logger.app_logger import AppLogger
from python_library.process.queue_process import QueueProcess

from config.project_config import ProjectConfig


class AppProcess(QueueProcess[str]):
    def __init__(self, app_name: str, process_name: str) -> None:
        super().__init__(process_name)
        self._app_name = app_name

    def _set_config(self) -> None:
        AppLogger.set_config(
            ProjectConfig.DEFAULT_LOGGING_CONFIG_PATH,
            f"{ProjectConfig.LOGGER_BASE_NAME}.{self.name}",
        )
        ProjectConfig.set_config(ProjectConfig.config_path())

    def get_app_name(self) -> str:
        return self._app_name
