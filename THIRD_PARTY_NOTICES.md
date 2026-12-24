# 第三方组件与许可

Open-CanLink 的 MIT 许可覆盖项目原创代码。第三方组件保留原作者权利和适用条款。硬件设计资料的许可范围见[硬件授权说明](https://github.com/DuRuofu/Open-CanLink/blob/master/hardware/README.md)。

## CH32 固件

[WCH CH32V20x](https://github.com/openwch/ch32v20x) 的内核、启动、链接、调试及外设支持文件位于 `software/ch32/ref/SRC/`。USB 设备库及部分平台初始化代码位于 `software/ch32/can_bridge/User/`。保留各源文件中的版权和使用声明。桌面版内置的两份 IAP 也包含编译后的 WCH 代码。

> Copyright (c) 2021 Nanjing Qinheng Microelectronics Co., Ltd.
>
> Attention: This software (modified or not) and binary are used for microcontroller manufactured by Nanjing Qinheng Microelectronics.

## Desktop

依赖版本见 [uv.lock](https://github.com/DuRuofu/Open-CanLink/blob/master/software/pc/uv.lock)。不同平台的成品可能包含不同的 Qt 插件、系统库和运行时组件。

| 组件 | 用途与许可 |
| --- | --- |
| [CPython](https://docs.python.org/3/license.html) | Python 运行时，PSF 许可及随附组件声明 |
| [Qt、PySide6、Shiboken6](https://doc.qt.io/qtforpython-6/licenses.html) | Qt for Python 绑定提供 LGPLv3、GPLv2 或 GPLv3 等许可选项。Qt 模块与插件按[各组件条款](https://doc.qt.io/qt-6/licensing.html)使用 |
| [pySerial](https://github.com/pyserial/pyserial/blob/v3.5/LICENSE.txt) | 串口访问，BSD-3-Clause |
| [PyInstaller](https://pyinstaller.org/en/stable/license.html) | 打包及引导程序，GPL 并附带分发例外，具体文件依原许可 |
| [Pillow](https://pillow.readthedocs.io/en/stable/about.html#license) | 构建时处理图标，MIT-CMU |

### pySerial

~~~text
Copyright (c) 2001-2020 Chris Liechti <cliechti@gmx.net>
All Rights Reserved.

Redistribution and use in source and binary forms, with or without
modification, are permitted provided that the following conditions are
met:

  * Redistributions of source code must retain the above copyright
    notice, this list of conditions and the following disclaimer.

  * Redistributions in binary form must reproduce the above
    copyright notice, this list of conditions and the following
    disclaimer in the documentation and/or other materials provided
    with the distribution.

  * Neither the name of the copyright holder nor the names of its
    contributors may be used to endorse or promote products derived
    from this software without specific prior written permission.

THIS SOFTWARE IS PROVIDED BY THE COPYRIGHT HOLDERS AND CONTRIBUTORS
"AS IS" AND ANY EXPRESS OR IMPLIED WARRANTIES, INCLUDING, BUT NOT
LIMITED TO, THE IMPLIED WARRANTIES OF MERCHANTABILITY AND FITNESS FOR
A PARTICULAR PURPOSE ARE DISCLAIMED. IN NO EVENT SHALL THE COPYRIGHT
HOLDER OR CONTRIBUTORS BE LIABLE FOR ANY DIRECT, INDIRECT, INCIDENTAL,
SPECIAL, EXEMPLARY, OR CONSEQUENTIAL DAMAGES (INCLUDING, BUT NOT
LIMITED TO, PROCUREMENT OF SUBSTITUTE GOODS OR SERVICES; LOSS OF USE,
DATA, OR PROFITS; OR BUSINESS INTERRUPTION) HOWEVER CAUSED AND ON ANY
THEORY OF LIABILITY, WHETHER IN CONTRACT, STRICT LIABILITY, OR TORT
(INCLUDING NEGLIGENCE OR OTHERWISE) ARISING IN ANY WAY OUT OF THE USE
OF THIS SOFTWARE, EVEN IF ADVISED OF THE POSSIBILITY OF SUCH DAMAGE.
~~~

## ESP32-S3 原型

[ESP-IDF](https://github.com/espressif/esp-idf/blob/v6.0.1/LICENSE) 主要采用 Apache-2.0，子组件以各自声明为准。组件管理器引入的 [esp_tinyusb](https://components.espressif.com/components/espressif/esp_tinyusb) 采用 Apache-2.0，[TinyUSB](https://github.com/hathach/tinyusb/blob/master/LICENSE) 采用 MIT。重新分发固件时请核对实际构建所用组件的 LICENSE 和 NOTICE。

## 结构设计

FreeCAD、Bambu Studio 和字体属于外部工具或资源。双色字模生成脚本读取本机字体，仓库不提供字体文件。再分发前请核对所用字体、元器件模型和打印机配置的授权。

本页为主要组件索引。再分发成品时仍需按实际所含组件保留许可全文、版权声明，并履行适用的源码提供和库替换等义务。
