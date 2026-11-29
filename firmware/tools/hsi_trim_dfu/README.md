# hsi_trim_dfu: test firmware to rescue Black Pill USB DFU (504 bytes)

**English** | [한국어](README.ko.md)

## Result (2026-11-23, first board, SN 3193356A3435)

- **LED:** 9 short blinks, meaning the **HSI is about 4.5 % fast**. The datasheet allows ±1 % at 25 °C and ±4 % over −10 to 85 °C.
- **Effect:** the bootloader read the 25 MHz crystal as about 23.9 MHz (rounded to 24 MHz), so the USB clock was off by about 4 %.
- **Fix confirmed:** the test firmware trimmed the HSI, then KEY jumped to the bootloader, and **the complete ECG firmware (10.9 KB) was written over DFU and verified**.
- **The bootloader keeps the HSITRIM value after the jump** (confirmed).

The same trim-and-jump code now lives in the main firmware (`src/dfu_entry.c`, KEY + NRST). This tool is only needed when the application in flash is broken.

## Why it is needed

According to AN2606 Rev 40 (Table 60), the ROM bootloader **measures the HSE (25 MHz crystal) with TIM11 running from the HSI (internal RC)** to set up the USB clock. If the HSI is off by a few percent, it misreads 25 MHz, the USB clock is wrong, and packets are lost during DFU writes (see `../../FLASHING.md`).

This firmware fits within 512 bytes, so it can be written even over the broken DFU link. It:
1. **measures the HSI error** against the crystal, using the same TIM11 + HSE/25 path as the bootloader;
2. **shows the error on the LED**;
3. tries every HSITRIM value 0–31 and **keeps the one closest to 16 MHz**;
4. on a KEY press, **jumps to the ROM bootloader (0x1FFF0000) with the trimmed HSI**, ready for a DFU retry.

⚠️ AN2606 does not say whether the bootloader resets HSITRIM when it starts. If it did, step 4 would have no effect, but steps 1–2 would still identify the cause. On this board, the trim was kept.

## LED codes (PC13 blue LED, repeating)

| Pattern | Meaning |
|---|---|
| **N short** blinks (about 0.1–0.2 s each) | HSI about **N × 0.5 % fast** |
| **N long** blinks (3× the short ones) | HSI about **N × 0.5 % slow** |
| 1 very long blink | HSI error within ±0.25 % (normal) |
| Continuous very fast blinking | The 25 MHz crystal (HSE) did not start |
| Off for more than 3 s | The TIM11 measurement path does not work |

The bootloader can only tell 25 MHz from 24 or 26 MHz if the HSI is within about ±2 %. **Four or more blinks (2 % or more)** therefore almost confirms the cause.

## Build

```powershell
cd C:\codes\ECG_Wrist\firmware\tools\hsi_trim_dfu
& "C:\Program Files (x86)\Arm GNU Toolchain arm-none-eabi\14.2 rel1\bin\arm-none-eabi-gcc.exe" -mcpu=cortex-m4 -mthumb -Os -ffreestanding -nostdlib -nostartfiles -fno-builtin -DSTM32F411xE -I..\..\vendor\cmsis\core -I..\..\vendor\cmsis\device -T link.ld -Wl,--gc-sections main.c -o hsi_trim_dfu.elf
& "C:\Program Files (x86)\Arm GNU Toolchain arm-none-eabi\14.2 rel1\bin\arm-none-eabi-objcopy.exe" -O binary hsi_trim_dfu.elf hsi_trim_dfu.bin
```

Result: `hsi_trim_dfu.bin`, 504 bytes.

## Procedure

1. **Enter DFU (1st time):** A10 tied to GND, then BOOT0 + NRST. Erase sector 0:
   `STM32_Programmer_CLI -c port=usb1 -e 0`
2. **Enter DFU (2nd time)** and write the test firmware. It is under 512 bytes, so it goes through in one transfer:
   `STM32_Programmer_CLI -c port=usb1 -w hsi_trim_dfu.bin 0x08000000 --skipErase -v`
3. **Press NRST without BOOT0** to run the firmware, then **read the LED pattern** (short or long, and how many).
4. **Hold KEY until the LED stops.** The firmware jumps to the bootloader, and "STM32 BOOTLOADER" reappears in Windows.
5. Write the real firmware:
   `STM32_Programmer_CLI -c port=usb1 -w ..\..\build\ecg_wrist.hex -v`
6. If it fails, start again from step 1. Step 5 erases sector 0, so the test firmware is gone too.
