"""값에 내부 메시지 구분자가 든 요청만 거절하고, 그 뒤의 올바른 요청은 처리하는지 검증."""
from __future__ import annotations

from tests.test_client._replay_client import replay_client


def test_play_with_delimiter_is_rejected_and_next_play_works(fake_pcaps):
    with replay_client(fake_pcaps) as client:
        listed = client.request(
            "PD_100", "PD_101", vehicle_id=fake_pcaps.vehicle_id, sensor_id_list=fake_pcaps.sensor_id_list,
            start_time=fake_pcaps.start_time, end_time=fake_pcaps.end_time,
        )
        assert listed["code"] == "OK"

        def play(start_time: str) -> dict:
            return client.request(
                "PD_200", "PD_201", vehicle_id=fake_pcaps.vehicle_id, sensor_id_list=fake_pcaps.sensor_id_list,
                section_id=1, start_time=start_time, end_time=fake_pcaps.end_time,
            )

        rejected = play("a|:|b")
        assert rejected["code"] == "INVALID_REQUEST"
        assert "a|:|b" in rejected["reason"]
        assert play(fake_pcaps.start_time)["code"] == "OK"
