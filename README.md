# QC QEMU

Run the Quad Cortex touchscreen interface from your own CorOS 3.1.0 disk image on a virtual ARM machine. The desktop panel displays the guest framebuffer and sends mouse gestures to ZenUI.

**Current status** • Touch, preset navigation, encoder gestures and the virtual volume knob work in the tested configuration. Audio processing and the stock effect catalog are unavailable. Presets can open with empty effect slots.

This independent research project has no affiliation with Neural DSP. Bring your own disk image. The repository contains source code and documentation only.

## Quick start

The tested host is macOS with QEMU 11.0.2. Install QEMU with `qemu-system-arm` and `qemu-img`, Python 3.10 or later with Tk, the GNU Arm embedded toolchain including `arm-none-eabi-gcc` and `arm-none-eabi-ld`, and the command-line tools `ar`, `tar`, `cpio`, `gzip` and `cmp`.

1. Keep your full raw image outside the repository. The default path is `../sd_ndsp_backup.img`.
2. Place the matching Debian armhf kernel, installer initrd and kernel package in the project root. See [boot inputs and checksums](docs/boot-inputs.md).
3. Run the following from the project root.

```sh
./prepare-initramfs.sh
./build-libraries.sh
./run-coros.sh uio
```

To select a different image, set `QC_IMAGE` to its absolute path before starting the launcher. After setup, macOS users can double-click **CorOS UIO.command**. No CorOS rebuild or flash operation is needed.

## Using the panel

| Gesture | Guest action |
| --- | --- |
| Click or drag on the screen | Touch or swipe |
| Click an encoder | Press and release |
| Scroll over a knob or drag vertically | Rotate |
| Double-click VOL | Return to 50% |
| Click Log | Show recent guest messages |

VOL changes the guest control position. The host audio level is unaffected.

## Launch modes

| Command | Purpose |
| --- | --- |
| `./run-coros.sh uio` | Panel with virtual interrupts, simulated DSP messages and the guest watchdog |
| `./run-coros.sh panel` | Simpler panel with direct simulated module responses |
| `./run-coros.sh shell` | Serial shell in the guest. Type `exit` to shut down |
| `./run-coros.sh ui` | Cocoa display without the panel or default DSP simulation |
| `./run-coros.sh ui-headless` | Headless guest for diagnostics |
| `QC_WIFI=isolated ./run-coros.sh panel` | Simulated QC-QEMU network with restricted QEMU user networking |

Networking defaults to off. **CorOS WiFi.command** and `./run-coros.sh wifi` explicitly enable outbound connectivity. A device image can contain active account sessions. Keep networking off when testing personal images. Each boot uses a disposable disk overlay. External network actions and host logs can persist.

The optional browser editor accepts local protobuf presets and a plain XML catalog. It saves a separate copy. Its changes stay outside ZenUI. Labels inferred from a different firmware version may be inaccurate.

## Development

Run `./verify.sh` with Node.js, Python with Tk and the Arm toolchain installed. This checks shell and JavaScript syntax, exercises volume and Wi-Fi simulation, and builds all three guest libraries. No firmware or graphical session is required. The GitHub Actions workflow also checks tracked files for accidental private data. Full guest boot tests require local inputs.

- [Boot setup and troubleshooting](docs/boot-inputs.md)
- [DSP transport and simulated interrupts](docs/dsp-transport.md)
- [Model catalog and USB message direction](docs/modelrepo-usb.md)
- [Preset import, compiler and scene values](docs/preset-import.md)
- [Contribution and release checks](CONTRIBUTING.md)

Only share source and sanitized diagnostics. Keep images, logs, credentials, presets, model catalogs and extracted binaries private.
