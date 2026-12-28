# DSP transport and virtual peripherals

The simulator targets the ARM userspace of CorOS 3.1.0. It does not execute SHARC instructions. The display compatibility code checks the original instructions before applying missing-object guards to a temporary ZenUI copy. DSP transport hooks run in guest memory. The stock watchdog runs separately without the simulator library.

## Startup

The UIO mode exposes FIFO-backed device interfaces and cumulative interrupt counters. The native receiver reads notifications, consumes queued messages and rearms the interface. The simulation supplies the following mapping, inferred from the ARM side.

| Startup request | Test response | Interrupt |
| --- | --- | --- |
| 0x4b | 0x21 | uio0 |
| 0x4c | 0x22 | uio1 |

Both test responses carry one zero byte after an eight-byte header. The original discovery loop accepts the nonempty buffers. The native discovery trace reported one byte per core. The watchdog started and both core timeouts disappeared. The stock catalog still produced a parse error. Hardware payload contents remain unknown.

The ordinary panel mode keeps the earlier empty-discovery behavior. To build the UIO control case with the stock wait and no startup replies, run the following.

```sh
QC_UIO=1 QC_NATIVE_DISCOVERY=1 sh build-dsp-simulator.sh /tmp/qc-control.so
QC_UIO_LIBRARY=/tmp/qc-control.so ./run-coros.sh uio
```

## Preset traffic

Observed ARM requests use little-endian values. The first three bytes identify operation, core and slot where applicable. Offset 8 contains the packet size. These observations describe a limited set of captures.

| Type | Observed data starting at byte 16 |
| --- | --- |
| 0x1c | Model start records, each containing a 32-bit ID, 16-bit slot, 16-bit reserved field and a 32-bit word |
| 0x1d | Bulk parameter triples of slot, index and floating-point value |
| 0x02 | Single float value |
| 0x03 | Single integer value |

For module starts the simulator replies with 0x0c and per-core started and failed bitmaps. The baseline without virtual effects generated four routing modules (22002). A successful module-start log alone does not prove that effects loaded.

## Virtual module path

The GUI catalog and compiler module list are separate. For CorOS 3.1.0, the graph builder calls 0x70B4E0 at 0x4052A0 to look up IDs in a tree at compiler offset 388. Missing entries drop out before packet construction. The cabinet path at 0x40562C resolves the preset clone 12006 to DSP base 12000 in Stevie T.

With the local XML and both descriptors present, the UIO adapter registers control-only models 14000 and 12000 after native discovery. Their names at compiler offset 7092 must be distinct. The allocation pass compares module names at 0x70D530. Two empty names produced two instances of 14000 in the initial experiment. The virtual loader at 0x70A7A0 returns a model handle for each simulated module. ZenUI builds and sends the 0x1C records itself. Internal routing stays in the graph.

The simulator indexes state by wire core, slot and parameter. A start resets that slot. Bulk and single writes retain their 32-bit payloads and type. Each virtual module supports 256 parameter indices. No SHARC binary executes. The UI uses one-based core numbers while serial messages use zero-based indices. Compiler layout positions and transport slots can differ because the graph includes internal modules.

## Local tracing

```sh
QC_UIO=1 QC_TRACE_PRESET=1 sh build-dsp-simulator.sh /tmp/qc-trace.so
QC_UIO_LIBRARY=/tmp/qc-trace.so ./run-coros.sh uio
python3 decode-preset-trace.py panel-serial.log
```

The decoder works without a catalog. Optional labels come from a local ModelRepo-4.0.1.xml file. Traces can contain private information. The default build leaves detailed packet sampling disabled.
