# STM32CubeProgrammer로 펌웨어 올리기 (GUI)

대상: WeAct Black Pill (STM32F411CEU6) · 파일: `firmware/build/ecg_wrist.bin` (또는 `ecg_wrist.hex`)
CubeProgrammer 위치: `C:\Program Files\STMicroelectronics\STM32Cube\STM32CubeProgrammer\bin\STM32CubeProgrammer.exe`

연결 방법은 세 가지이고, **화면 오른쪽 위에서 연결 방식만 다르고 나머지 과정은 같습니다.**

| 방법 | 필요한 것 | 이 보드에서 |
|---|---|---|
| **ST-Link (SWD)** | ST-Link V2 + 점퍼선 4개 | **가장 확실** |
| **UART** | USB-UART 어댑터 (CH340, CP2102 등) | USB 클럭 문제와 무관해서 안정적 |
| **USB (DFU)** | USB-C 케이블만 | 이 보드에서는 쓰기 도중 실패함 (아래 "문제 해결") |

---

## 0. 다른 PC에서 올릴 때 (예: 삼성 노트북)

**플래싱만 한다면** 빌드 도구는 필요 없습니다.

1. 그 PC에 **STM32CubeProgrammer**를 설치합니다 (ST 공식 사이트, 무료 계정 필요). 설치할 때 USB/ST-Link 드라이버도 같이 설치하세요.
2. 이 PC의 `C:\codes\ECG_Wrist\firmware\build\ecg_wrist.hex` (또는 `.bin`)를 USB 메모리 등으로 복사합니다.
   - `.hex`를 쓰면 주소(0x08000000)를 입력하지 않아도 됩니다.
   - 2026-11-22 빌드 (3전극 설정): `ecg_wrist.bin` SHA-256 `c7aa3616…1fde3f`, `ecg_wrist.hex` SHA-256 `7702b681…93e2d6`
3. 아래 1–4단계대로 올립니다.

