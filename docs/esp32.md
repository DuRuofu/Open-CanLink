# ESP32-S3 固件开发指南

CH32V203 的编译、首次烧录、USB 升级与双板回归见 [CH32 开发指南](../software/ch32/can_bridge/README.md)。以下各组命令从仓库根目录执行，请先将环境变量 `PORT` 设为目标 ESP32 串口。

## 环境准备

ESP-IDF 6.0.1，目标芯片 ESP32-S3。

## 固件架构

```
software/esp32/
├── components/              # 共享组件库
│   ├── can_driver/          # TWAI 驱动封装
│   ├── usb_cdc/             # USB CDC ACM 封装
│   └── protocol/            # JSON 协议解析器
├── test/                    # 硬件模块测试
│   ├── twai_loopback/       # CAN 芯片测试
│   └── usb_cdc_echo/        # USB 串口测试
└── can_bridge/              # 综合桥接程序
```

## 三个程序

### 1. twai_loopback — CAN 芯片测试

验证 TWAI 控制器和 TJA1051 收发器硬件连接。

- **模式**: 内部自测试回环（无需外部 CAN 总线）
- **测试内容**: 标准帧/扩展帧/多比特率/突发发送
- **引脚**: TX=GPIO4, RX=GPIO5

```bash
cd software/esp32/test/twai_loopback
idf.py set-target esp32s3   # 首次
idf.py build
idf.py -p "${PORT:?请先指定 ESP32 串口}" flash monitor
```

### 2. usb_cdc_echo — USB 串口测试

验证 ESP32-S3 USB-OTG CDC ACM 功能。

- **功能**: 回显所有接收到的数据
- **验证**: 用 PC 串口工具连接，输入字符，确认回显
- **引脚**: DP=GPIO20, DM=GPIO19 (固定)

```bash
cd software/esp32/test/usb_cdc_echo
idf.py set-target esp32s3
idf.py build
idf.py -p "${PORT:?请先指定 ESP32 串口}" flash monitor
```

### 3. can_bridge — 综合桥接程序

USB CDC ↔ CAN 桥接，使用[共用 JSON 协议](protocol.md)，具体能力以设备回报为准。

- **任务架构**:
  - `bridge` — USB RX → 协议解析 → 命令处理 → CAN TX
  - `periodic` — 周期 CAN 发送
  - `status_rpt` — 定期状态报告
  - `usb_cdc_rx` — USB 数据接收（组件内部）
  - `can_rx` — CAN 帧接收（组件内部）

```bash
cd software/esp32/can_bridge
idf.py set-target esp32s3
idf.py build
idf.py -p "${PORT:?请先指定 ESP32 串口}" flash monitor
```

## 引脚定义

| 信号 | GPIO | 连接 |
|------|------|------|
| CAN TX | GPIO4 | → TJA1051 TXD |
| CAN RX | GPIO5 | ← TJA1051 RXD |
| CAN STB | GPIO6 | → TJA1051 S (LOW=正常, HIGH=静音) |
| USB DP | GPIO20 | USB OTG (固定) |
| USB DM | GPIO19 | USB OTG (固定) |

## 构建系统

### 测试程序 (test/)

独立 ESP-IDF 项目，单文件 `main.c`，不依赖 `components/`。

最小 `CMakeLists.txt`:
```cmake
cmake_minimum_required(VERSION 3.16)
include($ENV{IDF_PATH}/tools/cmake/project.cmake)
idf_build_set_property(MINIMAL_BUILD ON)
project(项目名)
```

### 桥接程序 (can_bridge/)

使用 `EXTRA_COMPONENT_DIRS` 引用共享组件:
```cmake
set(EXTRA_COMPONENT_DIRS ${CMAKE_CURRENT_LIST_DIR}/../components)
```

### 组件 (components/)

每个组件有标准 ESP-IDF 组件结构:
```
component_name/
├── CMakeLists.txt      # idf_component_register()
├── idf_component.yml   # 外部依赖（如 esp_tinyusb）
├── component_name.c    # 实现
└── include/
    └── component_name.h  # 公共 API
```

## sdkconfig.defaults

| 配置项 | 值 | 说明 |
|--------|-----|------|
| CONFIG_TINYUSB_CDC_ENABLED | y | 启用 USB CDC |
| CONFIG_TINYUSB_DESC_USE_ESPRESSIF_VID | y | 使用 Espressif VID/PID |
| CONFIG_TWAI_ISR_IN_IRAM | y | TWAI ISR 放在 IRAM |

## 调试

- **UART0**: 所有 `ESP_LOGI`/`ESP_LOGW` 输出到 UART0 串口
- **USB CDC**: 桥接程序的命令/数据通道
- **逻辑分析仪**: 可接 CANH/CANL 观察 CAN 总线波形

## 协议

详见 [docs/protocol.md](protocol.md)。设备上电后 CAN 默认停止，需要发送 `{"cmd":"can_start"}` 启动。

## ESP32-S3-Zero 原型接线

[ESP32-S3-Zero](https://www.waveshare.net/shop/ESP32-S3-Zero.htm) 配 TJA1051T 收发器。GPIO4、GPIO5 分别接 TXD、RXD，GPIO6 接 S（低电平正常，高电平静默）。GPIO21 驱动板载 WS2812，原生 USB D+ / D− 使用 GPIO20 / GPIO19。

<img src="images/esp32-s3-zero.jpg" width="260" alt="ESP32-S3-Zero 开发板"> <img src="images/can-transceiver.webp" width="260" alt="CAN 收发器模块">
