"""Check native process presence and snapshot cleanup, without starting VR."""
import sys,ctypes as C,time,json
from ctypes import wintypes as W
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parent.parent))
from slimewrist.runtime_probe import process_running
api=C.WinDLL('kernel32',use_last_error=True)
api.GetCurrentProcess.restype=W.HANDLE
api.GetProcessHandleCount.argtypes=[W.HANDLE,C.POINTER(W.DWORD)]
api.GetProcessHandleCount.restype=W.BOOL
def handles():
    value=W.DWORD()
    assert api.GetProcessHandleCount(api.GetCurrentProcess(),C.byref(value))
    return value.value
assert process_running(Path(sys.executable).name)
assert not process_running('SlimeWrist-nonexistent-process-test.exe')
before=handles()
start=time.perf_counter()
for _ in range(100): process_running('vrcompositor.exe')
milliseconds=(time.perf_counter()-start)*10
after=handles()
assert after == before, (before,after)
print(json.dumps({'native_probe_mean_ms':round(milliseconds,3),'snapshot_handle_leaks':after-before}))
