#!/bin/bash
set -eu
cd "$(dirname "$0")"
T="${WCH_ROOT:-$HOME/tools/WCH/MRS_Toolchain_MAC_V240}"
MRS="$HOME/Applications/MounRiver Studio 3.app/Contents/Resources/app/resources/darwin/components/WCH"
if [ ! -d "$T" ]; then T="$MRS"; fi
P="$T/Toolchain/RISC-V Embedded GCC/bin/riscv-none-embed"
O="$T/OpenOCD/OpenOCD/bin"
ocd() {
    DYLD_LIBRARY_PATH="$MRS/Others/CommunicationLib/default:${DYLD_LIBRARY_PATH:-}" \
    "$O/openocd" -f "$O/wch-riscv.cfg" -c "gdb_port disabled; tcl_port disabled; telnet_port disabled; init; targets; flash probe 0; $1; shutdown"
}
case "${1:-build}" in
    test)
        mkdir -p obj
        cc -DIAP_APP -Wall -Werror -IUser User/protocol.c User/ring_buffer.c tests/protocol_test.c -o obj/protocol_test
        ./obj/protocol_test
        cc -DIAP_APP -Wall -Werror -Itests/mock -IUser User/protocol.c User/command_handler.c tests/periodic_test.c -o obj/periodic_test
        ./obj/periodic_test
        cc -Wall -Werror -IUser User/usb_tx.c tests/usb_tx_test.c -o obj/usb_tx_test
        ./obj/usb_tx_test
        exit ;;
    probe) ocd "flash banks"; exit ;;
    build|flash) ;;
    *) echo 'Usage: ./dev.sh [build|test|probe|flash]' >&2; exit 2 ;;
esac
S=../ref/SRC
mkdir -p obj
build_image() {
    local name="$1" base="$2" size="$3" init="$4"
    shift 4
    sed -e "s/ORIGIN = 0x00000000, LENGTH = 64K/ORIGIN = $base, LENGTH = $size/" \
        -e 's/LENGTH = 20K/LENGTH = 20464/' "$S/Ld/Link.ld" > "obj/$name.ld"
    sed "s/jal  SystemInit/jal  $init/" "$S/Startup/startup_ch32v20x_D6.S" > "obj/$name.S"
    "$P-gcc" -march=rv32imac -mabi=ilp32 -msmall-data-limit=8 -Os -ffunction-sections -fdata-sections -Wall \
        -IUser -IUser/USBLIB/CONFIG -IUser/USBLIB/USB-Driver/inc -I$S/Core -I$S/Debug -I$S/Peripheral/inc \
        "$@" User/USBLIB/CONFIG/*.c User/USBLIB/USB-Driver/src/*.c $S/Core/*.c $S/Debug/*.c $S/Peripheral/src/*.c "obj/$name.S" \
        -T"obj/$name.ld" -nostartfiles -Wl,--gc-sections,-Map=obj/$name.map --specs=nano.specs --specs=nosys.specs -o "obj/$name.elf"
    "$P-size" "obj/$name.elf"
    "$P-objcopy" -O binary "obj/$name.elf" "obj/$name.bin"
}
build_image boot 0 16K boot_dispatch -DIAP_BOOT boot/boot.c User/{system_ch32v20x,ch32v20x_it,ring_buffer,ws2812}.c
build_image can_bridge 0x4000 44K SystemInit -DIAP_APP User/*.c
python3 - <<'PY'
from pathlib import Path
import struct, zlib
boot = Path('obj/boot.bin').read_bytes()
app = Path('obj/can_bridge.bin').read_bytes()
if len(boot)>16384 or not 512<=len(app)<=45056 or len(app)%4 or app[4:8]!=struct.pack('<I',16384):
    raise SystemExit('invalid image layout')
record = struct.pack('<4sII', b'OCL1', len(app), zlib.crc32(app))
Path('obj/can_bridge.iap').write_bytes(record + app)
Path('obj/factory.bin').write_bytes(boot.ljust(16384,b'\xff') + app.ljust(45056,b'\xff') + record)
PY
if [ -f ../../pc/tools/sync_firmware.py ]; then
    python3 ../../pc/tools/sync_firmware.py obj/can_bridge.iap
fi
if [ "${1:-build}" = flash ]; then
    ocd "reset halt; flash write_image erase obj/factory.bin 0 bin; verify_image obj/factory.bin 0x08000000 bin; echo VERIFIED; reset run"
fi
