from dataclasses import dataclass
from enum import Enum


class JobStatusEnum(Enum):
    PENDING = "pending"
    RUNNING = "running"
    COMPLETED = "completed"
    FAILED = "failed"

@dataclass
class JobState:
    status: JobStatusEnum = JobStatusEnum.PENDING
    progress: int = 0
    message: str | None = None
    start_time: float | None = None
    end_time: float | None = None
