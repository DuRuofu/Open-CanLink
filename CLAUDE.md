# CLAUDE.md

## 项目概述

**open-can-link** — 基于 ESP32-S3 / CH32V203 + TJA1051 的 USB-CAN 2.0 调试工具。

目标：做一个开放、可编程、低成本的 CAN 调试接口，替代封闭的厂商 USB-CAN 模块。

## 开发环境

- CH32V203C8 使用 WCH 工具链，参见 [CH32 开发指南](software/ch32/can_bridge/README.md)。在该目录执行 `./dev.sh test` 与 `./dev.sh build`。构建同步应用升级包到上位机。
- 上位机使用 Python 3.12+ 和 PySide6，参见 [运行和构建](software/pc/README.md)。在 software/pc 下运行 `uv run --locked python -m unittest discover -s tests`。

### ESP32-S3

- **框架**: ESP-IDF 6.0
- **目标芯片**: ESP32-S3
- **编译器**: xtensa-esp32s3-elf-gcc（ESP-IDF 自带）
- **构建系统**: CMake（ESP-IDF 标准）

### 常用命令

```bash
# 在 ESP-IDF 6.0 环境中执行以下命令

# ESP32 固件构建
cd software/esp32/<project>
idf.py set-target esp32s3          # 设定目标芯片（首次）
idf.py build                       # 编译
idf.py -p <PORT> flash monitor     # 烧录 + 串口监控
idf.py fullclean                   # 完全清理

# PC 上位机
cd software/pc
uv sync                            # 安装依赖
uv run python main.py              # 启动
```

## 技术栈和关键依赖

### USB 通信 (Device 模式)
- **协议栈**: TinyUSB（ESP-IDF 内置组件 `espressif/esp_tinyusb`）
- **类**: CDC ACM（虚拟串口）
- **API 风格**: 高层封装，回调 + FreeRTOS Queue
- **参考代码**: `software/esp32/ref/tusb_serial_device/`
- **注意**: **不要使用 CherryUSB**（`software/ref/usb/device/cherryusb_serial_device/`），它是第三方底层库，API 复杂，项目不需要

### CAN 通信
- **外设**: ESP32-S3 内置 TWAI（Two-Wire Automotive Interface）控制器
- **收发器**: TJA1051
- **协议**: Classical CAN 2.0A / 2.0B（不支持 CAN FD）
- **参考代码**: `software/esp32/ref/twai/twai_utils/`（控制台交互式 TWAI 工具）

### Wi-Fi
- ESP32-S3 内置 Wi-Fi
- AP 模式（默认）或 STA 模式
- WebSocket 推送 CAN 报文到网页前端

### 通信协议
- 内部统一使用 JSON 格式的命令-响应协议
- USB CDC 和 Wi-Fi 共用同一套协议解析逻辑

## 硬件引脚定义

### USB-OTG（固定，不可更改）
| 信号 | GPIO |
|------|------|
| USB_DP | GPIO20 |
| USB_DM | GPIO19 |

### CAN / TWAI（默认，可在固件中修改）
| 信号 | GPIO | 连接 |
|------|------|------|
| CAN_TX | GPIO4 | → TJA1051 TXD |
| CAN_RX | GPIO5 | ← TJA1051 RXD |
| CAN_STB | GPIO6 | → TJA1051 S (LOW=正常, HIGH=静音) |

## 项目结构

目录和硬件引脚见[仓库说明](README.md)。上位机页面位于 `software/pc/ui/tabs/`，协议、录制、信号与设备处理位于 `software/pc/core/`。两种设备共用 USB CDC JSON 行协议，能力差异见[协议说明](docs/protocol.md)。Wi-Fi 和网关功能仍在规划中。

## 参考代码说明

### 需要参考的
| 目录 | 用途 | 关键文件 |
|------|------|----------|
| `software/esp32/ref/tusb_serial_device/` | USB CDC 虚拟串口 | `tusb_serial_device_main.c` |
| `software/esp32/ref/twai/twai_utils/` | TWAI 驱动用法 + 命令解析 | `twai_utils_main.c`, `cmd_twai*.c` |
| `software/esp32/ref/twai/twai_network/twai_sender/` | CAN 发送示例 | `twai_sender.c` |
| `software/esp32/ref/twai/twai_network/twai_listen_only/` | CAN 接收示例 | `twai_listen_only.c` |

### 不需要参考的（忽略）
- `software/ref/usb/device/cherryusb_*` — CherryUSB，不适合本项目
- `software/ref/usb/device/tusb_hid/msc/midi/ncm/` — 非 CDC 类，不相关
- `software/ref/usb/host/*` — 全部是 USB Host 模式，本项目是 Device 模式

## 开发注意事项

1. **ESP-IDF 版本必须是 6.0**，API 和配置项可能与其他版本不同
2. **不要直接用 GPIO 连接 CANH/CANL**，必须通过 TJA1051 收发器
3. **USB_DP/GPIO20 和 USB_DM/GPIO19 是 ESP32-S3 USB-OTG 的专用引脚**，不可用作普通 GPIO
4. **USB CDC 和 Wi-Fi 共用同一套 JSON 命令协议**，避免维护两套逻辑
5. CAN 总线需要正确的 120Ω 终端电阻，硬件上建议用拨码开关控制
6. `sdkconfig.defaults` 中需要开启 `CONFIG_TINYUSB_CDC_ENABLED=y`
7. 使用 FreeRTOS 任务间通信：ISR 回调用 Queue/TaskNotify 传递数据到应用层任务
8. 上电后默认进入安全/监听状态，避免误发 CAN 报文
9. 周期发送 CAN 报文时必须加入超时保护
10. 默认 VID/PID 可以使用 ESP32-S3 的测试值，正式发布前再申请
