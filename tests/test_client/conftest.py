"""test_client e2e 테스트용 공통 fixture.

- 설정은 ``REPLAYER_CONFIG_PATH``(보통 ``conf/application.test.conf``)로 정하고, 원본 저장소가 LOCAL이어야 한다.
  아니면 e2e를 skip한다. Redis는 설정의 IMDG 주소에 미리 띄워 둔다.
- 테스트마다 4개 앱(REST_SERVER, MESSAGE_BRIDGE, DOWNLOADER, STREAMER)을 같은 설정으로 새로 띄우고 끝나면 내린다(``apps``).
- fake PCAP 파일을 원본 저장소의 테스트용 vehicle 경로에 만든다. Downloader가 요청한 sensor_id 대소문자 그대로
  경로를 찾으므로(#119) 폴더와 파일 이름에 sensor_id를 그대로 쓴다.
"""
from __future__ import annotations

import contextlib
import os
import shutil
import signal
import socket
import struct
import subprocess
import sys
import time
from dataclasses import dataclass
from datetime import datetime, timedelta
from pathlib import Path
from typing import Iterator

import pytest

REPO_ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO_ROOT / "src"))

from config.project_config import E_STORAGE_TYPE, ProjectConfig  # noqa: E402
from sensor_category.sensor_category import SensorCategory  # noqa: E402

_TIMESTAMP_FORMAT = "%Y%m%d%H%M%S"

# 테스트용 unique vehicle — 기존 seed(vehicle-001)와 격리.
_TEST_VEHICLE_ID = "vehicle-test-lifecycle"
_TEST_SENSORS = ["AT128_ROOF_FRONT", "GNSS"]
_TEST_START = "20240101120000"
# 4초 분량 — seek가 중간 시각으로 이동 가능하도록 여유.
_TEST_END = "20240101120004"


@dataclass(frozen=True)
class FakePcapEnv:
    vehicle_id: str
    sensor_id_list: list[str]
    start_time: str
    end_time: str
    raw_root: Path
    raw_prefix: str
    cache_root: Path
    cache_prefix: str


# Streamer는 UDP payload가 비어 있으면 송출하지 않으므로, UDP 송출 테스트가 셀 수 있게 payload를 둔다.
_UDP_PAYLOAD = b"replayer"


def _minimal_udp_ethernet_packet() -> bytes:
    """Ethernet UDP 패킷 — link 14 + IP 20 + UDP 8 + payload 8 = 50 byte."""
    udp_length = 8 + len(_UDP_PAYLOAD)
    eth = bytes(12) + b"\x08\x00"           # dst+src MAC zeros, ethertype IPv4
    ip = (
        b"\x45\x00" + struct.pack(">H", 20 + udp_length)  # ver/ihl, dscp, total_len
        + b"\x00\x00\x00\x00"                # id, flags+offset
        b"\x40\x11\x00\x00"                  # ttl=64, protocol=17 (UDP), checksum=0
        b"\x7f\x00\x00\x01"                  # src=127.0.0.1
        b"\x7f\x00\x00\x01"                  # dst=127.0.0.1
    )
    udp = b"\x04\xd2\x04\xd2" + struct.pack(">H", udp_length) + b"\x00\x00"  # src=dst=1234, checksum=0
    return eth + ip + udp + _UDP_PAYLOAD


# Streamer는 직전 패킷과의 시각 차이만큼 쉬고 송출한다. 1초 파일에 패킷을 나눠 두어야 재생하는 동안
# 송출이 이어지고, UDP 송출 테스트가 재생 응답 뒤에 패킷을 셀 수 있다. 하나뿐이면 시작하자마자 다 보낸다.
_PACKETS_PER_FILE = 10
_PACKET_INTERVAL_US = 1_000_000 // _PACKETS_PER_FILE


