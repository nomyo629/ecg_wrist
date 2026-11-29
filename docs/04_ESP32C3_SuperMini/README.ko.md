# ESP32-C3 SuperMini — ⚠️ 2026-11-23 주문 취소 (참고용으로만 보관)

[English](README.md) | **한국어**

RISC-V 160 MHz, SRAM 400 KB, Wi-Fi + BLE 5, 칩 내장 USB 시리얼/JTAG.
STM32 Black Pill의 DFU 문제로 MCU를 이 보드로 전환할 예정입니다. 핀 배치는 보드를 받은 뒤 실제 인쇄와 대조해 확정합니다.

## 알려진 문제 (커뮤니티 보고)

| 문제 | 내용 | 이 프로젝트 영향 |
|---|---|---|
| 안테나 (일부 로트) | 2024년쯤 일부 로트에서 크리스털이 세라믹 안테나에 너무 가까움 (권장 1.0 mm → 약 0.3 mm). Wi-Fi/BLE 신호 약함 | SD 기록은 무관. BLE 사용 시 송신 출력 낮추기 또는 안테나 보강 |
| 전원 | 무선 송신 시 최대 500 mA 순간 전류 → 약한 레귤레이터에서 리셋/브라운아웃 | 무선을 켜면 3.3 V가 흔들려 AD8232/ADS1220에 잡음 가능 → 아날로그 전원 필터 중요 |
| Windows 인식/업로드 | COM 포트가 나타났다 사라지거나 업로드 실패 | **BOOT 누른 채 RESET → BOOT 떼기**로 다운로드 모드 진입. Arduino 설정 "USB CDC On Boot: Enabled" |
| GPIO20/21 | 안테나에 가장 가까움. 선을 연결하면 안테나 특성이 틀어짐 | BLE를 쓸 거면 이 핀은 피하거나 짧게 배선 |
| 플래시 없는 변종 | 일부 보드에 플래시 없는 칩 변종 사용 보고 | 칩 표기 **ESP32-C3FH4**(4 MB 내장) 확인 |

## Wi-Fi 사용 시 설계 (2026-11-23, 사용자가 Wi-Fi 사용 희망)

**핀 배치 초안 v2 (GPIO21 비움)** — ADS1220을 DOUT/DRDY 겸용 모드(REG3 DRDYM = 1)로 써서 DRDY 전용 핀을 없앰

| 신호 | GPIO | 비고 |
|---|---|---|
| SD SCK / MISO / MOSI / CS | 4 / 5 / 6 / 7 | 하드웨어 SPI |
| ADS1220 SCLK / DIN / DOUT·DRDY / CS | 10 / 3 / 1 / 0 | 소프트웨어 SPI, DOUT 하강 엣지로 데이터 준비 감지 |
| AD8232 LO+ | 2 | 부팅 설정 핀 (입력, 부팅 영향 확인 필요) |
| AD8232 SDN | 20 | 거의 안 바뀌는 신호, 짧은 선 |
| LED / 버튼 | 8 / 9 | 보드 내장 (부팅 설정 핀) |
| GPIO21 | 비움 | 안테나에 가장 가까움 |

**Wi-Fi가 ECG에 주는 영향과 대책**
- 송신 순간 전류로 3.3 V가 흔들림 → ADS1220은 AVDD를 기준 전압으로 쓰므로 측정값에 그대로 들어감 → **아날로그용 별도 저잡음 LDO** 또는 최소한 페라이트 비드 + 커패시터로 분리
- 전극 선이 2.4 GHz를 주움 → 전극 선은 안테나 반대쪽으로
- 단일 코어라 Wi-Fi 처리와 1 ms ADC 읽기가 경쟁 → ADC 읽기를 최우선 인터럽트로, 링 버퍼로 흡수. 실제 보드에서 샘플 누락 확인 필요

**사용 방식 선택지**
- A. 측정은 SD 기록, 끝나면 Wi-Fi로 파일 전송 — 전력 적고 측정 중 무선 꺼서 잡음 없음 (**추천**)
- B. 측정하며 실시간 Wi-Fi 전송 — 전력 많고 잡음 대책 필수
- C. 실시간은 BLE로 스마트폰, 파일은 Wi-Fi

## 받으면 점검할 것 (보드마다)

1. 칩 표기 확인 (ESP32-C3FH4)
2. LED 깜빡임 펌웨어 업로드 → 업로드와 실행 확인
3. **Wi-Fi 신호 세기(RSSI) 확인** — 약하면 송신 출력 낮춰 보기
4. 가장 상태 좋은 보드를 사용

## 출처

- [ESP32-C3 Super Mini (DONE.LAND)](https://done.land/components/microcontroller/families/esp/esp32/developmentboards/esp32-c3/c3supermini/)
- [ESP32-C3 supermini and why to avoid them](https://wereallgeeks.wordpress.com/2026/05/07/esp32-c3-supermini-bad/)
- [ESP32 C3 Super Mini WiFi Fix (Hackaday.io)](https://hackaday.io/project/205906-esp32-c3-super-mini-wifi-fix-3-methods-that-work)
- [ESP32 C3 super mini wifi signal booster (Home Assistant Community)](https://community.home-assistant.io/t/esp32-c3-super-mini-wifi-signal-booster/657661)
- [ESP32-C3 Super Mini - Can't upload any sketch (Arduino Forum)](https://forum.arduino.cc/t/esp32-c3-super-mini-cant-upload-any-sketch/1229072)
- [Win10 Can't see esp32 C3 SuperMini (esp32.com)](https://esp32.com/viewtopic.php?p=130067)
- [ESP32 C3 SuperMini / C3-Zero not responding (PlatformIO Community)](https://community.platformio.org/t/esp32-c3-supermini-c3-zero-not-responding/45853)
