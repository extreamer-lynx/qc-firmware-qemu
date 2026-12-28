#!/bin/sh
set -eu
umask 077

cd "$(dirname "$0")"
here=$(pwd -P)
mode=${1:-shell}
case "$mode" in
    shell) set -- -display none ;;
    uio) export QC_UIO=1 QC_WATCHDOG=1; exec "$here/run-coros.sh" panel ;;
    wifi) export QC_WIFI=online; exec "$here/run-coros.sh" panel ;;
    panel) exec "${QC_PANEL_PYTHON:-python3}" "$here/encoder-panel.py" ;;
    ui|ui-headless)
        display=cocoa
        [ "$mode" = ui ] || display=none
        set -- -display "$display" -global virtio-mmio.force-legacy=false \
            -device virtio-gpu-device,xres=800,yres=480 \
            -device virtio-tablet-device
        ;;
    *) echo "Usage: $0 [shell|ui|ui-headless|panel|wifi|uio]" >&2; exit 2 ;;
esac

wifi=${QC_WIFI:-off}
case "$wifi" in
    off) set -- "$@" -nic none ;;
    isolated|online)
        restrict=on
        [ "$wifi" != online ] || restrict=off
        set -- "$@" -netdev "user,id=wifi,restrict=$restrict,ipv6=off" -device virtio-net-device,netdev=wifi ;;
    *) echo "QC_WIFI must be off, isolated or online" >&2; exit 2 ;;
esac
image=${QC_IMAGE:-$here/../sd_ndsp_backup.img}
for required in "$image" vmlinuz coros-initramfs.gz; do
    if [ ! -r "$required" ]; then
        echo "Missing $required. See README.md for setup." >&2
        exit 1
    fi
done
case "$image" in /*) ;; *) image="$here/$image" ;; esac
scratch=$(mktemp -d "$here/boot.XXXXXX")
trap 'rm -rf "$scratch"' EXIT
trap 'exit 130' INT
trap 'exit 143' TERM
qemu-img create -q -f qcow2 -F raw -b "$image" "$scratch/disk.qcow2"

initramfs=coros-initramfs.gz
dsp_sim=${QC_DSP_SIM:-0}
if [ "${QC_UIO:-0}" = 1 ] || [ "${QC_WATCHDOG:-0}" = 1 ]; then
    dsp_sim=1
fi
peripherals=${QC_PERIPHERALS:-$dsp_sim}
if [ "$wifi" != off ] || { [ "$mode" != shell ] && { [ "$dsp_sim" = 1 ] || [ "$peripherals" = 1 ]; }; }; then
    mkdir "$scratch/overlay"
    cp init-coros start-coros-ui wifi-setup wifi-control.py "$scratch/overlay/"
    chmod +x "$scratch/overlay/init-coros"
    if [ "${QC_WATCHDOG:-0}" = 1 ]; then
        touch "$scratch/overlay/qc-watchdog"
    fi
    if [ "${QC_UIO:-0}" = 1 ]; then
        if [ -n "${QC_MODELREPO:-}" ]; then
            cp "$QC_MODELREPO" "$scratch/overlay/qc-catalog.xml"
            python3 validate-catalog.py "$scratch/overlay/qc-catalog.xml"
        fi
        cp "${QC_UIO_LIBRARY:-$here/qc-uio-armhf.so}" "$scratch/overlay/qc-uio.so"
    elif [ "$dsp_sim" = 1 ]; then
        cp "${QC_DSP_SIM_LIBRARY:-$here/qc-dsp-armhf.so}" "$scratch/overlay/qc-dsp.so"
    fi
    if [ "$peripherals" = 1 ]; then
        cp "$here/qc-peripherals-armhf.so" "$scratch/overlay/qc-peripherals.so"
        cp "$here/send-encoder-event" "$scratch/overlay/send-encoder-event"
    fi
    (
        cd "$scratch/overlay"
        find . -type f | cpio --quiet -o -H newc | gzip -c
    ) > "$scratch/overlay.gz"
    initramfs="$scratch/initramfs.gz"
    cat coros-initramfs.gz "$scratch/overlay.gz" > "$initramfs"
fi
logfile=${QC_SERIAL_LOG:-$here/$mode-serial.log}
panel=0
if [ -n "${QC_PANEL_PIPE:-}" ]; then
    panel=1
    set -- "$@" -chardev "pipe,id=panel,path=$QC_PANEL_PIPE,logfile=$logfile" \
        -serial chardev:panel -qmp stdio
elif [ "${QC_QMP_STDIO:-0}" = 1 ]; then
    set -- "$@" -serial "file:$logfile" -qmp stdio
else
    set -- "$@" -chardev "stdio,id=corosserial,mux=on,signal=off,logfile=$logfile" \
        -serial chardev:corosserial -mon chardev=corosserial,mode=readline
fi

ui=0
[ "$mode" = shell ] || ui=1
"${QEMU_SYSTEM_ARM:-qemu-system-arm}" \
    -M virt,highmem=off -cpu cortex-a15 -m 768M \
    -kernel vmlinuz -initrd "$initramfs" \
    -append "console=ttyAMA0 earlycon=pl011,0x09000000 nokaslr rdinit=/init-coros qc.wifi=$wifi qc.ui=$ui qc.ui_compat=${QC_UI_COMPAT:-$dsp_sim} qc.panel=$panel" \
    -drive "file=$scratch/disk.qcow2,format=qcow2,if=none,id=qc" \
    -device virtio-blk-device,drive=qc \
    -no-reboot "$@"
