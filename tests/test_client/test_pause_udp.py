"""Pause semantic deep validation — UDP 송출 rate가 0으로 떨어지는지 검증."""
import pytest

from tests.test_client._udp_helper import validate_lifecycle_stops_udp


# 재생 응답 뒤 StreamerManager가 WAIT로 돌아가, 재생 중 3초를 센 뒤 보내는 Pause가 거절된다.
# strict라서 #128을 고치면 이 테스트가 XPASS로 실패하므로 표시를 지운다.
@pytest.mark.xfail(reason="#128 StreamerManager returns to WAIT right after PLAY", strict=True)
def test_pause_stops_udp(fake_pcaps):
    """Play 중 UDP packet 도착 → PD_PAUSE → packet 멈춤 검증.

    PcapSenderThread.pause()가 송출 thread의 pause_event를 set해 송출 loop가
    sleep만 하는 상태가 되는 본체 동작을 e2e로 확인.
    """
    validate_lifecycle_stops_udp(
        fake_pcaps,
        lifecycle_req_id="PD_400",
        lifecycle_rep_id="PD_401",
    )
