"""
Windows' file dialogs (the Explorer ones: IFileOpenDialog and IFileSaveDialog), called
through COM with ctypes. See `appshell.filedialog` for the interface.

Given an owner window the dialog is modal to it: Windows disables the owner until the
dialog closes and keeps the dialog above it. That works from another thread than the
owner's, which is how an application shows one without stopping its main loop.
"""
import ctypes
import re
import uuid
from ctypes import POINTER, byref, c_long, c_uint, c_ulong, c_void_p, c_wchar_p


class _GUID(ctypes.Structure):
    _fields_ = [("bytes", ctypes.c_ubyte * 16)]


def _guid(text: str) -> _GUID:
    return _GUID.from_buffer_copy(uuid.UUID(text).bytes_le)


class _FilterSpec(ctypes.Structure):            # COMDLG_FILTERSPEC
    _fields_ = [("name", c_wchar_p), ("spec", c_wchar_p)]


_CLSID_FILE_OPEN_DIALOG = _guid("DC1C5A9C-E88A-4DDE-A5A1-60F82A20AEF7")
_CLSID_FILE_SAVE_DIALOG = _guid("C0B4E2F3-BA21-4773-8DBA-335EC946EB8B")
_IID_FILE_OPEN_DIALOG = _guid("D57C7288-D4AD-4768-BE02-9D969532D960")
_IID_FILE_SAVE_DIALOG = _guid("84BCCD23-5FDE-4CDB-AEA4-AF64B83D78AB")
_IID_SHELL_ITEM = _guid("43826D1E-E718-42EE-BC55-A1E261C37BFE")

_COINIT_APARTMENTTHREADED, _COINIT_DISABLE_OLE1DDE = 0x2, 0x4
_CLSCTX_INPROC_SERVER = 0x1
_FOS_NOCHANGEDIR, _FOS_PICKFOLDERS, _FOS_FORCEFILESYSTEM, _FOS_ALLOWMULTISELECT = 0x8, 0x20, 0x40, 0x200
_SIGDN_FILESYSPATH = 0x80058000
_CANCELLED = -2147023673                        # HRESULT_FROM_WIN32(ERROR_CANCELLED)

# Positions in the vtables (IUnknown's three methods come first in each).
_RELEASE = 2
_SHOW, _SET_FILE_TYPES, _SET_OPTIONS, _GET_OPTIONS, _SET_FOLDER = 3, 4, 9, 10, 12       # IFileDialog
_SET_FILE_NAME, _SET_TITLE, _GET_RESULT, _SET_DEFAULT_EXTENSION = 15, 17, 20, 22
_GET_RESULTS = 27                               # IFileOpenDialog
_GET_DISPLAY_NAME = 5                           # IShellItem
_GET_COUNT, _GET_ITEM_AT = 7, 8                 # IShellItemArray

# Libraries of our own, so the argument types set here don't change anyone else's.
_ole32 = ctypes.WinDLL("ole32")
_shell32 = ctypes.WinDLL("shell32")
_ole32.CoInitializeEx.argtypes = [c_void_p, c_ulong]
_ole32.CoInitializeEx.restype = c_long
_ole32.CoUninitialize.argtypes = []
_ole32.CoUninitialize.restype = None
_ole32.CoCreateInstance.argtypes = [POINTER(_GUID), c_void_p, c_ulong, POINTER(_GUID), POINTER(c_void_p)]
_ole32.CoCreateInstance.restype = ctypes.HRESULT
_ole32.CoTaskMemFree.argtypes = [c_void_p]
_ole32.CoTaskMemFree.restype = None
_shell32.SHCreateItemFromParsingName.argtypes = [c_wchar_p, c_void_p, POINTER(_GUID), POINTER(c_void_p)]
_shell32.SHCreateItemFromParsingName.restype = c_long


def _call(this: c_void_p, index: int, *args: tuple, check: bool = True) -> int:
    """
    Call the method at `index` of a COM object's vtable; `args` are (C type, value) pairs.
    A failure raises OSError, unless `check` is off: then the HRESULT is returned.
    """
    vtable = ctypes.cast(this, POINTER(POINTER(c_void_p)))[0]
    prototype = ctypes.WINFUNCTYPE(ctypes.HRESULT if check else c_long, c_void_p, *[kind for kind, _ in args])
    return prototype(vtable[index])(this, *[value for _, value in args])


