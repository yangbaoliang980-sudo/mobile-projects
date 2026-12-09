"""Read the Windows process list without launching tasklist for every card."""
import ctypes
from ctypes import wintypes

class ProcessEntry(ctypes.Structure):
    _fields_=[('size',wintypes.DWORD),('usage',wintypes.DWORD),
              ('pid',wintypes.DWORD),('heap',ctypes.c_size_t),
              ('module',wintypes.DWORD),('threads',wintypes.DWORD),
              ('parent',wintypes.DWORD),('priority',wintypes.LONG),
              ('flags',wintypes.DWORD),('exe',wintypes.WCHAR*260)]

def is_running(name):
    kernel=ctypes.WinDLL('kernel32',use_last_error=True)
    kernel.CreateToolhelp32Snapshot.argtypes=(wintypes.DWORD,wintypes.DWORD)
    kernel.CreateToolhelp32Snapshot.restype=wintypes.HANDLE
    kernel.Process32FirstW.argtypes=(wintypes.HANDLE,ctypes.POINTER(ProcessEntry))
    kernel.Process32NextW.argtypes=kernel.Process32FirstW.argtypes
    kernel.CloseHandle.argtypes=(wintypes.HANDLE,)
    snapshot=kernel.CreateToolhelp32Snapshot(2,0)
    if snapshot==ctypes.c_void_p(-1).value:raise ctypes.WinError(ctypes.get_last_error())
    try:
        row=ProcessEntry();row.size=ctypes.sizeof(row)
        found=kernel.Process32FirstW(snapshot,ctypes.byref(row))
        while found:
            if row.exe.casefold()==name.casefold():return True
            found=kernel.Process32NextW(snapshot,ctypes.byref(row))
        error=ctypes.get_last_error()
        if error!=18:raise ctypes.WinError(error)
        return False
    finally:kernel.CloseHandle(snapshot)
