# Preset import and compiler observations

## Why the grid can be empty

In the tested CorOS 3.1.0 build, the importer looks up each model before assembling the graph. A failed lookup at 0x55e580 returns a descriptor with ID zero. The importer writes zero to the model at 0x55eb00. In a local test of Stevie T, both 14000 and 12006 disappeared before DSP routing. Only four ZenLinkFwd modules remained. Simulated startup replies resolved both core waits, while the catalog parse error persisted.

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
