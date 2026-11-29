# STM32F411 Black Pill (WeAct MiniF4x1 V3.1)

[English](README.md) | **한국어**

출처: `datasheet/STM32F411xC_xE_datasheet_DS10314.pdf` (Rev 7), `board/BlackPill_V3.1_schematic.pdf`

## MCU: STM32F411CEU6 (UFQFPN48)

| 항목 | 사양 |
|---|---|
| 코어 | Arm Cortex-M4 + FPU (단정밀도), DSP 명령어, MPU, ART 가속기 |
| 클럭 | 최대 100 MHz, 125 DMIPS |
| 메모리 | Flash 512 KB / SRAM 128 KB |
| 전원 | 1.7 – 3.6 V (보드에서는 3.3 V) |
| ADC | 12-bit ×1, 최대 2.4 MSPS, 최대 16채널 (**DAC 없음**) |
| DMA | 16 스트림 (FIFO, 버스트 지원) |
| 타이머 | 최대 11개 (16-bit ×6, 32-bit ×2, 워치독 ×2, SysTick) |
| 통신 | I2C ×3, USART ×3, SPI/I2S ×5 (최대 50 Mbit/s), SDIO, USB 2.0 FS OTG (PHY 내장) |
| 기타 | CRC, 96-bit 고유 ID, RTC (VBAT 1 µA) |

### 소비 전류 (데이터시트 1페이지, 25 °C 기준)

| 모드 | 전류 |
|---|---|
| Run | 100 µA/MHz (주변장치 꺼진 상태) → 100 MHz에서 약 10 mA |
| Stop (Flash Stop, 빠른 복귀) | 42 µA typ |
| Stop (Flash Deep power-down) | 9 µA typ |
| Standby (RTC 없음, 1.7 V) | 1.8 µA |

> 웨어러블 배터리 수명을 계산할 때는 보드의 LDO 대기 전류와 전원 LED도 함께 따져야 합니다 (아래 참고).

## 보드 (V3.1 회로도 기준)

| 기능 | 핀 / 부품 |
|---|---|
| HSE 크리스털 | 25 MHz (PH0/PH1) |
| LSE 크리스털 | 32.768 kHz (PC14/PC15), RTC용 |
| 사용자 LED | PC13 (파란색) |
| 전원 LED | 빨간색 (3.3 V에 상시 연결) |
| 사용자 버튼 | PA0 (KEY) |
| BOOT0 / NRST | 버튼 각각 1개 |
| USB Type-C | PA11 (D−), PA12 (D+), CC 5.1 kΩ 풀다운 |
| SWD 헤더 | 3.3V, SWDIO (PA13), SWCLK (PA14), GND |
| 전원 | USB 5 V → SOT23 LDO → 3.3 V (보드 버전에 따라 ME6231 또는 AP7343D) |
| 옵션 SPI 플래시 (미실장) | W25Qxx: CS=PA4, SCK=PA5, MISO=PA6, MOSI=PA7 |

- 헤더에 나와 있는 핀: PA0–PA15, PB0–PB10, PB12–PB15, PC13–PC15, 5V, 3.3V, GND, VBAT, NRST
- 옵션 플래시 패드는 **PA4–PA7(SPI1)** 과 같은 핀입니다. 이 프로젝트에서는 ADS1220을 SPI1에 연결하므로 **플래시를 실장하면 안 됩니다** (`../WIRING.md` 참고).

## V3.0 보드 (실제 사용 중인 보드 표기, 2026-11-23 확인)

`board/BlackPill_V3.0_schematic.pdf`와 V3.1을 비교한 결과, 이 프로젝트에 관련된 부분은 **같습니다**: HSE 25 MHz(부하 8 pF ×2), LED PC13(Low = 켜짐), 버튼 PA0(330 Ω 직렬, Low = 눌림), USB PA11/PA12, SWD 헤더(3.3V · SWDIO · SWCLK · GND). → **펌웨어 수정 없이 V3.0에서 동작.**
USB DFU 쓰기 실패는 설계 차이가 아니라 부품 품질(복제 보드 가능성) 쪽으로 보이며, 같은 V3.0 보드의 커뮤니티 사례에서도 SWD로는 정상 기록됨.

### WeAct F4x1 보드의 알려진 DFU 문제 (커뮤니티 보고, 2026-11-23 조사)

- 공식 정오표는 없지만 V2.0/V3.0에서 **DFU 불안정(진입 실패, 쓰기 실패)**이 반복 보고됨. 같은 V3.0에서 "삭제는 되고 쓰기 실패, SWD는 정상" 사례 있음
- 유력한 메커니즘: ST 부트로더가 **HSI로 외부 크리스털 주파수를 측정**해 USB 클럭을 설정하는데, 25/26 MHz를 구분하려면 HSI가 약 ±2% 이내여야 함. V3.0 보드들의 HSI를 잰 사례에서 ±1.2%인 보드와 **3% 넘게 틀어진 보드**가 있었음 → 클럭이 어긋나면 짧은 명령은 되고 긴 전송에서 패킷 손실. HSI가 온도에 따라 변해서 "칩을 데우라"는 WeAct 안내가 나옴
- PA10(USART1 RX)이 떠 있으면 진입이 불안정 → GND 등에 고정
- V3.1의 변경점은 USB 호스트 전원 관련이라 DFU와는 무관
- 우회 방법: **SWD(ST-Link)**

### 이 프로젝트 보드의 필수 개조 (2026-11-23)

- **A10(PA10) ↔ GND 연결 유지** — ROM 부트로더 진입 안정화 (PA10은 USART1 RX라 떠 있으면 잡음으로 USART가 선택됨). ECG 펌웨어는 PA10을 쓰지 않음. UART가 필요하면 10 kΩ 풀다운으로 대체
- 펌웨어 업데이트는 **KEY + NRST** (HSI 보정 후 DFU). BOOT0 사용 금지 — `../../firmware/FLASHING.md`

## 개발 메모

- 펌웨어 업로드: ST-Link (SWD), 또는 USB DFU (BOOT0을 누른 채로 NRST를 눌렀다 떼기)
- 100 MHz 설정 예: HSE 25 MHz → PLLM=25, PLLN=200, PLLP=2 (USB 48 MHz가 필요하면 PLLN=192, PLLQ=4 → 96 MHz)
- 레지스터 단위 설명(ADC, SPI, DMA, 저전력 모드)은 `reference/RM0383...pdf` 참고
