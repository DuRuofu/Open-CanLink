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
    *) echo 'Usage: ./dev.sh [build|test|probe|flash] [v1|v2]' >&2; exit 2 ;;
esac
case "${2:-v1}" in
    v1) out=obj; flags=(-UPCB_V2) ;;
    v2) out=obj/v2; flags=(-DPCB_V2) ;;
    *) echo 'Board must be v1 or v2' >&2; exit 2 ;;
esac
S=../ref/SRC
mkdir -p "$out"
build_image() {
    local name="$1" base="$2" size="$3" init="$4"
    shift 4
    sed -e "s/ORIGIN = 0x00000000, LENGTH = 64K/ORIGIN = $base, LENGTH = $size/" \
        -e 's/LENGTH = 20K/LENGTH = 20464/' "$S/Ld/Link.ld" > "$out/$name.ld"
    sed "s/jal  SystemInit/jal  $init/" "$S/Startup/startup_ch32v20x_D6.S" > "$out/$name.S"
    "$P-gcc" -march=rv32imac -mabi=ilp32 -msmall-data-limit=8 -Os -ffunction-sections -fdata-sections -Wall \
        -IUser -IUser/USBLIB/CONFIG -IUser/USBLIB/USB-Driver/inc -I$S/Core -I$S/Debug -I$S/Peripheral/inc \
        "${flags[@]}" "$@" User/USBLIB/CONFIG/*.c User/USBLIB/USB-Driver/src/*.c $S/Core/*.c $S/Debug/*.c $S/Peripheral/src/*.c "$out/$name.S" \
        -T"$out/$name.ld" -nostartfiles -Wl,--gc-sections,-Map=$out/$name.map --specs=nano.specs --specs=nosys.specs -o "$out/$name.elf"
    "$P-size" "$out/$name.elf"
    "$P-objcopy" -O binary "$out/$name.elf" "$out/$name.bin"
}
build_image boot 0 16K boot_dispatch -DIAP_BOOT boot/boot.c User/{system_ch32v20x,ch32v20x_it,ring_buffer,ws2812}.c
build_image can_bridge 0x4000 44K SystemInit -DIAP_APP User/*.c
python3 - "$out" <<'PY'
from pathlib import Path
import struct, zlib, sys
out = Path(sys.argv[1])
boot = (out / 'boot.bin').read_bytes()
app = (out / 'can_bridge.bin').read_bytes()
if len(boot)>16384 or not 512<=len(app)<=45056 or len(app)%4 or app[4:8]!=struct.pack('<I',16384):
    raise SystemExit('invalid image layout')
record = struct.pack('<4sII', b'OCL2' if out.name == 'v2' else b'OCL1', len(app), zlib.crc32(app))
(out / 'can_bridge.iap').write_bytes(record + app)
(out / 'factory.bin').write_bytes(boot.ljust(16384,b'\xff') + app.ljust(45056,b'\xff') + record)
PY
if [ -f ../../pc/tools/sync_firmware.py ]; then
    python3 ../../pc/tools/sync_firmware.py $out/can_bridge.iap
fi
if [ "${1:-build}" = flash ]; then
    ocd "reset halt; flash write_image erase $out/factory.bin 0 bin; verify_image $out/factory.bin 0x08000000 bin; echo VERIFIED; reset run"
fi
