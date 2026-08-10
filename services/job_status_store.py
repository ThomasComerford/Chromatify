from threading import Lock

from model.job_state import JobState


class JobStatusStore:
    """
    Store for job status
    """
    def __init__(self):
        self._lock = Lock()
        self._state = JobState()

    def update(self, **kwargs):
        with self._lock:
            for key, value in kwargs.items():
                setattr(self._state, key, value)

    # Return a copy of the current state     
    def get(self):
        with self._lock:
            return JobState(**vars(self._state))
