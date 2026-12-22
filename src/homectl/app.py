import asyncio
import logging
import secrets
import time
from datetime import datetime
from importlib.metadata import version
from logging.handlers import RotatingFileHandler
from pathlib import Path
from urllib.parse import urlsplit

from aiohttp import web

from . import system
from .devices.humidifier import Humidifier
from .devices.sensor import Sensor
from .schedule import MODES, Schedule
from .store import DATA, LOG, PORT, authority, credentials, remote, url, write

WEB = Path(__file__).parent / "web"
VERSION = version("homectl")
LOCAL = {authority(host, PORT) for host in ("127.0.0.1", "localhost")}


class Home:
    def __init__(self, devices):
        self.started = time.monotonic()
        self.schedule = Schedule()
        self.sensor = Sensor(devices.get("sensor"))
        self.unit = Humidifier(devices.get("humidifier"))
        self.power = system.Power()
        self.actions = asyncio.Lock()
        self.stop = asyncio.Event()
        self.secret = secrets.token_hex(24)

    def state(self):
        now = datetime.now()
        return dict(sensor=self.sensor.state, unit=self.unit.state, **self.schedule.data,
                    service=dict(version=VERSION, uptime=int(time.monotonic() - self.started)),
                    active=self.power.active, next=self.schedule.next(now), now=now.timestamp())

    async def timer(self):
        while True:
            async with self.actions:
                await self.schedule.tick(datetime.now(), self.unit.apply)
            await asyncio.sleep(3)

    async def handle(self, req):
        local = req.host in LOCAL and "X-Forwarded-For" not in req.headers
        origin = f"http://{req.host}"
        if not local:
            config = remote()
            if not config or req.headers.get("Tailscale-User-Login") != config["user"]:
                raise web.HTTPForbidden()
            endpoint = urlsplit(config["origin"])
            hosts = {endpoint.netloc}
            if endpoint.scheme == "http":
                hosts.add(authority(endpoint.hostname.split(".")[0], PORT))
            if req.host not in hosts:
                raise web.HTTPForbidden()
            origin = f"{endpoint.scheme}://{req.host}"
        if req.headers.get("Origin", origin) != origin:
            raise web.HTTPForbidden()
        if req.method == "GET":
            if req.path == "/api":
                return web.json_response(self.state(), headers={"Cache-Control": "no-store"})
            if req.path in ("/", "/app.js", "/style.css"):
                return web.FileResponse(WEB / (req.path[1:] or "index.html"), headers={
                    "Cache-Control": "no-cache", "X-Frame-Options": "DENY",
                    "Content-Security-Policy": "default-src 'self'; img-src 'self' data:; frame-ancestors 'none'; base-uri 'none'"})
            raise web.HTTPNotFound()
        if req.method != "POST" or req.path != "/api" or req.content_type != "application/json":
            raise web.HTTPBadRequest()
        try:
            body = await req.json()
            if not isinstance(body, dict) or len(body) != 1:
                raise ValueError("参数无效")
            key, value = next(iter(body.items()))
            async with self.actions:
                if key == "stop":
                    if not local or value != self.secret:
                        raise web.HTTPForbidden()
                    self.stop.set()
                elif key == "retry":
                    self.unit.wake.set()
                elif key in ("power", "mode", "target"):
                    await self.unit.apply(key, value)
                    if key != "target":
                        self.schedule.skip()
                        self.schedule.save()
                    result = MODES[value] if key == "mode" else f"目标湿度 {value}%" if key == "target" else "开机" if value else "关机"
                    logging.info("加湿器: %s", result)
                else:
                    field = "power" if key == "awake" else key
                    if field == "unlock" and not local:
                        raise ValueError("请在本机设置")
                    if field == "power" and type(value) is bool:
                        self.power.set(value)
                    self.schedule.update(field, value)
                    logging.info("已更新%s", {"power": "电源管理", "kiosk": "登录面板", "unlock": "临时免锁屏", "plans": "每日计划"}[field])
            return web.json_response(self.state())
        except (ValueError, RuntimeError) as e:
            return web.json_response({"error": str(e)}, status=400)


async def run():
    DATA.mkdir(parents=True, exist_ok=True)
    LOG.parent.mkdir(exist_ok=True)
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(message)s", datefmt="%m-%d %H:%M:%S",
                        handlers=[RotatingFileHandler(LOG, maxBytes=300000, backupCount=2, encoding="utf-8")])
    for name in ("miio", "bleak", "xiaomi_ble"):
        logging.getLogger(name).setLevel(logging.CRITICAL)
    try:
        home = Home(credentials())
        app = web.Application(client_max_size=8192)
        app.router.add_route("*", "/{path:.*}", home.handle)
        runner = web.AppRunner(app, access_log=None)
        await runner.setup()
        await web.TCPSite(runner, "127.0.0.1", PORT).start()
        write(DATA / "session", home.secret.encode())
        logging.info("已启动 %s", url())
        try:
            if home.schedule.data["kiosk"]:
                system.open_on_login()
            async with asyncio.TaskGroup() as group:
                workers = [group.create_task(coro) for coro in (
                    home.sensor.run(), home.unit.run(), home.unit.keepalive(),
                    home.power.run(home.schedule.data), home.timer())]
                await home.stop.wait()
                for task in workers:
                    task.cancel()
        finally:
            await runner.cleanup()
            (DATA / "session").unlink(missing_ok=True)
            logging.info("已停止")
    except Exception:
        logging.exception("运行失败")
        raise
