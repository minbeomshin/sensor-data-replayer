"""등록되지 않은 센서가 든 요청만 거절하고, 그 뒤의 올바른 요청은 계속 처리하는지 검증."""
from __future__ import annotations

from tests.test_client._replay_client import ReplayClient, replay_client

# JSON으로는 문자열이 아닌 센서 ID나 목록이 아닌 값도 올 수 있다.
_REJECTED = [["GNSS", "TYPO"], ["GNSS", 123, ["a"]], [], None]


def _assert_rejected(client: ReplayClient, request_id: str, reply_id: str, **payload) -> None:
    for sensor_id_list in _REJECTED:
        reply = client.request(request_id, reply_id, sensor_id_list=sensor_id_list, **payload)
        assert reply["code"] == "INVALID_REQUEST"
        assert reply["reason"].startswith("unknown sensor: ")


def test_unknown_sensor_is_rejected_and_next_requests_work(fake_pcaps):
    target = {
        "vehicle_id": fake_pcaps.vehicle_id,
        "start_time": fake_pcaps.start_time,
        "end_time": fake_pcaps.end_time,
    }
    with replay_client(fake_pcaps) as client:
        _assert_rejected(client, "PD_100", "PD_101", **target)

        section = client.list_first_section()
        _assert_rejected(client, "PD_200", "PD_201", **target, section_id=section["sectionId"])

        client.send_play_section(section)
        assert client.receive("PD_201")["code"] == "OK"
        assert client.monitor.count_in_window(1) > 0
        assert client.request("PD_300", "PD_301")["code"] == "OK"
