# ADI AD8232 — 단일 리드 심박/ECG 아날로그 프론트엔드

[English](README.md) | **한국어**

출처: `datasheet/AD8232_datasheet.pdf` (Rev. A, SparkFun CDN 사본 — 최신판은 상위 `docs/README.md`의 ADI 링크 참고)

## 핵심 사양 (VS = 3 V, 25 °C)

| 항목 | 사양 |
|---|---|
| 용도 | 단일 리드 ECG / 생체전위 신호 조절 |
| 전원 | 단일 전원 2.0 – 3.5 V |
| 소비 전류 | 170 µA typ, SDN(셧다운) 핀 있음 |
| 전극 구성 | 2전극 또는 3전극 |
| 계측 증폭기 이득 | 100 V/V (DC 차단 기능 포함) |
| 반전지 전위 허용 | ±300 mV (DC 차동 입력 범위) |
| CMRR | 80 dB min / 86 dB typ (DC – 60 Hz) |
| 입력 바이어스 전류 | 50 pA typ, 200 pA max |
| 입력 임피던스 | 차동 10 GΩ ‖ 7.5 pF, 공통모드 5 GΩ ‖ 15 pF |
| 입력 노이즈 (RTI) | 100 nV/√Hz @1 kHz; 0.5 – 40 Hz 대역 14 µVp-p |
| 출력 | 레일투레일 (0.1 V – VS−0.1 V) |
| 필터 | 2극 HPF (조절 가능) + 범용 op amp로 3극 LPF 구성 가능 |
| 기타 | Fast restore, 리드오프 검출 (AC/DC), RLD 앰프, REFOUT 가상 그라운드 버퍼, RFI 필터, ESD 8 kV HBM |
| 패키지 | LFCSP-20, 4×4 mm |
| 온도 | 사양 보장 0 – 70 °C, 동작 −40 – +85 °C |

## 주요 핀

| 핀 | 기능 |
|---|---|
| OUT | 필터링·증폭된 ECG 아날로그 출력 (REFOUT 기준) |
| REFOUT | 가상 그라운드 (보통 VS/2) |
| LOD+, LOD− | 리드오프 검출 디지털 출력 |
| SDN | Low일 때 셧다운 |
| FR | Fast restore 활성화 |
| AC/DC | 리드오프 검출 방식 선택 |
| RLDFB / RLD | 우측 다리 구동 (3전극 구성) |

## 보드 (SparkFun 브레이크아웃 및 호환 모듈)

시중의 AD8232 모듈 대부분이 SparkFun 설계를 따릅니다. 회로도: [`board/SparkFun_AD8232_breakout_schematic.pdf`](https://github.com/sparkfun/AD8232_Heart_Rate_Monitor) (저장소에는 없음, SparkFun 원본 링크) (AD8232_Heart_Rate_Monitor v10, 2014-07-15). 아래는 이 회로도에서 직접 확인한 내용입니다. 갖고 계신 모듈이 클론이라면 부품 번호와 위치가 다를 수 있으니 실물과 대조하세요.

### 모듈 회로 (회로도 확인)

| 항목 | 모듈 구성 | 의미 |
|---|---|---|
| 헤더 JP3 | 1 GND, 2 3.3V, 3 OUTPUT, 4 LO−, 5 LO+, 6 SDN | |
| 전극 | LA → R3 180 kΩ → +IN, RA → R4 180 kΩ → −IN, RL → R5 360 kΩ → RLD | 3.5 mm 잭(JP2) 또는 패드(JP1) |
| 입력 바이어스 | R1, R2 10 MΩ → 공통 노드 → **R17 0 Ω → 3.3 V** | DC 리드오프용 풀업 (데이터시트 Fig. 50 구성) |
| R18 (DNP, 미실장) | 바이어스 노드 → **SW 노드** | RLD 연결 옵션이 **아님** |
| AC/DC | **R19 0 Ω → GND** (DC 모드). **R20 (DNP) → 3.3 V** 자리 있음 | R19 떼고 R20 채우면 AC 모드 |
| FR | 3.3 V | fast restore 사용 |
| 필터 | C4, C6 0.33 µF, R11, R13 10 MΩ, R12 1.4 MΩ, R6, R7 1 MΩ, C1 1.5 nF, C3 10 nF, R8 100 kΩ, R9 1 MΩ | 데이터시트 Fig. 66과 같음: 0.5–40 Hz, 이득 ≈1100 |
| REFIN | R10, R14 10 MΩ 분압 + C7 0.1 µF | 1.65 V |
| **SDN 풀업** | **R15 10 kΩ → 3.3 V (모듈에 이미 있음)** | 외부 풀업 필요 없음 |
| **출력 LED** | OUTPUT → R16 1 kΩ → 빨간 LED D1 → **SJ4 (LED DISABLE, 기본 연결)** → GND | 신호 피크가 LED 순방향 전압을 넘으면 출력에서 전류를 끌어가 파형이 왜곡될 수 있음 |

### 모듈을 그대로 쓸 때 (3전극)

개조 없이 바로 쓸 수 있고, 전체 신호 경로를 먼저 시험하기에 좋습니다.
- 전극: LA(왼팔/왼손목), RA(오른팔/오른손), RL(오른다리 또는 오른손목 아래쪽 등 세 번째 위치)
- 펌웨어: `firmware/src/ad8232.h`에서 `AD8232_TWO_ELECTRODE`를 **0**으로 (LO+/LO− 둘 다 사용)

### 2전극으로 개조 (손목 + 손가락)

**→ 단계별 가이드(그림 포함): [`../AD8232_2ELECTRODE_MOD.md`](../AD8232_2ELECTRODE_MOD.md)**

요약: ① R19 떼고 R20 브리지(AC 모드) ② R17 떼고 바이어스 노드 ↔ RL 핀 점퍼(RLD 바이어스) ③ SJ4 끊기(LED 분리) ④ LA = 왼손목, RA = 오른손 손가락 ⑤ 펌웨어 `AD8232_TWO_ELECTRODE 1`

설계 참고용 2전극 전체 회로도(직접 보드를 만들 때): [`../ad8232_2electrode_schematic.svg`](../ad8232_2electrode_schematic.svg)

## Black Pill 연결 예

| AD8232 모듈 | Black Pill |
|---|---|
| 3.3V / GND | 3.3V / GND |
| OUTPUT | ADS1220 AIN0 (이 프로젝트 배선, `../WIRING.md`) |
| LO+ / LO− | PB1 / PB10 (GPIO 입력). 2전극(AC 모드)에서는 LO+만 사용 |
| SDN | PA8 (GPIO 출력). 풀업은 모듈의 R15 10 kΩ이 이미 담당 |

자세한 내용은 `../WIRING.md`에 있습니다.

- 이 프로젝트는 2전극(손목 + 손가락)입니다. RLD 전극이 없어서 CMRR이 떨어지므로, 10 MΩ 바이어스 저항을 RLD에 연결해 공통모드를 억제하고 MCU 또는 PC에서 60 Hz 노치 필터를 함께 쓰세요. 회로는 `../WIRING.md`의 "2전극 구성"을 보세요.
