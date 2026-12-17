# SPDX-License-Identifier: MIT
# Copyright (c) 2026 Skrebi (Skrebi-Vishe)
"""Connection to SlimeVR Server over SolarXR (the same channel the SlimeVR window uses).

Runs on its own thread: connects to ws://127.0.0.1:21110, subscribes to tracker data
(status, temperature, battery) and sends commands — resets and pausing tracking.
Reconnects by itself when the link drops.
"""

import copy
import math
import struct
import threading
import time

import flatbuffers

from . import solarxr as S
from .ws import WebSocket, WSClosed


class TrackerState:
    """A snapshot of one tracker as the panel sees it."""

    def __init__(self, key):
        self.key = key  # (device_id, tracker_num)
        self.name = ""  # name from SlimeVR (custom or by body part)
        self.body_part = 0  # S.BodyPart
        self.imu_type = 0  # S.ImuType
        self.status = 0  # S.TrackerStatus
        self.temp = None  # °C
        self.battery = None  # %
        self.battery_v = None  # V
        self.rssi = None  # dBm
        self.ping = None  # ms
        self.is_hmd = False
        self.is_imu = True
        self.updated = 0.0  # time of the last update
        self.temp_updated = 0.0


class SlimeClient(threading.Thread):
    def __init__(self, host="127.0.0.1", port=21110, on_update=None, log=print):
        super().__init__(daemon=True, name="SlimeVR")
        self.host, self.port = host, port
        self.on_update = on_update or (lambda: None)
        self.log = log
        self.lock = threading.Lock()
        self.trackers = {}  # key -> TrackerState
        self.connected = False
        self.paused = None  # True/False when known
        self.reset = None  # (type, countdown_end) while a reset countdown runs
        self.reset_delay: dict = {}  # type → seconds SlimeVR counted last time (its own setting)
        self.reset_event = False  # a reset started or ended: the panel redraws at once
        self.last_reset = 0.0  # when the last reset (any: from here, SlimeVR or a gesture) finished
        self.last_error = ""
        self.last_data_at = 0.0
        self._last_stale_reconnect = 0.0
        self._ws = None
        self._tx = 0
        self._quit = threading.Event()
        self._wake = threading.Event()

    # ---------- sending ----------
    def _send_bundle(self, bundle):
        b = flatbuffers.Builder(256)
        b.Finish(bundle.Pack(b))
        ws = self._ws
        if ws is None:
            return False
        try:
            ws.send_binary(bytes(b.Output()))
            return True
        except (OSError, WSClosed) as e:
            self.last_error = str(e)
            return False

    def _rpc(self, msg_type, msg):
        self._tx += 1
        h = S.RpcMessageHeaderT()
        h.txId = S.TransactionIdT()
        h.txId.id = self._tx
        h.messageType, h.message = msg_type, msg
        bundle = S.MessageBundleT()
        bundle.rpcMsgs = [h]
        return self._send_bundle(bundle)

    def _start_feed(self):
        tmask = S.TrackerDataMaskT()
        tmask.info = tmask.status = tmask.temp = tmask.tps = True
        dmask = S.DeviceDataMaskT()
        dmask.trackerData, dmask.deviceData = tmask, True
        cfg = S.DataFeedConfigT()
        cfg.minimumTimeSinceLast = 500  # 2 updates a second are enough for the panel
        cfg.dataMask = dmask
        start = S.StartDataFeedT()
        start.dataFeeds = [cfg]
        h = S.DataFeedMessageHeaderT()
        h.messageType, h.message = S.DataFeedMessage.StartDataFeed, start
        bundle = S.MessageBundleT()
        bundle.dataFeedMsgs = [h]
        self._send_bundle(bundle)

    def reset_full(self):
        return self._reset(S.ResetType.Full)

    def reset_yaw(self):
        return self._reset(S.ResetType.Yaw)

    def reset_mounting(self, feet=False):
        parts = [S.BodyPart.LEFT_FOOT, S.BodyPart.RIGHT_FOOT] if feet else []
        return self._reset(S.ResetType.Mounting, parts)

    def _reset(self, rtype, parts=None):
        r = S.ResetRequestT()
        r.resetType = rtype
        r.bodyParts = parts or []
        ok = self._rpc(S.RpcMessage.ResetRequest, r)
        if ok:
            # the countdown shows at once; SlimeVR's own answer (a moment later) corrects it
            with self.lock:
                self.reset = (rtype, time.time() + self.reset_delay.get(rtype, 3.0))
                self.reset_event = True
        return ok

    def set_paused(self, paused):
        r = S.SetPauseTrackingRequestT()
        r.pauseTracking = bool(paused)
        ok = self._rpc(S.RpcMessage.SetPauseTrackingRequest, r)
        if ok:
            with self.lock:
                self.paused = bool(paused)  # show at once without waiting for the server
        self._rpc(S.RpcMessage.TrackingPauseStateRequest, S.TrackingPauseStateRequestT())
        return ok

    # ---------- receiving ----------
    def _on_message(self, data):
        if isinstance(data, str):  # SolarXR does not use text messages
            return
        try:
            bundle = S.MessageBundleT.InitFromPackedBuf(bytearray(data), 0)
        except (IndexError, TypeError, ValueError, struct.error):
            # Some SlimeVR builds send an empty device entry in DataFeedUpdate
            # with an offset past the end of the buffer. Do not drop the whole packet
            # for one entry: unpack the other devices safely.
            bundle = self._unpack_partial_bundle(data)
        changed = False
        for h in bundle.dataFeedMsgs or []:
            if h and h.messageType == S.DataFeedMessage.DataFeedUpdate:
                self._apply_update(h.message)
                changed = True
        for h in bundle.rpcMsgs or []:
            if not h:
                continue
            if h.messageType == S.RpcMessage.ResetResponse:
                m = h.message
                with self.lock:
                    if m.status == S.ResetStatus.STARTED and (m.duration or 0) > 0:
                        left = max(0, (m.duration or 0) - (m.progress or 0)) / 1000.0
                        self.reset = (m.resetType, time.time() + left)
                        self.reset_delay[m.resetType] = (m.duration or 0) / 1000.0
                    else:
                        self.reset = None
                        if m.status == S.ResetStatus.FINISHED:
                            self.last_reset = time.time()
                    self.reset_event = True
                changed = True
            elif h.messageType == S.RpcMessage.TrackingPauseStateResponse:
                with self.lock:
                    self.paused = bool(h.message.trackingPaused)
                changed = True
        if changed:
            self.on_update()

    def _unpack_partial_bundle(self, data):
        """Unpack a SolarXR packet, skipping damaged device entries."""
        raw = S.MessageBundle.GetRootAs(bytearray(data), 0)
        bundle = S.MessageBundleT()
        bundle.dataFeedMsgs, bundle.rpcMsgs = [], []

        for i in range(raw.DataFeedMsgsLength()):
            header = raw.DataFeedMsgs(i)
            if header is None:
                continue
            out = S.DataFeedMessageHeaderT()
            out.messageType = header.MessageType()
            table = header.Message()
            if table is None:
                continue
            if out.messageType == S.DataFeedMessage.DataFeedUpdate:
                update_raw = S.DataFeedUpdate()
                update_raw.Init(table.Bytes, table.Pos)
                update = S.DataFeedUpdateT()
                update.devices = []
                for j in range(update_raw.DevicesLength()):
                    try:
                        device = update_raw.Devices(j)
                        if device is not None:
                            update.devices.append(S.DeviceDataT.InitFromObj(device))
                    except (IndexError, TypeError, ValueError, struct.error):
                        continue
                out.message = update
            else:
                out.message = S.DataFeedMessageCreator(out.messageType, table)
            bundle.dataFeedMsgs.append(out)

        for i in range(raw.RpcMsgsLength()):
            header = raw.RpcMsgs(i)
            if header is None:
                continue
            try:
                bundle.rpcMsgs.append(S.RpcMessageHeaderT.InitFromObj(header))
            except (IndexError, TypeError, ValueError, struct.error):
                pass
        return bundle

    def _apply_update(self, upd):
        now = time.time()
        seen = set()
        with self.lock:
            for dev in upd.devices or []:
                hs = dev.hardwareStatus
                dev_id = dev.id.id if dev.id is not None else 255
                for tr in dev.trackers or []:
                    num = tr.trackerId.trackerNum if tr.trackerId else 0
                    key = (dev_id, num)
                    seen.add(key)
                    t = self.trackers.get(key) or TrackerState(key)
                    info = tr.info
                    if info is not None:
                        t.body_part = info.bodyPart or 0
                        t.imu_type = info.imuType or 0
                        t.is_hmd = bool(info.isHmd)
                        t.is_imu = bool(info.isImu)
                        # The custom name and display name belong to the
                        # tracker. The device name is often just a MAC/ID.
                        t.name = _s(info.customName) or _s(info.displayName) or _s(dev.customName)
                    t.status = tr.status or 0
                    if tr.temp is not None:
                        value = float(tr.temp.temp)
                        t.temp = value if math.isfinite(value) else None
                        t.temp_updated = now
                    if hs is not None:
                        if hs.batteryPctEstimate is not None:
                            pct = int(hs.batteryPctEstimate)
                            t.battery = pct if 0 <= pct <= 100 else None
                        if hs.batteryVoltage is not None:
                            t.battery_v = float(hs.batteryVoltage)
                        t.rssi = hs.rssi
                        t.ping = hs.ping
                    t.updated = now
                    self.trackers[key] = t
            self.last_data_at = now
            # trackers missing from the update are treated as gone
            for key, t in self.trackers.items():
                if key not in seen:
                    t.status = S.TrackerStatus.DISCONNECTED

    # ---------- loop ----------
    def run(self):
        while not self._quit.is_set():
            try:
                self._ws = WebSocket(self.host, self.port)
                self.connected, self.last_error = True, ""
                self.last_data_at = time.time()
                self.log("Подключено к SlimeVR")
                self._start_feed()
                self._rpc(S.RpcMessage.TrackingPauseStateRequest, S.TrackingPauseStateRequestT())
                self.on_update()
                while not self._quit.is_set():
                    self._on_message(self._ws.recv())
            except (OSError, WSClosed) as e:
                self.last_error = str(e)
            except Exception as e:  # a parse error must not crash the panel
                self.last_error = f"{type(e).__name__}: {e}"
                self.log("Ошибка данных SlimeVR: " + self.last_error)
            if self.connected:
                self.log("Связь с SlimeVR потеряна, переподключаюсь…")
            with self.lock:
                self.connected = False
                self.paused = self.reset = None
                for tracker in self.trackers.values():
                    tracker.status = S.TrackerStatus.DISCONNECTED
            if self._ws:
                self._ws.close()
            self._ws = None
            self.on_update()
            self._wake.wait(2.0)
            self._wake.clear()

    def reconnect(self):
        """Wake the existing connection thread without creating a second client."""
        self._wake.set()
        ws = self._ws
        if ws:
            ws.close()

    def configure(self, host, port):
        if (host, port) != (self.host, self.port):
            self.host, self.port = host, port
            self.reconnect()

    def stop(self):
        self._quit.set()
        self._wake.set()
        if self._ws:
            self._ws.close()

    def snapshot(self):
        stale = False
        with self.lock:
            now = time.time()
            if self.connected and self.last_data_at and now - self.last_data_at > 12.0:
                # A socket can survive a Wi-Fi transition while the server no
                # longer sends feed packets. Force the normal reconnect loop.
                if now - self._last_stale_reconnect > 5.0:
                    self._last_stale_reconnect = now
                    stale = True
            trackers = [copy.copy(tracker) for tracker in self.trackers.values()]
            for tracker in trackers:
                if not self.connected or now - tracker.updated > 10:
                    tracker.status = S.TrackerStatus.DISCONNECTED
                if tracker.temp_updated and now - tracker.temp_updated > 10:
                    tracker.temp = None
            result = trackers, self.connected, self.paused, self.reset
        if stale:
            self.reconnect()
        return result


def _s(v):
    if v is None:
        return ""
    if isinstance(v, (bytes, bytearray)):
        return v.decode("utf-8", "replace")
    return str(v)
