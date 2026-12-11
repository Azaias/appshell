"""
Where files live, for source checkouts and frozen (PyInstaller) executables alike.
"""
import os
import re
import sys
from pathlib import Path

_PACKAGE_DIR = Path(__file__).resolve().parents[1]


def is_frozen() -> bool:
    return bool(getattr(sys, "frozen", False))


def app_root() -> Path:
    """ Where the application's bundled files are: the unpacked bundle when frozen, else the main script's folder. """
    if is_frozen():
        return Path(getattr(sys, "_MEIPASS", Path(sys.executable).parent))
    main = sys.modules.get("__main__")
    main_file = getattr(main, "__file__", None)
    return Path(main_file).resolve().parent if main_file else Path.cwd()


def app_home() -> Path:
    """ The folder a user sees the application in: beside the executable when frozen, else `app_root()`. """
    return Path(sys.executable).parent if is_frozen() else app_root()


def resource_path(*parts: str) -> Path:
    """
    A data file of the application. A file beside the executable wins over the bundled copy,
    so a shipped application's data can be replaced without rebuilding it.
    """
    external = app_home().joinpath(*parts)
    return external if external.exists() else app_root().joinpath(*parts)


def data_path(*parts: str) -> Path:
    """ A file shipped inside this package (fonts). """
    return _PACKAGE_DIR.joinpath("data", *parts)


def user_dir(app_name: str, create: bool = True) -> Path:
    """
    The per-user folder for an application's settings: `%APPDATA%/<name>` on Windows,
    `~/Library/Application Support/<name>` on macOS, `$XDG_CONFIG_HOME/<name>` elsewhere.

    The `APPSHELL_HOME` environment variable replaces the base folder. Set it when driving an
    application from tests or scripts, so they never touch the real user's settings.
    """
    name = re.sub(r'[<>:"/\\|?*\x00-\x1f]', "_", app_name).strip(" .") or "Application"
    override = os.environ.get("APPSHELL_HOME")
    if override:
        base = Path(override)
    elif sys.platform == "win32":
        base = Path(os.environ.get("APPDATA") or Path.home() / "AppData" / "Roaming")
    elif sys.platform == "darwin":
        base = Path.home() / "Library" / "Application Support"
    else:
        base = Path(os.environ.get("XDG_CONFIG_HOME") or Path.home() / ".config")
    path = base / name
    if create:
        path.mkdir(parents=True, exist_ok=True)
    return path
