# homectl

![homectl](./docs/panel.webp)

[深色](./docs/dark.webp) / [手机](./docs/mobile.webp)

**把 Surface 变成家庭中控.**

## 功能

- [x] 蓝牙读取温湿度
- [x] 通过移动热点控制加湿器, 支持每日定时切换模式
- [x] 熄屏时保持运行, 登录时全屏打开面板
- [x] 通过 Tailscale 远程访问面板

### 支持的设备

- [x] 米家温湿度计 3 mini
- [x] 米家纯净式智能加湿器 Pro 增强版

## 快速安装

在 Windows x64 上用 PowerShell 安装.

```powershell
irm https://raw.githubusercontent.com/zhhc99/homectl/main/install.ps1 | iex
```

然后在新的终端使用 `homectl` 命令, 或在 `http://127.0.0.1:6688` 访问中控面板.

### 卸载

```powershell
powershell -ExecutionPolicy Bypass -File "$env:LOCALAPPDATA\homectl\app\uninstall.ps1"
```

如需删除应用数据, 请手动清理 `%LOCALAPPDATA%\homectl\data`. 该目录有设备密钥, 配置和历史记录等.

## 常用命令

```text
服务
   homectl                      查看状态
   homectl start                启动
   homectl stop                 停止
   homectl restart              重启
   homectl log                  查看日志

设置
   homectl power <on|off>       电源管理
   homectl kiosk <on|off>       登录时全屏打开面板
   homectl autostart <on|off>   登录自启动
   homectl tailnet <on|off>     远程访问
   homectl port <端口>          设置面板端口

其他
   homectl version              版本
   homectl help                 帮助
```
