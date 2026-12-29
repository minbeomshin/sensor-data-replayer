"""목록을 받고 재생하지 않거나 일부 센서만 재생해도 다음 목록 요청과 종료가 동작하는지 검증."""
from __future__ import annotations

from tests.test_client._replay_client import replay_client


def _list(client, fake_pcaps, start_time: str | None = None) -> dict:
    return client.request(
        "PD_100", "PD_101", vehicle_id=fake_pcaps.vehicle_id, sensor_id_list=fake_pcaps.sensor_id_list,
        start_time=start_time or fake_pcaps.start_time, end_time=fake_pcaps.end_time,
    )


def test_list_again_without_playing_replaces_listing(fake_pcaps):
    with replay_client(fake_pcaps) as client:
        first = _list(client, fake_pcaps)
        assert first["code"] == "OK"
        second = _list(client, fake_pcaps, start_time="20240101120002")
        assert second["code"] == "OK"
        assert [s["startTime"] for s in second["section_list"]] == ["20240101120002"]

        client.send_play_section(first["section_list"][0])
        assert client.receive("PD_201")["code"] == "INVALID_REQUEST"
        client.send_play_section(second["section_list"][0])
        assert client.receive("PD_201")["code"] == "OK"


def test_list_again_after_empty_listing(fake_pcaps):
    with replay_client(fake_pcaps) as client:
        empty = client.request(
            "PD_100", "PD_101", vehicle_id=fake_pcaps.vehicle_id, sensor_id_list=fake_pcaps.sensor_id_list,
            start_time="20250101120000", end_time="20250101120004",
        )
        assert (empty["code"], empty["section_list"]) == ("OK", [])
        assert _list(client, fake_pcaps)["code"] == "OK"


def test_close_after_listing_replies_and_accepts_next_list(fake_pcaps):
    with replay_client(fake_pcaps) as client:
        assert _list(client, fake_pcaps)["code"] == "OK"
        assert client.request("PD_300", "PD_301")["code"] == "OK"
        assert _list(client, fake_pcaps)["code"] == "OK"


def test_list_again_after_playing_some_sensors(fake_pcaps):
    with replay_client(fake_pcaps) as client:
        section = _list(client, fake_pcaps)["section_list"][0]
        played = client.request(
            "PD_200", "PD_201", vehicle_id=fake_pcaps.vehicle_id, sensor_id_list=fake_pcaps.sensor_id_list[:1],
            section_id=section["sectionId"], start_time=section["startTime"], end_time=section["endTime"],
        )
        assert played["code"] == "OK"
        assert _list(client, fake_pcaps)["code"] == "OK"
