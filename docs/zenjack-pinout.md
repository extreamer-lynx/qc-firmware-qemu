# ZenJack output map

**Identify the package and revision before using the pin numbers.** This is a static analysis of the D11A application in the CorOS 3.1.0 dump. D11A identifies the firmware version. The MCU marking and PCB traces have yet to be checked. The signals below control external circuitry. They do not establish jack tip/ring/sleeve wiring, coil connections, voltage limits or the failed component.

![Conditional top view of the SAM C20/C21 J package with ZenJack signal labels](zenjack-pinout.svg)

## Which output path is populated?

At 0x48F8 the firmware reads PA00 and PA01 as bits 0 and 1. The cached value at 0x20000094 is accessible via 0x4968 and host register 0x22. This is a two-bit configuration code. The PCB's printed revision may differ.

- **Code 1** (PA00 high, PA01 low) selects six direct ground lift outputs.
- **Codes 0, 2 and 3** also use the power sensor bus (SERCOM2 on PA12/PA13, pins 29/30) for an I²C expander at 0x20. At 0x4FA4 the application also drives PB14 high. Do not use PB14 as an XLR 1 status indicator on this path. The initial write is `12 F0 0F`. The update routine at 0x5018 sends register 0x12 followed by data bytes A and B. The expander part number is unverified.

## What the CorOS revision log means

ZenUI reads both controllers at 0x55270 and 0x55278. The comparisons at 0x5527C and 0x560FC select the following messages.

| ZenJack | Zencoder | ZenUI log | Expected ground lift path |
|---|---|---|---|
| 0 | 0 | Revision: MK1.0 | Expander at 0x20 |
| 1 | 1 | Revision: MK1.5 | Direct GPIO |
| Other combination | | Revision: UNDEFINED | Cannot determine from the message |

In libzenhal.so, CZenjack::BoarRevisionGet (0xBD70) issues ioctl 0x4004E02C. The kernel reads register 0x22 at 0xCCC. The HAL returns 2 if the device is unavailable or the ioctl fails. CZencoder::BoarRevisionGet (0x7C7C) also has a fallback of 2. A fallback value must never be treated as a sampled strap value. A successful firmware version query alone does not establish the board code.

The expander sits on the MCU's local bus. Its absence from the Linux device tree is inconclusive. A successful raw revision read identifies the firmware path. Physical population requires separate evidence, such as a confirmed device on that bus or PCB inspection.

## Host commands and output levels

The ioctl column gives the last byte of Linux request 0x4004E0xx. The level column shows the GPIO level or expander bit for **host register bytes 0 and 1**, in that order. The HAL's SetGroundLiftStatus at 0xA974 swaps 0 and 1 before sending the command. Contact position and UI state cannot be read directly from these levels.

| HAL function or control | ioctl | Host reg | Code 1 GPIO (J pin) | Other codes | 0 / 1 | MCU handler → helper |
|---|---|---|---|---|---|---|
| SetMIDIType | 08 | 0x0F | PB05 (6) | PB05 (6) | L / H | 6104 |
| SetNCOutSel | 11 | 0x10 | PB17 (40) | PB17 (40) | L / H | 611C |
| XLR out 1 ground lift | 0B | 0x14 | PB14 (27) | B bit 2 | H / L | 6162 → 6274 |
| XLR out 2 ground lift | 0C | 0x15 | PB15 (28) | B bit 3 | H / L | 6136 → 6298 |
| Input 1 ground lift | 0D | 0x16 | PA15 (32) | B bit 0 | L / H | 61E6 → 6264 |
| Input 2 ground lift | 0E | 0x17 | PA14 (31) | B bit 1 | L / H | 618E → 6254 |
| Return 1 ground lift | 0F | 0x18 | PB00 (61) | A bit 4 | H / L | 61BA → 628E |
| Return 2 ground lift | 10 | 0x19 | PB01 (62) | A bit 5 | H / L | 60D6 → 6282 |

PB05 starts high and PB17 starts low. The names follow libzenhal.so. Trace the calls from SetMIDIType (0xA6F0), SetNCOutSel (0xB454) and the XLR, input and return setters (0xB118, 0xAAA0, 0xADDC) through zenjack_fops_ioctl (0x728, common write at 0x9A8). The MCU callback at 0x60AC indexes the table at 0x8948 by subtracting 0x0F. Registers 0x11–0x13 go to the default case in this callback.

## Capacitive power button

