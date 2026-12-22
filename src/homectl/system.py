import asyncio
import ctypes as ct
import json
import logging
import os
import subprocess
import time
from pathlib import Path

from .store import DATA, ROOT, url, write

MARKER = DATA / "lock.json"


def panel():
    edge = Path(os.environ["ProgramFiles(x86)"]) / "Microsoft/Edge/Application/msedge.exe"
    subprocess.Popen([str(edge), f"--user-data-dir={ROOT / 'browser'}", "--no-first-run",
                      "--kiosk", url(), "--edge-kiosk-type=fullscreen", "--no-default-browser-check"])


def idle_unlocked():
    data, size = ct.c_void_p(), ct.c_ulong()
    api = ct.windll.wtsapi32
    if not api.WTSQuerySessionInformationW(0, -1, 25, ct.byref(data), ct.byref(size)):
        return False
    try:
        unlocked = size.value >= 20 and ct.c_int.from_address(data.value + 16).value == 1
    finally:
        api.WTSFreeMemory(data)
    info = (ct.c_uint32 * 2)(8, 0)
    return (unlocked and ct.windll.user32.GetLastInputInfo(info)
            and (ct.windll.kernel32.GetTickCount() - info[1]) % 2**32 >= 180000)


def lock_delay(hold):
    import winreg

    if hold == MARKER.exists():
        return
    path, name = r"Control Panel\Desktop", "DelayLockInterval"
    with winreg.OpenKey(winreg.HKEY_CURRENT_USER, path, 0, winreg.KEY_READ | winreg.KEY_SET_VALUE) as key:
        try:
            previous = winreg.QueryValueEx(key, name)
        except FileNotFoundError:
            previous = None
        if hold:
            if previous and previous[0] == 0xFFFFFFFF:
                return
            write(MARKER, json.dumps(previous).encode())
            winreg.SetValueEx(key, name, 0, winreg.REG_DWORD, 0xFFFFFFFF)
        else:
            saved = json.loads(MARKER.read_bytes())
            if previous and previous[0] == 0xFFFFFFFF:
                if saved:
                    winreg.SetValueEx(key, name, 0, saved[1], saved[0])
                else:
                    winreg.DeleteValue(key, name)
            MARKER.unlink()
        ct.windll.user32.SendMessageTimeoutW(65535, 26, 0, path, 2, 200, None)


class Power:
    active = False

    def set(self, enabled):
        if not ct.windll.kernel32.SetThreadExecutionState(0x80000000 | int(enabled)):
            raise RuntimeError("电源请求失败")
        self.active = enabled

    async def run(self, config):
        lock_delay(False)
        try:
            refreshed = 0
            while True:
                if config["power"] != self.active or time.monotonic() >= refreshed:
                    self.set(config["power"])
                    refreshed = time.monotonic() + 20
                lock_delay(bool(self.active and config["unlock"] and idle_unlocked()))
                await asyncio.sleep(2)
        finally:
            self.set(False)
            lock_delay(False)


def open_on_login():
    import win32api
    import win32security

    token = win32security.OpenProcessToken(win32api.GetCurrentProcess(), 8)
    stamp = DATA / "login"
    login = str(win32security.GetTokenInformation(token, win32security.TokenStatistics)["AuthenticationId"])
    if not stamp.exists() or stamp.read_text() != login:
        try:
            panel()
            stamp.write_text(login)
        except OSError:
            logging.error("无法打开全屏面板")
