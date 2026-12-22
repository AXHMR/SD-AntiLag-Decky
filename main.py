import asyncio
import json
import os
import re

import decky

SETTINGS = os.path.join(decky.DECKY_PLUGIN_SETTINGS_DIR, "settings.json")
DEFAULT_NAME = "SD-AntiLag_File"
MARKER = b"SD-AntiLag\n"


def unescape(text):
    """Decode the escapes used in /proc/mounts and /dev/disk names."""
    return re.sub(r"\\(x[0-9a-fA-F]{2}|[0-7]{3})",
                  lambda m: chr(int(m[1][1:], 16) if m[1][0] == "x" else int(m[1], 8)), text)


def links(kind):
    """Map each device to its filesystem label or UUID."""
    folder = f"/dev/disk/by-{kind}"
    try:
        return {os.path.realpath(os.path.join(folder, n)): unescape(n) for n in os.listdir(folder)}
    except OSError:
        return {}


def find_devices():
    """Writable SD cards and removable drives, SD cards first."""
    labels, uuids, found = links("label"), links("uuid"), {}
    with open("/proc/mounts") as f:
        for line in f:
            dev, path, _, options = line.split()[:4]
            path = unescape(path)
            if not dev.startswith("/dev/") or "rw" not in options.split(","):
                continue
            sd = False
            if dev.startswith("/dev/mmcblk"):
                try:
                    with open(f"/sys/block/{dev[5:].split('p')[0]}/device/type") as t:
                        sd = t.read().strip() == "SD"  # skips internal eMMC
                except OSError:
                    pass
            if not sd and not path.startswith("/run/media/"):
                continue
            real = os.path.realpath(dev)
            name = labels.get(real) or os.path.basename(path)
            try:
                st = os.statvfs(path)
            except OSError:
                continue
            size = round(st.f_blocks * st.f_frsize / 1e9)
            found[real] = {"id": uuids.get(real, dev), "path": path, "sd": sd,
                           "name": f"{name} ({'SD card' if sd else 'drive'}, {size} GB)"}
    return sorted(found.values(), key=lambda d: not d["sd"])


def clean_name(name):
    name = name.strip()
    if not name or name in (".", "..") or any(c in name for c in '/\\:*?"<>|\0'):
        return DEFAULT_NAME
    return name[:100]


def poke(folder, name):
    """Write the AntiLag file to the device, then read it back."""
    flags = os.O_RDWR | os.O_CREAT | os.O_NOFOLLOW
    fd = os.open(os.path.join(folder, name), flags, 0o644)
    try:
        start = os.pread(fd, len(MARKER), 0)
        if start and start != MARKER and name != DEFAULT_NAME:
            raise RuntimeError(f"{name} already exists. Pick another file name.")
        if not start:
            os.pwrite(fd, MARKER, 0)  # tag a new file as ours, once
        os.pwrite(fd, os.urandom(1), len(MARKER))
        os.fsync(fd)
        os.posix_fadvise(fd, 0, 0, os.POSIX_FADV_DONTNEED)  # drop the RAM copy
        os.pread(fd, 1, len(MARKER))
    finally:
        os.close(fd)


class Plugin:
    async def _main(self):
        self.enabled = False
        self.interval = 3
        self.background = True
        self.error = ""
        self.device = ""
        self.filename = DEFAULT_NAME
        try:
            with open(SETTINGS) as f:
                data = json.load(f)
            self.background = bool(data.get("background", True))
            self.interval = int(data.get("interval", 3))
            self.device = data.get("device", "")
            self.filename = clean_name(data.get("filename", DEFAULT_NAME))
            self.enabled = self.background and bool(data.get("enabled", False))
        except (OSError, ValueError):
            pass
        self.task = asyncio.create_task(self._loop())

    async def _loop(self):
        while True:
            self.error = ""
            if self.enabled:
                try:
                    device = self._selected(find_devices())
                    if device:
                        await asyncio.to_thread(poke, device["path"], self.filename)
                    else:
                        self.error = "Selected device is not connected"
                except Exception as e:  # card pulled, device waking, etc.
                    self.error = str(e)
                    decky.logger.warning(self.error)
            await asyncio.sleep(self.interval)

    def _selected(self, devices):
        """The chosen device, or the first SD card if none has been chosen."""
        for d in devices:
            if d["id"] == self.device or (not self.device and d["sd"]):
                return d
        return None

    async def get_status(self):
        devices = find_devices()
        selected = self._selected(devices)
        return {"enabled": self.enabled, "interval": self.interval,
                "background": self.background, "error": self.error,
                "filename": self.filename, "devices": devices,
                "device": selected["id"] if selected else self.device}

    async def set_settings(self, enabled: bool, interval: int, background: bool,
                           device: str, filename: str):
        self.enabled = bool(enabled)
        self.interval = max(1, min(10, int(interval)))
        self.background = bool(background)
        self.device = device
        self.filename = clean_name(filename)
        os.makedirs(decky.DECKY_PLUGIN_SETTINGS_DIR, exist_ok=True)
        with open(SETTINGS, "w") as f:
            json.dump({"enabled": self.enabled, "interval": self.interval,
                       "background": self.background, "device": self.device,
                       "filename": self.filename}, f)

    async def _unload(self):
        self.task.cancel()
