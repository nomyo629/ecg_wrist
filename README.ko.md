# ECG_Wrist

[English](README.md) | **한국어**

![첫 기록: 60 Hz 잡음 제거 후 심박](docs/results/ecg_0007_filtered.png)

*이 장치로 처음 기록한 심전도 (2026-11-23): 60 Hz 전원 잡음을 걸러낸 뒤 76 bpm 박동. 자세한 설명과 한계: [docs/results/](docs/results/README.md)*

손목형 심전도(ECG) 기록 장치: **AD8232** (아날로그 프론트엔드) → **ADS1220** (24-bit ADC, 1000 SPS) → **STM32F411 Black Pill** → **microSD**

## 바로 가기

| 찾는 것 | 문서 |
|---|---|
| **AD8232 모듈 2전극 개조 (단계별, 그림 포함)** | [docs/AD8232_2ELECTRODE_MOD.md](docs/AD8232_2ELECTRODE_MOD.md) |
| 모듈 간 배선표, ADS1220 레지스터 설정, 2전극 회로 원리 | [docs/WIRING.md](docs/WIRING.md) |
| 배선도 (AD8232 · ADS1220 · Black Pill · microSD) | [docs/wiring_schematic.svg](docs/wiring_schematic.svg) |
| AD8232 2전극 전체 회로도 (직접 보드를 만들 때) | [docs/ad8232_2electrode_schematic.svg](docs/ad8232_2electrode_schematic.svg) |
| **CubeProgrammer로 펌웨어 올리기 (GUI, 단계별)** | [firmware/FLASHING.md](firmware/FLASHING.md) |
| 펌웨어 빌드 · 동작 · 파일 형식 · LED 의미 | [firmware/README.md](firmware/README.md) |
| 플래싱이 안 될 때 (DFU 오류) | [firmware/README.md → 플래싱 문제 해결](firmware/README.md#플래싱-문제-해결) |
| **블로그 글: Black Pill DFU를 HSI 보정으로 살린 과정** | [한국어](docs/blog/stm32f411_dfu_hsi_rescue_ko.md) · [English](docs/blog/stm32f411_dfu_hsi_rescue_en.md) |
| SD 기록 파일을 CSV · 그래프로 변환 | [tools/ecg_bin2csv.py](tools/ecg_bin2csv.py) |
| **심전도 분석 알고리즘 (QRS 검출, HRV, 신호 품질, 이상 탐지, 부정맥 12종)** | [docs/ALGORITHMS.md](docs/ALGORITHMS.md) · 실행: `python algorithm/ecg_analyze.py 파일.BIN --plot out.png` |
| **첫 기록 분석 그래프** | [docs/results/README.md](docs/results/README.md) |
| 데이터시트 · 레퍼런스 매뉴얼 · 모듈 회로도 모음 | [docs/README.md](docs/README.md) |
| 부품별 사양 요약 | [Black Pill](docs/01_STM32F411_BlackPill/README.md) · [ADS1220](docs/02_ADS1220/README.md) · [AD8232](docs/03_AD8232/README.md) |

## 현재 상태 (2026-11-23 종료 시점)

**자세한 경과와 다음 할 일: [WORKLOG.md](WORKLOG.md)**

- **보드:** 첫 번째 Black Pill (SN 3193356A3435) — 주 개발 보드. **A10–GND 연결 필수**
- **업데이트:** KEY + NRST → HSI 보정 → USB DFU (BOOT0 사용 금지). 원인은 이 보드의 HSI +4.5% 오차
- **펌웨어:** ECG 기록 + KEY DFU + 부팅 시 ADC 진단, 3전극 설정 (`AD8232_TWO_ELECTRODE 0`)
- **동작 확인됨:** ADS1220 SPI 통신, SD 기록, 구간 분할, 샘플 누락 0
- **AD8232:** 출력이 전극 붙임 1.65 V / 뗌 0.5 V로 정상. 모듈은 개조 전 (3전극)
- **남은 문제:** 전극을 붙이고 다시 켰을 때 진단·기록이 갱신되지 않음 (SD 인식 의심, LED 패턴 미확인), LO+/LO− 신호 확인 필요
- 검토 후 보류: 정품 ST-Link·NUCLEO, ESP32-C3 (주문 취소)

## 폴더

```
ECG_Wrist/
├── docs/       데이터시트, 배선, 회로도, 개조 가이드
├── firmware/   STM32F411 펌웨어 (CMake + Arm GNU Toolchain, CMSIS, FatFs)
└── tools/      PC용 변환 스크립트
```
