# Open-CanLink

用一块 USB-CAN 模块和桌面上位机，收发经典 CAN 报文、查看信号波形、记录总线数据，或调试 CANopen 节点。

[**下载上位机**](https://github.com/DuRuofu/Open-CanLink/releases/latest) · [快速上手](docs/getting_started.md) · [硬件与外壳](hardware/ch32/README.md) · [上位机手册](docs/pc_upper_computer.md) · [通信协议](docs/protocol.md)

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="attachments/desktop-dark.png">
  <img src="attachments/desktop-light.png" alt="Open-CanLink 桌面版的设备信息、CAN 报文监视和单帧发送界面">
</picture>

*Desktop v0.9.4 的 CAN 收发页，图中为模拟报文。上位机可跟随系统外观，也可单独选择深色或浅色。*

## 下载与运行

在 [GitHub Releases](https://github.com/DuRuofu/Open-CanLink/releases) 的 **Assets** 中按系统和处理器选择文件。成品包含 Python、Qt 和两版 CH32 应用固件，无需另装开发环境。

| 系统 | 下载文件后缀 | 解压后运行 |
| --- | --- | --- |
| Windows x64 | `windows-x64.zip` | `Open-CanLink.exe` |
| macOS · Apple Silicon | `macos-arm64.zip` | `Open-CanLink.app` |
| macOS · Intel | `macos-x64.zip` | `Open-CanLink.app` |
| Linux x64 | `linux-x64.tar.gz` | 在解压目录执行 `./Open-CanLink` |

Linux 包在 Ubuntu 24.04 构建，使用前请确认当前用户有串口访问权限。Windows 和 macOS 成品未使用开发者证书签名，macOS 成品未经 Apple 公证。请从本仓库下载并核对同一版本的 `SHA256SUMS.txt`。

<details>
<summary>从源码启动，或自行构建</summary>

安装 [uv](https://docs.astral.sh/uv/getting-started/installation/)，在仓库根目录执行以下命令。

```sh
cd software/pc
uv run --locked python main.py
```

也可以双击 [macOS 启动脚本](software/pc/Open-CanLink.command) 或 [Windows 启动脚本](software/pc/Open-CanLink.bat)。本地打包和 GitHub Actions 发布流程见[构建说明](software/pc/README.md)。

</details>

## 第一次收发

1. 用 USB 数据线连接模块，刷新设备列表并点击 **连接**。核对硬件和固件版本。连接时上位机会请求停止 CAN，接入正在工作的设备前请确认影响。
2. 在 **CAN 收发** 页选择总线速率。支持经典 CAN 2.0A / 2.0B、标准帧和扩展帧，以及 125、250、500 kbit/s 和 1 Mbit/s。不支持 CAN FD。
3. **监听现有网络**时，支持只听的 CH32 默认选择只听，不发报文或 ACK。确认网络已有应答节点，并检查终端电阻。只听模式不会断开终端。
4. **两板独立互测**时，CANH 接 CANH，CANL 接 CANL，确认参考地和两端终端配置。两端都选正常模式并启动 CAN。在一端发送标准帧 `0x123`、数据 `01 02 03 04`，在另一端核对后交换方向。

更多示例见[接线与排障](docs/getting_started.md)。周期发送带心跳保护，停止发帧不能替代驱动器的安全停机措施。

## 选择硬件

| 型号 | 接口与用途 | 固件与资料 |
| --- | --- | --- |
| **USB V2.0** · CH32V203 | USB-C、隔离 CAN、三位插拔端子、可切换 120 Ω 终端、独立收发灯 | [v0.7.0 升级包](software/pc/firmware/can_bridge_v2.iap) · [原理图](hardware/ch32/v2.0/pcb/) · [外壳与打印](hardware/ch32/v2.0/structure/README.md) |
| **USB V1.0** · CH32V203 | USB 公头、五位端子、固定 120 Ω 终端 | [v0.6.3 升级包](software/pc/firmware/can_bridge.iap) · [原理图与 EDA 工程](hardware/ch32/v1.0/pcb/) · [外壳与打印](hardware/ch32/v1.0/structure/README.md) |
| **Air 原型** · ESP32-S3 | 开发板配外接 CAN 收发器，目前通过 USB 使用。Wi-Fi 和浏览器访问仍在规划中 | [ESP-IDF 固件](software/esp32/) · [接线与烧录](docs/firmware.md) · [产品规划](docs/product_plan.md) |

![USB V2.0 上盖与板卡装配效果图](hardware/ch32/v2.0/structure/preview/preview.png)

*USB V2.0 Rev C 结构渲染。可下载[单色打印件](hardware/ch32/v2.0/structure/print/)、[双色上盖 3MF](hardware/ch32/v2.0/structure/print/two_color/lid_A1mini_02.3mf) 或 [FreeCAD 与 STEP 文件](hardware/ch32/v2.0/structure/cad/)。两版外壳尺寸不同。*

- **空白 CH32 板**用 WCH-Link 首次烧录，按实物选择 [V1 或 V2 工厂镜像](software/ch32/can_bridge/README.md#首次烧录)。默认构建目标是 V1。
- **已经装有 IAP 的板子**连接上位机并识别板型后，打开 **工具 → CH32 固件升级 → 使用内置固件**。升级过程中保持 USB 供电。
- **早期 V1.0 实物**请检查 U2 和 C8 的 5 V 供电。当前归档工程已修正 `5V` 和 `+5V` 网络分离的问题。详见[硬件资料与引脚](hardware/ch32/README.md)。

## 上位机功能

| 任务 | 操作 |
| --- | --- |
| 收发与过滤 | 单帧、快捷指令、接收过滤、周期任务。周期控制需要支持 `periodic_v2` 的 CH32 固件。 |
| [总线分析](docs/pc_upper_computer.md#总线分析) | 按 ID 和帧类型统计，比较字节变化、周期、抖动及估算负载。 |
| [波形与回放](docs/pc_upper_computer.md#波形与离线回放) | 最多四路信号，支持缩放与单位换算。SQLite 离线回放不会向总线发帧。[示例信号配置](software/pc/examples/waveform-demo.json) |
| [连续录制](docs/pc_upper_computer.md#连续录制与恢复) | 写入 SQLite，支持录制文件导出 CSV。暂停显示不影响录制。 |
| [CANopen](docs/pc_upper_computer.md#canopen-对象字典) | 节点监视、对象字典、PDO 解码、SDO 读取与错误诊断。 |

## 开发与验证

[CH32 固件与台架脚本](software/ch32/can_bridge/README.md) · [桌面端构建](software/pc/README.md) · [自动发布](.github/workflows/desktop.yml) · [开发计划](docs/roadmap.md)

两组 V1.0 / V2.0 样板已在独立总线上完成四档速率双向收发、只听、周期任务、录制与回放验证。两次带序号的短测分别核对了 32,000 和 52,000 帧，均按序写盘。电气隔离性能、长期稳定性与真实驱动器兼容性仍需单独验证。[Windows 长时间测试记录](docs/windows_testing.md)保留了此前的丢帧情况。

## 许可与商业使用

- **原创软件和代码**采用 [MIT](LICENSE)，包括上位机、固件代码和建模脚本。第三方依赖与参考代码遵循各自的许可。
- **原创硬件设计资料**采用 [CC BY-NC-SA 4.0](hardware/LICENSE)。在许可覆盖范围内，商业使用须另获授权，分享时须署名，发布改编资料须相同方式共享。详见[许可边界与商业授权入口](hardware/README.md)。