def _write_minimal_pcap(path: Path, when: datetime) -> None:
    """PCAP — file header(24) + (packet header(16) + body(50)) × _PACKETS_PER_FILE, 0.1초 간격."""
    body = _minimal_udp_ethernet_packet()
    file_header = struct.pack(
        "<IHHIIII",
        0xA1B2C3D4,          # magic
        2, 4,                # major, minor
        0, 0,                # gmt_to_local, timestamp(unused)
        65535,               # max_caplen
        1,                   # link_type = Ethernet
    )
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("wb") as f:
        f.write(file_header)
        for index in range(_PACKETS_PER_FILE):
            packet_header = struct.pack(
                "<IIII",
                int(when.timestamp()),
                index * _PACKET_INTERVAL_US,  # microseconds
                len(body),
                len(body),
            )
            f.write(packet_header)
            f.write(body)


def _build_pcap_path(root: Path, prefix: str, sensor_id: str, when: datetime) -> Path:
    category = SensorCategory.get(sensor_id)
    if category is None:
        raise ValueError(f"unknown sensor: {sensor_id}")
    timestamp = when.strftime(_TIMESTAMP_FORMAT)
    parts = [prefix, _TEST_VEHICLE_ID, category, sensor_id,
             when.strftime("%Y%m%d"), when.strftime("%H"), when.strftime("%M"),
             f"{sensor_id}_{timestamp}.pcap"]
    return root.joinpath(*[p for p in parts if p])


@pytest.fixture(scope="session")
def fake_pcaps() -> Iterator[FakePcapEnv]:
    """fake PCAP 파일 set up + 세션 종료 시 cleanup.

    cleanup 대상: raw(source) 디렉토리 + cache 디렉토리 — Downloader가 PLAY 흐름에서
    raw → cache로 복사하므로 둘 다 정리해야 후속 test에 pollution 없음.
    """
    # ProjectConfig는 상대 ROOT를 현재 위치 기준 절대 경로로 바꾼다. 앱은 저장소 루트에서 뜨므로 pytest를 어디서 돌려도 같은 곳을 보게 한다.
    with pytest.MonkeyPatch.context() as mp:
        mp.chdir(REPO_ROOT)
        yield from _create_fake_pcaps()


def _create_fake_pcaps() -> Iterator[FakePcapEnv]:
    ProjectConfig.set_config(str(REPO_ROOT / ProjectConfig.config_path()))
    cfg = ProjectConfig.instance()
    # S3 원본에는 가짜 PCAP을 만들 수 없다. 앱도 같은 설정으로 떠 있어야 하므로 테스트용 설정을 쓰게 안내한다.
    if cfg.storage_type != E_STORAGE_TYPE.LOCAL:
        pytest.skip(
            f"e2e needs a LOCAL source storage: set {ProjectConfig.CONFIG_PATH_ENV}=conf/application.test.conf"
        )
    root = Path(cfg.storage_root)
    prefix = cfg.storage_prefix or ""

    cache_root = Path(cfg.cache_storage_root)
    cache_prefix = cfg.cache_storage_prefix or ""

    raw_vehicle_dir = root / prefix / _TEST_VEHICLE_ID
    cache_vehicle_dir = cache_root / cache_prefix / _TEST_VEHICLE_ID

    start_dt = datetime.strptime(_TEST_START, _TIMESTAMP_FORMAT)
    end_dt = datetime.strptime(_TEST_END, _TIMESTAMP_FORMAT)

    cursor = start_dt
    while cursor <= end_dt:
        for sensor_id in _TEST_SENSORS:
            _write_minimal_pcap(_build_pcap_path(root, prefix, sensor_id, cursor), cursor)
        cursor += timedelta(seconds=1)

    try:
        yield FakePcapEnv(
            vehicle_id=_TEST_VEHICLE_ID,
            sensor_id_list=list(_TEST_SENSORS),
            start_time=_TEST_START,
            end_time=_TEST_END,
            raw_root=root,
            raw_prefix=prefix,
            cache_root=cache_root,
            cache_prefix=cache_prefix,
        )
    finally:
        if raw_vehicle_dir.exists():
            shutil.rmtree(raw_vehicle_dir, ignore_errors=True)
        if cache_vehicle_dir.exists():
            shutil.rmtree(cache_vehicle_dir, ignore_errors=True)



