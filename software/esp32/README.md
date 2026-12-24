# Open-CanLink Air · ESP32-S3 原型

当前使用原生 USB CDC 和外接 CAN 收发器。Wi-Fi 与浏览器访问处于[规划阶段](../../ROADMAP.md)。桌面端按设备能力开放操作，ESP32 不支持 CH32 的 USB IAP，桌面端也不为它启用周期任务。

[接线、构建与烧录](../../docs/esp32.md) · [串口协议](../../docs/protocol.md)

| 目录 | 用途 |
| --- | --- |
| [can_bridge](can_bridge/) | USB-CAN 桥接主程序 |
| [components](components/) | TWAI、USB CDC 和 JSON 协议共享组件 |
| [test/twai_loopback](test/twai_loopback/) | CAN 回环测试 |
| [test/usb_cdc_echo](test/usb_cdc_echo/) | USB 串口回显测试 |
