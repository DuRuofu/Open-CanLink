# Open-CanLink 快速上手

已装桥接固件的模块可以直接连接上位机。空白板请先看 [CH32 首次烧录](../software/ch32/can_bridge/README.md#首次烧录) 或 [ESP32-S3 固件指南](esp32.md)。

## 下载与运行

从 [GitHub Releases](https://github.com/DuRuofu/Open-CanLink/releases/latest) 的 **Assets** 选择对应系统的成品包，内含 Python、Qt 和两版 CH32 应用固件。无需下载 Source code。

| 系统 | 文件后缀 | 解压后运行 |
| --- | --- | --- |
| Windows x64 | `windows-x64.zip` | `Open-CanLink.exe` |
| macOS · Apple Silicon | `macos-arm64.zip` | `Open-CanLink.app` |
| macOS · Intel | `macos-x64.zip` | `Open-CanLink.app` |
| Linux x64 | `linux-x64.tar.gz` | 在解压目录执行 `./Open-CanLink` |

Windows 和 macOS 成品未使用开发者证书签名，macOS 成品未经 Apple 公证。建议核对同一版本的 `SHA256SUMS.txt`。Linux 包在 Ubuntu 24.04 构建，请用 `tar -xzf` 解压并确认当前用户有串口访问权限。

## 连接模块

1. 用支持数据传输的 USB 线连接模块。关闭占用该串口的串口终端或其他程序。
2. 运行已构建的 Open-CanLink，或在 [software/pc](../software/pc/) 中双击 macOS 的 `Open-CanLink.command` 或 Windows 的 `Open-CanLink.bat`。源码环境和打包方法见[构建说明](../software/pc/README.md)。
3. 在左侧刷新设备并点击 **连接**。悬停可查看实际串口路径。CH32 的显示后缀来自系统端口名，换 USB 接口后可能变化。
4. 核对硬件型号、PCB 版本和固件版本。CH32 v0.6.2 起识别时短闪白灯，随后停止状态为蓝灯。连接会请求停止 CAN，接入正在运行的设备前请确认影响。

## 选择工作模式

在 **CAN 收发** 页面选择与总线一致的速率，再启动 CAN。支持 125、250、500 kbit/s 和 1 Mbit/s 的经典 CAN。USB 串口的 115200 设置与 CAN 速率无关。

- **监听已有网络**时，支持只听的 CH32 默认使用只听模式，灯为青色，不发送数据或 ACK。确认总线已有其他应答节点。V1.0 固定接入 120 Ω 终端，V2.0 由 120R 开关控制。接入前核对总线终端配置，只听模式不会改变终端电阻。
- **两板独立互测**时，确认 CANH 对 CANH、CANL 对 CANL，参考地与终端配置正确。两端各用一个上位机实例，选相同速率和正常模式，启动后绿灯常亮。切换模式前先停止 CAN。

## 固件升级

已装 IAP 的 CH32 连接后，核对板型，打开 **工具 → CH32 固件升级 → 使用内置固件**，升级期间保持 USB 供电。空白板须先用 WCH-Link 烧录对应板型的工厂镜像。

## 验证双向收发

仅在独立的两板测试网络上操作。两块板都要选正常模式，速率一致，CANH 接 CANH、CANL 接 CANL，并核对参考地和两端 120 Ω 终端。两端先清除接收过滤并应用。在一端选择标准帧、十六进制 ID `123`、DLC 4、数据 `01 02 03 04`，点击 **发送一次**。在另一端确认 ID 和数据，再交换方向。完成后两端停止 CAN，确认停止应答。

| 现象 | 优先检查 |
| --- | --- |
| 设备列表为空或连接失败 | USB 数据线、端口占用、系统是否枚举出 USB CDC 设备 |
| 只有一侧收到帧，发送端提示缺 ACK | 对端是否只听、两端速率、接线及终端电阻 |
| 能连接但没有 CAN 数据 | CAN 是否已启动，是否有其他发送节点，过滤规则是否放行 |
| CH32 V1.0 收发异常 | 核对[收发器供电与板载终端](../hardware/ch32/README.md#ch32-接线速查)，排查故障后再重启 CAN |
| 设备进入 IAP | 使用[完整应用升级包恢复](../software/ch32/can_bridge/README.md#usb-升级) |

更多操作见[上位机使用指南](pc_upper_computer.md)。脚本开发见[通信协议](protocol.md)。
