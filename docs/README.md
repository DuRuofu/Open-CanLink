# Open-CanLink 文档

[返回首页](../README.md) · [下载桌面版](https://github.com/DuRuofu/Open-CanLink/releases/latest)

## 使用设备

| 我想做什么 | 从这里开始 |
| --- | --- |
| 第一次连接、监听总线、两板互测 | [快速上手与故障排查](getting_started.md) |
| 配置过滤、周期发送或录制 | [上位机使用指南](pc_upper_computer.md) |
| 查看信号变化、分析已有记录 | [波形与离线回放](pc_upper_computer.md#波形与离线回放) · [示例配置](../software/pc/examples/waveform-demo.json) |
| 调试 CANopen 节点 | [对象字典与 SDO](pc_upper_computer.md#canopen-对象字典) |
| 给 CH32 烧录或升级 | [空白板首次烧录](../software/ch32/can_bridge/README.md#首次烧录) · [USB 升级与恢复](../software/ch32/can_bridge/README.md#usb-升级) |

## 制作硬件

- [USB V2.0 制作指南](../hardware/ch32/v2.0/pcb/README.md)包含工程、BOM、Gerber 和装配顺序。
- [CH32 板卡资料与接线](../hardware/ch32/README.md)按版本列出原理图、可用工程和打印文件。早期 V1.0 板请留意收发器供电修正。
- 打印外壳前核对板型。[V2.0 装配](../hardware/ch32/v2.0/structure/README.md)使用 0.2 mm 喷嘴，[V1.0 装配](../hardware/ch32/v1.0/structure/README.md)使用 0.4 mm 喷嘴。
- [ESP32-S3 原型](esp32.md)包含开发板接线、回环与 USB 测试。

## 开发与维护

[开发环境与构建](development.md) · [JSON 通信协议](protocol.md) · [更新日志](../CHANGELOG.md) · [开发计划](../ROADMAP.md)
