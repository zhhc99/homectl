import asyncio
import json
import logging
import time

from bleak import BleakScanner
from home_assistant_bluetooth import BluetoothServiceInfo
from xiaomi_ble import XiaomiBluetoothDeviceData

from ..store import DATA, write

UUID = "0000fe95-0000-1000-8000-00805f9b34fb"
CACHE = DATA / "sensor.json"


class Sensor:
    def __init__(self, config):
        self.config = config
        self.state = {"status": "等待广播" if config else "未配置"}
        if config and CACHE.exists():
            cached = json.loads(CACHE.read_bytes())
            if cached["mac"] == config["mac"] and 0 <= time.time() - cached["last"] < 600:
                self.state = {k: v for k, v in cached.items() if k != "mac"}
                self.state["status"] = "上次读数"

    def receive(self, device, adv):
        raw = adv.service_data.get(UUID)
        if not raw or device.address.upper() != self.config["mac"].upper():
            return
        now = time.time()
        if len(adv.platform_data) == 2 and hasattr(adv.platform_data[1], "adv"):
            for event in adv.platform_data[1]:
                if event and any(bytes(s.data) == b"\x95\xfe" + raw for s in event.advertisement.get_sections_by_type(22)):
                    now = event.timestamp.timestamp()
            if abs(time.time() - now) > 60:
                return
        packet = BluetoothServiceInfo(name="MJWSD06MMC", address=device.address, rssi=adv.rssi,
            manufacturer_data={}, service_data={UUID: raw}, service_uuids=[UUID], source="go2")
        parser = XiaomiBluetoothDeviceData(bindkey=bytes.fromhex(self.config["key"]))
        values = parser.update(packet).entity_values
        if parser.pending:
            return
        if raw[0] & 8 and not parser.bindkey_verified:
            self.state["status"] = "密钥无效"
            return
        changed = False
        for key, item in values.items():
            name = str(key.key)
            if name in ("temperature", "humidity", "battery") and now > self.state.get(name + "_at", 0):
                self.state[name] = item.native_value
                self.state[name + "_at"] = now
                self.state.update(last=now, status="在线")
                changed = True
        if changed:
            write(CACHE, json.dumps(dict(self.state, mac=self.config["mac"])).encode())

    async def run(self):
        if not self.config:
            return
        while True:
            try:
                async with BleakScanner(self.receive):
                    start = time.time()
                    while time.time() - max(self.state.get("last", 0), start) < 300:
                        await asyncio.sleep(30)
                    self.state["status"] = "未收到广播"
            except Exception as e:
                self.state["status"] = "蓝牙不可用"
                logging.warning("蓝牙: %s", type(e).__name__)
            await asyncio.sleep(5)
