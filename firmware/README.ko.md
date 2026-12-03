# ECG_Wrist 펌웨어

[English](README.md) | **한국어**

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

결과물: `build/ecg_wrist.elf`, `build/ecg_wrist.bin`, `build/ecg_wrist.hex` (Flash 약 13 KB, RAM 약 42 KB)

## 플래싱 (KEY + NRST → USB DFU)

**자세한 방법과 문제 해결 기록: [FLASHING.md](FLASHING.md)**

1. **KEY를 누른 채 NRST**를 눌렀다 뗍니다 → 펌웨어가 HSI를 보정하고 ROM USB DFU 부트로더로 진입
2. 쓰기:

```powershell
& "C:\Program Files\STMicroelectronics\STM32Cube\STM32CubeProgrammerbin\STM32_Programmer_CLI.exe" -c port=usb1 -w build\ecg_wrist.hex -v
```

3. NRST를 눌러 실행

**BOOT0으로 DFU에 들어가지 마세요** (이 보드는 HSI가 약 +4.5% 빨라서 BOOT0 경로에서는 USB 쓰기가 실패). **A10(PA10)–GND 연결 유지.** 앱이 망가졌을 때 복구 방법은 FLASHING.md와 [`tools/hsi_trim_dfu`](tools/hsi_trim_dfu/README.ko.md)에 있습니다. ST-Link(SWD)는 쓰지 않기로 했습니다.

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

## 플래싱 문제 해결 (요약)

2026-11-21–23에 USB DFU 쓰기가 계속 실패했습니다 (연결·읽기·삭제는 되고 쓰기만 실패). 원인은 첫 번째 보드의 **HSI가 약 +4.5% 빠른 것**이었습니다. ROM 부트로더가 HSI로 25 MHz 크리스털을 재다가 24 MHz로 잘못 읽어 USB 클럭이 어긋났습니다. 펌웨어의 `src/dfu_entry.c`가 HSI를 보정한 뒤 부트로더로 점프해서 해결했습니다. 전체 기록은 [FLASHING.md](FLASHING.md), 정리한 글은 [`../docs/blog/`](../docs/blog/)에 있습니다.

연결 상태 확인:

```powershell
& "C:\Program Files\STMicroelectronics\STM32Cube\STM32CubeProgrammerbin\STM32_Programmer_CLI.exe" -l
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

**리드오프 설정:** `src/ad8232.h`의 `AD8232_TWO_ELECTRODE`가 **현재 1**(2026-11-29부터)이에요. 2전극(왼손목 + 오른손 손가락)·AC 리드오프 — LO+만 사용하고, 개조한 모듈이 필요해요([`../docs/AD8232_2ELECTRODE_MOD.md`](../docs/AD8232_2ELECTRODE_MOD.md)). 개조하지 않은 모듈로 시험할 때는 0(3전극·DC 리드오프 — LO+/LO−)으로 되돌리세요.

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

- 하드웨어 시험 (2026-11-23): ADS1220 통신, SD 기록(샘플 누락 0), 리드오프 구간 분할, KEY DFU는 확인했습니다. 깨끗한 심전도 파형은 아직 얻지 못했습니다 (전극 접촉 문제로 추정, [`../WORKLOG.md`](../WORKLOG.md)).
- RTC 시각 기록이 없어서 파일 시각은 FatFs 고정값(2026-01-01)입니다.
- 디지털 필터(60 Hz 노치, 대역통과)와 R 피크 검출은 펌웨어에 넣지 않았습니다. 원신호를 기록하고 PC에서 처리합니다 ([`../algorithm/`](../algorithm/), [`../docs/ALGORITHMS.md`](../docs/ALGORITHMS.md)). PC 쪽에서 펌웨어용 실시간 필터 계수를 C 표로 뽑을 수 있습니다 (`--export-c`).
- 저전력 최적화(Stop 모드)는 아직 하지 않았습니다. 기록 중에는 WFI를 쓰고, SD 전송은 DMA로 처리합니다.
