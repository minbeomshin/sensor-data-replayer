import os
from enum import StrEnum

from python_library.configure.app_config import AppConfig
from python_library.define.enum import IENUM


class E_STORAGE_TYPE(StrEnum):
    LOCAL = "LOCAL"
    S3 = "S3"


class ProjectConfig(AppConfig):
    DEFAULT_CONFIG_PATH = "./conf/application.conf"
    DEFAULT_LOGGING_CONFIG_PATH = "./conf/logging.conf"
    LOGGER_BASE_NAME = "sensor-data-replayer"
    # 테스트처럼 다른 설정으로 앱을 띄울 때 쓴다. 자식 프로세스도 환경 변수를 물려받아 같은 설정을 읽는다.
    CONFIG_PATH_ENV = "REPLAYER_CONFIG_PATH"

    class E_CATE_TYPE(IENUM):
        COMMON = "COOMON"
        IMDG = "IMDG"
        REST = "REST"
        STREAM = "STREAM"
        STORAGE = "STORAGE"
        STORAGE_CACHE = "STORAGE_CACHE"
        STREAM_OUTPUT = "STREAM_OUTPUT"
        PLAYER = "PLAYER"

    class E_CATE_ELE_PLAYER(IENUM):
        BUFFER_SIZE = "BUFFER_SIZE"
        READER_BUFFERING_TIME = "READER_BUFFERING_TIME"
        FILE_REFIND_COUNT = "FILE_REFIND_COUNT"
        FILE_REFIND_SLEEP_TIME = "FILE_REFIND_SLEEP_TIME"

    class E_CATE_ELE_COMMON(IENUM):
        PROJECT_NAME = "PROJECT_NAME"
        CHANNEL_NAME = "CHANNEL_NAME"
        pass

    class E_CATE_ELE_IMDG(IENUM):
        SERVER_IP = "SERVER_IP"
        SERVER_PORT = "SERVER_PORT"
        POOL_SIZE = "POOL_SIZE"
        SCHEMA_NAME = "SCHEMA_NAME"
        pass

    class E_CATE_ELE_REST(IENUM):
        BIND_IP = "BIND_IP"
        BIND_PORT = "BIND_PORT"
        pass

    class E_CATE_ELE_STREAM(IENUM):
        STREAM_NAME = "STREAM_NAME"
        GROUP_NAME = "GROUP_NAME"
        pass

    class E_CATE_ELE_STORAGE(IENUM):
        TYPE = "TYPE"
        ROOT = "ROOT"
        PREFIX = "PREFIX"
        pass

    @classmethod
    def config_path(cls) -> str:
        return os.environ.get(cls.CONFIG_PATH_ENV) or cls.DEFAULT_CONFIG_PATH

    def __init__(self) -> None:
        super().__init__()

        self.project_name = self.get_config(
            ProjectConfig.E_CATE_TYPE.COMMON, ProjectConfig.E_CATE_ELE_COMMON.PROJECT_NAME
        )
        self.channel_name = self.get_config(
            ProjectConfig.E_CATE_TYPE.COMMON, ProjectConfig.E_CATE_ELE_COMMON.CHANNEL_NAME
        )

        self.server_ip = self.get_config(
            ProjectConfig.E_CATE_TYPE.IMDG, ProjectConfig.E_CATE_ELE_IMDG.SERVER_IP
        )
        self.server_port = self.get_config(
            ProjectConfig.E_CATE_TYPE.IMDG, ProjectConfig.E_CATE_ELE_IMDG.SERVER_PORT
        )
        self.pool_size = self.get_config(
            ProjectConfig.E_CATE_TYPE.IMDG, ProjectConfig.E_CATE_ELE_IMDG.POOL_SIZE
        )
        self.schema_name = self.get_config(
            ProjectConfig.E_CATE_TYPE.IMDG, ProjectConfig.E_CATE_ELE_IMDG.SCHEMA_NAME
        )

        self.bind_ip = self.get_config(
            ProjectConfig.E_CATE_TYPE.REST, ProjectConfig.E_CATE_ELE_REST.BIND_IP
        )
        self.bind_port = int(self.get_config(
            ProjectConfig.E_CATE_TYPE.REST, ProjectConfig.E_CATE_ELE_REST.BIND_PORT
        ))

        self.stream_name = self.get_config(
            ProjectConfig.E_CATE_TYPE.STREAM, ProjectConfig.E_CATE_ELE_STREAM.STREAM_NAME
        )
        self.stream_group_name = self.get_config(
            ProjectConfig.E_CATE_TYPE.STREAM, ProjectConfig.E_CATE_ELE_STREAM.GROUP_NAME
        )

        self.storage_root = self.get_config(
            ProjectConfig.E_CATE_TYPE.STORAGE, ProjectConfig.E_CATE_ELE_STORAGE.ROOT
        )
        self.storage_prefix = self.get_config(
            ProjectConfig.E_CATE_TYPE.STORAGE, ProjectConfig.E_CATE_ELE_STORAGE.PREFIX
        )
        self.storage_type = self.__get_storage_type()
        if self.storage_type == E_STORAGE_TYPE.LOCAL:
            self.storage_root = self.__to_absolute(self.storage_root)

        # Cache storage: downloader가 source에서 받아 저장하는 로컬 경로.
        # 키 형식은 STORAGE와 동일(ROOT/PREFIX)이라 E_CATE_ELE_STORAGE를 재사용.
        self.cache_storage_root = self.get_config(
            ProjectConfig.E_CATE_TYPE.STORAGE_CACHE, ProjectConfig.E_CATE_ELE_STORAGE.ROOT
        )
        self.cache_storage_prefix = self.get_config(
            ProjectConfig.E_CATE_TYPE.STORAGE_CACHE, ProjectConfig.E_CATE_ELE_STORAGE.PREFIX
        )
        self.cache_storage_root = self.__to_absolute(self.cache_storage_root)

        # Player buffer 설정
        self.player_buffer_size = int(self.get_config(
            ProjectConfig.E_CATE_TYPE.PLAYER, ProjectConfig.E_CATE_ELE_PLAYER.BUFFER_SIZE
        ))
        self.player_reader_buffering_time = int(self.get_config(
            ProjectConfig.E_CATE_TYPE.PLAYER, ProjectConfig.E_CATE_ELE_PLAYER.READER_BUFFERING_TIME
        ))
        self.player_file_refind_count = int(self.get_config(
            ProjectConfig.E_CATE_TYPE.PLAYER, ProjectConfig.E_CATE_ELE_PLAYER.FILE_REFIND_COUNT
        ))
        self.player_file_refind_sleep_time = float(self.get_config(
            ProjectConfig.E_CATE_TYPE.PLAYER, ProjectConfig.E_CATE_ELE_PLAYER.FILE_REFIND_SLEEP_TIME
        ))

    @staticmethod
    def __to_absolute(path: str) -> str:
        # LocalStorage는 '/'로 시작하는 경로만 받는다. 설정의 상대 경로는 앱을 띄운 위치(저장소 루트) 기준으로 푼다.
        if not path or os.path.isabs(path):
            return path
        return os.path.abspath(path)

    def __get_storage_type(self) -> E_STORAGE_TYPE:
        # TYPE이 없는 기존 설정 파일은 원본을 S3에서 읽던 동작 그대로 둔다.
        try:
            value = self.get_config(
                ProjectConfig.E_CATE_TYPE.STORAGE, ProjectConfig.E_CATE_ELE_STORAGE.TYPE
            )
        except KeyError:
            return E_STORAGE_TYPE.S3
        return E_STORAGE_TYPE(value.upper())

    def get_stream_output(self, sensor_name: str) -> tuple[str, int]:
        """sensor name → (target_ip, target_port). config 키는 <SENSOR>_IP / <SENSOR>_PORT (대문자)."""
        upper = sensor_name.upper()
        ip = self.get_config(ProjectConfig.E_CATE_TYPE.STREAM_OUTPUT, f"{upper}_IP")
        port = int(self.get_config(ProjectConfig.E_CATE_TYPE.STREAM_OUTPUT, f"{upper}_PORT"))
        return ip, port