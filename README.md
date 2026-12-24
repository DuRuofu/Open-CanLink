<h1 align="center">Open-CanLink</h1>

<p align="center"><strong>通用 USB-CAN 模块与跨平台调试软件</strong></p>

<p align="center">
  <a href="https://github.com/DuRuofu/Open-CanLink/releases/latest"><img alt="最新桌面版" src="https://img.shields.io/github/v/release/DuRuofu/Open-CanLink?filter=desktop-v*&amp;label=Desktop&amp;color=087F72"></a>
  <a href="https://github.com/DuRuofu/Open-CanLink/actions/workflows/desktop.yml"><img alt="Desktop CI" src="https://github.com/DuRuofu/Open-CanLink/actions/workflows/desktop.yml/badge.svg?branch=master"></a>
  <a href="hardware/ch32/v2.0/pcb/README.md"><img alt="USB V2.0" src="https://img.shields.io/badge/USB-V2.0-3268AB"></a>
  <a href="LICENSE"><img alt="软件 MIT" src="https://img.shields.io/badge/software-MIT-15805D"></a>
  <a href="hardware/LICENSE"><img alt="硬件 CC BY-NC-SA 4.0" src="https://img.shields.io/badge/hardware-CC%20BY--NC--SA%204.0-AC641C"></a>
</p>

<p align="center">
  <a href="#下载桌面版"><strong>下载桌面版</strong></a> ·
  <a href="docs/getting_started.md">快速上手</a> ·
  <a href="hardware/ch32/v2.0/pcb/README.md">硬件制作指南</a> ·
  <a href="docs/README.md">文档中心</a> ·
  <a href="https://github.com/DuRuofu/Open-CanLink/issues">反馈问题</a>
</p>

<p align="center">
  <a href="hardware/ch32/v2.0/structure/preview/usb-v2.0.png">
    <img src="https://raw.githubusercontent.com/DuRuofu/Open-CanLink/9d10ba7d38f0a2f3e33c09d91779ed0570f2c632/docs/images/usb-v2.0.jpg" width="840" alt="Open-CanLink USB V2.0 双色外壳与板卡渲染图">
  </a>
</p>

## 功能特性

- **经典 CAN**　支持 CAN 2.0A/B 标准帧与扩展帧。
- **总线速率**　支持 125、250、500 kbit/s 和 1 Mbit/s。
- **电气隔离**　USB V2.0 采用隔离供电与信号隔离，配备 120 Ω 终端开关。
- **报文收发**　支持只听、接收过滤、单帧发送和周期发送。
- **总线分析**　按 ID 统计报文周期和抖动，估算总线负载。
- **录制回放**　支持 SQLite 录制、CSV 导出和四路信号波形回放。
- **CANopen**　支持节点监视、PDO 解码、EDS 导入和 SDO 读取。
- **二次开发**　通过 USB 虚拟串口收发 JSON 指令与报文。
- **固件升级**　CH32 模块支持通过上位机进行 USB IAP 升级。

## 下载桌面版

