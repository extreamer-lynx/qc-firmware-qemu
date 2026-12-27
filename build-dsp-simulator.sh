#!/bin/sh
set -eu

cd "$(dirname "$0")"
output=$1
uio_flag=
[ "${QC_UIO:-0}" != 1 ] || uio_flag=-DQC_UIO
discovery_flag=
[ "${QC_NATIVE_DISCOVERY:-0}" != 1 ] || discovery_flag=-DQC_NATIVE_DISCOVERY
trace_flag=
[ "${QC_TRACE_PRESET:-0}" != 1 ] || trace_flag=-DQC_TRACE_PRESET
"${ARM_CC:-arm-none-eabi-gcc}" -mcpu=cortex-a15 -marm -mfloat-abi=hard \
    $trace_flag $uio_flag $discovery_flag -O2 -Wall -Wextra -Werror -ffreestanding -fPIC -c dsp-simulator.c -o "$output.o"
"${ARM_LD:-arm-none-eabi-ld}" -shared -o "$output" "$output.o" \
    "$("${ARM_CC:-arm-none-eabi-gcc}" -mcpu=cortex-a15 -marm -mfloat-abi=hard -print-libgcc-file-name)"
