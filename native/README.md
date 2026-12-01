# SlimeWrist native material bridge (ABI v3)

The portable includes this original C++17 implementation. Build with
`powershell -File tools/build_native.ps1` (MSVC x64 + Windows SDK).
The release checks the native source/DLL hashes and packages matching wrappers.
SSE2 is baseline on Windows x64; no AVX requirement or external C++ runtime.

## Desktop source

Default: IDXGIOutputDuplication, AcquireNextFrame(0), GPU-only copy/reduction.
768 probes produce 24 colour zones (6x4); CPU reads 384 bytes asynchronously.
Three staging/query slots use DO_NOT_WAIT. Each result retains its original crop.
Own current/prior window positions, shadow and taskbar are excluded. No screen
writes, foreign repaint messages, hiding or capture exclusion are used.
Other adapters, remote desktops and access loss have a bounded safe fallback;
GDI is sampled at most 5 Hz there. WGC remains an explicit alternative and may
show a Windows 10 capture border. PrintWindow is absent from all runtime paths.

## Opaque material

sw_cpu_render computes directly at device resolution, using float cubic
interpolation and one final sub-LSB quantisation (no enlarged 8-bit alpha map,
no contrast-noise film). SSE2 processes four pixels at a time.
One background worker keeps only the latest job/result and one GUI notification.
Qt paintEvent only copies the finished RGB32 cache 1:1; native rendering and
capture never execute in it. Static/hidden materials do not animate.

The VR material stays GPU-resident and updates independently of text/cards.
A composited OpenVR mirror cannot reveal hidden scene pixels. A masked ring
estimates surrounding light; current/prior projected panel positions are omitted.
The mirror SRV is acquired once and released at shutdown, not each frame.

## Primary implementation references

- https://learn.microsoft.com/en-us/windows/win32/direct3ddxgi/desktop-dup-api
- https://learn.microsoft.com/en-us/windows/win32/api/dxgi1_2/nf-dxgi1_2-idxgioutputduplication-acquirenextframe
- https://learn.microsoft.com/en-us/windows/win32/api/d3d11/ne-d3d11-d3d11_map_flag
- https://github.com/robmikh/Win32CaptureSample
- https://github.com/Rectus/openvr_ambient_light
- https://github.com/ValveSoftware/openvr/issues/1888
- https://learn.microsoft.com/en-us/uwp/api/windows.graphics.capture.graphicscapturesession.isborderrequired
