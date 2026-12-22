import json
import subprocess
from urllib.parse import urlsplit

from .store import PORT, REMOTE, authority, remote, url, write


def tailscale(*args):
    try:
        result = subprocess.run(["tailscale", *args], capture_output=True, timeout=20)
    except FileNotFoundError:
        raise RuntimeError("未找到 Tailscale, 请先安装并连接") from None
    except subprocess.TimeoutExpired:
        raise RuntimeError("Tailscale 响应超时") from None
    if result.returncode:
        raise RuntimeError("Tailscale 未连接" if args[0] == "status" else "Tailscale Serve 配置失败")
    if "--json" in args:
        return json.loads(result.stdout or b"{}") or {}


def address(config):
    if not config:
        return "关闭"
    endpoint = urlsplit(config["origin"])
    if endpoint.scheme == "https":
        return config["origin"]
    return "http://" + authority(endpoint.hostname.split(".")[0], endpoint.port or 80)


def check(port, config):
    serve = tailscale("serve", "status", "--json")
    if str(port) not in (serve.get("TCP") or {}):
        return False
    if config:
        endpoint = urlsplit(config["origin"])
        web = (serve.get("Web") or {}).get(f"{endpoint.hostname}:{port}", {})
        if serve["TCP"][str(port)].get(endpoint.scheme.upper()) and web.get("Handlers") == {"/": {"Proxy": url(port)}}:
            return True
    raise RuntimeError(f"Tailscale 端口 {port} 已占用")


def prepare(port, previous):
    state = tailscale("status", "--json")
    if state.get("BackendState") != "Running":
        raise RuntimeError("Tailscale 未连接")
    node = state.get("Self") or {}
    user = (state.get("User") or {}).get(str(node.get("UserID")), {}).get("LoginName")
    name = (node.get("DNSName") or "").rstrip(".")
    if not user or not name:
        raise RuntimeError("无法获取 Tailscale 账号或设备域名")
    if previous and previous["user"] != user:
        raise RuntimeError("Tailscale 账号已更换, 请先关闭远程访问")
    check(port, previous if port == PORT else {})
    scheme = "https" if name in (state.get("CertDomains") or []) else "http"
    return dict(user=user, origin=f"{scheme}://{authority(name, port, scheme)}")


def publish(config, port):
    scheme = urlsplit(config["origin"]).scheme
    tailscale("serve", "--bg", f"--{scheme}={port}", url(port))
    write(REMOTE, json.dumps(config).encode())


def remove(config, port):
    if check(port, config):
        scheme = urlsplit(config["origin"]).scheme
        tailscale("serve", f"--{scheme}={port}", "off")


def set_enabled(enabled):
    previous = remote()
    if enabled:
        publish(prepare(PORT, previous), PORT)
    elif previous:
        remove(previous, PORT)
        REMOTE.unlink()
