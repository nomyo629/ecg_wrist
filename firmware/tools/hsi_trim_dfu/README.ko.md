# hsi_trim_dfu — Black Pill USB DFU 살리기용 테스트 펌웨어 (504 바이트)

[English](README.md) | **한국어**

## ✅ 결과 (2026-11-23, 첫 번째 보드 SN 3193356A3435)

- LED: **짧게 9번** → **HSI가 약 4.5% 빠름** (데이터시트 사양 ±1%@25 °C, ±4%@−10–85 °C를 넘음)
- 부트로더는 25 MHz를 약 23.9 MHz(→ 24 MHz)로 잘못 읽어 USB 클럭이 약 4% 어긋났던 것
- 테스트 펌웨어로 HSI 보정 → KEY로 부트로더 점프 → **ECG 펌웨어 전체(10.9 KB) DFU 쓰기 + 검증 성공**
- **부트로더는 점프 후에도 HSITRIM 보정값을 유지함** (확인됨)

## 왜 필요한가
AN2606 Rev 40 (Table 60)에 따르면 ROM 부트로더는 **HSI(내부 RC)로 돌아가는 TIM11로 HSE(25 MHz 크리스털)를 재서** USB 클럭을 만듭니다.
HSI가 몇 % 틀어지면 25 MHz를 잘못 읽어 USB 클럭이 어긋나고, DFU 쓰기 도중 패킷이 사라집니다 (`../../FLASHING.md` 참고).

이 펌웨어는 512바이트 안에 들어가서 DFU로도 쓸 수 있고, 다음을 합니다.
1. 크리스털(정확)을 기준으로 **HSI 오차를 측정** (부트로더와 같은 TIM11 + HSE/25 경로)
2. **LED로 오차를 표시**
3. HSITRIM 0–31을 모두 시험해서 **16 MHz에 가장 가까운 값으로 보정**
4. KEY를 누르면 **보정된 HSI 상태로 ROM 부트로더(0x1FFF0000)로 점프** → DFU 재시도

⚠️ 부트로더가 시작하면서 HSITRIM을 기본값으로 되돌리는지는 문서에 없습니다. 되돌리면 4번 효과는 없지만, 1–2번으로 원인(HSI 오차)은 확인할 수 있습니다.

## LED 표시 (PC13 파란 LED, 반복)
| 패턴 | 의미 |
|---|---|
| **짧게 N번** (약 0.1–0.2초) | HSI가 **약 N × 0.5% 빠름** |
| **길게 N번** (짧은 것의 3배) | HSI가 **약 N × 0.5% 느림** |
| 아주 길게 1번 | HSI 오차 ±0.25% 이내 (정상) |
| 아주 빠른 깜빡임이 계속 | 25 MHz 크리스털(HSE)이 시작되지 않음 |
| 3초 넘게 꺼진 채 | TIM11 측정 경로가 동작하지 않음 |

부트로더가 25 MHz와 24/26 MHz를 구분하려면 HSI 오차가 약 ±2% 이내여야 하므로, **4번(2%) 이상 깜빡이면 원인 확정**에 가깝습니다.

## 빌드
```powershell
cd C:\codes\ECG_Wrist\firmware\tools\hsi_trim_dfu
& "C:\Program Files (x86)\Arm GNU Toolchain arm-none-eabi\14.2 rel1\bin\arm-none-eabi-gcc.exe" -mcpu=cortex-m4 -mthumb -Os -ffreestanding -nostdlib -nostartfiles -fno-builtin -DSTM32F411xE -I..\..\vendor\cmsis\core -I..\..\vendor\cmsis\device -T link.ld -Wl,--gc-sections main.c -o hsi_trim_dfu.elf
& "C:\Program Files (x86)\Arm GNU Toolchain arm-none-eabi\14.2 rel1\bin\arm-none-eabi-objcopy.exe" -O binary hsi_trim_dfu.elf hsi_trim_dfu.bin
```
결과: `hsi_trim_dfu.bin` 504 바이트

## 사용 순서
1. **DFU 진입 ①** (A10–GND 연결, BOOT0 + NRST) → 섹터 0 삭제:
   `STM32_Programmer_CLI -c port=usb1 -e 0`
2. **DFU 진입 ②** → 테스트 펌웨어 쓰기 (512바이트 이하라 한 번에 써짐):
   `STM32_Programmer_CLI -c port=usb1 -w hsi_trim_dfu.bin 0x08000000 --skipErase -v`
3. **BOOT0 없이 NRST** → 펌웨어 실행 → **LED 패턴 확인** (짧게/길게, 몇 번인지)
4. **KEY를 LED가 멈출 때까지 누르고 있기** → 부트로더로 점프 (Windows에 "STM32 BOOTLOADER"가 다시 나타남)
5. 그 상태에서 원래 펌웨어 쓰기:
   `STM32_Programmer_CLI -c port=usb1 -w ..\..\build\ecg_wrist.hex -v`
6. 실패하면 1번부터 다시 (5번이 섹터 0을 지우므로 테스트 펌웨어도 지워짐)
