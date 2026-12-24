# Open-CanLink USB V2.0 制作指南

[硬件总览](../../README.md) · [外壳与装配](../structure/README.md) · [使用授权](../../../README.md)

![USB V2.0 双色外壳与板卡渲染图](../structure/preview/usb-v2.0.png)

## 制作文件

| 文件 | 用途 |
| --- | --- |
| [嘉立创 EDA 专业版工程](open-can-link-ch32v203-v2.0.epro2) | 在专业版中导入工程，编辑原理图和 PCB |
| [原理图 SVG](open-can-link-ch32v203-v2.0-schematic.svg) | 浏览电路、核对位号和信号 |
| [BOM 表](open-can-link-ch32v203-v2.0-bom.csv) | 31 组物料、53 个元件位号，按一块板统计 |
| [Gerber ZIP](open-can-link-ch32v203-v2.0-gerber.zip) | 裸板制作用的双层板光绘与钻孔文件 |

## 从打板到装壳

1. **打板**　将 Gerber ZIP 上传到板厂，预览并核对 65 × 32 mm 圆角板框、四个安装孔和钻孔层。配套外壳按 1.6 mm 板厚设计。如已改动 PCB，请从修改后的工程重新导出生产文件。
2. **备料与焊接**　按 BOM、丝印和工程核对封装与方向。先焊低矮贴片，再安装排针、隔离电源和端子。CN1 是 5.08 mm 间距的三位板端插座，接线另需配套插头。装壳前检查端子焊脚高度，避免顶到底板。
3. **首次烧录**　断开 CAN 接线，检查电源网络有无短路。使用 WCH-Link 和 [V2 工厂镜像](../../../../software/ch32/can_bridge/README.md#首次烧录)，明确指定 `v2`。首次烧录后可通过板载 USB 连接上位机，核对板型和固件版本。
4. **装配**　断电后按 [Rev C 打印与装配说明](../structure/README.md)固定板卡，确认拨杆行程、USB-C 和端子插拔无干涉，再扣紧上盖。
5. **接线**　按 L、H、G 分别连接 CANL、CANH、隔离侧参考地 CGND。按总线位置设置 120R 终端开关，参见[快速上手](../../../../docs/getting_started.md)。
