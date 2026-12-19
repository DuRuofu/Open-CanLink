# Open-CanLink

Open-CanLink 是一套用于经典 CAN 总线的调试工具。通过同一个桌面上位机，可以收发报文、查看波形、记录总线数据和分析 CANopen 通信。

## 产品系列

| 产品 | 适用场景 | 当前可用 | 后续方向 |
| --- | --- | --- | --- |
| **Open-CanLink USB** · CH32V203 | 实验室开发、台架测试 | V1.0 与 V2.0 样板、固件和外壳 | V2.0 隔离性能、终端阻值和长期稳定性验证 |
| **Open-CanLink Air** · ESP32-S3 | 移动设备现场诊断 | 开发板搭配 CAN 收发器，通过 USB 调试 | 自建 Wi-Fi 热点、局域网接入、浏览器监看与本地记录 |
| **Open-CanLink Desktop** | macOS、Windows 桌面调试 | 通过 USB 连接上述两套硬件 | 复用现有分析界面接入 Air 网络设备 |

**当前两套硬件均通过 USB 使用。** Air 的无线功能和 Web 界面尚未发布。两套方案共用 USB CDC 和 JSON 行协议，支持经典 CAN 2.0A / 2.0B、标准帧与扩展帧，速率为 125、250、500 kbit/s 和 1 Mbit/s。不支持 CAN FD。

[产品规划与选型](docs/product_plan.md) · [快速上手](docs/getting_started.md) · [上位机使用指南](docs/pc_upper_computer.md) · [CH32 烧录与升级](software/ch32/can_bridge/README.md) · [ESP32-S3 固件](docs/firmware.md) · [开发计划](docs/roadmap.md)

| 当前版本 | 主要功能 |
| --- | --- |
| [桌面上位机 v0.9.4](software/pc/README.md) | 明暗主题、总线分析、SQLite 录制、四路波形与回放、CANopen 对象字典和 SDO 读取 |
| [CH32 V1 固件 v0.6.3](software/ch32/can_bridge/) | USB IAP、连接白灯短闪、只听模式、周期心跳保护、微秒接收时间与丢帧统计 |
| [CH32 V2 固件 v0.7.0](software/ch32/can_bridge/) | 板型分压识别、MODE 读数、独立收发指示灯和 V2 USB 升级包 |
| [CH32 硬件与模型索引](hardware/ch32/README.md) | 原理图、板卡模型、FreeCAD 工程、单色打印件和 V2 双色上盖 |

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

[硬件与模型索引](hardware/ch32/README.md) · [V1.0 打印与装配](hardware/ch32/v1.0/structure/README.md) · [V2.0 打印与装配](hardware/ch32/v2.0/structure/README.md) · [V2.0 双色上盖 3MF](hardware/ch32/v2.0/structure/print/two_color/lid_A1mini_02.3mf)

| 板型 | CAN 收发器 | 端子 | 120 Ω 终端 | 指示灯 |
| --- | --- | --- | --- | --- |
| V1.0 | TJA1051T | L、H、3、5、G | 固定接入 | PA7 |
| V2.0 | CA-IF1051HS | L、H、G（隔离地） | 侧面 120R 开关 | PA8 状态灯、PB12 发送、PB13 接收 |

> **V1.0 供电修订（2026-12-14）**。当前工程已将 U2（TJA1051T/3）的 VCC 和 C8 接入 USB VBUS 所在的 `+5V` 网络，并补齐 PCB 走线。此前导出的工程将 `5V` 与 `+5V` 分开，使用旧版实物时请核对 U2 供电。
>
> V1.0 的 CAN_S 接 PA2，[CH32 固件](software/ch32/can_bridge/) 已适配。板载 R3（120 Ω）直接跨接 CANH 和 CANL，接入总线时请计入终端电阻。

两版均使用 CH32V203C8T6（64 KiB Flash、20 KiB RAM），固件工作频率 96 MHz。CAN1 使用 PB9 发送、PB8 接收，PA2 控制静默模式。USB D−、D+ 分别接 PA11、PA12。USART1 的 TX、RX 分别为 PA9、PA10。V2.0 通过 PA4 读取板型分压，PB7 读取 MODE 开关。详见 [CH32 开发指南](software/ch32/can_bridge/README.md)。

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
├── hardware/ch32/            # 按 v1.0、v2.0 分版归档
│   └── v2.0/                 # v1.0 采用相同目录结构
│       ├── pcb/              # 电路资料
│       └── structure/        # cad/、print/、preview/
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
