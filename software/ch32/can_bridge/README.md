# CH32V203C8 USB-CAN 固件

适用于 [CH32 V1.0](../../../hardware/ch32/v1.0/) 和 [V2.0](../../../hardware/ch32/v2.0/)。应用版本见 [User/version.h](User/version.h)，引导程序见 [boot/boot.c](boot/boot.c)。使用已烧录的设备请先看[快速上手](../../../docs/getting_started.md)。

## 编译与测试

在 macOS 上安装 WCH MRS 工具链、宿主 C 编译器和 Python 3。脚本优先使用 `WCH_ROOT` 或 `~/tools/WCH/MRS_Toolchain_MAC_V240`，也会检查本机 MounRiver Studio 3 的安装目录。从仓库根目录执行以下命令。

```sh
cd software/ch32/can_bridge
./dev.sh test
./dev.sh build v1
./dev.sh build v2
```

`test` 在本机运行协议和周期任务测试，无需连接模块。构建时自动同步对应板型的升级包至上位机，不写入设备。省略板型时默认 V1。首次烧录前必须确认实物板型，Link 直接覆盖引导程序，无法依靠 USB 升级包的板型检查。

| PCB | 构建目录 | 首次烧录 | 上位机升级包 |
| --- | --- | --- | --- |
| V1.0 | `obj/` | `./dev.sh flash v1` | [can_bridge.iap](../../pc/firmware/can_bridge.iap) |
| V2.0 | `obj/v2/` | `./dev.sh flash v2` | [can_bridge_v2.iap](../../pc/firmware/can_bridge_v2.iap) |

| 文件 | 用途 |
| --- | --- |
| `boot.bin` | 引导程序，Flash 前 16 KiB |
| `can_bridge.bin` | 应用程序，偏移 0x4000，最大 44 KiB |
| `can_bridge.iap` | 带 OCL1（V1）或 OCL2（V2）头、长度和 CRC32 的 USB 升级包 |
| `factory.bin` | 引导程序、应用和末尾 4 KiB 区域中的校验记录，供调试器首次烧录 |

## 首次烧录

空白板或引导程序损坏时使用 WCH-Link。确认目标是 CH32V203C8、供电与调试接线正确，断开其他调试目标。在本目录执行 `./dev.sh probe` 确认识别，再按上表执行对应板型的烧录命令。后者会重新构建、擦写工厂镜像、校验并复位，覆盖现有固件。已安装引导程序的板子日常使用 USB 升级即可。

## USB 升级

1. 停止 CAN 并确认目标端口。上位机 **工具 → CH32 固件升级** 连接并识别板型后可使用内置包或本地 `.iap`。升级期间保持供电，等待设备重启和版本核验。
2. 如使用命令行，先关闭占用该端口的上位机。在 `software/pc` 下执行 `uv run python -m core.ch32_iap firmware/can_bridge.iap --port /dev/cu.usbmodem114101`，V2 使用 `firmware/can_bridge_v2.iap`，端口替换为真实路径。
3. 如果应用无效，设备会保留在 IAP。仅 V1 可按住 PB4 按键复位，进入引导程序后松开，再从头发送完整升级包。无法枚举时先检查 USB、供电与引导程序。

应用收到 `enter_iap` 后重启。引导程序以 `ocl-v203-iap` 应答设备查询。客户端按偏移传输最多 512 字节的数据块，首块包含包头，每块校验 CRC32。收到 `OK` 继续，全部传完发送 `commit`。设备校验整包、写入有效记录并返回 `DONE`，重启后客户端核对版本。CRC32 只校验完整性，请使用可信来源的包。

## V2.0 单板验收

只连接一块 CH32 V2，退出占用串口的应用，无需 CAN 接线。运行 `../../pc/.venv/bin/python bench_board.py`，检查外部时钟、版本分压、5 次串口连接、100 次状态查询、连接白闪与红绿蓝自检的 GPIO 回读。脚本不启动 CAN。实物应在红色阶段亮 TX、绿色阶段亮 RX，结束后蓝色常亮，TX 和 RX 熄灭。MODE 两档可通过 `get_info` 查询，拨动不会切换 CAN 状态。

2026-12-18 样板使用 WCH-LinkE 烧录 v0.7.0 并校验通过。首次未枚举，重插板载 USB 后完成同版本 USB IAP、自动重连和单板验收，版本 ADC 为 2057，MODE 从 0 切到 1。未验证实际光效、独立供电冷启动及 CAN 总线功能。

## 台架回归

以下命令均在 `software/ch32/can_bridge` 目录执行，使用[上位机的 Python 环境](../../pc/README.md)。端口名仅作示例。涉及发送的测试只适用于独立互连的两块板。

## v0.4.0 双 CH32 回归

仅在两块已升级的 CH32 互连且与其他节点隔离时执行。关闭占用串口的上位机。用实际串口替换下列参数。脚本会切换速率、清空过滤器、发送测试帧，正常结束时两侧均设置为 500 kbit/s 并停止 CAN。交换参数再运行可让另一侧执行 60 秒全停观察。

```sh
./dev.sh test
../../pc/.venv/bin/python bench_dual.py /dev/cu.usbmodem114101 /dev/cu.usbmodem114301
```

