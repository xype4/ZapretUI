"""Общие модели состояний приложения (без Tkinter)."""

from dataclasses import dataclass, field
from enum import Enum
from typing import Any, Optional


class RunState(Enum):
    STOPPED = "stopped"
    STARTING = "starting"
    RUNNING = "running"
    STOPPING = "stopping"


@dataclass
class RunSnapshot:
    state: RunState = RunState.STOPPED
    running: dict[str, bool] = field(default_factory=dict)
    can_start: bool = False
    busy_text: Optional[str] = None
    # key -> (доступен ли переключатель, включён ли)
    switches: dict[str, tuple[bool, bool]] = field(default_factory=dict)
    # key -> можно ли запустить компонент сейчас (наличие + переключатель + готовность)
    startable: dict[str, bool] = field(default_factory=dict)

    @property
    def any_running(self):
        return any(self.running.values())


class UpdateState(Enum):
    IDLE = "idle"
    CHECKING = "checking"
    UP_TO_DATE = "up_to_date"
    UPDATE_AVAILABLE = "update_available"
    UPDATING = "updating"


@dataclass
class UpdateInfo:
    available: bool = False
    latest: Optional[str] = None
    local: Optional[str] = None


@dataclass
class UpdateSnapshot:
    key: str
    state: UpdateState = UpdateState.IDLE
    installed: bool = False
    available: bool = False
    latest: Optional[str] = None
    local: Optional[str] = None
    text: Optional[str] = None
    error: Optional[str] = None
    extra: Any = None

    @property
    def updating(self):
        return self.state == UpdateState.UPDATING

    @property
    def checking(self):
        return self.state == UpdateState.CHECKING

    @property
    def needs_update(self):
        return (not self.installed) or self.available
