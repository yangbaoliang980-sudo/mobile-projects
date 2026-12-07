"""P21 Windows isolated filesystem adapter. Preserve fail-closed sync and exclusion."""
from contextlib import contextmanager
import os
import sys
from pathlib import Path
import time
import uuid
from .model import SaveError, need, encode, decode
from . import fs_posix

def platform_check():
    need(os.name in ("nt", "posix"), "E_PLATFORM_NOT_PROBED")

def no_symlinks(path):
    path = fs_posix.no_symlinks(path)
    if os.name == "nt":
        for item in (path, *path.parents):
            if item.exists():
                need(not item.lstat().st_file_attributes & 0x400, "E_REPARSE_POINT", str(item))
    return path

def sync_dir(path):
    if os.name != "nt":
        return fs_posix.sync_dir(path)
    import ctypes
    from ctypes import wintypes as w
    kernel = ctypes.WinDLL("kernel32", use_last_error=True)
    kernel.CreateFileW.argtypes = [w.LPCWSTR, w.DWORD, w.DWORD, w.LPVOID, w.DWORD, w.DWORD, w.HANDLE]
    kernel.CreateFileW.restype = w.HANDLE
    handle = kernel.CreateFileW(str(path), 0x40000000, 7, None, 3, 0x02000000, None)
    if handle == w.HANDLE(-1).value:
        raise ctypes.WinError(ctypes.get_last_error())
    try:
        if not kernel.FlushFileBuffers(w.HANDLE(handle)):
            raise ctypes.WinError(ctypes.get_last_error())
    finally:
        kernel.CloseHandle(w.HANDLE(handle))

def sync_file(path):
    with open(path, "r+b") as file:
        os.fsync(file.fileno())

def _android_publish_new(source, destination):
    """Publish a flushed temporary file without overwriting any existing name.

    Android app sandboxes can reject hard links. Android API 30+ exposes the
    atomic RENAME_NOREPLACE operation; fail closed if unavailable or unsupported.
    """
    import ctypes
    libc = ctypes.CDLL('libc.so', use_errno=True)
    rename = libc.renameat2
    rename.argtypes = [ctypes.c_int, ctypes.c_char_p, ctypes.c_int, ctypes.c_char_p, ctypes.c_uint]
    rename.restype = ctypes.c_int
    if rename(-100, os.fsencode(source), -100, os.fsencode(destination), 1) != 0:
        error = ctypes.get_errno()
        raise OSError(error, os.strerror(error), str(destination))

def atomic_bytes(path, raw, *, new=False, mode=0o600):
    path = no_symlinks(path)
    need(path.parent.is_dir(), "E_PARENT_MISSING")
    if new:
        need(not path.exists(), "E_DESTINATION_EXISTS")
    tmp = path.with_name(path.name + ".partial." + uuid.uuid4().hex)
    try:
        with os.fdopen(os.open(tmp, os.O_WRONLY|os.O_CREAT|os.O_EXCL| getattr(os,"O_BINARY",0), mode), "wb") as file:
            file.write(raw)
            file.flush()
            os.fsync(file.fileno())
        if new and os.name == 'nt':
            # Windows rename refuses an existing destination and preserves read-only mode.
            os.rename(tmp, path)
        elif new and hasattr(sys, 'getandroidapilevel'):
            _android_publish_new(tmp, path)
        elif new:
            os.link(tmp, path)
            tmp.unlink()
        else:
            os.replace(tmp, path)
        sync_dir(path.parent)
    finally:
        if tmp.exists():
            tmp.unlink()

def write_json(path,value,*,new=False,mode=0o600):
    atomic_bytes(path,encode(value),new=new,mode=mode)

def read_json(path):
    path = no_symlinks(path)
    need(path.is_file(), "E_FILE_MISSING", path.name)
    with path.open("rb") as file:
        return decode(file.read(1_048_577))

@contextmanager
def file_lock(path, timeout=2.0):
    if os.name != "nt":
        with fs_posix.file_lock(path, timeout):
            yield
        return
    import msvcrt
    path = no_symlinks(path)
    deadline = time.monotonic() + timeout
    with open(path, "a+b", buffering=0) as file:
        file.seek(0)
        while True:
            try:
                msvcrt.locking(file.fileno(), msvcrt.LK_NBLCK, 1)
                break
            except OSError as error:
                if error.errno not in (13, 11, 36):
                    raise
                if time.monotonic() >= deadline:
                    raise SaveError("E_BUSY", retryable=True) from error
                time.sleep(.01)
        try:
            yield
        finally:
            file.seek(0)
            msvcrt.locking(file.fileno(), msvcrt.LK_UNLCK, 1)

def io_error(exc):
    import errno
    if isinstance(exc, OSError) and exc.errno in (errno.ENOSPC, getattr(errno,"EDQUOT",-1)):
        return SaveError("E_DISK_FULL", retryable=True)
    if isinstance(exc,PermissionError):
        return SaveError("E_PERMISSION")
    return SaveError("E_IO",type(exc).__name__)
