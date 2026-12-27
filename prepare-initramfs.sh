#!/bin/sh
set -eu

cd "$(dirname "$0")"
stage=$(mktemp -d "${TMPDIR:-/tmp}/qc-initramfs.XXXXXX")
trap 'rm -rf "$stage"' EXIT

kernel_release=6.1.0-50-armmp
module_root="./lib/modules/$kernel_release/kernel"
ar -p linux-image-armmp.deb data.tar.xz > "$stage/kernel.tar.xz"
tar -xf "$stage/kernel.tar.xz" -C "$stage" \
    "./boot/vmlinuz-$kernel_release" \
    "$module_root/drivers/block/virtio_blk.ko" \
    "$module_root/drivers/input/evdev.ko" \
    "$module_root/crypto/crc32c_generic.ko" \
    "$module_root/fs/ext4/ext4.ko" \
    "$module_root/fs/jbd2/jbd2.ko" \
    "$module_root/fs/mbcache.ko" \
    "$module_root/lib/crc16.ko"
cmp "vmlinuz" "$stage/boot/vmlinuz-$kernel_release"

mkdir -p "$stage/overlay/qc-modules"
find "$stage/lib" -name '*.ko' -exec cp {} "$stage/overlay/qc-modules/" \;
cp init-coros start-coros-ui "$stage/overlay/"
chmod +x "$stage/overlay/init-coros"
(
    cd "$stage/overlay"
    find . -print | cpio --quiet -o -H newc | gzip -c
) > "$stage/overlay.gz"
cat initrd.gz "$stage/overlay.gz" > coros-initramfs.gz
