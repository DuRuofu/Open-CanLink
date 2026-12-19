# Open-CanLink 上位机

通过 USB 串口连接 ESP32-S3 或 CH32V203，监视 CAN 帧、发送单帧或周期帧、保存快捷指令、配置过滤器和导出日志。

## 启动与构建

| 平台 | 双击运行源码 | 双击构建 | 可分发成品 |
| --- | --- | --- | --- |
| macOS | [Open-CanLink.command](Open-CanLink.command) | [Build.command](Build.command) | `dist/Open-CanLink.app` |
| Windows | [Open-CanLink.bat](Open-CanLink.bat) | [Build.bat](Build.bat) | `dist/Open-CanLink.exe` |
| Linux x64 | `uv run --locked python main.py` | `uv run --locked python tools/build.py --bundled` | `dist/Open-CanLink` |

构建在对应目标系统上执行，推荐先安装 [uv](https://docs.astral.sh/uv/getting-started/installation/)。脚本优先复用本机 .venv，构建环境缺依赖时由 uv 按 uv.lock 安装。首次安装需要联网。只运行源码也可用 Python 3.12+。请保留源码目录结构，桌面可创建快捷方式。分发时只需复制整个 .app 或单个 .exe，已内置 Python、Qt 和 CH32 升级包。

## 连接与升级

- 选择设备并连接，悬停可看实际串口路径。上位机固定以 115200 打开 USB CDC，CAN 速率单独设置。从设备的 `get_info` 响应读取硬件型号、PCB 版本、固件版本。旧版固件省略的字段会显示“未上报”。PCB 版本是固件声明的适用板号。
- 升级前会复核所选串口的 USB 位置。串口被其他位置的设备占用时，请刷新并重新选择。没有唯一序列号的同型号板卡在同一个 USB 插口互换时，位置检查无法区分它们。
- 连接时会先请求停止 CAN。选择速率和工作模式后点击 **启动 CAN**。支持只听的 CH32 默认选中 **只听**，不会应答，也无法发送。两板互测时双方都选 **正常**。切换前先停止 CAN。未上报只听能力的固件只提供正常模式。
- 周期任务要求 CH32 v0.4.0 及以上上报 periodic_v2。旧固件和 ESP32 的周期操作禁用。出现“状态未知”时请点 **全部停止** 并检查确认。不要用停止发送代替驱动器停机保护。
- **周期发送** 展开周期配置和列表。右上角 **工具** 可刷新设备信息、查询总线状态。
- 启动 CAN 后点击 **录制** 持续写入 SQLite。暂停、清表和切换页面不影响录制。**快照** 仅保存当前表格，完整 CSV 请使用 **工具 → 录制文件导出 CSV**。详见[录制与恢复](../../docs/pc_upper_computer.md#连续录制与恢复)。
- **波形** 页支持[四路实时信号、单位换算及 SQLite 离线回放](../../docs/pc_upper_computer.md#波形与离线回放)。双击总线分析页的数据字节可以快速添加信号。离线回放期间禁用主动发送，包括快捷指令和 SDO。进入回放时会取消队列中待发的帧、周期启动和续约命令，已交给串口线程执行的写入无法撤回。若有周期任务或待确认的周期命令，进入回放时会请求停止 CAN。退出回放不会自动重启任务。
- **总线分析** 页提供[ID 聚合、变化高亮、周期与抖动、接收负载估算和筛选导出](../../docs/pc_upper_computer.md#总线分析)。
- **CANopen** 页提供[对象字典和 SDO 读取](../../docs/pc_upper_computer.md#canopen-对象字典)及[被动分析及离线脚本](../../docs/pc_upper_computer.md#canopen-被动分析)，可导入[示例 PDO 映射](examples/canopen-demo.json)。
- 右上角 **外观** 支持跟随系统、浅色、深色，选择会保存在本机。
- 连接 CH32 串口，等上位机识别板型后打开 **工具 → CH32 固件升级**，核对目标与版本后选择 **使用内置固件**。也可以选择本地 .iap。升级期间保持供电，完成后重新连接即可。已安装对应引导程序的 CH32V203C8 V1.0 和 V2.0 均支持此流程。ESP32 使用独立的固件下载方式。
- 升级失败可重新选择同一 USB 设备和完整包进行恢复。首次安装和恢复说明见 [CH32 开发指南](../ch32/can_bridge/README.md)。

## 维护固件和发版

CH32 版本定义在 [version.h](../ch32/can_bridge/User/version.h)。在固件目录执行 `./dev.sh build v1` 或 `./dev.sh build v2`，分别校验并同步 [V1 升级包](firmware/can_bridge.iap) 或 [V2 升级包](firmware/can_bridge_v2.iap)。省略板型时默认构建 V1。两份升级包都与上位机源码一同纳入版本控制，Windows 构建机就不需要配置 WCH。不会打入引导程序或整片镜像。

Windows 默认使用已同步的包，避免误用 obj 中的旧文件。Mac 上检测到默认 WCH 工具链或设置了 WCH_ROOT 时，双击构建会先重新编译 V1，否则优先使用本机 CH32 obj 下的 V1 升级包，找不到时使用已同步的包。发布 V2 新固件时先执行上面的 V2 构建命令，再用 `--bundled` 打包。在本目录执行以下命令。

```sh
uv run python tools/sync_firmware.py               # 同步本机 CH32 构建结果
uv run python tools/build.py --rebuild            # macOS 从 CH32 源码开始构建
uv run python tools/build.py --bundled            # 使用已同步的包
uv run python tools/build.py --firmware file.iap  # 同步指定包并构建
uv run python -m unittest discover -s tests       # 离线测试
```

构建会检查型号、PCB 版本、入口、长度与 CRC32，随后运行成品的 `--check-firmware` 自检。升级时还会检查设备标识和重启后回报的版本。CRC32 不提供来源认证，请只用可信固件。脚本没有配置开发者签名或公证。

## GitHub Actions 自动发布

[Desktop 工作流](../../.github/workflows/desktop.yml) 使用 Python 3.12 和 `uv.lock`，在 Windows x64、macOS arm64 / x64、Linux x64 上分别运行桌面端离线测试。另在 Ubuntu 上运行 CH32 宿主测试。云端打包使用仓库内已验证的两份 IAP，不需要连接硬件或安装 WCH 工具链。

- 与桌面、CH32 或流水线相关的主分支推送和 Pull Request 自动测试。
- 在 **Actions → Desktop → Run workflow** 手动运行会额外构建原生应用，成品保存在该次运行的 Artifacts 中 7 天。手动运行不会创建 Release。
- 正式发布前，更新 `pyproject.toml` 里的桌面版本，运行 `uv lock`，核对两份内置固件并提交。推送匹配的 `desktop-vX.Y.Z` 标签后，工作流会验证标签与版本一致，所有平台测试、构建和成品自检通过后，发布四份压缩包与 `SHA256SUMS.txt`。标签使用桌面版本，独立于 PCB 和固件。

在已通过测试的提交上，从本目录执行以下命令。仅在准备发布新版本时推送标签。

```sh
version=$(uv run --locked python -c 'from core.version import APP_VERSION; print(APP_VERSION)')
git tag -a "desktop-v$version" -m "Open-CanLink Desktop v$version"
git push origin "refs/tags/desktop-v$version"
```

Windows 包解压后运行 EXE，macOS 解压后保留整个应用包。Linux x64 在 Ubuntu 24.04 构建，使用 `tar -xzf` 解压以保留执行权限，桌面环境需提供 Qt 所需的系统图形库。平台构建通过不代表各平台均已完成实物台架验证。
