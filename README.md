# open-can-link

基于 **ESP32-S3 / CH32V203** 的 USB-CAN 2.0 调试工具，外接 TJA1051T CAN 收发器。

双硬件方案，共用同一套 JSON 协议和 PC 上位机。开放、可编程、低成本，替代封闭的厂商 USB-CAN 模块。

![open-can-link 系统全景](attachments/img.png)

---

## 硬件

项目提供两套硬件方案，根据成本和功能需求选择。

### 方案 A：ESP32-S3-Zero（主力方案）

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

### 方案 B：CH32V203C8T6（低成本方案）

成本更低的替代方案，适合大批量部署或成本敏感场景。

[V1.0 硬件资料](hardware/ch32/v1.0/) · [原理图](hardware/ch32/v1.0/pcb/open-can-link-ch32v203-v1.0-schematic.svg) · [嘉立创 EDA 工程](hardware/ch32/v1.0/pcb/open-can-link-ch32v203-v1.0.epro2) · [免螺丝外壳及打印说明](hardware/ch32/v1.0/structure/) · [板卡 STEP 模型](hardware/ch32/v1.0/structure/open-can-link-ch32v203-v1.0.step)

> **V1.0 打板前请核对供电。** PCB 中 U2（TJA1051T/3）的 VCC 与 C8 接在独立的 `5V` 网络，USB VBUS 接在 `+5V` 网络。网表中未见两者相连，U2 可能无法获得供电。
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

CAN 2.0A / 2.0B，11/29-bit ID，0~8 字节数据，波特率 125k/250k/500k/1M。不支持 CAN FD。

---

## 工作模式

- **USB-CAN 有线模式**：USB CDC 虚拟串口，适合自动化测试和脚本控制（两套硬件通用）

---

## 快速开始

CH32V203 的编译、下载和双板测试请见 [CH32 开发指南](software/ch32/can_bridge/)。

```bash
# ESP32 固件
cd software/esp32/can_bridge
get_idf60 && idf.py set-target esp32s3 && idf.py build && idf.py -p <PORT> flash

# PC 上位机（两套硬件通用）
cd software/pc && uv sync && uv run python main.py
```

上位机连接后先通过 `get_info` 识别设备，确认 CAN 已停止。选择速率和模式后点击 **启动 CAN**。支持只听的 CH32 默认选中只听，两板互测时两端都要选择 **正常**。双击启动、构建及内置 CH32 固件升级见 [上位机说明](software/pc/README.md)。

---

## 通信协议

USB CDC 共用同一套 JSON 命令协议。用任何串口终端都能直接和设备交互：

```bash
echo '{"cmd":"can_start"}' > /dev/ttyACM0
echo '{"cmd":"send","id":291,"ext":false,"data":[1,2,3]}' > /dev/ttyACM0
```

完整协议见 [docs/protocol.md](docs/protocol.md)。选择 JSON 而非二进制协议的设计考量也记录在该文件中。

---

## 项目结构

```
open-can-link/
├── docs/                     # 文档
├── software/
│   ├── esp32/                # ESP32-S3 固件（方案 A）
│   │   ├── can_bridge/       # 综合桥接程序
│   │   ├── components/       # 共享组件 (can_driver / usb_cdc / protocol)
│   │   ├── test/             # 硬件模块测试
│   │   └── ref/              # 参考代码
│   ├── ch32/                 # CH32V203 固件（方案 B）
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
| [docs/firmware.md](docs/firmware.md) | 固件开发指南 |
| [docs/getting_started.md](docs/getting_started.md) | 详细上手教程 |
| [docs/pc_upper_computer.md](docs/pc_upper_computer.md) | PC 上位机说明 |

---

## 未来计划

CH32 v0.6.2 连接上位机时白灯短闪一次，支持周期心跳、只听、微秒接收时间和分层丢帧统计。上位机 v0.9.1 支持[EDS 对象字典与 SDO 读取](docs/pc_upper_computer.md#canopen-对象字典)、[波形与离线回放](docs/pc_upper_computer.md#波形与离线回放)、[总线分析](docs/pc_upper_computer.md#总线分析)和[连续录制与恢复](docs/pc_upper_computer.md#连续录制与恢复)。后续继续验证长时间采集与异常工况。详见[软件开发计划与底盘需求评审](docs/roadmap.md)，含已复现问题、实施顺序和验收条件。

**v0.3.3 使用提示**：扩展帧 ID 大于 0x7FF 时，上位机单停和“全部停止”都可能未生效。CH32 可用 `can_stop` 清除周期任务并停止 CAN，需核实设备确认和实际总线状态。停止发帧不能保证电机停转。

- **Wi-Fi 无线模式**（ESP32-S3 方案 A 专属）：设备自建热点，网页调试
- **网关模式**（ESP32-S3 方案 A 专属）：接入现有网络，提供 TCP / WebSocket 接口

---

## License

MIT License