[**最新版本**](https://github.com/DuRuofu/Open-CanLink/releases/latest) · [更新日志](CHANGELOG.md) · [从源码运行](docs/development.md#桌面端)

下表提供 **Desktop v0.9.4** 的直接下载链接。解压即可运行，无需安装 Python 或 Qt。

| 系统 | 处理器 | 下载 | 启动 |
| --- | --- | --- | --- |
| Windows | x64 | [Windows ZIP](https://github.com/DuRuofu/Open-CanLink/releases/download/desktop-v0.9.4/Open-CanLink-v0.9.4-windows-x64.zip) | 双击 `Open-CanLink.exe` |
| macOS | Apple Silicon | [Mac ARM64 ZIP](https://github.com/DuRuofu/Open-CanLink/releases/download/desktop-v0.9.4/Open-CanLink-v0.9.4-macos-arm64.zip) | 打开 `Open-CanLink.app` |
| macOS | Intel | [Mac x64 ZIP](https://github.com/DuRuofu/Open-CanLink/releases/download/desktop-v0.9.4/Open-CanLink-v0.9.4-macos-x64.zip) | 打开 `Open-CanLink.app` |
| Linux | x64 | [Linux TAR.GZ](https://github.com/DuRuofu/Open-CanLink/releases/download/desktop-v0.9.4/Open-CanLink-v0.9.4-linux-x64.tar.gz) | 执行 `./Open-CanLink` |

[安装说明与串口权限](docs/getting_started.md#下载与运行) · [SHA256 校验文件](https://github.com/DuRuofu/Open-CanLink/releases/download/desktop-v0.9.4/SHA256SUMS.txt)

## 桌面上位机

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="docs/images/desktop-dark.png">
  <img src="docs/images/desktop-light.png" alt="Open-CanLink 收发页，左侧显示板型和固件版本，右侧使用模拟报文演示监视与发送">
</picture>

上位机自动识别板型与固件版本，支持浅色、深色及跟随系统三种外观设置。

| 功能 | 主要操作 |
| --- | --- |
| [报文收发](docs/pc_upper_computer.md#启动与界面) | 设置接收过滤器，保存常用指令，单次或周期发送。CH32 周期任务带心跳保护。 |
| [总线分析](docs/pc_upper_computer.md#总线分析) | 按 ID 聚合报文，高亮变化字节，查看发送周期、抖动和估算总线负载。 |
| [波形与回放](docs/pc_upper_computer.md#波形与离线回放) | 从报文中提取最多四路信号，设置字节序、比例和单位，离线回放录制的波形。 |
| [连续录制](docs/pc_upper_computer.md#连续录制与恢复) | 保存到 SQLite，暂停界面显示时继续录制，结束后可导出 CSV。 |
| [CANopen 调试](docs/pc_upper_computer.md#canopen-对象字典) | 监视节点心跳和故障，解码 PDO，导入 EDS 并通过 SDO 读取对象。 |

### 连接与收发

通过 USB 连接模块，在上位机中选择设备并点击 **连接**。连接时上位机会请求模块停止 CAN 通信。在 **CAN 收发** 页选择总线速率和工作模式，再点击 **启动 CAN**。

- **监听现有总线**　CH32 选择只听模式。若总线两端已有终端电阻，将 V2.0 的 120R 开关拨至断开位置。
- **双板互测**　两端选择相同速率和正常模式，按[双向收发示例](docs/getting_started.md#验证双向收发)发送并核对报文。

## 硬件选型

| 版本 | 主控 | 接口与配置 |
| --- | --- | --- |
| [**USB V2.0**](hardware/ch32/v2.0/pcb/README.md) | CH32V203 | USB-C、隔离 CAN、三位插拔端子、可切换 120 Ω 终端 |
| [USB V1.0](hardware/ch32/v1.0/pcb/) | CH32V203 | USB 公头、五位端子、固定 120 Ω 终端 |
| [Air 原型](docs/esp32.md) | ESP32-S3 | USB CDC、外接 CAN 收发器，无线功能规划中 |

### USB V2.0 制作与装配

PCB 尺寸为 **65 × 32 mm**，板厚 **1.6 mm**。外壳采用免螺丝卡扣结构，通孔、薄窗和双色嵌字上盖共用同一底座。

| 环节 | 资料与操作 |
| --- | --- |
| 电路设计 | [原理图](hardware/ch32/v2.0/pcb/open-can-link-ch32v203-v2.0-schematic.svg) · [嘉立创 EDA 工程](hardware/ch32/v2.0/pcb/open-can-link-ch32v203-v2.0.epro2) |
| 制板与采购 | [Gerber 生产文件](hardware/ch32/v2.0/pcb/open-can-link-ch32v203-v2.0-gerber.zip) · [BOM 物料清单](hardware/ch32/v2.0/pcb/open-can-link-ch32v203-v2.0-bom.csv) |
| 固件烧录 | 首次使用 WCH-Link 写入 [V2 工厂镜像](software/ch32/can_bridge/README.md#首次烧录)，后续通过上位机进行 [USB 升级](software/ch32/can_bridge/README.md#usb-升级)。 |
| 外壳打印 | [底座 STL](hardware/ch32/v2.0/structure/print/base.stl) 搭配 [通孔上盖](hardware/ch32/v2.0/structure/print/lid.stl)、[薄窗上盖](hardware/ch32/v2.0/structure/print/lid_diffuser.stl) 或 [双色上盖 3MF](hardware/ch32/v2.0/structure/print/two_color/lid_A1mini_02.3mf) |
| 结构设计 | [FreeCAD 与 STEP](hardware/ch32/v2.0/structure/cad/) · [打印参数与装配说明](hardware/ch32/v2.0/structure/README.md) |

[**下载 USB V2.0 硬件资料包**](https://github.com/DuRuofu/Open-CanLink/releases/tag/usb-hw-v2.0) · [完整制作指南](hardware/ch32/v2.0/pcb/README.md) · [各版硬件资料](hardware/ch32/README.md)

## 二次开发

模块通过 USB 虚拟串口收发 JSON，每行一条消息。例如，在串口终端发送以下命令并以换行符结束，即可查询板型、固件版本和设备支持的功能。

```json
{"cmd":"get_info"}
```

[通信协议](docs/protocol.md) · [CH32 固件](software/ch32/can_bridge/README.md) · [ESP32 固件](software/esp32/README.md) · [桌面端构建](software/pc/README.md) · [开发计划](ROADMAP.md)

## 许可

原创软件、固件代码和建模脚本采用 [MIT](LICENSE) 许可。原创硬件设计资料采用 [CC BY-NC-SA 4.0](hardware/LICENSE)（署名、非商业性使用、相同方式共享）。

[硬件商业授权](hardware/README.md#商业授权) · [第三方许可声明](THIRD_PARTY_NOTICES.md)
