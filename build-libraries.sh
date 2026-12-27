#!/bin/sh
set -eu
cd "$(dirname "$0")"
cc=${ARM_CC:-arm-none-eabi-gcc}
ld=${ARM_LD:-arm-none-eabi-ld}
stage=$(mktemp -d "${TMPDIR:-/tmp}/qc-libs.XXXXXX")
trap 'rm -rf "$stage"' EXIT
"$cc" -mcpu=cortex-a15 -marm -mfloat-abi=hard -O2 -Wall -Wextra -Werror \
    -ffreestanding -fPIC -c peripherals.c -o "$stage/peripherals.o"
"$ld" -shared -o "$stage/qc-peripherals-armhf.so" "$stage/peripherals.o" \
    "$("$cc" -mcpu=cortex-a15 -marm -mfloat-abi=hard -print-libgcc-file-name)"
QC_UIO=0 sh build-dsp-simulator.sh "$stage/qc-dsp-armhf.so"
QC_UIO=1 sh build-dsp-simulator.sh "$stage/qc-uio-armhf.so"
cp "$stage"/*.so .
