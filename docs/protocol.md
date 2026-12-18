# open-can-link 通信协议

ESP32-S3 和 CH32V203 通过 USB CDC 使用换行分隔的 JSON。扩展能力取决于设备返回的 `get_info`。

---

## 协议概述

- 格式：JSON，每条命令/响应为一行（换行符分隔）
- 编码：UTF-8
- 方向：
  - Host → Device：发送命令（`cmd`）
  - Device → Host：推送数据（`type`）+ 命令响应

---

## Host → Device 命令

### CH32 USB 固件升级

安装 IAP 的 CH32V203C8 应用支持 `{"cmd":"enter_iap"}`。收到成功响应后设备重启并重新枚举，CAN 通信停止。后续使用 [USB 升级协议](../software/ch32/can_bridge/README.md#usb-升级)。ESP32 固件不使用此命令。

### 发送 CAN 报文

```json
{
  "cmd": "send",
  "id": 291,
  "ext": false,
  "data": [1, 2, 3, 4]
}
```

| 字段 | 类型 | 说明 |
|------|------|------|
| cmd | string | 固定为 `"send"` |
| id | int | CAN ID（标准帧 0~2047，扩展帧 0~536870911） |
| ext | bool | `false` 为标准帧（11位），`true` 为扩展帧（29位） |
| data | int[0..8] | 数据字节（0~8 字节，每个 0~255） |

### 周期发送 CAN 报文

```json
{
  "cmd": "periodic_start",
  "rid": 41,
  "id": 512,
  "ext": false,
  "data": [1, 0, 0, 0, 0, 0, 0, 0],
  "period_ms": 20
}
```

| 字段 | 类型 | 说明 |
|------|------|------|
| cmd | string | `"periodic_start"` 或 `"periodic_stop"` |
| id | int | CAN ID |
| ext | bool | 是否扩展帧 |
| data | int[0..8] | 数据字节 |
| period_ms | int | 周期（毫秒），仅 `periodic_start` 需要 |

### 停止周期发送

```json
{
  "cmd": "periodic_stop",
  "rid": 42,
  "ext": false,
  "id": 512
}
```

### CH32 v0.4.0 周期任务控制

仅当 `get_info` 返回 `"periodic_v2":true` 时启用。每次请求使用新的正整数 `rid`（1 至 4294967295），心跳重复最近一次成功启动的 rid。最多四个任务，按 (id, ext) 区分。相同键重新启动会更新原槽，全部任务共用一个心跳。启动必须带 rid，设备接受后立即开始计时。旧版纯 ID 停止请求仅在无歧义时可用，重复停止有效。旧客户端需升级才能启动周期任务。

每行单独发送，以下示例接在启动 41 后。实际运行时需持续发送心跳。

```jsonl
{"cmd":"heartbeat","rid":41}
{"cmd":"get_periodic","rid":43}
{"cmd":"periodic_stop_all","rid":44}
```

响应中的 tasks 是处理时的活动键列表，第二项 0 表示标准帧，1 表示扩展帧。命令拒绝时检查 status 和 message，确认超时应停止续期、查询状态并根据需要全停。全停保持 CAN 运行，can_stop 还会停止控制器。

```json
{"type":"response","cmd":"get_periodic","rid":43,"status":"ok","message":"","tasks":[[512,0]]}
```

上位机在确认后约 50 ms 发送下一次心跳。固件从成功启动或有效心跳起 200 ms 到期，普通查询不续期。USB 复位、挂起、DTR 下降沿（v0.6.3 起）、检测到 bus-off、周期发送失败或进入 IAP 也会撤销周期任务。心跳不能恢复已清除的任务。此保护仅覆盖周期调度，不能撤回已发出的帧，不能保证电机停机。

### 设置 CAN 波特率

```json
{
  "cmd": "set_bitrate",
  "bitrate": 500000
}
```

| 字段 | 类型 | 说明 |
|------|------|------|
| bitrate | int | 支持：125000, 250000, 500000, 1000000 |

### 设置 CAN ID 过滤

```json
{
  "cmd": "set_filter",
  "filter": [
    {"id": 256, "mask": 2032, "ext": false}
  ]
}
```

CH32 v0.6.3 起，若设备信息包含 `"filter_rid":true`，客户端可在 `set_filter` 中附带非零 32 位请求编号。设备按原值返回，客户端仅使用当前请求的确认。省略编号仍兼容旧版请求。示例请求及响应如下。

```jsonl
{"cmd":"set_filter","filter":[],"rid":72}
{"type":"response","cmd":"set_filter","rid":72,"status":"ok","message":""}
```

CH32 支持最多四条规则。传空数组恢复全接收。停止时更新的是下次启动配置，运行时立即写入过滤器。

### 打开 / 关闭 CAN 接口

每行一条命令，先停止，选择速率，再选择一种启动命令。此例为 CH32 v0.5.1 的只听流程。需要发送或应答时用 `can_start` 替换 `can_listen`。

```jsonl
{"cmd":"can_stop"}
{"cmd":"set_bitrate","bitrate":500000}
{"cmd":"can_listen"}
{"cmd":"get_status"}
```

仅在 `get_info` 返回 `"listen_only":true` 时可请求只听。启动后核对状态 `listen_only` 或 `running`，不匹配则停止。禁止直接在运行中切换模式或速率。只听使用 CAN Silent 和收发器 S 高电平，不发送 ACK。板载 120 Ω 终端仍接入总线。

---

## Device → Host 推送

### 接收 CAN 报文

```json
{
  "type": "rx",
  "id": 291,
  "ext": false,
  "dlc": 4,
  "data": [1, 2, 3, 4],
  "timestamp_ms": 123456
}
```

| 字段 | 类型 | 说明 |
|------|------|------|
| type | string | 固定为 `"rx"` |
| id | int | CAN ID |
| ext | bool | 是否扩展帧 |
| dlc | int | 数据长度码（0~8） |
| data | int[] | 数据字节 |
| timestamp_ms | int | 毫秒时间戳（设备上电后） |

### 总线状态

```json
{
  "type": "status",
  "state": "running",
  "tx_errors": 0,
  "rx_errors": 0,
  "lec": 0,
  "bus_off": false
}
```

| 字段 | 类型 | 说明 |
|------|------|------|
| state | string | `"stopped"` / `"running"` / `"listen_only"` / `"bus_off"` |
| lec | int | 最近一次 CAN 错误码（CH32 v0.5.1） |
| tx_errors | int | 发送错误计数 |
| rx_errors | int | 接收错误计数 |
| bus_off | bool | 是否进入总线关闭状态 |

---

## 命令响应

所有命令都会返回响应：

```json
{
  "type": "response",
  "cmd": "send",
  "status": "ok",
  "message": ""
}
```

```json
{
  "type": "response",
  "cmd": "send",
  "status": "error",
  "message": "tx_timeout",
  "lec": 3,
  "tx_errors": 128,
  "rx_errors": 0
}
```

| 字段 | 类型 | 说明 |
|------|------|------|
| type | string | 固定为 `"response"` |
| cmd | string | 原始命令名 |
| status | string | `"ok"` 或 `"error"` |
| message | string | 错误时包含描述信息 |

---

CH32 v0.5.1 的发送失败原因有 `stopped`、`listen_only`、`invalid_frame`、`bus_off`、`no_mailbox`、`revoked` 和 `tx_timeout`。无法解析的命令或参数返回通用错误。状态和驱动发送失败回包包含 TEC、REC 及 LEC 快照。LEC 0–7 依次为无错误、填充、格式、ACK、隐性位、显性位、CRC 和软件置位。LEC 为最近错误，可能随重试变化，不能单独用它判断接线故障。启动时重新初始化控制器，错误计数也会重置。

## 完整命令列表

| 命令 | 说明 |
|------|------|
| `can_start` | 正常模式启动 CAN 接口 |
| `can_listen` | CH32 只听模式启动 |
| `can_stop` | 停止 CAN 接口 |
| `set_bitrate` | 设置波特率 |
| `set_filter` | 设置 ID 过滤 |
| `send` | 发送单帧 CAN 报文 |
| `periodic_start` | 开始周期发送 |
| `periodic_stop` | 停止指定周期任务 |
| `periodic_stop_all` | CH32 v2 全停周期任务 |
| `get_periodic` | CH32 v2 查询活动键 |
| `heartbeat` | CH32 v2 周期任务续期 |
| `get_status` | 查询总线状态 |
| `get_info` | 查询设备信息 |

---

## 设备信息响应

`hw` 为硬件型号，`version` 为设备固件版本。CH32 应用从 0.3.1 开始提供 `hw_version`，表示固件针对的 PCB 版本。可选的 `clock` 表示启动时实际使用的时钟源。旧固件缺少的字段由上位机显示为“未上报”。

```json
{
  "type": "info",
  "firmware": "open-can-link",
  "version": "0.3.1",
  "hw": "CH32V203+TJA1051T",
  "hw_version": "1.0",
  "clock": "HSI"
}
```

---

## 为什么用 JSON，而不是二进制协议

**零工具依赖。** 任何串口终端都能直接和设备交互，不需要专用上位机。对于一个替代封闭厂商模块的工具，开放的第一步就是不写代码也能上手。

**协议自描述。** 对比同一条 CAN 帧：

```
JSON:   {"type":"rx","id":291,"ext":false,"dlc":3,"data":[1,2,3],"timestamp_ms":12345}
Binary: 02 00 00 01 23 00 03 01 02 03 00 00 30 39
```

JSON 盯着看就能理解，二进制需要翻协议文档对着字节偏移量数。

**向前兼容。** 加新字段不破坏旧解析器，无需协议版本号协商。

**性能够用。** 日常调试场景（115200bps 下约 115 帧/秒）完全覆盖。高负载 CAN 总线下瓶颈是 USB CDC 波特率而非 JSON 开销。如需 3000+ 帧/秒持续记录，建议提高波特率或考虑专业 CAN 分析仪。

**权衡。** JSON 每帧约 100 字节 vs 二进制约 14 字节。这是一个调试工具，优先级是「先让人理解，再让机器优化」。

## CH32 v0.6.1 接收时间与统计

get_info 的 rx_stats 为 true 表示支持接收统计。RX 保留 timestamp_ms，增加 timestamp_us、seq、rtr。微秒时间来自 CAN1 RX1 中断读取 FIFO 时的 TIM2 计数，包含中断延迟，未校准绝对误差。由 32 位毫秒和毫秒内计数拼成，约 49.7 天回绕。远程帧保留 DLC，data 为空。

每个有效接收帧入软件队列前分配一个 32 位 seq，按模 2³² 递增。get_status 附加自本次开机以来的计数，重启后重新计算基准。

| 字段 | 含义 |
|---|---|
| rx_seq | 最近一次分配的序号，包含尚未上传的帧 |
| fifo_overruns | 硬件 FIFO 溢出标志观测次数，无法反推精确丢帧数 |
| rx_drops / rx_peak | 128 帧软件队列溢出或停止时清除的帧数 / 历史峰值 |
| usb_failures | v0.6.3 起统计 USB 发送队列拒绝或会话结束时清除的消息，含控制响应。旧版统计等待超时 |
| invalid_dlc | DLC 超过 8 的丢弃次数 |
| command_overflows | USB 命令环溢出次数。丢弃受损行并撤销周期任务，按换行恢复解析 |

序号缺口只反映编号之后的缺失，不能覆盖硬件 FIFO 之前的损失。主机应同时比对独立发送端载荷序号、硬件统计与落盘行数。

## CH32 v0.6.2 连接指示

USB 复位或 CDC DTR 从低变高后，首次有效的 `get_info` 触发一次约 300 ms 的 WS2812 白色脉冲。同一会话再次查询不重复触发。仅插入 USB 或打开端口而未查询不会触发连接脉冲。上电 RGB 测试仍保留，连接会提前结束上电测试。总线关闭故障红灯优先。灯效由主循环定时更新，不阻塞收发。

## CH32 v0.6.3 会话与拥塞

- USB 复位、挂起、DTR 下降沿和命令环溢出会撤销周期授权，丢弃边界前的命令及未完成的解析行。只有心跳超时时，普通单次发送仍可继续。进入发送邮箱前和等待完成期间会检查会话是否失效。已经上总线的帧无法撤回。
- 应用的 USB IN 按 64 字节分包，端点忙时保留当前行，后续循环继续发送。队列最多四行，接收上报最多占一行，其余位置保留给响应。队列满时响应可能丢失，未收到确认不能据此判断命令是否执行。主机长时间不读时，128 帧 CAN 接收队列仍会满，请同时检查 rx_drops 和序号。
- 上位机 v0.9.2 默认队列上限 32 条，周期全停有额外保留位置。普通请求等待写出超过 100 ms 会被丢弃并记录错误。can_stop 清空尚未写出的队列。断开时等待停止确认最多 850 ms，未确认时保留警告并取消排队的升级。

## CH32 PCB V2.0（固件 v0.7.0）

`get_info` 返回 `hw="CH32V203+CA-IF1051HS"`。启动时 PA4 采样 16 次取平均值，`board_adc` 在 1843～2253 时返回 `hw_version="2.0"`，否则返回 `"unknown"` 并拒绝启动 CAN 和只听模式。采样超时返回 -1。`mode_sw` 是 PB7 消抖后的 0 或 1，仅上报开关位置。

`get_led` 中 `pa8_grb` 为 TIM1 驱动 WS2812 时的引脚回读。`tx_led`、`rx_led` 分别表示 PB12、PB13 是否处于点亮电平，`standby` 为 PA2 电平。LED 数据回读无法判断实际发光或隔离侧供电。

V2 引导程序报告 `firmware="ocl-v203-iap"`、`version="2"`、`hw_version="2.0"`，只接受 OCL2。V1 使用 OCL1。升级客户端在进入引导程序前及重连后分别检查板型。
