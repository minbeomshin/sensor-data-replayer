from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime
from typing import Optional

from protocol.message.imdg.replay.play import PlayReq
from protocol.section_element import SectionElement, SectionElementContainer


@dataclass(frozen=True)
class PlayableListing:
    """마지막으로 응답한 재생 가능 목록. 재생 요청이 이 안에 드는지 판단한다."""

    sensor_ids: list[str] = field(default_factory=list)
    sections: list[SectionElement] = field(default_factory=list)

    def reject_reason(self, packet: PlayReq) -> Optional[str]:
        unlisted = [sensor_id for sensor_id in packet.sensor_id_list if sensor_id not in self.sensor_ids]
        if unlisted:
            return f"sensor not in playable list: {', '.join(unlisted)}"

        start, end = packet.start_time, packet.end_time
        for value in (start, end):
            if not self._is_valid_time(value):
                return f"invalid time: expected YYYYMMDDHHMMSS, got {value!r}"
        if start > end:
            return f"invalid section: start_time {start} is after end_time {end}"
        if not any(section.start_time <= start and end <= section.end_time for section in self.sections):
            return f"section not in playable list: {start} ~ {end}"
        return None

    @staticmethod
    def _is_valid_time(value: object) -> bool:
        # 요청을 파싱할 때 타입은 검사하지 않아 문자열이 아닌 값도 들어온다
        if not isinstance(value, str):
            return False
        try:
            parsed = datetime.strptime(value, SectionElementContainer.TIME_FORMAT)
        except ValueError:
            return False
        # strptime은 자릿수가 모자란 값도 받지만, 파일은 14자리 문자열로 비교해 고른다
        return parsed.strftime(SectionElementContainer.TIME_FORMAT) == value
