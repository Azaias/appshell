from collections import deque
from time import perf_counter, sleep


class Clock:
    """
    Frame timing. `tick()` returns the time since the previous tick, clamped: a hitch (the OS
    stalling the process, a breakpoint, a blocking dialog) must not reach the simulation as
    one enormous step, and a zero step must not either.
    """

    def __init__(self, min_dt: float = 0.0001, max_dt: float = 0.1, fps_window: int = 60):
        self.min_dt = min_dt
        self.max_dt = max_dt
        self.dt = 0.0
        self.frame = 0
        self._start = 0.0
        self._last = 0.0
        self._recent: deque[float] = deque(maxlen=fps_window)

    def start(self) -> None:
        self._start = self._last = perf_counter()
        self.dt = 0.0
        self.frame = 0
        self._recent.clear()

    def tick(self, fps_limit: int = 0) -> float:
        if fps_limit > 0:
            remaining = 1.0 / fps_limit - (perf_counter() - self._last)
            if remaining > 0:
                sleep(remaining)
        now = perf_counter()
        self.dt = min(max(now - self._last, self.min_dt), self.max_dt)
        self._last = now
        self._recent.append(self.dt)
        self.frame += 1
        return self.dt

    @property
    def time(self) -> float:
        """ Seconds since `start()`, as of the last tick. """
        return self._last - self._start

    @property
    def fps(self) -> float:
        """ Frames per second, averaged over the last frames. """
        total = sum(self._recent)
        return len(self._recent) / total if total > 0 else 0.0
