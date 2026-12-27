# Boot inputs and reproducibility

Use a full local raw image with the original partition table. The guest expects an ext4 system on partition 1 and an ext4 data volume on partition 4. Keep the image outside the checkout. The default location is `../sd_ndsp_backup.img`. Set `QC_IMAGE` to an absolute path to use another location.

## Debian boot files

The tested setup used Debian Bookworm armhf netboot files for **6.1.0-50-armmp**, package version **6.1.176-1**. Obtain matching files from the [Debian installer archive](https://deb.debian.org/debian/dists/bookworm/main/installer-armhf/) and [Debian Linux package pool](https://deb.debian.org/debian/pool/main/l/linux/). Older versions may require [Debian Snapshot](https://snapshot.debian.org/). The current installer can change independently of the kernel package. Check Debian's published signatures and checksums.

Place the three inputs at the repository root. The SHA-256 values below identify the exact local inputs used for the test.

| File | SHA-256 |
| --- | --- |
| `vmlinuz` | `1ae18b60e4720ef744afac6fb51d18a1cd377521072dab55772c2fc09ed290d4` |
| `initrd.gz` | `6508c92879e0704d33635bcb59cd3c1852036d85d377c47dc2c35aeaa1d23acd` |
| `linux-image-armmp.deb` | `ddd1d8dd0c6beabb9eb96bcfab26549eb30c63331bae31de481ffae4af0e982a` |

Rename the original `linux-image-6.1.0-50-armmp_6.1.176-1_armhf.deb` to the shorter name above. Run `./prepare-initramfs.sh`. It extracts selected kernel modules from the package, compares the kernel byte for byte and appends a guest overlay to the installer initrd. A mismatch means the input set must be corrected. A different ABI needs a port of the module list and another boot test.

## What runs

QEMU boots a Cortex-A15 on the virt board with 768 MiB RAM. The custom init script mounts the two filesystems and enters the original userspace with chroot. The shell skips the device init scripts. In graphical modes the guest starts QWS and ZenUI. The panel uses QMP for the display and touch and a private serial pipe for encoder events.

The original SC58x kernel and board peripherals are outside this setup. The guest uses a temporary QCOW2 overlay. A normal exit discards guest writes. If a host crash leaves a boot directory, check that no VM still uses it before cleaning it up.

## Troubleshooting

- If the panel cannot import tkinter, check `python3 -m tkinter` and select a Tk-enabled interpreter with `QC_PANEL_PYTHON`.
- If a guest module fails to load, check the kernel release, initrd and package as a set.
- An unexpected ZenUI instruction sequence can indicate a different firmware build. Keep the version checks enabled.
- Allow several minutes for software emulation. Check the Log button for progress. A catalog error can leave a usable grid with empty blocks.
