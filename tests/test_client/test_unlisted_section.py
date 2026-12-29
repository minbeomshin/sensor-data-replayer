"""응답한 목록에 없는 구간·센서의 재생만 거절하고, 목록을 다시 요청하지 않아도 올바른 구간을 재생하는지 검증."""
from __future__ import annotations

import time
from pathlib import Path

import pytest

from tests.test_client._replay_client import replay_client

_LISTED_SENSOR = "AT128_ROOF_FRONT"
_MISSING = "20240101120001"


@pytest.fixture
def missing_second(fake_pcaps):
    """중간 1초의 원본을 잠시 치워 목록이 120000~120000과 120002~120004로 나뉘게 한다."""
    vehicle_dir: Path = fake_pcaps.raw_root / fake_pcaps.raw_prefix / fake_pcaps.vehicle_id
    originals = {path: path.read_bytes() for path in vehicle_dir.rglob(f"*_{_MISSING}.pcap")}
    assert originals
    for path in originals:
        path.unlink()
    yield
    for path, data in originals.items():
        path.write_bytes(data)


def test_unlisted_play_is_rejected_and_listed_play_works(fake_pcaps, missing_second):
    with replay_client(fake_pcaps) as client:
        listed = client.request(
            "PD_100", "PD_101", vehicle_id=fake_pcaps.vehicle_id, sensor_id_list=fake_pcaps.sensor_id_list,
            start_time=fake_pcaps.start_time, end_time=fake_pcaps.end_time,
        )
        assert [(s["startTime"], s["endTime"]) for s in listed["section_list"]] == [
            ("20240101120000", "20240101120000"), ("20240101120002", "20240101120004"),
        ]

        def play(start: object, end: object, sensors: list[str]) -> dict:
            return client.request(
                "PD_200", "PD_201", vehicle_id=fake_pcaps.vehicle_id, sensor_id_list=sensors,
                section_id=1, start_time=start, end_time=end,
            )

        for start, end, sensors, reason in (
            ("20240101120000", "20240101120004", [_LISTED_SENSOR], "section not in playable list"),
            ("20240101120003", "20240101120002", [_LISTED_SENSOR], "invalid section"),
            ("2024010112000", "20240101120004", [_LISTED_SENSOR], "invalid time"),
            (None, "20240101120004", [_LISTED_SENSOR], "invalid time"),
            ("20240101120002", "20240101120004", [_LISTED_SENSOR, "AT128_ROOF_LEFT"], "sensor not in playable list"),
        ):
            reply = play(start, end, sensors)
            assert reply["code"] == "INVALID_REQUEST"
            assert reply["reason"].startswith(reason)

        # 둘째 구간의 일부를, 목록 센서의 일부로 재생한다. 송출은 응답보다 먼저 시작하므로 재생 전부터 센다.
        client.monitor.reset_count()
        assert play("20240101120002", "20240101120003", [_LISTED_SENSOR])["code"] == "OK"
        time.sleep(1.5)
        assert client.monitor.get_count() > 0
