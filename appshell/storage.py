"""
User settings as a dataclass saved to JSON in the application's user directory.

    from appshell.storage import Settings

    @dataclass
    class NotesSettings(Settings):
        theme: str = "dark"
        recent_files: list[str] = field(default_factory=list)

    settings = NotesSettings.load("Notes")      # defaults when there is no file yet
    settings.theme = "light"
    settings.save()
"""
import json
import logging
from dataclasses import asdict, dataclass, field, fields
from pathlib import Path

from .core._atomic_file import write_text_atomic as _write_text_atomic
from .core.paths import user_dir as _user_dir

__all__ = ["Settings"]

_log = logging.getLogger("appshell")


@dataclass
class Settings:
    """
    Subclass with `@dataclass` and add fields (with defaults). Values must be JSON types:
    numbers, strings, booleans, lists and dicts of those.

    Loading is forgiving: a missing or unreadable file gives the defaults, unknown keys are
    ignored, and fields the file lacks keep their default, so adding or removing a field
    never breaks existing installations.
    """
    FILE_NAME = "settings.json"

    _path: Path | None = field(default=None, init=False, repr=False, compare=False)

    @classmethod
    def load(cls, app_name: str | None = None, *, path=None):
        """ Read from `path`, or from `FILE_NAME` in `paths.user_dir(app_name)`. """
        target = Path(path) if path is not None else _user_dir(app_name or "Application", create=False) / cls.FILE_NAME
        settings = None
        if target.exists():
            try:
                data = json.loads(target.read_text(encoding="utf-8"))
                names = {f.name for f in fields(cls) if f.init}
                settings = cls(**{key: value for key, value in data.items() if key in names})
            except (OSError, ValueError, TypeError, AttributeError) as error:
                _log.warning("Ignoring unreadable settings file %s (%s)", target, error)
        if settings is None:
            settings = cls()
        settings._path = target
        return settings

    def save(self) -> bool:
        """ Write back to where the settings were loaded from. Returns False (and logs) on failure. """
        if self._path is None:
            raise RuntimeError("These settings were not loaded from a file; use save_as(path)")
        return self.save_as(self._path)

    def save_as(self, path) -> bool:
        self._path = Path(path)
        data = {key: value for key, value in asdict(self).items() if not key.startswith("_")}
        try:
            _write_text_atomic(self._path, json.dumps(data, indent=2) + "\n")
            return True
        except OSError as error:
            _log.warning("Could not save settings to %s: %s", self._path, error)
            return False
