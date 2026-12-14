"""Native Windows file picker, owned by the game window."""
import ctypes as ct
from ctypes import wintypes as wt
import sys


def choose_legacy_save(owner):
    if sys.platform != "win32":
        raise OSError("此平台请通过 --import-save 选择旧存档")

    class OpenFileName(ct.Structure):
        _fields_ = [
            ("size", wt.DWORD), ("owner", wt.HWND), ("instance", wt.HINSTANCE),
            ("filter", wt.LPCWSTR), ("custom_filter", wt.LPWSTR), ("custom_size", wt.DWORD),
            ("filter_index", wt.DWORD), ("file", wt.LPWSTR), ("file_size", wt.DWORD),
            ("file_title", wt.LPWSTR), ("file_title_size", wt.DWORD), ("initial_dir", wt.LPCWSTR),
            ("title", wt.LPCWSTR), ("flags", wt.DWORD), ("file_offset", wt.WORD),
            ("extension_offset", wt.WORD), ("default_extension", wt.LPCWSTR),
            ("custom_data", wt.LPARAM), ("hook", ct.c_void_p), ("template", wt.LPCWSTR),
            ("reserved", ct.c_void_p), ("reserved_word", wt.DWORD), ("extra_flags", wt.DWORD),
        ]

    buffer = ct.create_unicode_buffer(32768)
    dialog = OpenFileName()
    dialog.size = ct.sizeof(dialog)
    dialog.owner = owner
    dialog.filter = "旧版游戏存档\0*.dat\0所有文件\0*.*\0\0"
    dialog.filter_index = 1
    dialog.file = ct.cast(buffer, wt.LPWSTR)
    dialog.file_size = len(buffer)
    dialog.title = "选择旧版游戏的 save.dat"
    dialog.flags = 0x1000 | 0x800 | 0x8 | 0x80000
    library = ct.WinDLL("comdlg32", use_last_error=True)
    library.GetOpenFileNameW.argtypes = [ct.POINTER(OpenFileName)]
    library.GetOpenFileNameW.restype = wt.BOOL
    if library.GetOpenFileNameW(ct.byref(dialog)):
        return buffer.value
    error = library.CommDlgExtendedError()
    if error:
        raise OSError(f"无法打开文件选择窗口（{error}）")
    return None
