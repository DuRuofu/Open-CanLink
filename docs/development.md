# 开发指南

[文档首页](README.md) · [协议](protocol.md) · [第三方依赖](../THIRD_PARTY_NOTICES.md)

以下命令分别从仓库根目录开始。离线测试无需板卡，首次安装依赖可能需要联网。

## 桌面端

安装 [uv](https://docs.astral.sh/uv/getting-started/installation/) 和 Python 3.12 或更高版本。

```sh
cd software/pc
uv sync --locked
uv run --locked python -m unittest discover -s tests
uv run --locked python main.py
```

无显示环境可将 `QT_QPA_PLATFORM` 设为 `offscreen` 运行测试。双击启动、构建、固件同步和自动发布见[桌面端构建说明](../software/pc/README.md)。

- [串口管理](../software/pc/core/serial_manager.py)由工作线程处理 I/O，UI 通过信号接收数据。在 [MainWindow](../software/pc/ui/main_window.py) 注册页面并连接发送请求，避免页面直接写串口。
- [协议模块](../software/pc/core/can_protocol.py)负责按行组帧、解析消息和构造命令。修改协议时同步更新设备端、[协议文档](protocol.md)和兼容性测试。根据设备声明的能力开放操作，保留只听和回放期间的发送限制。
- 分析与录制逻辑放在 `core/`，界面放在 `ui/`，离线用例放在 `tests/`。界面改动请同时检查深色和浅色。

## USB · CH32V203

```sh
cd software/ch32/can_bridge
bash dev.sh test
bash dev.sh build v1
bash dev.sh build v2
```

宿主测试只需 Bash 和 C 编译器。构建使用 macOS WCH 工具链和 Python 3，依赖 [WCH SDK](../software/ch32/ref/SRC/)。两个构建命令分别更新桌面端内置的 V1、V2 应用包，不会烧录设备。提交前核对目标板型和固件版本。首次烧录及 USB 恢复见[固件指南](../software/ch32/can_bridge/README.md)。

## Air 原型 · ESP32-S3

激活 ESP-IDF 6.0.1 后，在全新工程目录中执行以下命令。已有配置的工程先核对目标，切换目标会重置构建配置。

```sh
cd software/esp32/can_bridge
idf.py set-target esp32s3
idf.py build
```

[ESP32 指南](esp32.md)列出了 USB CDC 和 TWAI 独立测试。共享组件在 [components](../software/esp32/components/)。中断回调通过队列或任务通知交给应用任务处理。CAN 必须通过收发器连接，不可用 GPIO 直连 CANH、CANL。

## 硬件资料发布

[Hardware 工作流](../.github/workflows/hardware.yml)在 Pull Request 和主分支推送时检查文档链接、BOM 数量与位号、工程与光绘压缩包、外壳文件以及最终 ZIP 的 SHA256。需要 Python 3.10+ 和 Git。新文件先加入 Git，再从仓库根目录运行：

```sh
python3 tools/check_docs.py
python3 tools/package_hardware.py usb-hw-v2.0
```

成品位于 `dist/usb-hw-v2.0/`。在 GitHub Actions 手动运行可下载预览包，不创建公开版本。首次发布使用 `usb-hw-v2.0`，后续修订依次使用 `usb-hw-v2.0.1`、`usb-hw-v2.0.2` 等新标签。将标签推送到已通过检查的提交即可发布。硬件发布保留桌面版的默认下载入口。

桌面版使用独立的 [desktop-vX.Y.Z 发布流程](../software/pc/README.md#github-actions-自动发布)，构建时检查内置固件、可执行文件和许可声明。
