# ECG_Wrist 펌웨어

AD8232 → ADS1220 (1000 SPS, 24-bit) → STM32F411 Black Pill → microSD 기록.
레지스터 직접 제어(CMSIS) 방식이라 HAL이나 CubeMX가 필요 없습니다. 파일 시스템은 FatFs R0.15를 씁니다.
배선은 [`../docs/WIRING.md`](../docs/WIRING.md)를 따릅니다.

## 빌드

필요한 것: Arm GNU Toolchain (winget `Arm.GnuArmEmbeddedToolchain`, 설치 완료), CMake 3.20+, Ninja

```powershell
cmake -S . -B build -G Ninja
```

```powershell
cmake --build build
```

결과물: `build/ecg_wrist.elf`, `build/ecg_wrist.bin`, `build/ecg_wrist.hex` (현재 Flash 약 10 KB, RAM 약 42 KB)

## 플래싱 (STM32CubeProgrammer CLI, 설치되어 있음)

**GUI로 직접 올리는 단계별 방법: [FLASHING.md](FLASHING.md)**

ST-Link (SWD 헤더: 3.3V, SWDIO, SWCLK, GND):

```powershell
& "C:\Program Files\STMicroelectronics\STM32Cube\STM32CubeProgrammer\bin\STM32_Programmer_CLI.exe" -c port=SWD -w build\ecg_wrist.bin 0x08000000 -v -rst
```

USB DFU (BOOT0 버튼을 누른 채 NRST를 눌렀다 떼고, BOOT0을 뗌):

```powershell
& "C:\Program Files\STMicroelectronics\STM32Cube\STM32CubeProgrammer\bin\STM32_Programmer_CLI.exe" -c port=usb1 -w build\ecg_wrist.bin 0x08000000 -v
```

## 다른 PC에 개발 환경 만들기

