# Open-CanLink 上位机

通过 USB 串口连接 ESP32-S3 或 CH32V203，监视 CAN 帧、发送单帧或周期帧、保存快捷指令、配置过滤器和导出日志。

## 启动与构建

| 平台 | 双击运行源码 | 双击构建 | 可分发成品 |
| --- | --- | --- | --- |
| macOS | [Open-CanLink.command](Open-CanLink.command) | [Build.command](Build.command) | `dist/Open-CanLink.app` |
| Windows | [Open-CanLink.bat](Open-CanLink.bat) | [Build.bat](Build.bat) | `dist/Open-CanLink.exe` |

构建在对应目标系统上执行，推荐先安装 [uv](https://docs.astral.sh/uv/getting-started/installation/)。脚本优先复用本机 .venv，构建环境缺依赖时由 uv 按 uv.lock 安装。首次安装需要联网。只运行源码也可用 Python 3.12+。请保留源码目录结构，桌面可创建快捷方式。分发时只需复制整个 .app 或单个 .exe，已内置 Python、Qt 和 CH32 升级包。

## 连接与升级

- 选择串口并连接，从设备的 `get_info` 响应读取硬件型号、PCB 版本、固件版本。旧版固件省略的字段会显示“未上报”。PCB 版本是固件声明的适用板号。
- 连接时会先请求停止 CAN。选好速率后点击 **启动 CAN**，等待确认后才能发送。当前为正常模式，会应答总线。修改速率前先停止 CAN。
- 周期任务要求 CH32 v0.4.0 上报 periodic_v2。旧固件和 ESP32 的周期操作禁用。出现“状态未知”时请点 **全部停止** 并检查确认。不要用停止发送代替驱动器停机保护。
- **周期发送** 展开周期配置和列表。右上角 **工具** 可刷新设备信息、查询总线状态。
- 右上角 **外观** 支持跟随系统、浅色、深色，选择会保存在本机。
- 选择 CH32 串口，打开 **工具 → CH32 固件升级**，核对目标与版本后选择 **使用内置固件**。也可以选择本地 .iap。升级期间保持供电，完成后重新连接即可。只有已装 IAP 的 CH32V203C8 V1.0 支持此流程。ESP32 使用独立的固件下载方式。
- 升级失败可重新选择同一 USB 设备和完整包进行恢复。首次安装和恢复说明见 [CH32 开发指南](../ch32/can_bridge/README.md)。

## 维护固件和发版

CH32 版本定义在 [version.h](../ch32/can_bridge/User/version.h)。每次 `dev.sh build` 会校验并同步应用升级包至 [firmware/can_bridge.iap](firmware/can_bridge.iap)。将它与上位机源码一同纳入版本控制，Windows 构建机就不需要配置 WCH。不会打入引导程序或整片镜像。

Mac 上检测到默认 WCH 工具链或设置了 WCH_ROOT 时，双击构建会先重新编译 CH32。其他情况默认优先使用本机 CH32 obj 下的升级包，找不到时使用已同步的包。发布时可显式指定来源。在本目录执行以下命令。

```sh
uv run python tools/sync_firmware.py               # 同步本机 CH32 构建结果
uv run python tools/build.py --rebuild            # macOS 从 CH32 源码开始构建
uv run python tools/build.py --bundled            # 使用已同步的包
uv run python tools/build.py --firmware file.iap  # 同步指定包并构建
uv run python -m unittest discover -s tests       # 离线测试
```

构建会检查型号、PCB 版本、入口、长度与 CRC32，随后运行成品的 `--check-firmware` 自检。升级时还会检查设备标识和重启后回报的版本。CRC32 不提供来源认证，请只用可信固件。脚本没有配置开发者签名或公证。

## v0.4.0 双 CH32 回归

仅在两块已升级的 CH32 互连且与其他节点隔离时执行。关闭占用串口的上位机。用实际串口替换下列参数。脚本会切换速率、清空过滤器、发送测试帧，正常结束时两侧均设置为 500 kbit/s 并停止 CAN。交换参数再运行可让另一侧执行 60 秒全停观察。

```sh
./dev.sh test
../../pc/.venv/bin/python bench_dual.py /dev/cu.usbmodem114101 /dev/cu.usbmodem114301
```

心跳测试持续查询状态以验证查询不会续期。读数是主机收到心跳确认至收到最后一帧的时间，包含 USB 和操作系统调度误差。脚本的时间窗口仅用于台架回归。详细约定见[协议](../../../docs/protocol.md)。

## v0.5.1 只听模式与错误诊断

停止后选择速率，再发 `can_listen` 进入只听或 `can_start` 进入正常模式。只听常亮青色，正常常亮绿色，停止蓝色，收发有白色脉冲。切换模式先停再启动。启动时重新初始化 CAN 控制器，恢复速率和过滤器，并核对 BTIMR 模式位、预分频和 PA2 电平。只听时控制器 Silent 与 TJA1051 S 高电平同时生效。板载 120 Ω 终端仍然存在。

仅在两块 v0.5.1 模块隔离互连时执行下列测试。脚本会有意制造 ACK 错误，禁止用于在役总线。先验证正常收发，再验证只听接收、拒绝发送、对端缺 ACK 及恢复正常模式，双向互换后停 CAN。无其他应答节点时，正常端可能反复重发同一帧，不能按监听帧数推算上位机发送次数。

```sh
../../pc/.venv/bin/python bench_listen.py /dev/cu.usbmodem114101 /dev/cu.usbmodem114301
```

## v0.6.1 采集回归

CAN1 所有接收过滤器分配至 FIFO1。RX1 独立中断最多一次取三帧，按设备时间和序号写入 128 帧队列。主循环读队列并通过 USB CDC 上传。RX0 向量仍供 USB 使用。TIM2 的 100 微秒中断和 1 MHz 计数器组合提供设备时间，时间戳取在读取硬件 FIFO 时。APP 二进制 31,556 字节，构建报告 data 752 字节，bss 11,104 字节。

只在隔离的两块 CH32 上运行，先退出占用串口的应用。第一个端口发送，第二个端口接收。测试会清空过滤器或修改速率，完成后停 CAN。临时 SQLite 和 CSV 在测试完成时清理。首个脚本覆盖真实 Qt 控件和 CSV，第二个脚本按载荷编号验证写盘顺序。均为短测。

```sh
PYTHONPATH=../../pc ../../pc/.venv/bin/python bench_capture.py /dev/cu.usbmodem114101 /dev/cu.usbmodem114301
PYTHONPATH=../../pc ../../pc/.venv/bin/python bench_numbered.py /dev/cu.usbmodem114101 /dev/cu.usbmodem114301
```

## CANopen 双板模拟

仅在两块独立互连的 CH32 v0.6.1 上运行，禁止连接真实驱动器或其他总线节点。脚本会清空过滤器、使用 500 kbit/s 正常模式并由第一块板模拟两个节点以及 SDO 客户端，第二块板提供 ACK 并通过真实 Qt 接收链路分析。运行结束双方停 CAN。第二阶段从上位机读取模拟节点的 0x1018:01，验证其他节点响应、Abort、超时及只听禁发。

```sh
PYTHONPATH=../../pc ../../pc/.venv/bin/python bench_canopen.py /dev/cu.usbmodem114101 /dev/cu.usbmodem114301
```

## 上位机 v0.8.0 波形回归

仅对独立互连的两块 CH32 v0.6.1 执行。脚本会清空过滤并启用 500 kbit/s 正常模式。第一块发出 300 帧模拟信号，第二块通过实际 Qt 界面解码、冻结、恢复并记录到临时 SQLite 文件。回放后核对各路时间、数值和顺序，检查对端未收到回放报文，退出时停止 CAN。bench_capture.py 另覆盖四路曲线与高频录制。

```sh
PYTHONPATH=../../pc ../../pc/.venv/bin/python bench_waveform.py /dev/cu.usbmodem114101 /dev/cu.usbmodem114301
```

## v0.6.2 连接闪灯验证

待 CAN 停止后，在本目录运行以下命令。脚本两次打开同一端口，检查首次识别时 PA7 输出白色、恢复蓝色、刷新信息不重复闪灯。端口名按实物替换。电气回读不检测灯珠本身。

```sh
PYTHONPATH=. ../../pc/.venv/bin/python tests/connection_led.py /dev/cu.usbmodem114101
```
