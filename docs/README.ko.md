# ECG_Wrist 기술 문서 모음

[English](README.md) | **한국어**

손목형 ECG 프로젝트에 쓰는 세 부품의 데이터시트·레퍼런스·보드 자료입니다.
부품별 폴더의 `README.md`에 핵심 사양 요약이 있습니다.

배선과 ADS1220 레지스터 설정은 [`WIRING.md`](WIRING.md)에 있습니다.

**AD8232 모듈 2전극 개조 가이드: [`AD8232_2ELECTRODE_MOD.md`](AD8232_2ELECTRODE_MOD.md)**

```
docs/
├── AD8232_2ELECTRODE_MOD.md  AD8232 모듈 2전극 개조 단계 (그림 포함)
├── WIRING.md                 모듈 간 배선표 + 설정·검토 메모
├── wiring_schematic.svg      배선도 (rev. 2: AD8232 LO+/LO−/SDN 포함)
├── ad8232_2electrode_schematic.svg  AD8232 2전극 회로도 (Fig. 62 입력부 + Fig. 66 필터)
├── 01_STM32F411_BlackPill/   MCU 보드 (WeAct Black Pill V3.1, STM32F411CEU6)
│   ├── datasheet/            칩 데이터시트 (전기적 특성, 핀 기능, 패키지)
│   ├── reference/            레퍼런스 매뉴얼 (레지스터 단위 주변장치 설명)
│   └── board/                보드 회로도, 핀맵, 외형도, 3D(STEP)
│       └── components/       보드 위 LDO, 옵션 SPI 플래시 데이터시트
├── 02_ADS1220/               24-bit 델타-시그마 ADC (TI)
│   └── datasheet/
├── 03_AD8232/                단일 리드 ECG 아날로그 프론트엔드 (ADI)
│   ├── datasheet/
│   └── board/                SparkFun 모듈 회로도, 개조 단계 그림(mod_step*.png)
└── 04_ESP32C3_SuperMini/     (주문 취소, 참고용) ESP32-C3 조사 내용
```

## 파일 목록

| 부품 | 파일 | 문서 | 판 | 출처 |
|---|---|---|---|---|
| STM32F411 | `datasheet/STM32F411xC_xE_datasheet_DS10314.pdf` | 데이터시트 (149p) | Rev 7 | ST (WeAct GitHub 사본) |
| STM32F411 | `reference/RM0383_STM32F411_reference_manual.pdf` | 레퍼런스 매뉴얼 (844p) | Rev 3 | ST (WeAct GitHub 사본) |
| Black Pill | `board/BlackPill_V3.1_schematic.pdf` | 회로도 | V3.1 | WeAct Studio |
| Black Pill | `board/BlackPill_V3.0_schematic.pdf` | 회로도 (**실제 사용 보드 표기**) | V3.0 | WeAct Studio |
| Black Pill | `board/BlackPill_V2.0+_pinout.pdf` | 핀 배치도 | V2.0+ | WeAct Studio |
| Black Pill | `board/BlackPill_V3.1_board_outline.pdf` | 외형·치수 | V3.1 | WeAct Studio |
| Black Pill | `board/BlackPill_V3.1_3D.step` | 3D 모델 (케이스 설계용) | V3.1 | WeAct Studio |
| Black Pill | `board/components/*.pdf` | 3.3V LDO (ME6231 / AP7343D), W25Q64 플래시 | – | WeAct Studio |
| ADS1220 | `datasheet/ADS1220_datasheet_SBAS501.pdf` | 데이터시트 (78p) | SBAS501D (2026-05) | TI |
| AD8232 | `datasheet/AD8232_datasheet.pdf` | 데이터시트 (28p) | Rev. A | ADI (SparkFun CDN 사본) |
| AD8232 모듈 | `board/SparkFun_AD8232_breakout_schematic.pdf` | 모듈 회로도 (2전극 개조 정보는 `03_AD8232/README.md`) | v10 (2014-07) | SparkFun |

## 받지 못한 문서 (직접 다운로드 필요)

자동 다운로드 시 st.com과 analog.com이 응답하지 않았던 문서들입니다. 필요하면 브라우저로 받으세요.

- **ES0287** STM32F411 에라타: https://www.st.com/resource/en/errata_sheet/es0287-stm32f411xc-and-stm32f411xe-device-errata-stmicroelectronics.pdf
- **PM0214** Cortex-M4 프로그래밍 매뉴얼 (FPU/DSP 명령어): https://www.st.com/resource/en/programming_manual/pm0214-stm32-cortexm4-mcus-and-mpus-programming-manual-stmicroelectronics.pdf
- **AD8232 최신판** 데이터시트 (ADI 공식): https://www.analog.com/media/en/technical-documentation/data-sheets/ad8232.pdf

## 원본 링크

- WeAct Black Pill 저장소: https://github.com/WeActStudio/WeActStudio.MiniSTM32F4x1
- ST STM32F411CE 제품 페이지: https://www.st.com/en/microcontrollers-microprocessors/stm32f411ce.html
- TI ADS1220 제품 페이지: https://www.ti.com/product/ADS1220
- ADI AD8232 제품 페이지: https://www.analog.com/en/products/ad8232.html
- SparkFun AD8232 저장소: https://github.com/sparkfun/AD8232_Heart_Rate_Monitor

_수집일: 2026-11-21_