**그 PC에서 코드도 고치고 빌드하려면** [README.md → 다른 PC에 개발 환경 만들기](README.md#다른-pc에-개발-환경-만들기)를 보세요.

## 1. 보드 준비

### ST-Link

| ST-Link | Black Pill (끝쪽 4핀 SWD 헤더) |
|---|---|
| 3.3V | 3V3 |
| SWDIO | DIO (PA13) |
| SWCLK | SCK (PA14) |
| GND | GND |

- Black Pill의 SWD 헤더는 **USB-C 반대쪽 끝의 4핀**입니다. 핀 순서는 보드에 인쇄된 글자(3V3 · DIO · SCK · GND)를 보고 맞추세요.
- 흔한 **USB 스틱형 ST-Link V2(클론)**는 10핀 헤더이고, 케이스에 핀 이름이 인쇄돼 있습니다. 대표적인 배치는 아래와 같지만 제품마다 다를 수 있으니 **반드시 케이스 인쇄를 확인**하세요.

  ```
  1 RST    2 SWCLK
  3 SWIM   4 SWDIO
  5 GND    6 GND
  7 3.3V   8 3.3V
  9 5.0V  10 5.0V
  ```

  → **SWCLK, SWDIO, GND, 3.3V** 4개만 씁니다. **5.0V와 SWIM은 연결하지 마세요.**
- **핀 위치 확인 방법** (커넥터의 홈만 보고 정하지 마세요 — 클론마다 다를 수 있음):
  1. 케이스에 인쇄된 표가 **커넥터 핀 배치와 같은 모양**인지 봅니다. 보통 2열 표의 각 칸이 바로 옆 핀에 해당합니다.
  2. 커넥터 옆의 **작은 삼각형(▲)이나 `1` 표시**가 1번 핀입니다.
  3. **멀티미터로 확인 (가장 확실):** ST-Link를 PC에 꽂은 상태에서
     - USB 커넥터의 금속 외피와 **도통(삐 소리)**되는 핀 → **GND**
     - GND 기준으로 **약 3.3 V**가 나오는 핀 → **3.3V**, 약 5 V → **5.0V** (이 핀은 쓰지 않음)
     - GND와 3.3V 위치를 찾으면, 인쇄된 표와 맞춰서 SWDIO와 SWCLK 위치를 정합니다
- **이 프로젝트의 클론 ST-Link (2026-11-22 확인):** 멀티미터 도통 시험에서 **5번과 6번이 서로 통함(= 둘 다 GND)** → **케이스 인쇄가 맞음.** Amazon 판매 페이지 그림(2 SWDIO, 3·4 GND, 6 SWCLK)은 이 제품과 다릅니다. 같은 상품이라도 내부가 다를 수 있으니 **반드시 도통 시험으로 확인**하세요.
- **4핀 하우징(일체형 점퍼)을 쓸 때:** **짝수 줄 2 · 4 · 6 · 8번 = SWCLK · SWDIO · GND · 3.3V**에 꽂고, 10번(5.0V) 칸은 비웁니다.
  - 홀수 줄(1 · 3 · 5 · 7 = RST · SWIM · GND · 3.3V)에 꽂으면 **전원은 들어가는데 타깃은 안 보입니다** (GND와 3.3V는 두 줄 모두 같은 칸이라서).
  - 어느 줄인지 모르겠으면, 5.0V 칸을 비운 상태로 **줄만 바꿔 꽂아 보는 것은 안전**합니다.
  - 2026-11-22 이 프로젝트의 배선 (색은 해당 점퍼 기준, 케이스 인쇄 기준): ST-Link 2 SWCLK = **주황 → SWSCK**, 4 SWDIO = **빨강 → SWDIO**, 6 GND = **노랑 → GND**, 8 3.3V = **갈색 → 3V3**
- **전원은 한쪽에서만** 넣는 것을 권장합니다:
  - **플래싱만 할 때:** ST-Link 3.3V를 연결하고 보드의 USB-C는 뺍니다.
  - **AD8232 · ADS1220 · SD 카드까지 붙여서 돌릴 때:** ST-Link 3.3V는 빼고(GND · SWDIO · SWCLK 3개만), 보드는 USB-C로 전원을 넣습니다. 클론 ST-Link의 3.3 V는 전류 여유가 작아서 SD 카드 쓰기 전류를 감당하지 못할 수 있습니다.
- 부트로더 모드로 들어갈 필요 없습니다.

### UART

| USB-UART 어댑터 | Black Pill |
|---|---|
| TX | **PA10** |
| RX | **PA9** |
| GND | GND |
| 3.3V | 3V3 |

- **보드의 USB-C는 빼고**, 어댑터의 3.3 V로 전원을 넣습니다 (WeAct 권장).
- 어댑터의 전압 설정이 3.3 V인지 확인하세요 (5 V 아님).
- **부트로더 모드로 진입:** BOOT0 버튼을 누른 채 → NRST 버튼을 눌렀다 떼고 → 0.5초 뒤 BOOT0을 뗍니다.

### USB (DFU)

- USB-C로 PC에 연결하고, 위와 같이 **부트로더 모드로 진입**합니다.
- 장치 관리자에 "STM32 BOOTLOADER"가 보이면 정상입니다.

## 2. 연결 (Connect)

1. CubeProgrammer를 실행합니다.
2. 화면 **오른쪽 위**의 연결 방식 드롭다운에서 선택합니다.

| 선택 | 설정 |
|---|---|
| **ST-LINK** | Port: `SWD` · Frequency: `4000` kHz (불안정하면 `1000`) · Mode: `Normal` · Reset mode: `Software reset` |
| **UART** | Port: `COMx` (새로고침 버튼으로 찾기) · Baudrate: `115200` · Parity: `Even` · Data bits: `8` · Stop bits: `1` · Flow control: `Off` |
| **USB** | Port: `USB1` (안 보이면 새로고침 버튼) |

3. 초록색 **Connect** 버튼을 누릅니다.
4. 아래 로그에 `Device name: STM32F411xC/E`가 나오고 버튼이 "Disconnect"로 바뀌면 연결된 것입니다.

## 3. 쓰기 (Erasing & Programming)

1. 왼쪽 세로 메뉴에서 **두 번째 아이콘(Erasing & programming, 아래 화살표 모양)**을 누릅니다.
2. **File path** → `Browse`로 `C:\codes\ECG_Wrist\firmware\build\ecg_wrist.bin`을 고릅니다.
3. **Start address**: `0x08000000`
   - `.hex` 파일을 고르면 주소가 파일 안에 있어서 입력하지 않아도 됩니다.
4. 옵션:
   - ☑ **Verify programming** (쓴 뒤 다시 읽어서 비교) — 켜기
   - ☑ **Run after programming** — 켜면 다 쓴 뒤 바로 실행 (ST-Link일 때 편함)
   - ☐ **Skip flash erase before programming** — **끄기** (지우지 않으면 쓰기가 틀어짐)
5. **Start Programming**을 누릅니다.
6. `File download complete`와 (Verify를 켰다면) `Download verified successfully` 메시지가 나오면 성공입니다.

## 4. 실행

- **ST-Link:** "Run after programming"을 켰다면 바로 실행됩니다. 아니면 Disconnect 후 NRST를 누릅니다.
- **UART / USB:** Disconnect → **BOOT0을 누르지 않은 상태에서 NRST**를 누르면 펌웨어가 실행됩니다.

정상 동작 확인 (보드의 파란 LED, PC13):

| LED | 의미 |
|---|---|
| 2 Hz 깜빡임 | 정상. 세션 중이지만 전극이 안 붙었거나 안정화 대기 |
| 1초마다 짧게 깜빡 | 정상. 유효 데이터 기록 중 |
| 2번 깜빡 → 쉼 반복 | ADS1220 응답 없음 (SPI1 배선 PA4–PA7, 전원 확인) |
| 3번 깜빡 → 쉼 반복 | SD 카드 문제 (카드 없음, FAT32 아님, SPI2 배선 PB12–PB15) |
| 1번 깜빡 → 쉼 반복 | 25 MHz 크리스털/클럭 시작 실패 |

자세한 동작은 [`README.md`](README.md)를 보세요.

---

## 문제 해결

| 증상 | 원인 / 해결 |
|---|---|
| USB에서 `Write failed at address: 0x8000800` 또는 `failed to download Segment[0]` | 저온에서 F411 부트로더의 USB 클럭이 틀어지는 문제 (WeAct 공식 안내). MCU를 손으로 데운 뒤 다시 시도. 이 보드는 데운 뒤에도 실패했으므로 **ST-Link나 UART를 쓰세요** |
| USB에서 한 번 실패한 뒤 다음 시도도 계속 실패 | 부트로더가 쓰기 도중 상태(dfuDNBUSY)로 멈춤 → **BOOT0 + NRST로 부트로더에 다시 진입**한 뒤 재시도 |
| ST-Link는 보이는데 타깃이 안 보임 (`No STM32 target found`, `Unable to get core ID`) | 아래 "ST-Link 타깃 연결 안 될 때" 순서대로 |
| UART로 연결이 안 됨 | TX/RX 교차 확인 (어댑터 TX → PA10), Parity `Even`, 부트로더 모드 진입 확인, USB-C 분리 |
| 쓰기는 됐는데 LED가 전혀 안 깜빡임 | BOOT0을 누른 채로 리셋하지 않았는지 확인. Verify 결과 확인 |

### USB DFU 쓰기가 중간에 실패할 때 (2026-11-22 조사)

- **보드는 망가지지 않습니다.** BOOT0 모드의 ST 부트로더는 ROM에 있어서 플래시 내용과 상관없이 항상 진입할 수 있습니다.
- 커뮤니티에서 찾은 시도 순서:
  1. **PA10을 GND에 연결한 채 DFU 진입 → 쓰기.** 안 되면 **PA10을 3V3에** 연결하고 다시. (부트로더가 UART RX인 PA10의 잡음에 반응하는 문제. 원래는 DFU가 아예 안 잡힐 때의 해결책이라 중간 실패에 맞는지는 불확실)
     - 2026-11-22 시험 결과: **A10을 GND에 묶으면 DFU 진입은 안정적**(사용자 관찰)이지만, **쓰기는 여전히 첫 블록에서 실패** → 진입 문제와 쓰기 문제는 원인이 다름
     - 2026-11-22 수동 나눠 쓰기 (진입 1회당 512바이트, 이전 보드): 조각 1·2 성공, 조각 3에서 **마지막 64바이트(USB 패킷 1개)가 0으로 써짐** → USB 패킷이 무작위로 사라지고 부트로더가 그 자리를 0으로 채워 씀. 실패하면 섹터 전체를 지워야 해서 나눠 쓰기로는 끝까지 가기 어려움 (조각당 성공률 80%면 22조각 연속 성공 확률 1% 미만)
     - **AN2606 Rev 40 (STM32F411 부트로더, Table 60) 확인:** 부트로더가 감시하는 통로는 USART1(RX = **PA10**), USART2(RX = PD6 — 48핀 패키지에는 없음), SPI1–3(부트로더가 **내부 풀다운** 사용), I2C1–3(정확한 주소 필요), USB DFU(PA11/PA12). → **Black Pill에서 잡음에 민감한 핀은 PA10 하나**. DFU가 선택되면 USB 클럭은 외부 크리스털(4–26 MHz, 1 MHz 배수)에서 만들고, 플래시는 1바이트 단위로 씀
     - 2026-11-22 재시도 (도크 제거 + 충전기 분리·배터리 동작 + 본체 포트 직결 + A10–GND): 조각 1 성공, **조각 2에서 다시 패킷 손실** → 이 환경에서 USB DFU로 끝까지 쓰기는 사실상 불가로 판단, **ST-Link로 진행**
  2. **USB 허브를 거쳐 연결** — PC/포트에 따라 쓰기 에러가 달라지고 허브를 거치면 된 사례가 있음
  3. **DfuSe Demo + STTub30 드라이버** — CubeProgrammer(WinUSB)는 실패하는데 DfuSe Demo는 된 사례가 있음
  4. 보드 핀에 연결된 다른 것(센서 등)을 모두 떼고 시도
  5. 그래도 안 되면 **SWD(ST-Link)** — 같은 증상의 WeAct F411 보드에서도 SWD로는 정상으로 써짐

### Black Pill을 SWD 없이 살리기: USART 부트로더 (AN2606 근거, 2026-11-23)

- **원인 (AN2606 Rev 40, Table 60, 30.1–30.2절):** DFU 부트로더는 HSI로 시작해 **TIM11로 HSE 주파수를 측정**(1 MHz 배수, 4–26 MHz)하고 그 값으로 USB 클럭을 만듦. HSI가 틀어지면 25 MHz를 잘못 판별 → USB 클럭 어긋남 → 패킷 손실
- **해결:** "The system clock is derived from the embedded internal high-speed RC for **USARTx**, I2Cx and SPIx bootloaders" → **USART 부트로더는 HSE를 쓰지 않음.** 또 첫 바이트 0x7F로 보레이트를 자동 감지하므로 HSI 오차의 영향이 작음
- **준비:** USB-UART 변환기(CH340/CP2102) — 또는 ESP32-C3 하나를 USB-UART 중계기로 사용
- **배선:** 변환기 TX → **PA10**, RX → **PA9**, GND → GND, 3.3V → 3V3
  - ⚠️ **A10–GND 선 제거** (PA10이 UART 수신 핀)
  - ⚠️ **보드 USB-C 분리** (USB가 감지되면 부트로더가 DFU를 고를 수 있음)
- **진입:** BOOT0 누른 채 NRST → BOOT0 떼기
- **CubeProgrammer:** UART, COM 포트, 115200, **Parity Even**, 8 data, 1 stop → Connect → 쓰기
- 예비책: I2C/SPI 부트로더도 HSE를 쓰지 않지만 다른 MCU를 호스트로 써야 해서 복잡함

### ✅ 테스트 펌웨어로 DFU 살리기 — 성공 (2026-11-23)

**원인 확정: 첫 번째 보드의 HSI가 약 +4.5% (사양 초과).** 보정 후 부트로더로 점프하니 ECG 펌웨어 전체가 DFU로 써지고 검증 통과.

**앞으로의 업데이트 방법 (ECG 펌웨어에 `dfu_entry` 기능 포함, 2026-11-23 실제 보드에서 검증 완료):**
1. **KEY를 누른 채 NRST를 눌렀다 떼고**, LED가 잠깐 켜졌다 꺼질 때까지(약 0.2초) KEY 유지
2. Windows에 "STM32 BOOTLOADER"가 나타나면 CubeProgrammer USB로 `ecg_wrist.hex` 쓰기
3. NRST로 새 펌웨어 실행
- BOOT0 버튼은 쓰지 않습니다 (BOOT0로 들어가면 HSI 보정이 안 되어 다시 실패)
- ⚠️ **A10(PA10)을 GND에 연결한 상태를 유지하세요.** KEY로 점프해도 같은 ROM 부트로더가 USB · USART1(PA10) · I2C · SPI를 동시에 감시하므로, PA10이 떠 있으면 잡음 때문에 USART를 골라 DFU가 불안정해집니다 (AN2606 30.2절). 이 펌웨어는 PA10을 쓰지 않으므로 영구 연결해도 됩니다. 나중에 UART로 쓸 거면 선 대신 10 kΩ 풀다운으로 바꾸세요
- 펌웨어가 망가져 KEY 진입이 안 되면: BOOT0로 DFU 진입 → 섹터 0 삭제 → 다시 진입 → `tools/hsi_trim_dfu` 쓰기 → KEY로 점프 → 펌웨어 쓰기

512바이트 이하라 DFU로도 써지는 테스트 펌웨어: [`tools/hsi_trim_dfu/`](tools/hsi_trim_dfu/README.md) (504 바이트). HSI 오차를 25 MHz 크리스털 기준으로 재서 LED로 보여주고, HSI를 보정한 뒤 KEY를 누르면 ROM 부트로더로 점프해 DFU를 다시 시도할 수 있게 함.

### ST-Link 타깃 연결 안 될 때

위에서부터 순서대로 확인하세요.

1. **보드 전원:** Black Pill의 **빨간 전원 LED**가 켜져 있나요? 안 켜졌다면 ST-Link 3.3V 선(또는 USB-C)이 빠진 것입니다.
2. **Target voltage:** CubeProgrammer 오른쪽 ST-LINK 설정 칸 아래에 표시되는 값이 **약 3.3 V**여야 합니다. 0 V 근처면 GND나 3.3V 배선 문제입니다. (일부 클론은 이 값을 제대로 표시하지 못합니다)
3. **배선:** SWDIO ↔ DIO, SWCLK ↔ SCK가 **서로 바뀌지 않았는지**, GND가 연결됐는지 확인. 점퍼선이 헐거우면 교체
4. **속도 낮추기:** Frequency를 `1000` → `480` → `100` kHz 순서로 낮춰서 다시 Connect
5. **부트로더 모드에서 연결 (가장 효과적):** 플래시에 깨진 펌웨어가 있으면 MCU가 켜지자마자 오류 상태(lockup)에 빠져 SWD 연결이 안 될 수 있습니다.
   **BOOT0을 누른 채 NRST를 눌렀다 떼고, BOOT0을 뗀 뒤** Connect를 누르면 ST 부트로더가 실행 중인 상태에서 연결됩니다. 연결되면 평소처럼 쓰기 → 끝나면 NRST로 리셋.
   - 2026-11-22 이 보드는 DFU 실패로 **앞 2 KB만 써진 상태**라 이 경우에 해당할 가능성이 높습니다.
6. **리셋하면서 연결:** Mode를 `Under reset`으로 바꾸고, **NRST 버튼을 누른 채 Connect를 누른 뒤 0.5초 후 NRST를 뗍니다.**
   (ST-Link의 RST 핀을 Black Pill 옆 헤더의 `R`(NRST) 핀에 연결하면 버튼 없이 `Under reset` + `Hardware reset`으로 됩니다)
6-1. **커뮤니티 사례 (ST Community, 2026-11-22 조사):** Black Pill + 클론 ST-Link에서 같은 `Unable to get core ID`의 실제 원인이 **SWDIO 접촉 불량**이었던 사례가 있습니다 (재납땜으로 해결). 핀을 눌러서 임시로 연결하면 3.3V/GND는 닿아 전압은 읽히는데 신호 핀이 떠서 이 에러가 나기 쉽습니다 → **SWD 헤더를 납땜**하거나, 멀티미터 도통 모드로 ST-Link 핀 ↔ 보드 SWDIO/SWSCK 패드를 확인하세요. 클론은 핀 배치가 제품마다 달라 인쇄와 다를 수 있습니다.
7. **ST-Link 펌웨어 업데이트:** CubeProgrammer 오른쪽 ST-LINK 설정 칸의 `Firmware upgrade` (클론은 실패할 수 있음)

### 새 보드를 받았을 때 (2026-11-22 첫 보드 교체 후)

1. **크리스털 확인:** MCU 옆 금속 크리스털에 **`25.000`**이 찍혀 있는지 봅니다. 이 펌웨어는 25 MHz 기준입니다 (WeAct 정품 V2.0 이상). 8 MHz 보드라면 `src/clock.c`의 PLLM을 8로 바꿔야 합니다 — 그대로 올리면 LED가 1번씩 깜빡입니다 (클럭 오류).
2. **칩 표기 확인:** `STM32F411CEU6` (F401이면 메모리·클럭이 다름)
3. **배선 전에 빈 보드로 먼저 플래싱:** 센서 · SD를 연결하기 전에 USB-C 또는 ST-Link만 연결해서 위 절차대로 올리고, LED가 3번씩 깜빡이면(SD 없음 = 펌웨어는 정상 실행 중) 성공입니다.
4. ST-Link는 **짝수 줄(2 · 4 · 6 · 8 = SWCLK · SWDIO · GND · 3.3V)**에 꽂습니다 (클론마다 다를 수 있으니 도통 시험으로 확인).

### 정품 ST-Link를 쓸 때 (2026-11-22 클론 반품, 정품 구입 예정)

- 추천: **NUCLEO-F411RE**(보드 위 정품 ST-Link를 외부용으로 사용, CN4 SWD 헤더 2.54 mm) 또는 **STLINK-V3MINIE**(STDC14 1.27 mm → 변환 케이블 필요). 공식 유통사(ST eStore, DigiKey, Mouser)에서 구입
- ⚠️ **정품은 보드에 전원을 주지 않습니다.** Black Pill은 **USB-C로 전원**을 넣고, ST-Link의 **VDD_TARGET(T_VCC)은 보드 3V3에 연결**(전압 기준용). 빼먹으면 Target voltage 0 V로 연결 실패
- NUCLEO를 쓸 때: **CN2 점퍼 2개 제거** → CN4: 1 VDD_TARGET → 3V3, 2 SWCLK → SWSCK, 3 GND → GND, 4 SWDIO → SWDIO (받은 뒤 보드 매뉴얼로 재확인)

### 명령줄로 하기 (참고)

```powershell
& "C:\Program Files\STMicroelectronics\STM32Cube\STM32CubeProgrammer\bin\STM32_Programmer_CLI.exe" -c port=SWD -w C:\codes\ECG_Wrist\firmware\build\ecg_wrist.bin 0x08000000 -v -rst
```

`port=SWD` 대신 UART는 `port=COM3 br=115200 P=EVEN`, USB는 `port=usb1`. 연결된 장치 확인은 `-l`.
