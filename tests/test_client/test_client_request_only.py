"""클라이언트가 보낸 요청용이 아닌 메시지를 다른 클라이언트에 전달하지 않고, 그 뒤의 올바른 요청은 처리하는지 검증."""
from __future__ import annotations

import socketio

from tests.test_client._replay_client import _SERVER_URL, ReplayClient, replay_client

_RESPONSE = {"message_direction": 1, "code": "OK", "code_nm": "OK", "reason": ""}
_PLAY = {"section_id": 1, "vehicle_id": "v", "sensor_id_list": ["GNSS"], "start_time": "", "end_time": ""}
_NOT_REQUESTS = [
    *[(protocol_id, _RESPONSE) for protocol_id in ("PD_101", "PD_201", "PD_301", "PD_401", "PD_501", "PD_601")],
    ("PD_203", {"message_direction": 2, "sensor_id": "GNSS", "reason": "fake"}),
    # 방향을 요청으로 속여도 protocol_id로 거른다.
    ("PD_201", {**_RESPONSE, "message_direction": 0}),
    ("200", _PLAY),
    ("-200", _PLAY),
    ("PD_999", {}),
    (None, {}),
]


def test_only_client_requests_are_handled(fake_pcaps):
    other_sio = socketio.Client()
    with replay_client(fake_pcaps) as sender:
        other = ReplayClient(other_sio, fake_pcaps, sender.monitor)
        other_sio.connect(_SERVER_URL, wait_timeout=10)
        try:
            for protocol_id, payload in _NOT_REQUESTS:
                sender.send(protocol_id, **payload)

            # 무시하지 않고 전달했다면 목록 응답보다 먼저 도착한다.
            assert sender.list_first_section()
            assert other.receive("PD_101")["code"] == "OK"
        finally:
            other_sio.disconnect()
