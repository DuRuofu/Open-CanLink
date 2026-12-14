# Open-CanLink

Open-CanLink 是一套用于经典 CAN 总线的调试工具。通过同一个桌面上位机，可以收发报文、查看波形、记录总线数据和分析 CANopen 通信。

## 产品系列

| 产品 | 适用场景 | 当前可用 | 后续方向 |
| --- | --- | --- | --- |
| **Open-CanLink USB** · CH32V203 | 实验室开发、台架测试 | V1.0 有线 USB-CAN 板卡、固件与外壳设计 | V2.0 评估电气隔离、Type-C 和可切换终端 |
| **Open-CanLink Air** · ESP32-S3 | 移动设备现场诊断 | 开发板搭配 CAN 收发器，通过 USB 调试 | 自建 Wi-Fi 热点、局域网接入、浏览器监看与本地记录 |
| **Open-CanLink Desktop** | macOS、Windows 桌面调试 | 通过 USB 连接上述两套硬件 | 复用现有分析界面接入 Air 网络设备 |

**当前两套硬件均通过 USB 使用。** Air 的无线功能和 Web 界面尚未发布。两套方案共用 USB CDC 和 JSON 行协议，支持经典 CAN 2.0A / 2.0B、标准帧与扩展帧，速率为 125、250、500 kbit/s 和 1 Mbit/s。不支持 CAN FD。

[产品规划与选型](docs/product_plan.md) · [快速上手](docs/getting_started.md) · [上位机使用指南](docs/pc_upper_computer.md) · [CH32 烧录与升级](software/ch32/can_bridge/README.md) · [ESP32-S3 固件](docs/firmware.md) · [开发计划](docs/roadmap.md)

| 当前版本 | 主要功能 |
| --- | --- |
| [桌面上位机 v0.9.4](software/pc/README.md) | 明暗主题、总线分析、SQLite 录制、四路波形与回放、CANopen 对象字典和 SDO 读取 |
| [CH32 固件 v0.6.3](software/ch32/can_bridge/) | USB IAP、连接白灯短闪、只听模式、周期心跳保护、微秒接收时间与丢帧统计 |
| [CH32 硬件 V1.0](hardware/ch32/v1.0/) | PCB、原理图、板卡模型和 Rev C 免螺丝外壳 |

![open-can-link 系统全景](attachments/img.png)

---

## 硬件

项目提供两套硬件方案，根据成本和功能需求选择。

### Open-CanLink Air · ESP32-S3-Zero 原型

