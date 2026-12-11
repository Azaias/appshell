"""
Logging on top of the standard `logging` module.

Two loggers: "appshell" for the framework and "app" for your code (`appshell.log.info(...)` and
friends). Nothing is printed until `init()` installs a console handler, so the package
stays quiet when embedded in a program that configures logging itself.

`LogBuffer` keeps the most recent records in memory for a log panel or a status bar.
"""
import logging
import sys
import threading
from collections import deque
from dataclasses import dataclass

DEBUG, INFO, WARNING, ERROR, CRITICAL = logging.DEBUG, logging.INFO, logging.WARNING, logging.ERROR, logging.CRITICAL

core = logging.getLogger("appshell")
app = logging.getLogger("app")
core.addHandler(logging.NullHandler())

_console_handler: logging.Handler | None = None

debug = app.debug
info = app.info
warning = warn = app.warning
error = app.error
critical = fatal = app.critical
exception = app.exception


class _ColorFormatter(logging.Formatter):
    _COLORS = {DEBUG: "\x1b[36m", INFO: "\x1b[32m", WARNING: "\x1b[33m", ERROR: "\x1b[31m", CRITICAL: "\x1b[1;31m"}

    def __init__(self, fmt: str, datefmt: str, color: bool):
        super().__init__(fmt, datefmt)
        self._color = color

    def format(self, record: logging.LogRecord) -> str:
        text = super().format(record)
        if not self._color:
            return text
        return f"{self._COLORS.get(record.levelno, '')}{text}\x1b[0m"


def _supports_color(stream) -> bool:
    if not hasattr(stream, "isatty") or not stream.isatty():
        return False
    if sys.platform != "win32":
        return True
    try:    # Turn on ANSI escape processing in the Windows console.
        import ctypes
        kernel32 = ctypes.windll.kernel32
        handle = kernel32.GetStdHandle(-12)     # STD_ERROR_HANDLE
        mode = ctypes.c_uint32()
        if not kernel32.GetConsoleMode(handle, ctypes.byref(mode)):
            return False
        return bool(kernel32.SetConsoleMode(handle, mode.value | 0x0004))
    except Exception:
        return False


def _level(level) -> int:
    if isinstance(level, str):
        name = level.strip().upper()
        return {"WARN": WARNING, "FATAL": CRITICAL}.get(name, getattr(logging, name, DEBUG))
    return int(level)


def init(level: int | str = INFO, file: str | None = None) -> None:
    """
    Print the "appshell" and "app" loggers to the console (coloured by level) at `level`, and
    optionally also write them to `file`. Calling it again only changes the level.
    """
    global _console_handler
    level = _level(level)
    core.setLevel(level)
    app.setLevel(level)
    # A windowed frozen executable has no stderr to write to.
    if _console_handler is None and sys.stderr is not None:
        handler = logging.StreamHandler()
        handler.setFormatter(_ColorFormatter("[%(asctime)s] %(name)s: %(message)s", "%H:%M:%S",
                                             _supports_color(sys.stderr)))
        add_handler(handler)
        _console_handler = handler
    if file:
        add_file_handler(file)


def add_handler(handler: logging.Handler) -> None:
    """ Attach `handler` to both loggers. """
    core.addHandler(handler)
    app.addHandler(handler)


def remove_handler(handler: logging.Handler) -> None:
    core.removeHandler(handler)
    app.removeHandler(handler)


def add_file_handler(path, level: int | str = DEBUG) -> logging.Handler:
    """
    Also write the logs to `path` (overwritten each run). Worth doing in a shipped, windowed
    executable, where a crash would otherwise leave nothing to diagnose.
    """
    handler = logging.FileHandler(path, mode="w", encoding="utf-8")
    handler.setFormatter(logging.Formatter("[%(asctime)s] %(name)s %(levelname)s: %(message)s", "%H:%M:%S"))
    handler.setLevel(_level(level))
    add_handler(handler)
    return handler


def shutdown() -> None:
    """ Remove the console handler installed by `init()`. """
    global _console_handler
    if _console_handler is not None:
        remove_handler(_console_handler)
        _console_handler = None


# ---------- In-memory buffer ---------- #
@dataclass
class LogEntry:
    seq: int
    level: int
    logger: str
    time: str
    message: str


class LogBuffer(logging.Handler):
    """
    A handler that keeps the last `capacity` records, safe to fill from any thread.

        buffer = appshell.log.LogBuffer()
        appshell.log.add_handler(buffer)
    """

    def __init__(self, capacity: int = 2000, level: int = DEBUG):
        super().__init__(level=level)
        self._entries: deque[LogEntry] = deque(maxlen=capacity)
        self._entries_lock = threading.Lock()
        self._counts: dict[int, int] = {}
        self._time = logging.Formatter()
        self.version = 0        # bumps with every change, for auto-scrolling views

    def emit(self, record: logging.LogRecord) -> None:
        try:
            message = record.getMessage()
            if record.exc_info:
                message = f"{message}\n{self._time.formatException(record.exc_info)}"
        except Exception:
            message = str(record.msg)
        entry = LogEntry(0, record.levelno, record.name, self._time.formatTime(record, "%H:%M:%S"), message)
        with self._entries_lock:
            entry.seq = self.version
            self._entries.append(entry)
            self._counts[record.levelno] = self._counts.get(record.levelno, 0) + 1
            self.version += 1

    def snapshot(self) -> list[LogEntry]:
        with self._entries_lock:
            return list(self._entries)

    def last(self) -> LogEntry | None:
        with self._entries_lock:
            return self._entries[-1] if self._entries else None

    def count(self, *levels: int) -> int:
        """ Records received at the given levels since the last `clear()`. """
        with self._entries_lock:
            return sum(self._counts.get(level, 0) for level in levels)

    def clear(self) -> None:
        with self._entries_lock:
            self._entries.clear()
            self._counts.clear()
            self.version += 1
