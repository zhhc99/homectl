import asyncio
import ipaddress
import logging
import socket
import subprocess
import time

import ifaddr
from miio.miioprotocol import MiIOProtocol

PROPS = {"power": (2, 1), "fault": (2, 2), "mode": (2, 3), "target": (2, 6),
         "water": (2, 7), "humidity": (3, 1), "dry": (8, 13), "filter": (11, 3)}


def hotspot():
    for adapter in ifaddr.get_adapters():
        if "wi-fi direct" not in adapter.nice_name.lower():
            continue
        for addr in adapter.ips:
            if isinstance(addr.ip, str) and 0 < addr.network_prefix < 31:
                net = ipaddress.IPv4Interface((addr.ip, addr.network_prefix))
                if net.ip.is_private and not net.ip.is_link_local:
                    return net


def discover(net, did):
    with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as sock:
        sock.bind((str(net.ip), 0))
        sock.setsockopt(socket.SOL_SOCKET, socket.SO_BROADCAST, 1)
        for _ in range(2):
            sock.sendto(b"\x21\x31\x00\x20" + b"\xff" * 28, (str(net.network.broadcast_address), 54321))
        end = time.monotonic() + 2
        while time.monotonic() < end:
            sock.settimeout(max(0.01, end - time.monotonic()))
            reply, (ip, _) = sock.recvfrom(1024)
            if (len(reply) == 32 and reply[:2] == b"\x21\x31" and
                    ipaddress.ip_address(ip) in net.network and int.from_bytes(reply[8:12], "big") == int(did)):
                return ip
    raise TimeoutError()


class Protocol(MiIOProtocol):
    def send_handshake(self, **kwargs):
        return super().send_handshake(retry_count=0)


class Humidifier:
    def __init__(self, config):
        self.config = config
        self.ip = config.get("ip") if config else None
        self.client = None
        self.state = {"status": "连接中" if config else "未配置", "online": False}
        self.lock = asyncio.Lock()
        self.wake = asyncio.Event()

    def request(self, values):
        did = self.config["did"]
        props = [dict(did=did, siid=PROPS[k][0], piid=PROPS[k][1], **({"value": v} if v is not None else {}))
                 for k, v in values.items()]
        reply = self.client.send("set_properties" if any(v is not None for v in values.values()) else "get_properties",
                                 props, retry_count=0)
        items = {(i["siid"], i["piid"]): i for i in reply if i.get("code") == 0 and str(i.get("did")) == did}
        return {k: items[PROPS[k]].get("value") for k in values if PROPS[k] in items}

    async def read(self):
        values = await asyncio.to_thread(self.request, dict.fromkeys(PROPS))
        if not {"power", "mode", "humidity"} <= values.keys():
            raise OSError()
        self.state = dict(values, hotspot=True, online=True, status="在线", last=time.time())

    async def poll(self):
        net = hotspot()
        self.state["hotspot"] = bool(net)
        if not self.config:
            return
        previous = self.state["status"]
        try:
            if not net:
                raise OSError()
            if not self.client or ipaddress.ip_address(self.ip) not in net.network:
                if not self.ip or ipaddress.ip_address(self.ip) not in net.network:
                    self.ip = await asyncio.to_thread(discover, net, self.config["did"])
                self.client = Protocol(self.ip, self.config["token"], timeout=3, handshake_timeout=60)
            await self.read()
        except Exception:
            self.client = self.ip = None
            self.state.update(online=False, status="离线" if net else "热点未开启")
        if self.state["status"] != previous:
            logging.info("加湿器: %s", self.state["status"])

    async def run(self):
        while True:
            self.wake.clear()
            async with self.lock:
                await self.poll()
            try:
                await asyncio.wait_for(self.wake.wait(), 15)
            except TimeoutError:
                pass

    async def keepalive(self):
        while True:
            net = hotspot()
            if self.ip and net and ipaddress.ip_address(self.ip) in net.network:
                proc = await asyncio.create_subprocess_exec("ping.exe", "-4", "-n", "1", "-w", "1000", self.ip,
                    creationflags=subprocess.CREATE_NO_WINDOW, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
                await proc.wait()
            await asyncio.sleep(10)

    async def apply(self, key, value):
        if key == "mode" and type(value) is int and value in range(4):
            changes = {"power": True, "mode": value}
        elif key == "target" and type(value) is int and 40 <= value <= 70:
            changes = {key: value}
        elif key == "power" and type(value) is bool:
            changes = {key: value}
        else:
            raise ValueError("设置无效")
        async with self.lock:
            if not self.state["online"]:
                raise RuntimeError("加湿器离线")
            try:
                for name, target in changes.items():
                    if name == "power" and self.state["power"] == target and key == "mode":
                        continue
                    receipt = await asyncio.to_thread(self.request, {name: target})
                    if name not in receipt:
                        raise RuntimeError("设备拒绝设置")
                for delay in (0.6, 1.5):
                    await asyncio.sleep(delay)
                    await self.read()
                    if all(self.state.get(k) == v for k, v in changes.items()):
                        return
                raise RuntimeError("设备状态未确认")
            except RuntimeError:
                raise
            except Exception:
                raise RuntimeError("设备未响应") from None
            finally:
                self.wake.set()