| 模块 | 型号 | 购买 |
|------|------|------|
| 主控 | [ESP32-S3-Zero](https://www.waveshare.net/shop/ESP32-S3-Zero.htm)（板载 WS2812） | 微雪 |
| CAN 模块 | TJA1051T | [淘宝](https://item.taobao.com/item.htm?id=624503860089) |

<table><tr>
<td><img src="attachments/ESP32-S3-Zero-1.jpg" width="280"></td>
<td><img src="attachments/can模块.webp" width="280"></td>
</tr></table>

**引脚连接：**

```
ESP32-S3 CAN_TX (GPIO4)  →  CAN 模块 TXD
ESP32-S3 CAN_RX (GPIO5)  ←  CAN 模块 RXD
ESP32-S3 GPIO6           →  CAN 模块 S   (LOW=正常, HIGH=静音)
ESP32-S3 GPIO21          →  WS2812 LED   (状态指示)
USB OTG (GPIO20/19)      →  USB-C 数据线  (CDC 虚拟串口)
```

### Open-CanLink USB · CH32V203C8T6


[V1.0 硬件资料](hardware/ch32/v1.0/) · [原理图](hardware/ch32/v1.0/pcb/open-can-link-ch32v203-v1.0-schematic.svg) · [嘉立创 EDA 工程](hardware/ch32/v1.0/pcb/open-can-link-ch32v203-v1.0.epro2) · [免螺丝外壳及打印说明](hardware/ch32/v1.0/structure/) · [板卡 STEP 模型](hardware/ch32/v1.0/structure/open-can-link-ch32v203-v1.0.step)

> **V1.0 供电修订（2026-12-14）**。当前工程已将 U2（TJA1051T/3）的 VCC 和 C8 接入 USB VBUS 所在的 `+5V` 网络，并补齐 PCB 走线。此前导出的工程将 `5V` 与 `+5V` 分开，使用旧版实物时请核对 U2 供电。
>
> V1.0 的 CAN_S 接 PA2，[CH32 固件](software/ch32/can_bridge/) 已适配。板载 R3（120 Ω）直接跨接 CANH 和 CANL，接入总线时请计入终端电阻。

| 模块 | 型号 |
|------|------|
| 主控 | CH32V203C8T6 (RISC-V, 144MHz, 64KB Flash / 20KB RAM) |
| CAN 模块 | TJA1051T |
| 开发环境 | MounRiver Studio Ⅱ |

**引脚连接：**

```
CH32V203 CAN_TX (PB9)    →  CAN 模块 TXD
CH32V203 CAN_RX (PB8)    ←  CAN 模块 RXD
CH32V203 CAN_S  (PA2)    →  CAN 模块 S   (LOW=正常, HIGH=静音)
CH32V203 USB_D- (PA11)   →  USB 数据线
CH32V203 USB_D+ (PA12)   →  USB 数据线
CH32V203 UART_TX (PA9)   →  USB-UART 桥接（调试输出）
CH32V203 UART_RX (PA10)  ←  USB-UART 桥接（调试输出）
CH32V203 WS2812  (PA7)   →  WS2812 LED   (状态指示)
```


---

## 快速开始

1. 已装桥接固件的模块可直接通过 USB 数据线连接电脑。空白板请按上方对应硬件指南烧录。
2. 进入 [software/pc](software/pc/)，macOS 双击 `Open-CanLink.command`，Windows 双击 `Open-CanLink.bat`。也可从仓库根目录运行 `cd software/pc && uv run --locked python main.py`。
3. 选择设备并连接，核对型号与版本。在 **CAN 收发** 中选择速率和模式，点击 **启动 CAN**。支持只听的 CH32 默认选中只听。两板独立互测时两端都要选择正常模式。

## 通信协议

在串口终端中每行发送一条 JSON 命令。查询设备和总线状态的示例如下。

```jsonl
{"cmd":"get_info"}
{"cmd":"get_status"}
```

完整协议见 [docs/protocol.md](docs/protocol.md)。

---

## 项目结构

```
open-can-link/
├── docs/                     # 文档
├── software/
│   ├── esp32/                # ESP32-S3 固件（Air）
│   │   ├── can_bridge/       # 综合桥接程序
│   │   ├── components/       # 共享组件 (can_driver / usb_cdc / protocol)
│   │   ├── test/             # 硬件模块测试
│   │   └── ref/              # 参考代码
│   ├── ch32/                 # CH32V203 固件（USB）
│   │   ├── can_bridge/       # USB-CAN 固件与双板测试
│   │   └── ref/              # 参考代码
│   └── pc/                   # PC 上位机（两套硬件通用）
├── hardware/                 # 硬件设计
├── README.md
└── CLAUDE.md
```

---

## 文档

| 文档 | 说明 |
|------|------|
| [docs/protocol.md](docs/protocol.md) | JSON 通信协议 |
| [docs/firmware.md](docs/firmware.md) | ESP32-S3 固件开发指南 |
| [CH32 开发指南](software/ch32/can_bridge/README.md) | 编译、首次烧录、USB 恢复与台架测试 |
| [docs/getting_started.md](docs/getting_started.md) | 详细上手教程 |
| [docs/pc_upper_computer.md](docs/pc_upper_computer.md) | PC 上位机说明 |

---

## 验证范围与后续计划

CH32 双板已验证基础通信、录制、回放和模拟 CANopen 节点。真实驱动器的 EDS、对象量纲和长时间采集仍待验证。详见[软件开发计划与底盘需求评审](docs/roadmap.md)。

**v0.3.3 使用提示**：扩展帧 ID 大于 0x7FF 时，上位机单停和“全部停止”都可能未生效。CH32 可用 `can_stop` 清除周期任务并停止 CAN，需核实设备确认和实际总线状态。停止发帧不能保证电机停转。

[Windows 双板测试记录](docs/windows_testing.md)包含两小时高频采集中的丢帧数据。串口和电源管理调整后仍需重复耐久测试。

---

## License

MIT License