def _release(this: c_void_p) -> None:
    if this:
        _call(this, _RELEASE, check=False)


def _path(item: c_void_p) -> str:
    """ The file system path of an IShellItem. """
    text = c_void_p()
    _call(item, _GET_DISPLAY_NAME, (c_ulong, _SIGDN_FILESYSPATH), (POINTER(c_void_p), byref(text)))
    try:
        return ctypes.wstring_at(text.value)
    finally:
        _ole32.CoTaskMemFree(text)


def show(mode: str, title: str, folder: str, name: str, filters: list[tuple[str, list[str]]],
         owner: int | None) -> list[str]:
    # COM is set up per thread. If this thread already has it another way that is fine too,
    # only then it isn't ours to shut down.
    initialised = _ole32.CoInitializeEx(None, _COINIT_APARTMENTTHREADED | _COINIT_DISABLE_OLE1DDE) >= 0
    try:
        return _show(mode, title, folder, name, filters, owner)
    finally:
        if initialised:
            _ole32.CoUninitialize()


def _show(mode: str, title: str, folder: str, name: str, filters: list[tuple[str, list[str]]],
          owner: int | None) -> list[str]:
    save = mode == "save"
    dialog = c_void_p()
    _ole32.CoCreateInstance(byref(_CLSID_FILE_SAVE_DIALOG if save else _CLSID_FILE_OPEN_DIALOG), None,
                            _CLSCTX_INPROC_SERVER,
                            byref(_IID_FILE_SAVE_DIALOG if save else _IID_FILE_OPEN_DIALOG), byref(dialog))
    try:
        options = c_ulong()
        _call(dialog, _GET_OPTIONS, (POINTER(c_ulong), byref(options)))
        # File system paths only, and the process's working directory stays where it is.
        flags = options.value | _FOS_FORCEFILESYSTEM | _FOS_NOCHANGEDIR
        if mode == "folder":
            flags |= _FOS_PICKFOLDERS
        elif mode == "open_multiple":
            flags |= _FOS_ALLOWMULTISELECT
        _call(dialog, _SET_OPTIONS, (c_ulong, flags))
        if title:
            _call(dialog, _SET_TITLE, (c_wchar_p, title))
        if filters and mode != "folder":
            specs = (_FilterSpec * len(filters))(*[
                _FilterSpec(label, ";".join("*.*" if pattern == "*" else pattern for pattern in patterns))
                for label, patterns in filters])
            _call(dialog, _SET_FILE_TYPES, (c_uint, len(filters)), (POINTER(_FilterSpec), specs))
            extension = re.fullmatch(r"\*\.(\w+)", filters[0][1][0])
            if save and extension:
                # Added to a name typed without one; it follows the filter the user selects.
                _call(dialog, _SET_DEFAULT_EXTENSION, (c_wchar_p, extension.group(1)))
        if name:
            _call(dialog, _SET_FILE_NAME, (c_wchar_p, name))
        if folder:
            item = c_void_p()
            if _shell32.SHCreateItemFromParsingName(folder, None, byref(_IID_SHELL_ITEM), byref(item)) >= 0:
                try:
                    _call(dialog, _SET_FOLDER, (c_void_p, item))
                finally:
                    _release(item)

        result = _call(dialog, _SHOW, (c_void_p, owner), check=False)       # returns when the user is done
        if result == _CANCELLED:
            return []
        if result < 0:
            raise ctypes.WinError(result)

        if mode != "open_multiple":
            item = c_void_p()
            _call(dialog, _GET_RESULT, (POINTER(c_void_p), byref(item)))
            try:
                return [_path(item)]
            finally:
                _release(item)
        items, paths = c_void_p(), []
        _call(dialog, _GET_RESULTS, (POINTER(c_void_p), byref(items)))
        try:
            count = c_ulong()
            _call(items, _GET_COUNT, (POINTER(c_ulong), byref(count)))
            for index in range(count.value):
                item = c_void_p()
                _call(items, _GET_ITEM_AT, (c_ulong, index), (POINTER(c_void_p), byref(item)))
                try:
                    paths.append(_path(item))
                finally:
                    _release(item)
        finally:
            _release(items)
        return paths
    finally:
        _release(dialog)
