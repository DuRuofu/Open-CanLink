# Open-CanLink USB 硬件

[返回首页](../../README.md) · [烧录与升级](../../software/ch32/can_bridge/README.md) · [通信协议](../../docs/protocol.md)

先按实物选版本。两版外壳都标为 Rev C，尺寸和开孔不同，上下壳须用同一版。下列 STL 已按 XY 收缩 0.3% 预放大，按 100% 比例打印。

| 资料 | V1.0 · USB 公头、五位端子 | V2.0 · Type-C 母座、三位端子 |
| --- | --- | --- |
| 板卡 | [原理图](v1.0/pcb/open-can-link-ch32v203-v1.0-schematic.svg) · [嘉立创工程](v1.0/pcb/open-can-link-ch32v203-v1.0.epro2) | [原理图](v2.0/pcb/open-can-link-ch32v203-v2.0-schematic.svg) · [嘉立创工程](v2.0/pcb/open-can-link-ch32v203-v2.0.epro2) |
| 制作资料 | 见嘉立创工程 | [BOM](v2.0/pcb/open-can-link-ch32v203-v2.0-bom.csv) · [Gerber](v2.0/pcb/open-can-link-ch32v203-v2.0-gerber.zip) · [制作指南](v2.0/pcb/README.md) |
| 板卡模型 | [STEP](v1.0/structure/cad/open-can-link-ch32v203-v1.0.step) | [简化 STEP](v2.0/structure/cad/open-can-link-ch32v203-v2.0.step) |
| 外壳设计 | [FreeCAD](v1.0/structure/cad/enclosure.FCStd) · [装配 STEP](v1.0/structure/cad/enclosure.step) | [FreeCAD](v2.0/structure/cad/enclosure.FCStd) · [装配 STEP](v2.0/structure/cad/enclosure.step) |
| 单色打印 | [下壳](v1.0/structure/print/base.stl) + [通孔盖](v1.0/structure/print/lid.stl) 或 [薄窗盖](v1.0/structure/print/lid_diffuser.stl) | [下壳](v2.0/structure/print/base.stl) + [通孔盖](v2.0/structure/print/lid.stl) 或 [薄窗盖](v2.0/structure/print/lid_diffuser.stl) |
| 双色打印 | 暂无 | [下壳](v2.0/structure/print/base.stl) + [双色盖 3MF](v2.0/structure/print/two_color/lid_A1mini_02.3mf) · [分件 STL](v2.0/structure/print/two_color/) |
| 打印及装配 | [V1.0 说明](v1.0/structure/README.md) · 0.4 mm 喷嘴 | [V2.0 说明](v2.0/structure/README.md) · 0.2 mm 喷嘴 |
| USB 升级 | [V1 固件](../../software/pc/firmware/can_bridge.iap) | [V2 固件](../../software/pc/firmware/can_bridge_v2.iap) |

## 文件放在哪里

每个硬件版本都保留 `pcb/` 和 `structure/` 两个入口。

- `pcb/` 存放原理图及已归档的 PCB 工程。
- `structure/cad/` 存放板卡参考模型、FreeCAD 工程、外壳 STEP 和生成脚本。调整尺寸时修改对应版本的 `enclosure.py`。
- `structure/print/` 存放直接切片的模型。V2 的双色盖单独放在 `two_color/` 内，3MF 只包含上盖。
- `structure/preview/` 存放效果图和装配细节。

## 硬件许可

原创硬件资料采用 [CC BY-NC-SA 4.0](../LICENSE)，商业使用须另获授权。详见[署名、共享与商业授权说明](../README.md)。

## CH32 接线速查

两版均使用 CH32V203C8T6（64 KiB Flash、20 KiB RAM），固件工作频率 96 MHz。CAN1 的 TX / RX 对应 PB9 / PB8，PA2 控制静默模式。USB D− / D+ 对应 PA11 / PA12，USART1 的 TX / RX 对应 PA9 / PA10。

| 板型 | 收发器 | 终端 | 其他信号 |
| --- | --- | --- | --- |
| V1.0 | TJA1051T | R3 固定接入 120 Ω | PA7 状态灯 |
| V2.0 | CA-IF1051HS | 120R 开关控制 | PA8 状态灯，PB12 发送，PB13 接收，PA4 板型分压，PB7 MODE |

早期 V1.0 工程曾将 `5V` 和 `+5V` 分开。当前工程已将 U2 的 VCC 和 C8 接到 USB VBUS 所在的 `+5V` 网络。使用旧板时请核对供电。
