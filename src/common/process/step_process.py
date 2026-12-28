from __future__ import annotations

from abc import abstractmethod
from contextlib import AbstractContextManager, nullcontext
import time
from typing import Any, Optional

from python_library.state import StateMachine

from common.process.app_process import AppProcess
from common.state.locked_state_machine import LockedStateMachine


class StepProcess(AppProcess):
    def __init__(self, app_name: str, process_name: str) -> None:
        super().__init__(app_name, process_name)
        self._state_machine: Optional[StateMachine[Any, Any]] = None

    def set_state_machine(self, state_machine: StateMachine[Any, Any]) -> None:
        # 첫 tick() 전에는 current_id가 None이라, 그 사이에 온 요청이 WAIT가 아니라고 거절된다
        state_machine.tick()
        self._state_machine = state_machine

    def message_lock(self) -> AbstractContextManager[object]:
        """메시지 하나를 처리하는 동안 리스너가 쥔다.

        IMDG와 Inner Queue 리스너는 다른 스레드라, 처리 도중 끼어들면 응답 순서가 바뀌거나 예약된 전환을 덮어쓴다.
        """
        if isinstance(self._state_machine, LockedStateMachine):
            return self._state_machine.lock
        return nullcontext()

    def action(self) -> None:
        self._set_config()
        self.on_init()
        self.on_proc_once()

        try:
            while self.is_running():
                self.on_proc_every_frame()

                if self._state_machine is not None:
                    self._state_machine.tick()

                time.sleep(0.001)
        except Exception as e:
            raise e

    @abstractmethod
    def on_init(self):
        raise NotImplementedError

    @abstractmethod
    def on_proc_once(self):
        raise NotImplementedError

    @abstractmethod
    def on_proc_every_frame(self):
        raise NotImplementedError
