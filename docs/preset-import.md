# Preset import and compiler observations

## Why the grid can be empty

In the tested CorOS 3.1.0 build, the importer looks up each model before assembling the graph. A failed lookup at 0x55e580 returns a descriptor with ID zero. The importer writes zero to the model at 0x55eb00. In a local test of Stevie T, both 14000 and 12006 disappeared before DSP routing. Only four ZenLinkFwd modules remained. Simulated startup replies resolved both core waits, while the catalog parse error persisted.

## Local XML in ZenUI

The optional UIO launcher validates a plain UTF-8 Models document up to 2 MiB and stages it in the guest's temporary filesystem. Use trusted files only. The host check validates the basic structure and IDs. It cannot establish full schema compatibility.

The stock import runs first. If the model tree at offset 8 is empty, the simulator passes the separate XML to the original Qt 4 parser at 0x40E484 using a QByteArray. The normal catalog file, DSP discovery messages and firmware image remain unchanged. An initial `Model Repo parse error` may still appear. Check subsequent messages in `panel-serial.log` for the result.

```text
[qc-catalog] parsing local XML bytes=556732
[qc-catalog] lookup 14000=14000 12006=12006
```

The two IDs are diagnostic probes specific to Stevie T. Both lookups must succeed for the virtual module adapter to register its two models. A zero means that the corresponding descriptor was missing. The tested XML contained 533 model entries. Individual model availability varies across firmware versions.

In an offline QEMU test, Stevie T displayed both blocks. Dragging Gain in Amped Stevie T changed 0.0 to +18.2 dB. Moving Dynamic 57 in 412 Brit 60B GB 71 (M) changed position from 5.5 to 2.0 and distance from 3.1 to 1.1. No core timeout or parameter index error appeared during this test. This first, catalog-only run still contained four 22002 routing records. Blob import and missing resource statistics warnings remain.

## End-to-end virtual module test

The updated [virtual module path](dsp-transport.md#virtual-module-path) supports the two DSP models used by Stevie T. The compiler assigned layout positions 0 and 1 on Core 2. The transport used core index 1 and slots 1 and 2 after adding an internal module in slot 0. The loader received source ID 12006 for the cabinet and returned the base handle 12000. ZenUI sent eight start records, with IDs 22000, 14000, 12000, 22003, 22001, 22002, 22002 and 22002 in slot order. The native receiver consumed mask 0xff. Bulk parameter initialization followed.

| Touch gesture after load | Wire slot | Model | Parameter | Initial float | Final float |
|---|---|---|---|---|---|
| Amped Stevie T Gain, 0 to +9.6 dB | 1 | 14000 | 0 | 0.5 | 0.70 |
| Dynamic 57 Level, 0 to +2.9 dB | 2 | 12000 | 2 | 0.5 | 0.71 |

Both gestures produced single float writes (0x02). Open **CorOS Models.command**, load Stevie T and drag both controls vertically. Watch the green status line or open Log. The optional command `python3 check-sharc.py panel-serial.log` verifies module IDs, response mask, initial bulk values and subsequent writes for both slots in the latest preset. It cannot identify what caused a write. The original image remains unchanged. No sound, SHARC instruction execution or round-trip preset compatibility has been established.

## Comparing versions

The optional `compare-catalog.py` analysis reads local partition images `../qc_p1.img` and `../qc_p4.img` with debugfs. It expects a local `ModelRepo-4.0.1.xml` at the repository root and the same preset paths as the original research image. The comparison used a [pyquadcortex catalog fixture](https://github.com/stokes-audio/pyquadcortex/blob/main/tests/fixtures/catalog/model_repo_coros_4_0_1.bin). No fixture is bundled.

All 207 distinct model IDs from 305 factory presets appeared in the 533-model comparison catalog. This checks ID coverage only. The script reconstructs parameter positions using the base model, clone overrides and two trailing controls. It does not execute the ARM XML parser.

## Scene values

The sample preset was saved with CorOS 2.3.1. The 3.1.0 importer compares the version with 2.0.0. For the two ordinary models in the sample, when the description has grown by more than one slot, the importer skips a direct assignment of the final saved value. It recovers that value for MUTE at descriptor count minus two. BYPASS occupies the last descriptor. This concerns scene values. Expression metadata follows a separate loop.

| Model | Saved parameters | Predicted slots with 4.0.1 | Saved MUTE position | Predicted MUTE position |
| --- | ---: | ---: | ---: | ---: |
| 14000 | 7 | 8 | 6 | 6 |
| 12006 | 20 | 23 | 19 | 21 |

The cabinet inherits from 12000 and replaces the IR selectors at positions 1 and 9. The two IR NAME fields in the comparison catalog explain why a direct positional comparison reports a string mismatch. Positions are zero-based. The predicted positions depend on the supplied XML.

## Optional QEMU probe

The read-only plugin in `trace-compiler.c` targets QEMU 11 with one virtual CPU. Use matching QEMU plugin headers and GLib development files. Example for Intel macOS with an Intel QEMU build:

```sh
work=$(mktemp -d)
clang -arch x86_64 -dynamiclib -undefined dynamic_lookup -I/usr/local/include \
  trace-compiler.c $(pkg-config --cflags --libs glib-2.0) -o "$work/trace.so"
printf '%s\n' '#!/bin/sh' 'exec qemu-system-arm -plugin "$QC_PROBE" "$@"' > "$work/qemu"
chmod +x "$work/qemu"
QC_UIO=1 QC_TRACE_PRESET=1 sh build-dsp-simulator.sh "$work/uio.so"
QC_PROBE="$work/trace.so" QEMU_SYSTEM_ARM="$work/qemu" \
  QC_UIO_LIBRARY="$work/uio.so" ./run-coros.sh uio 2>"$work/compiler.log"
python3 check-startup.py panel-serial.log "$work/compiler.log"
```

The final check expects one complete boot with the specific test preset. It validates transport events and reports catalog errors separately. Keep the raw logs private.
