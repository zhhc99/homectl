import json
import socket
import subprocess
import sys
import time
from collections import deque
from importlib.metadata import version
from urllib.error import HTTPError
from urllib.request import ProxyHandler, build_opener, Request

from . import tailnet
from .schedule import MODES
from .store import DATA, LOG, PORT, PORT_FILE, REMOTE, remote, url, write

HELP = """服务
   start              启动
   stop               停止
   restart            重启
   log                查看日志

设置
   power on|off       电源管理
   kiosk on|off       登录时全屏打开面板
   autostart on|off   登录自启动
   tailnet on|off     远程访问
   port <端口>        设置面板端口

其他
   version            版本
   help               帮助"""


def autostart(enabled=None):
    import win32com.client
    from pywintypes import com_error

    try:
        scheduler = win32com.client.Dispatch("Schedule.Service")
        scheduler.Connect()
        folder = scheduler.GetFolder("\\")
        definition = folder.GetTask("homectl").Definition
        trigger = definition.Triggers.Item(1)
        if enabled is not None and trigger.Enabled != enabled:
            trigger.Enabled = enabled
            principal = definition.Principal
            folder.RegisterTaskDefinition("homectl", definition, 4, principal.UserId, None, principal.LogonType)
        return trigger.Enabled
    except com_error:
        raise RuntimeError("无法访问 homectl 计划任务") from None


def api(port=PORT, **fields):
    body = json.dumps(fields).encode() if fields else None
    request = Request(url(port) + "/api", body, {"Content-Type": "application/json"})
    try:
        with build_opener(ProxyHandler({})).open(request, timeout=15) as r:
            return json.load(r)
    except HTTPError as e:
        raise RuntimeError("请求失败") from e
    except OSError:
        if fields:
            raise RuntimeError("服务未启动") from None


def service(start, port=PORT):
    if bool(api(port)) != start:
        if start:
            r = subprocess.run(["schtasks", "/Run", "/TN", "homectl"], capture_output=True)
            if r.returncode:
                raise RuntimeError("启动失败")
        else:
            api(port, stop=(DATA / "session").read_text())
        for _ in range(80):
            if bool(api(port)) == start and (start or not (DATA / "session").exists()):
                break
            time.sleep(0.25)
        else:
            raise RuntimeError("操作超时, 请查看 homectl log")


def change_port(value):
    if not value.isascii() or not value.isdecimal() or len(value) > 5 or not 1 <= int(value) <= 65535:
        raise RuntimeError("端口范围为 1-65535")
    port = int(value)
    if port == PORT:
        return port
    with socket.socket() as sock:
        try:
            sock.bind(("127.0.0.1", port))
        except OSError:
            raise RuntimeError(f"端口 {port} 不可用") from None
    previous = remote()
    target = tailnet.prepare(port, previous) if previous else None
    running = bool(api())
    if running:
        service(False)
    try:
        write(PORT_FILE, str(port).encode())
        if running:
            service(True, port)
        if target:
            tailnet.publish(target, port)
            tailnet.remove(previous, PORT)
    except (RuntimeError, OSError):
        published = target and remote() == target
        if published:
            write(REMOTE, json.dumps(previous).encode())
        if running:
            service(False, port)
        write(PORT_FILE, str(PORT).encode())
        if running:
            service(True)
        if published:
            tailnet.remove(target, port)
        raise
    return port


def switch(on):
    return "开启" if on else "关闭"


def status():
    state = api()
    print(f"""服务        {"运行中" if state else "已停止"}
登录自启动  {switch(autostart())}
面板        {url()}
远程面板    {tailnet.address(remote())}""")
    if not state:
        return
    sensor, unit, plan = state["sensor"], state["unit"], state["next"]
    readings = sensor["status"]
    if "temperature" in sensor and "humidity" in sensor and state["now"] - min(sensor["temperature_at"], sensor["humidity_at"]) < 600:
        readings = f"{sensor['temperature']:g}°C  {sensor['humidity']:g}%"
        if sensor["status"] != "在线":
            readings += f"  {sensor['status']}"
    mode = unit["status"]
    if unit["online"]:
        mode = MODES[unit["mode"]] if unit["power"] else "关机"
        if unit["power"] and unit["mode"] == 0:
            mode += f"  {unit.get('target', '-')}%"
    upcoming = f"{plan['at']}  {MODES[plan['mode']]}" if plan else "无"
    print(f"""电源管理    {switch(state["active"])}
登录面板    {switch(state["kiosk"])}
移动热点    {switch(unit.get("hotspot"))}

温湿度计    {readings}
加湿器      {mode}
下次计划    {upcoming}""")


def main():
    if sys.stdout and not sys.stdout.isatty():
        sys.stdout.reconfigure(encoding="utf-8")
        sys.stderr.reconfigure(encoding="utf-8")
    args = sys.argv[1:]
    try:
        match args:
            case []:
                status()
            case ["daemon"]:
                import asyncio
                from .app import run
                asyncio.run(run())
            case ["start" | "stop" | "restart" as cmd]:
                if cmd == "restart":
                    service(False)
                service(cmd != "stop")
                print("服务已" + {"start": "启动", "stop": "停止", "restart": "重启"}[cmd])
            case ["power" | "kiosk" as key, "on" | "off" as value]:
                enabled = value == "on"
                api(**{"awake" if key == "power" else key: enabled})
                print(("电源管理" if key == "power" else "登录面板") + "已" + switch(enabled))
            case ["autostart", "on" | "off" as value]:
                print("登录自启动已" + switch(autostart(value == "on")))
            case ["tailnet", "on" | "off" as value]:
                tailnet.set_enabled(value == "on")
                print("远程面板    " + tailnet.address(remote()))
            case ["port", value]:
                print("面板        " + url(change_port(value)))
                if remote():
                    print("远程面板    " + tailnet.address(remote()))
            case ["log"]:
                if LOG.exists():
                    with LOG.open(encoding="utf-8") as f:
                        print("".join(deque(f, 50)), end="")
            case ["version"]:
                print(version("homectl"))
            case ["help" | "-h" | "--help"]:
                print(HELP)
            case _:
                raise RuntimeError("参数无效, 请查看 homectl help")
    except (RuntimeError, OSError) as e:
        sys.exit(str(e))


if __name__ == "__main__":
    main()