1. 프로젝트 폴더 `C:\codes\ECG_Wrist` 전체를 복사합니다 (`firmware\build\`는 빼도 됨 — 다시 만들어짐). 약 25 MB.
2. 필요한 프로그램을 설치합니다 (PowerShell):

```powershell
winget install --id Arm.GnuArmEmbeddedToolchain --exact
```

```powershell
winget install --id Kitware.CMake --exact
```

```powershell
winget install --id Ninja-build.Ninja --exact
```

   - STM32CubeProgrammer는 ST 공식 사이트에서 설치
   - 변환 스크립트를 쓰려면 Python 3 (그래프는 matplotlib)
3. 새 터미널을 열고 빌드합니다:

```powershell
cd C:\codes\ECG_Wrist\firmware; cmake -S . -B build -G Ninja; cmake --build build
```

컴파일러는 `cmake/arm-none-eabi.cmake`가 기본 설치 폴더에서 자동으로 찾습니다. 다른 곳에 설치했다면 환경 변수 `ARM_TOOLCHAIN_DIR`에 그 폴더를 지정하세요.

## 플래싱 문제 해결

**DFU에서 `Write failed at address: 0x8000800` / `failed to download Segment[0]`** (2026-11-21 첫 플래싱에서 실제로 발생)

- 원인 (WeAct 공식 문서 "STM32 下载烧录问题汇总"): 실내 온도가 낮으면 내부 RC 클럭(HSI)이 틀어지고, ST 부트로더가 HSI로 25 MHz 크리스털 주파수를 잘못 측정해서 USB 타이밍이 어긋납니다. 첫 2 KB 블록 뒤에서 전송이 끊기는 게 전형적인 증상입니다.
- 쓰기 보호(WRP)나 읽기 보호(RDP)는 원인이 아닙니다 (옵션 바이트 확인: RDP Level 0, WRP 비활성).
- 해결:
  1. **MCU를 손으로 감싸 25 °C 이상으로 데운 뒤** 다시 DFU 진입 (BOOT0 누른 채 NRST 눌렀다 떼고, 0.5초 뒤 BOOT0 떼기) → 플래싱
  2. 안 되면 **ST-Link (SWD)** 사용 — 가장 확실합니다
  3. 또는 USB-UART로 시리얼 부트로더 사용 (TX → PA10, RX → PA9, 이때 USB-C는 연결하지 말고 외부 전원)

**2026-11-21 시도 기록:** 손으로 데운 뒤에도 실패. 읽기(`-u`)는 16 KB를 정상으로 읽고, 전체 삭제(`-e all`)도 성공하지만, 쓰기(`-w`)는 처음 한 번 2 KB만 써지고 그 뒤로는 `--skipErase`로 2 KB씩 나눠 써도 모두 실패했습니다. 이 PC/케이블 조합에서는 DFU 쓰기가 안 되는 상태라, **ST-Link 또는 USB-UART로 플래싱**하는 걸 권장합니다. USB 3 포트 대신 USB 2 포트나 허브, 다른 케이블로 바꿔 보는 것도 방법입니다.

**추가 진단 (같은 날, USB 포트·케이블 교체 후):**
- CubeProgrammer는 0x08000000에서 시작하는 2 KB만 써지고, 다른 주소로 시작하는 쓰기는 모두 실패
- 실패 후 부트로더가 `dfuDNBUSY` 상태로 멈춰 있어서, 그 뒤 명령이 줄줄이 실패함 → **실패하면 DFU에 다시 진입(리셋)해야 함**
- dfu-util 0.11로 깨끗한 상태에서 시도: 삭제는 성공, 쓰기는 **약 600–700바이트를 보낸 뒤 데이터가 0으로 깨지거나 `LIBUSB_ERROR_PIPE`로 끊김** (전송 크기를 2048 → 256으로 줄여도 같음)
- 결론: PC → 보드 방향 USB 데이터가 전송 도중 깨짐 = USB 링크 불안정 (저온 HSI 문제와 일치). **ST-Link(SWD) 또는 USB-UART 시리얼 부트로더 권장** — 둘 다 USB 클럭과 무관합니다
- 2026-11-22: **새 Black Pill 보드(시리얼 3184358E3435)도 같은 패턴**: 첫 2 KB 전송 중 1,280바이트 뒤부터 0으로 깨짐 → 보드 불량보다 **환경(실내 온도)** 쪽이 유력. 부트로더는 **리셋 순간** 크리스털 주파수를 재므로 **보드를 충분히 데운 뒤 DFU에 진입**해야 함
- 2026-11-22: 새 보드를 충분히 데운 뒤 DFU에 진입해도 같은 쓰기 실패 → **USB DFU 포기, ST-Link로 진행**
- 2026-11-22: 도크 없이 노트북 본체 포트에 직접 연결해도 새 보드 DFU 쓰기 실패 → **USB DFU 중단, ST-Link 사용 결정**
- 2026-11-22 추가 시도 (새 보드): dfu-util `-t 64`로도 1,088바이트에서 실패. CubeProgrammer `--skipErase`로 512바이트씩 쓰면 0x08000200처럼 **0이 아닌 주소에도 쓸 수 있었음** (이전 보드의 "0 이외 주소 불가" 결론은 부트로더가 멈춘 상태에서 시험한 것이라 틀렸음). 하지만 진입할 때마다 768바이트씩 나눠 쓰는 자동 스크립트도 쓰기 오류가 무작위로 나서 실패 → 오류가 나면 섹터 0 전체를 지워야 해서 끝까지 못 씀. 재진입 감지가 부정확했을 수 있음(같은 진입 안에서 두 번째 조각을 쓴 경우가 있어 보임).
- 2026-11-22: **다른 노트북(삼성)에서도 USB DFU 플래싱 실패** → PC가 아니라 보드 쪽(부트로더의 USB 클럭: 25 MHz 크리스털 측정 / 온도) 문제로 판단. ST-Link 또는 UART로 진행

dfu-util 사용법 (DFU가 안정적인 환경에서):

```powershell
dfu-util-static.exe -a 0 -s 0x08000000:leave -D build\ecg_wrist.bin
```

연결 상태 확인:

```powershell
& "C:\Program Files\STMicroelectronics\STM32Cube\STM32CubeProgrammer\bin\STM32_Programmer_CLI.exe" -l
```

## 동작

| 상황 | 동작 |
|---|---|
| 전원 인가 | 초기화 후 **세션** 시작. 전극이 붙어 있고 1초 안정화가 끝나면 첫 파일 기록 |
| 전극 떨어짐 (LO+ High) | 현재 파일을 닫고 ADS1220 power-down. **유효하지 않은 데이터는 기록하지 않음.** AD8232는 켜둔 채 LO+만 감시 |
| 전극 다시 붙음 | ADS1220 재시작 → 1.5초 안정화 구간은 버림 → **새 파일**로 기록 재개 |
| KEY (PA0) 누름 | 세션 중이면 정지(파일 닫고 AD8232 셧다운), 정지 상태면 새 세션 시작, 에러 상태면 재시도 |
| **KEY를 누른 채 NRST(또는 전원 인가)** | HSI를 크리스털 기준으로 보정한 뒤 **ROM USB DFU 부트로더로 진입** → 펌웨어 업데이트 (`src/dfu_entry.c`). 보정하는 동안 LED가 잠깐 켜졌다 꺼짐 |
| 기록 중 | 2초마다 `f_sync`. 전원이 갑자기 끊겨도 최대 약 2초 분량만 잃습니다 |

한 세션의 파일들은 헤더에 같은 `session` 번호(세션 첫 파일의 번호)와 순서대로 `segment` 번호를 가져요. `seg_start_ms`가 세션 시작부터의 시각이라, 파일들을 같은 시간축에 다시 배치할 수 있습니다(파일 사이의 빈 시간 = 전극이 떨어져 있던 시간).

**전원을 끄기 전에 KEY를 눌러 정지하세요.** 그래야 마지막 파일 헤더에 실측 샘플레이트가 기록됩니다.

**리드오프 설정:** `src/ad8232.h`의 `AD8232_TWO_ELECTRODE`가 **현재 0**(3전극·DC 리드오프 — LO+/LO−, 개조 안 한 모듈 시험용)이에요. 2전극(AC 리드오프 — LO+만)으로 쓰려면 모듈을 개조하고([`../docs/AD8232_2ELECTRODE_MOD.md`](../docs/AD8232_2ELECTRODE_MOD.md)) 1로 바꾸세요.

### LED (PC13)

| 패턴 | 의미 |
|---|---|
| 1초마다 짧게 깜빡 | 유효 데이터 기록 중 |
| 2 Hz로 깜빡 | 세션 중이지만 **기록 안 함**: 전극 떨어짐, 또는 안정화 대기 |
| 3초마다 아주 짧게 깜빡 | 정지 상태 |
| N번 깜빡 → 쉼 반복 | 에러: **1** = HSE/PLL 클럭, **2** = ADS1220 응답 없음(레지스터 확인 실패), **3** = SD 카드 (없음, 마운트 실패, 쓰기 실패) |

## 파일 형식 (`ECG_nnnn.BIN`)

| 오프셋 | 내용 |
|---|---|
| 0 – 511 | 헤더 (`src/ecglog.h`의 `ecg_header_t`, **version 3**): magic `ECGWRST1`, 공칭 SPS, VREF, 샘플 수, 첫 샘플→마지막 샘플 시간 ms, 드롭 수, 링 버퍼 용량과 최고 사용량, **세션 번호, 구간 번호, 구간 시작 시각** |
| 512 – | 샘플마다 `uint32` 하나 (little endian) |

샘플 `uint32` 구조:

| 비트 | 내용 |
|---|---|
| 0 – 23 | ADS1220 코드 (24-bit 2의 보수). 전압 = code / 2²³ × 3.3 V |
| 27 | GAP: 이 샘플 바로 앞에서 버퍼 오버플로로 샘플이 빠짐 |

v3 파일에는 유효한 샘플만 들어 있어서, 예전 버전의 LO+/LO−/SETTLING 비트(24–26)는 항상 0이에요. 샘플레이트는 (샘플 수 − 1) / `duration_ms`로 계산합니다.

용량: 1000 SPS × 4 B = 4 KB/s ≈ 14 MB/시간

**링 버퍼 최고 사용량 (`buf_high_water`):** 기록하는 동안 SD 쓰기를 기다리며 버퍼에 쌓였던 샘플 수의 최대값이에요. 정상 종료할 때 기록되고, 변환 스크립트가 `ring buffer peak: 312 / 8192 samples (3.8 %, 316 ms of SD write backlog)`처럼 보여줍니다. 실제 카드로 오래 녹화해서 이 값이 수십 %까지 올라가면 더 빠른 카드로 바꾸거나 버퍼를 키우는 걸 검토하세요. 8192가 찍혔다면 오버플로가 난 것이고, `dropped`와 GAP 플래그를 확인하세요.

PC에서 CSV로 변환 (파일마다 CSV 하나, `time_s`는 세션 시작부터의 초. `--plot`은 한 세션의 파일들을 같은 시간축에 그리며 matplotlib 필요):

```powershell
python ..\tools\ecg_bin2csv.py "E:\ECG_*.BIN" --plot
```

## 구조

| 파일 | 역할 |
|---|---|
| `src/board.h` | 핀 맵 + GPIO 헬퍼 |
| `src/clock.c` | HSE 25 MHz → SYSCLK 96 MHz (APB2 96, APB1 48 MHz), SysTick 1 ms, DWT µs 지연 |
| `src/spi.c` | SPI 폴링 드라이버 |
| `src/ads1220.c` | ADS1220: 리셋, 레지스터 쓰기 후 읽어서 확인, START/POWERDOWN/재개, DRDY(PB0) → EXTI0 |
| `src/ad8232.c` | SDN(PA8) 출력, LO+(PB1)/LO−(PB10) 입력, 2전극/3전극 설정 |
| `src/acq.c` | DRDY 인터럽트: 안정화 → 기록 → 리드오프 시 ADC 정지 상태 머신. 유효 샘플과 구간 시작/끝 마커를 링 버퍼(8192 × 4 B)에 저장 |
| `src/sdcard.c` | SD/SDHC SPI 모드 드라이버 (SPI2, 초기화 375 kHz → 12 MHz). 512 B 블록은 **DMA1 Stream 4 (TX) + Stream 3 (RX)** 로 전송하고, 전송 중과 카드 busy 대기 중에는 CPU가 WFI로 잠 |
| `src/diskio.c` | FatFs ↔ sdcard 연결부 |
| `src/ecglog.c` | 구간 파일 생성, 512 B 섹터 단위 기록, 닫을 때 헤더 갱신 |
| `src/main.c` | 세션 상태 머신 (기록 / 정지 / 에러), 마커를 보고 파일 열기·닫기, KEY, LED |
| `vendor/` | CMSIS (Arm, ST), FatFs (elm-chan). FatFs `ffconf.h`는 3줄 수정(`ECG_Wrist` 주석) |

## 처음 테스트할 때 확인할 것

1. **ADS1220 응답:** LED가 2번씩 깜빡이면 SPI1 배선(PA4–PA7)과 ADS1220 전원을 확인하세요.
2. **SD 카드:** LED가 3번씩 깜빡이면 FAT32로 포맷됐는지, 3.3 V 모듈인지, SPI2 배선(PB12–PB15)을 확인하세요.
3. **리드오프:** 전극을 붙이지 않으면 2 Hz로 깜빡이고 파일이 생기지 않아야 합니다. 전극을 붙이면 1–1.5초 뒤 1초 간격 깜빡임으로 바뀌고 새 파일이 생깁니다. 2전극은 AD8232 회로를 AC 리드오프용으로 바꾼 뒤에 확인하세요.
4. **실측 샘플레이트:** 변환 스크립트 출력의 "measured SPS"가 약 988 ± 20 범위이면 정상입니다. "1000 SPS" 설정의 실제 레이트는 4.096 MHz ÷ 4144 = 988.4 SPS이고, 내부 오실레이터 오차가 ±2%입니다.

## 아직 하지 않은 것

- 하드웨어 실측 테스트를 하지 않았습니다 (빌드와 벡터 테이블, PC 변환 스크립트까지만 확인).
- RTC 시각 기록이 없어서 파일 시각은 FatFs 고정값(2026-01-01)입니다.
- 디지털 필터(60 Hz 노치, 대역통과)와 R 피크 검출은 아직 넣지 않았습니다. 지금은 원신호를 기록하고 PC에서 처리하는 구조입니다.
- 저전력 최적화(Stop 모드)는 아직 하지 않았습니다. 기록 중에는 WFI를 쓰고, SD 전송은 DMA로 처리합니다.