_APPS = ("rest_server", "message_bridge", "downloader", "streamer")
_REST_ADDRESS = ("127.0.0.1", 9999)
_STARTUP_TIMEOUT = 30.0
# REST 서버가 먼저 떠도 다른 앱이 Redis 구독을 마칠 때까지 기다린다.
_SUBSCRIBE_GRACE = 2.0
_SHUTDOWN_TIMEOUT = 5.0


@pytest.fixture(autouse=True)
def apps(fake_pcaps: FakePcapEnv, request: pytest.FixtureRequest) -> Iterator[None]:
    """테스트마다 앱 4개를 새로 띄우고 끝나면 내린다.

    앱의 상태 머신이 요청 사이에 상태를 남기는 경우가 있어(#128, #129), 앱을 이어서 쓰면 앞 테스트가 뒤 테스트를 깨뜨린다.
    fake_pcaps에 기대므로 e2e를 skip하면 앱을 띄우지 않는다. 앱 출력은 ``data/e2e/logs/<테스트>/``에 남긴다.
    """
    log_dir = REPO_ROOT / "data" / "e2e" / "logs" / request.node.name
    log_dir.mkdir(parents=True, exist_ok=True)
    # conf/logging.conf가 ./logs/에 쓰는데 폴더가 없으면 앱이 시작하다 죽는다(gitignore 대상).
    (REPO_ROOT / "logs").mkdir(exist_ok=True)
    if _is_listening(_REST_ADDRESS):
        pytest.fail(f"{_REST_ADDRESS} is already in use: stop the running replayer before e2e")
    env = {**os.environ, ProjectConfig.CONFIG_PATH_ENV: ProjectConfig.config_path()}
    processes: list[subprocess.Popen] = []
    try:
        for app in _APPS:
            with (log_dir / f"{app}.log").open("wb") as log:
                # 앱이 띄우는 하위 프로세스까지 한 번에 내리려고 앱마다 세션(프로세스 그룹)을 따로 둔다.
                processes.append(subprocess.Popen(
                    [sys.executable, f"src/{app}_app.py"],
                    cwd=REPO_ROOT, env=env, stdout=log, stderr=subprocess.STDOUT, start_new_session=True,
                ))
        _wait_until_listening(_REST_ADDRESS, _STARTUP_TIMEOUT, processes, log_dir)
        time.sleep(_SUBSCRIBE_GRACE)
        yield
    finally:
        _stop(processes)


def _is_listening(address: tuple[str, int]) -> bool:
    try:
        with socket.create_connection(address, timeout=0.5):
            return True
    except OSError:
        return False


def _wait_until_listening(
    address: tuple[str, int], timeout: float, processes: list[subprocess.Popen], log_dir: Path
) -> None:
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        for app, process in zip(_APPS, processes):
            if process.poll() is not None:
                raise RuntimeError(f"{app} exited with {process.returncode} during startup: see {log_dir / f'{app}.log'}")
        if _is_listening(address):
            return
        time.sleep(0.2)
    raise TimeoutError(f"REST server did not start listening on {address} within {timeout}s")


def _stop(processes: list[subprocess.Popen]) -> None:
    for process in processes:
        with contextlib.suppress(ProcessLookupError):
            os.killpg(process.pid, signal.SIGTERM)
    deadline = time.monotonic() + _SHUTDOWN_TIMEOUT
    for process in processes:
        try:
            process.wait(timeout=max(deadline - time.monotonic(), 0))
        except subprocess.TimeoutExpired:
            pass
        # 앱 본체가 먼저 끝나도 하위 프로세스가 남을 수 있으므로 그룹째 정리한다.
        with contextlib.suppress(ProcessLookupError):
            os.killpg(process.pid, signal.SIGKILL)
        process.wait()
        # 하위 프로세스가 포트를 쥔 채 아직 종료 중이면 다음 테스트의 포트 확인에 걸리므로 그룹이 사라질 때까지 기다린다.
        _wait_group_gone(process.pid, _SHUTDOWN_TIMEOUT)


def _wait_group_gone(pgid: int, timeout: float) -> None:
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        try:
            os.killpg(pgid, 0)
        except ProcessLookupError:
            return
        time.sleep(0.05)
