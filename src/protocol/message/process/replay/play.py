from dataclasses import dataclass

from protocol.message.process.process import (
    abProcessNotiMessage,
    abProcessRequestMessage,
    abProcessResponseMessage,
)


@dataclass
class InrPlayReq(abProcessRequestMessage):
    section_id: int = 0
    vehicle_id: str = ""
    start_time: str = ""
    end_time: str = ""


@dataclass
class InrPlayRep(abProcessResponseMessage):
    pass


@dataclass
class InrPlayEndNoti(abProcessNotiMessage):
    pass


@dataclass
class InrPlayErrorNoti(abProcessNotiMessage):
    reason: str = ""
