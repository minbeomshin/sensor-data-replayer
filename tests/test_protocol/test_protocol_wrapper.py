"""요청 값에 구분자가 들어 있어도 메시지를 온전히 해석하는지 검증."""
from __future__ import annotations

from protocol.protocol_meta import E_PROTOCOL_ID, ProtocolMeta
from protocol.protocol_wrapper import ProtocolWrapper


def test_delimiter_in_values_survives_round_trip():
    packet = ProtocolMeta.instance().get_protocol_factory(E_PROTOCOL_ID.PLAY_REQ)(
        "REST_SERVER/REST_SERVER", "MESSAGE_BRIDGE/MESSAGE_BRIDGE",
        1, "|:|", ["GNSS", "a|:|b|:|c"], "a|:|b", "|:|20240101120004",
    )
    wrapper = ProtocolWrapper.get_protocol_wrapper(packet)

    decoded_wrapper, decoded = ProtocolWrapper.decode_protocol_wrapper_with_message_protocol(
        wrapper.get_protocol_packet_message()
    )

    assert decoded == packet
    assert decoded_wrapper.message_id == wrapper.message_id
