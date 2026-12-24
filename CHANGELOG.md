# 更新日志

桌面版、设备固件和硬件各自编号。[下载桌面版](https://github.com/DuRuofu/Open-CanLink/releases) · [后续计划](ROADMAP.md)

## [USB Hardware v2.0](https://github.com/DuRuofu/Open-CanLink/releases/tag/usb-hw-v2.0)

- 公开 [USB V2.0 嘉立创工程、BOM 和 Gerber](hardware/ch32/v2.0/pcb/README.md)，补充制作与装配指南。
- USB V2.0 Rev C 上盖给插拔端子凸筋增加 1.33 mm 净空。已有 Rev C 底座可继续使用，[打印文件](hardware/ch32/v2.0/structure/README.md)已同步更新，修订后的上盖待试装。
- 新增文档链接检查、硬件归档校验与标签自动发布。
- 精简参考工程，整理用户文档、开发指南和第三方声明。

## Desktop v0.9.4

[下载此版本](https://github.com/DuRuofu/Open-CanLink/releases/tag/desktop-v0.9.4)

- 提供 Windows x64、macOS arm64 / x64 和 Linux x64 成品及 SHA256 校验文件。
- 升级前复核串口和 USB 位置，过滤旧串口会话的回调。进入离线回放时清除排队的主动发送和周期续约。
- Windows 调整串口读取方式，录制期间请求系统保持运行。

| 随桌面版提供的应用固件 | 适用硬件 | 主要变化 |
| --- | --- | --- |
| v0.7.0 | USB V2.0 | 适配隔离收发器、板型识别、独立收发灯和 V2 专用升级包 |
| v0.6.3 | USB V1.0 | 改进周期任务撤销和 USB 拥塞处理 |

## 早期开发里程碑

- Desktop 0.9 系列加入 CANopen 对象字典、EDS 导入和单次 SDO 读取。
- Desktop 0.8 系列加入信号波形及离线回放，0.7 系列加入按 ID 聚合的总线分析。
- CH32 V1 固件逐步加入周期任务心跳、只听模式、控制器诊断和接收序号。
