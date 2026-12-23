from __future__ import annotations

from abc import abstractmethod
import time
from typing import Any, Optional

from python_library.state import StateMachine

from common.process.app_process import AppProcess


class StepProcess(AppProcess):
    def __init__(self, app_name: str, process_name: str) -> None:
        super().__init__(app_name, process_name)
        self._state_machine: Optional[StateMachine[Any, Any]] = None

    def set_state_machine(self, state_machine: StateMachine[Any, Any]) -> None:
        # 첫 tick() 전에는 current_id가 None이라, 그 사이에 온 요청이 WAIT가 아니라고 거절된다
        state_machine.tick()
        self._state_machine = state_machine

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
