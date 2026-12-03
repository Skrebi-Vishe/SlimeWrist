# SPDX-License-Identifier: MIT
# Copyright (c) 2026 Skrebi (Skrebi-Vishe)
"""Cheap native process detection on a worker, never on the GUI thread."""

import ctypes as C
import threading
from ctypes import wintypes as W


class PROCESSENTRY32W(C.Structure):
    _fields_ = [
        ('dwSize', W.DWORD),
        ('cntUsage', W.DWORD),
        ('th32ProcessID', W.DWORD),
        ('th32DefaultHeapID', C.c_size_t),
        ('th32ModuleID', W.DWORD),
        ('cntThreads', W.DWORD),
        ('th32ParentProcessID', W.DWORD),
        ('pcPriClassBase', W.LONG),
        ('dwFlags', W.DWORD),
        ('szExeFile', W.WCHAR * 260),
    ]


_api = None


def _kernel():
    global _api
    if _api is not None:
        return _api
    api = C.WinDLL('kernel32', use_last_error=True)
    api.CreateToolhelp32Snapshot.argtypes = [W.DWORD, W.DWORD]
    api.CreateToolhelp32Snapshot.restype = W.HANDLE
    api.Process32FirstW.argtypes = [W.HANDLE, C.POINTER(PROCESSENTRY32W)]
    api.Process32FirstW.restype = W.BOOL
    api.Process32NextW.argtypes = [W.HANDLE, C.POINTER(PROCESSENTRY32W)]
    api.Process32NextW.restype = W.BOOL
    api.CloseHandle.argtypes = [W.HANDLE]
    api.CloseHandle.restype = W.BOOL
    _api = api
    return api


def process_running(name):
    api = _kernel()
    handle = api.CreateToolhelp32Snapshot(2, 0)
    if handle == C.c_void_p(-1).value:
        raise C.WinError(C.get_last_error())
    try:
        entry = PROCESSENTRY32W()
        entry.dwSize = C.sizeof(entry)
        found = api.Process32FirstW(handle, C.byref(entry))
        while found:
            if entry.szExeFile.casefold() == name.casefold():
                return True
            found = api.Process32NextW(handle, C.byref(entry))
        return False
    finally:
        api.CloseHandle(handle)


class ProcessMonitor:
    def __init__(self, query, interval=1.0):
        self.query, self.interval = query, interval
        self.present = threading.Event()
        self._stop = threading.Event()
        self._thread = threading.Thread(target=self._run, name='SteamVR-presence', daemon=True)

    @property
    def ready(self):
        return self.present.is_set()

    def start(self):
        self._thread.start()

    def _run(self):
        while not self._stop.is_set():
            try:
                found = bool(self.query())
            except OSError:
                found = False
            if found:
                self.present.set()
            else:
                self.present.clear()
            if self._stop.wait(self.interval):
                return

    def stop(self):
        self._stop.set()
        if self._thread.is_alive():
            self._thread.join(timeout=1.0)