心跳测试持续查询状态以验证查询不会续期。读数是主机收到心跳确认至收到最后一帧的时间，包含 USB 和操作系统调度误差。脚本的时间窗口仅用于台架回归。详细约定见[协议](../../../docs/protocol.md)。

## v0.5.1 只听模式与错误诊断

停止后选择速率，再发 `can_listen` 进入只听或 `can_start` 进入正常模式。只听常亮青色，正常常亮绿色，停止蓝色，收发有白色脉冲。切换模式先停再启动。启动时重新初始化 CAN 控制器，恢复速率和过滤器，并核对 BTIMR 模式位、预分频和 PA2 电平。只听时控制器 Silent 与 TJA1051 S 高电平同时生效。板载 120 Ω 终端仍然存在。

仅在两块支持只听的 CH32 模块隔离互连时执行下列测试。脚本会有意制造 ACK 错误，禁止用于在役总线。先验证正常收发，再验证只听接收、拒绝发送、对端缺 ACK 及恢复正常模式，双向互换后停 CAN。无其他应答节点时，正常端可能反复重发同一帧，不能按监听帧数推算上位机发送次数。

```sh
../../pc/.venv/bin/python bench_listen.py /dev/cu.usbmodem114101 /dev/cu.usbmodem114301
```

## v0.6.1 采集回归

CAN1 所有接收过滤器分配至 FIFO1。RX1 独立中断最多一次取三帧，按设备时间和序号写入 128 帧队列。主循环读队列并通过 USB CDC 上传。RX0 向量仍供 USB 使用。TIM2 的 100 微秒中断和 1 MHz 计数器组合提供设备时间，时间戳取在读取硬件 FIFO 时。

只在隔离的两块 CH32 上运行，先退出占用串口的应用。第一个端口发送，第二个端口接收。测试会清空过滤器或修改速率，完成后停 CAN。临时 SQLite 和 CSV 在测试完成时清理。首个脚本覆盖真实 Qt 控件和 CSV，第二个脚本按载荷编号验证写盘顺序。均为短测。

```sh
PYTHONPATH=../../pc ../../pc/.venv/bin/python bench_capture.py /dev/cu.usbmodem114101 /dev/cu.usbmodem114301
PYTHONPATH=../../pc ../../pc/.venv/bin/python bench_numbered.py /dev/cu.usbmodem114101 /dev/cu.usbmodem114301
```

## CANopen 双板模拟

仅在两块独立互连的 CH32 v0.6.1 及以上版本上运行，禁止连接真实驱动器或其他总线节点。脚本会清空过滤器、使用 500 kbit/s 正常模式并由第一块板模拟两个节点以及 SDO 客户端，第二块板提供 ACK 并通过真实 Qt 接收链路分析。运行结束双方停 CAN。第二阶段从上位机读取模拟节点的 0x1018:01，验证其他节点响应、Abort、超时及只听禁发。

```sh
PYTHONPATH=../../pc ../../pc/.venv/bin/python bench_canopen.py /dev/cu.usbmodem114101 /dev/cu.usbmodem114301
```

## 上位机 v0.8.0 波形回归

仅对独立互连的两块 CH32 v0.6.1 及以上版本执行。脚本会清空过滤并启用 500 kbit/s 正常模式。第一块发出 300 帧模拟信号，第二块通过实际 Qt 界面解码、冻结、恢复并记录到临时 SQLite 文件。回放后核对各路时间、数值和顺序，检查对端未收到回放报文，退出时停止 CAN。bench_capture.py 另覆盖四路曲线与高频录制。

```sh
PYTHONPATH=../../pc ../../pc/.venv/bin/python bench_waveform.py /dev/cu.usbmodem114101 /dev/cu.usbmodem114301
```

## v0.6.2 连接闪灯验证

待 CAN 停止后，在本目录运行以下命令。脚本两次打开同一端口，检查首次识别时 PA7 输出白色、恢复蓝色、刷新信息不重复闪灯。端口名按实物替换。电气回读不检测灯珠本身。

```sh
PYTHONPATH=. ../../pc/.venv/bin/python tests/connection_led.py /dev/cu.usbmodem114101
```

## v0.6.3 稳定性回归

以下命令仅用于隔离互连的两块 CH32，需关闭占用串口的应用。脚本清空过滤器并改变速率。稳定性测试交替打开两块板共 100 次，测量 1、5、10 ms 周期，拉低 DTR 并有意暂停读取 12 秒。此阶段可能丢帧，需确认恢复后能收到停止应答。采集脚本可指定每个速率的秒数，默认每档 4 秒。长测会生成临时 SQLite 和 CSV，请预留充足磁盘空间。

```sh
PYTHONPATH=../../pc ../../pc/.venv/bin/python bench_stability.py /dev/cu.usbmodem114101 /dev/cu.usbmodem114301
PYTHONPATH=../../pc ../../pc/.venv/bin/python bench_capture.py /dev/cu.usbmodem114101 /dev/cu.usbmodem114301 --seconds 7200 --rate 500000
```

v0.6.3 同时给引导程序的分包解码增加长度检查。USB IAP 只替换应用，已有板上的引导程序保持原样。首次烧录工厂镜像才会包含该检查。
