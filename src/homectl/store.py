import json
import os
from pathlib import Path

ROOT = Path(os.getenv("HOMECTL_HOME") or Path(os.getenv("LOCALAPPDATA", Path.home())) / "homectl")
DATA = ROOT / "data"
LOG = ROOT / "logs" / "homectl.log"
PORT_FILE = DATA / "port"
REMOTE = DATA / "remote.json"
PORT = int(PORT_FILE.read_text() if PORT_FILE.exists() else os.getenv("HOMECTL_PORT", "6688"))


def authority(host, port, scheme="http"):
    return host if port == (443 if scheme == "https" else 80) else f"{host}:{port}"


def url(port=PORT):
    return "http://" + authority("127.0.0.1", port)


def remote():
    return json.loads(REMOTE.read_bytes()) if REMOTE.exists() else {}


def write(path, content):
    tmp = path.with_suffix(".tmp")
    tmp.write_bytes(content)
    tmp.replace(path)


def credentials():
    import win32crypt

    def read(path):
        return json.loads(win32crypt.CryptUnprotectData(path.read_bytes(), None, None, None, 1)[1])

    path = DATA / "devices.dpapi"
    if path.exists():
        return read(path)
    legacy = ROOT.parent / "humictl" / "credentials.dpapi"
    if not legacy.exists():
        return {}
    old = read(legacy)
    devices = {}
    for mac, item in old.get("sensors", {}).items():
        if item.get("bindkey"):
            devices["sensor"] = dict(mac=mac, key=item["bindkey"])
            break
    for did, item in old.get("humidifiers", {}).items():
        if item.get("token"):
            devices["humidifier"] = dict(did=did, token=item["token"], ip=item.get("localip"))
            break
    if devices:
        blob = win32crypt.CryptProtectData(json.dumps(devices).encode(), "homectl", None, None, None, 1)
        write(path, blob)
    return devices