The [Quad Cortex manual](https://neuraldsp.com/manual/quad-cortex) specifies a capacitive control and automatic startup when external power is applied. This differs from waking the device after software shutdown. The button event and the power sequencing outputs are separate signals.

The D11A firmware strongly matches a **Microchip CAP1203** on SERCOM2, 7-bit address 0x28. At 0x4A9C it obtains the controller via 0x4EE0, checks register 0xFD for product ID 0x6D and initializes the sensor. The I²C lines are used even if ground lift is controlled directly, so bus activity alone cannot establish that an expander is installed.

| Stage | Observation |
|---|---|
| Touch | 0x4B6C reads register 0x03. At 0x4C28 the state machine selects bit 0, channel CS1. Routine 0x4B94 clears the interrupt bit in register 0x00. |
| Host notification | MCU code at 0x4DE2 posts 0xAA to host register 0x1F. The Linux worker reads it at 0x3BC and checks for 0xAA at 0x3F8. |
| Application | ZenHAL PowerButtonEvent at 0xB968 polls /dev/zjack/soundcard_power_button with a 250 ms timeout. This timeout is not a required press duration. |
| Sensitivity | SetPowerButtonSensitivity at 0xBDE0 uses ioctl 0x4004E029. The driver selects register 0x21 at 0xD7C. MCU code at 0x4ED4 calls 0x4B44 to write the CS1 threshold at sensor register 0x30. |

For a confirmed CAP1203, the [Microchip pin table](https://ww1.microchip.com/downloads/en/DeviceDoc/00001572B.pdf#page=5) lists 1 ALERT#, 2 SDA, 3 SCL, 4 VDD, 5 GND, 6 CS3, 7 CS2 and 8 CS1. See also the [sensor status bits](https://ww1.microchip.com/downloads/en/DeviceDoc/00001572B.pdf#page=23) and [product ID](https://ww1.microchip.com/downloads/en/DeviceDoc/00001572B.pdf#page=44). Confirm the installed marking and orientation before tracing. A capacitive pad does not close a contact when touched. Do not inject voltage or short the pad. A missing power menu alone cannot isolate a fault to the sensor because the event depends on ZenJack and its host link.

## Power sequencing and relay clicks

**PB12 (25) and PB10 (23)** participate in restart and shutdown. Startup at 0x64C0 configures both pins and clears PB10 at 0x64F0. The state table at 0x891C gives these paths.

| Command | State and address | Observed sequence |
|---|---|---|
| Restart, register 0x1E | 6 at 0x4C4A | Set PB12 and PB10, clear PB12, pulse PB10 low then high |
| Shutdown, register 0x20 | 3 at 0x4D2A | Set PB12 and PB10, clear PB12, pulse PB10 low then high |
| Reset stage | 8 at 0x4E10 | PB12 high, PB10 low then high, reset |

The two lines are useful starting points for tracing the power circuit. A click alone cannot distinguish a supply transition from a ground lift or another relay. No coil driver has been identified. Do not apply 12 V to these pins.

## Input selection and peripheral buses

- **Input 1** uses register 0x0B, channel 3, PA28 (53) and PA20 (41). **Input 2** uses 0x0C, channel 2, PA05 (14) and PA25 (46). For each pair in the order given, type 0 selects L/H, type 1 selects L/L and type 2 selects H/L. See 0x519C, 0x5334, 0x5370, 0x6704 and dispatch at 0x6748.
- **Gain and impedance** use SERCOM3. PA22 (43) and PA23 (44) are PAD0/PAD1, likely data and clock. PA24 (45) is the likely active-low select based on the GPIO writes around transfers. Confirm the mux on hardware. See 0x3968, 0x503C and 0x5080. Registers 0x05–0x08 address gain channels 3, 2, 0, 1 respectively. Registers 0x09–0x0A address impedance channels 3 and 2.
- **Headphone control** uses SERCOM1 at 0x60 via PA16/PA17 (35/36, SDA/SCL). A control line goes low then high on PA27 (51) for code 1 or PB06 (9) otherwise. Enable or reset is a working hypothesis. See 0x5464, 0x5400, 0x565C and 0x5D50.
- **Host I²C** uses SERCOM0 via PA08/PA09 (17/18, SDA/SCL) at 7-bit address 0x45. The Linux device tree lists bootloader address 0x43. The node name zenjack@7F is misleading. The three I²C interfaces above use separate pin pairs.
- **Event output PB04 (5)** idles low. Initialization at 0x6B18 clears the output before enabling it. Pending events set mask 0x10 via PORTB OUTSET (+0x18) at 0x6AD4. Acknowledgment clears it via OUTCLR (+0x14) at 0x6AFC. The driver requests a rising edge at 0x1248–0x1254 after gpiod_to_irq. The request differs from the static interrupt flags in the device tree.

## Sensed inputs

The sampling path at 0x5A94 and 0x57FC gives the following bit order. Individual connector labels remain unverified.

| Status group | Bit 0 | 1 | 2 | 3 | 4 | 5 | 6 | 7 |
|---|---|---|---|---|---|---|---|---|
| 0x1A | PB09 | PA04 | PA06 | PA19 | PA10 | PA11 | PB03 | PB02 |
| 0x1C | PB07 | PB08 | PB30 | PB31 | PB11 | — | — | — |

PA02/PA03 (3/4) are likely expression ADC inputs based on the ADC0 sequence mask at 0x5C3E and pin configuration at 0x5C94. PB02/PB03 also participate in the digital sampling path at 0x5B50.

## Evidence and limits

Addresses refer to the application loaded at 0x2000. Subtract 0x2000 for offsets in the flat application file. The GCLK base 0x40001C00, PORT groups 0x41000000 and 0x41000080, SERCOM0–3 at 0x42000400 through 0x42001000, TC3 at 0x42003C00 and ADC0 at 0x42004400 match the SAM C20/C21 family. The observed PB pins fit the J package. A larger package remains possible. Confirm the top marking, pin count and pin 1 indicator before mapping a trace. Unlabeled pins may still be connected.

See Microchip DS60001479G for the [64-pin J top view, section 4.3.1](https://ww1.microchip.com/downloads/en/DeviceDoc/SAM_C20_C21_Family_Data_Sheet_60001479G.pdf#page=22), [pin multiplexing](https://ww1.microchip.com/downloads/en/DeviceDoc/SAM_C20_C21_Family_Data_Sheet_60001479G.pdf#page=29), [memory map](https://ww1.microchip.com/downloads/en/DeviceDoc/SAM_C20_C21_Family_Data_Sheet_60001479G.pdf#page=42) and [PORT registers](https://ww1.microchip.com/downloads/en/DeviceDoc/SAM_C20_C21_Family_Data_Sheet_60001479G.pdf#page=440).
