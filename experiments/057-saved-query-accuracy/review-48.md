# 057 검토 표: 조건 48개

본 판정에 쓰는 조건 372개에서 시드 57로 뽑았다. 괄호 안은 상품 수다. 상품 번호는 `sample.json`의 같은 조건 번호에 있다.

**확인할 것:** "정답에 넣은 값"이 모두 조건에 맞고, "뺀 값"에는 맞는 것이 없는가?

**검토 결과(2026-12-29):** 45개는 그대로 맞음. ✎ 표시한 PSRR은 검토 의견에 따라 정답을 고쳤다. 저장된 값이 범위면 조건의 값이 그 안에 있을 때 정답이고, "이상~이하"는 범위 전체가 들어갈 때만 정답이다.

| # | 조건 번호 | 스펙 | 맥락 | 조건 | 정답 수 | 정답에 넣은 값 | 뺀 값 |
|---:|---|---|---|---|---:|---|---|
| 1 | DigiKey_1112-05 | 전압 - 공급(Vcc/Vdd) |  | **3.6V 값을 포함하는 범위** | 40 | 1.8V ~ 5.5V (21)<br>2.7V ~ 5.5V (5)<br>2V ~ 5.5V (5)<br>2.3V ~ 5.5V (7)<br>2.95V ~ 5.5V<br>1.8V ~ 3.6V | 1.8V ~ 3.3V (2) |
| 2 | DigiKey_1112-09 | 전압 - 공급(Vcc/Vdd) | 하한 | **2.3V 이하** | 36 | 1.8V ~ 5.5V (21)<br>2V ~ 5.5V (5)<br>2.3V ~ 5.5V (7)<br>1.8V ~ 3.3V (2)<br>1.8V ~ 3.6V | 2.7V ~ 5.5V (5)<br>2.95V ~ 5.5V |
| 3 | DigiKey_129-04 | 전류 - 출력 |  | **1.6A** | 1 | 1.6A(스위치) | 200mA (4)<br>100mA (9)<br>300mA (10)<br>150mA<br>1A (7)<br>500mA<br>600mA (5)<br>800mA<br>250mA<br>450mA<br>2A (3)<br>1.5A(스위치)<br>1.5A (2)<br>3A (4)<br>2.5A (2)<br>4A<br>2.5A(스위치) |
| 4 | DigiKey_129-05 | 전류 - 출력 |  | **1.5A 또는 3A** | 7 | 1.5A(스위치)<br>1.5A (2)<br>3A (4) | 200mA (4)<br>100mA (9)<br>300mA (10)<br>150mA<br>1A (7)<br>500mA<br>600mA (5)<br>800mA<br>250mA<br>450mA<br>2A (3)<br>2.5A (2)<br>4A<br>2.5A(스위치)<br>1.6A(스위치) |
| 5 | DigiKey_129-08 | 전류 - 출력 |  | **300mA 또는 2A 또는 2.5A** | 16 | 300mA (10)<br>2A (3)<br>2.5A (2)<br>2.5A(스위치) | 200mA (4)<br>100mA (9)<br>150mA<br>1A (7)<br>500mA<br>600mA (5)<br>800mA<br>250mA<br>450mA<br>1.5A(스위치)<br>1.5A (2)<br>3A (4)<br>4A<br>1.6A(스위치) |
| 6 | DigiKey_1429-05 | 전압 - 출력(최대) |  | **5V 이하** | 3 | 5V (2)<br>3.6V | - (35)<br>5.5V (3)<br>37V<br>32V<br>36V<br>7V (8)<br>10V (2)<br>15V |
| 7 | DigiKey_1471-02 | 전압 - 입력(최소) |  | **4.5V** | 4 | 4.5V (4) | 2.5V (3)<br>2.3V<br>3V (3)<br>4.2V (5)<br>2.7V<br>0.9V (2) |
| 8 | DigiKey_1471-11 | 전압 - 입력(최소) |  | **0.9V 이하** | 2 | 0.9V (2) | 2.5V (3)<br>2.3V<br>3V (3)<br>4.2V (5)<br>4.5V (4)<br>2.7V |
| 9 ✎ | DigiKey_2064-02 | PSRR |  | **65dB** | 14 | 80dB ~ 65dB(1kHz ~ 10kHz)<br>68dB ~ 45db(100Hz ~ 10kHz)<br>68dB ~ 54dB(100Hz ~ 10kHz)<br>70dB ~ 60dB(100Hz ~ 1kHz)<br>65dB(100Hz ~ 1kHz) (3)<br>75dB ~ 55dB(1kHz ~ 10kHz)<br>91dB ~ 48dB(100Hz ~ 100kHz) (2)<br>80dB ~ 65dB(120Hz)<br>65dB ~ 40dB(100Hz ~ 1MHz)<br>70dB ~ 43dB(100Hz ~ 100kHz) (2) | 73dB(1kHz)<br>62dB(120Hz) (2)<br>75dB(1kHz) (2)<br>60dB(1kHz) (2)<br>70dB(120Hz) (3)<br>75dB(100Hz) (3)<br>49dB(120Hz) (5)<br>80dB(120Hz)<br>68dB(1kHz) (2)<br>52dB(1kHz ~ 1MHz) |
| 10 | DigiKey_2064-07 | PSRR |  | **68dB 이상 73dB 이하** | 6 | 73dB(1kHz)<br>70dB(120Hz) (3)<br>68dB(1kHz) (2) | 62dB(120Hz) (2)<br>75dB(1kHz) (2)<br>60dB(1kHz) (2)<br>80dB ~ 65dB(1kHz ~ 10kHz)<br>68dB ~ 45db(100Hz ~ 10kHz)<br>68dB ~ 54dB(100Hz ~ 10kHz)<br>70dB ~ 60dB(100Hz ~ 1kHz)<br>75dB(100Hz) (3)<br>65dB(100Hz ~ 1kHz) (3)<br>49dB(120Hz) (5)<br>75dB ~ 55dB(1kHz ~ 10kHz)<br>80dB(120Hz)<br>91dB ~ 48dB(100Hz ~ 100kHz) (2)<br>80dB ~ 65dB(120Hz)<br>65dB ~ 40dB(100Hz ~ 1MHz)<br>52dB(1kHz ~ 1MHz)<br>70dB ~ 43dB(100Hz ~ 100kHz) (2) |
| 11 ✎ | DigiKey_2064-12 | PSRR |  | **60dB 또는 62dB 또는 73dB** | 16 | 73dB(1kHz)<br>62dB(120Hz) (2)<br>60dB(1kHz) (2)<br>80dB ~ 65dB(1kHz ~ 10kHz)<br>68dB ~ 45db(100Hz ~ 10kHz)<br>68dB ~ 54dB(100Hz ~ 10kHz)<br>70dB ~ 60dB(100Hz ~ 1kHz)<br>75dB ~ 55dB(1kHz ~ 10kHz)<br>91dB ~ 48dB(100Hz ~ 100kHz) (2)<br>80dB ~ 65dB(120Hz)<br>65dB ~ 40dB(100Hz ~ 1MHz)<br>70dB ~ 43dB(100Hz ~ 100kHz) (2) | 75dB(1kHz) (2)<br>70dB(120Hz) (3)<br>75dB(100Hz) (3)<br>65dB(100Hz ~ 1kHz) (3)<br>49dB(120Hz) (5)<br>80dB(120Hz)<br>68dB(1kHz) (2)<br>52dB(1kHz ~ 1MHz) |
| 12 | DigiKey_2196-09 | 전류 - 공급(최대) |  | **6mA 초과** | 3 | 15 mA (3) | 65 µA (3)<br>6 mA (4)<br>270 µA<br>370 µA<br>2 mA<br>40 µA |
| 13 | DigiKey_2610-10 | 전압 - 범위(최대) |  | **30V 미만** | 8 | 5.5 V (3)<br>26 V<br>6 V (4) | 30 V (4)<br>32 V (3)<br>36 V |
| 14 | DigiKey_2610-12 | 전압 - 범위(최대) |  | **6V 미만** | 3 | 5.5 V (3) | 30 V (4)<br>26 V<br>32 V (3)<br>36 V<br>6 V (4) |
| 15 | DigiKey_276-04 | 전압 - 공급 |  | **1.65V ~ 5.5V와 일치** | 8 | 1.65V ~ 5.5V (8) | 2.5V ~ 5.5V (5)<br>1.7V ~ 3.6V (3)<br>2.7V ~ 4.5V<br>1.7V ~ 5.5V (17)<br>1.8V ~ 5.5V (2)<br>1.65V ~ 3.6V<br>1.15V ~ 1.25V (7)<br>2.375V ~ 3.465V (2)<br>1.14V ~ 1.26V (4)<br>1.425V ~ 1.575V<br>4.5V ~ 5.5V (6)<br>2.8V ~ 5.5V, 4.5V ~ 5.5V<br>4.75V ~ 5.25V (2) |
| 16 | DigiKey_449-02 | 전류 - 공급 |  | **50µA** | 2 | 50µA (2) | 700µA(x2 채널)<br>800µA(x2 채널) (2)<br>300µA<br>500µA(x2 채널) (3)<br>300µA(x2 채널)<br>1.4mA(x4 채널)<br>70µA<br>100µA (2)<br>85µA (2) |
| 17 | DigiKey_449-08 | 전류 - 공급 |  | **100µA 이상** | 11 | 700µA(x2 채널)<br>800µA(x2 채널) (2)<br>300µA<br>500µA(x2 채널) (3)<br>300µA(x2 채널)<br>1.4mA(x4 채널)<br>100µA (2) | 50µA (2)<br>70µA<br>85µA (2) |
| 18 | DigiKey_449-12 | 전류 - 공급 |  | **500µA 초과** | 4 | 700µA(x2 채널)<br>800µA(x2 채널) (2)<br>1.4mA(x4 채널) | 50µA (2)<br>300µA<br>500µA(x2 채널) (3)<br>300µA(x2 채널)<br>70µA<br>100µA (2)<br>85µA (2) |
| 19 | DigiKey_582-01 | 리셋 타임아웃 |  | **150ms** | 4 | 150ms 최소 (4) | 1ms 최소<br>140ms 최소 (9)<br>143ms 최소<br>-<br>80ms 최소 (3)<br>조정가능/선택가능 |
| 20 | DigiKey_582-02 | 리셋 타임아웃 |  | **80ms** | 3 | 80ms 최소 (3) | 1ms 최소<br>140ms 최소 (9)<br>143ms 최소<br>-<br>150ms 최소 (4)<br>조정가능/선택가능 |
| 21 | DigiKey_658-07 | 이득 대역폭 곱 |  | **700kHz 이상 1MHz 이하** | 13 | 1 MHz (9)<br>900 kHz<br>700 kHz (3) | 1.1 MHz<br>1.2 MHz (2) |
| 22 | DigiKey_658-09 | 이득 대역폭 곱 |  | **1.1MHz 이상** | 3 | 1.1 MHz<br>1.2 MHz (2) | 1 MHz (9)<br>900 kHz<br>700 kHz (3) |
| 23 | DigiKey_658-11 | 이득 대역폭 곱 |  | **900kHz 이상** | 13 | 1 MHz (9)<br>1.1 MHz<br>900 kHz<br>1.2 MHz (2) | 700 kHz (3) |
| 24 | DigiKey_800-10 | 클록 주파수 |  | **125kHz 이상** | 28 | 2 MHz (4)<br>1 MHz (13)<br>125 kHz<br>400 kHz (9)<br>100 MHz | 100 kHz |
| 25 | DigiKey_800-11 | 클록 주파수 |  | **2MHz 이상** | 5 | 2 MHz (4)<br>100 MHz | 1 MHz (13)<br>125 kHz<br>100 kHz<br>400 kHz (9) |
| 26 | TME_120-07 | Operating voltage |  | **1.7V 값을 포함하는 범위** | 2 | 1.7...5.5V (2) | 4.4...36V DC<br>7...40V DC<br>1.8...5.5V (6)<br>2.5...5.5V (7)<br>2.8...5.25V |
| 27 | TME_1481-12 | Operating frequency | 상한 | **16MHz 초과** | 24 | 0...20MHz (11)<br>0...32MHz (9)<br>0...40MHz<br>0...64MHz (2)<br>0...41667kHz | 0...4MHz (3)<br>0...16MHz<br>0...8MHz (2) |
| 28 | TME_2364-11 | Number of macrocells |  | **10 초과** | 4 | 72<br>36<br>40<br>15408 | 8 (4)<br>10 (3) |
| 29 | TME_2388-12 | Slew rate |  | **0.45V/μs 미만** | 5 | 0.4V/μs (3)<br>0.35V/μs<br>0.3V/μs | 0.6V/μs (8)<br>3.5V/μs (2)<br>0.45V/μs<br>13V/μs (2)<br>10V/μs<br>7V/μs<br>16V/μs (2)<br>2.4V/μs |
| 30 | TME_2911-10 | Number of output compare channels |  | **4 이상 6 이하** | 5 | 4<br>5 (3)<br>6 | 1 (3)<br>2 (8)<br>10<br>3 (2) |
| 31 | TME_32-01 | Operating temperature |  | **-25°C ~ 85°C와 일치** | 1 | -25...85°C | 0...125°C (8)<br>-40...125°C (44)<br>-40...85°C (68)<br>-20...125°C<br>0...70°C (12)<br>-40...105°C (7)<br>-40...150°C (9)<br>-25...125°C |
| 32 | TME_32-02 | Operating temperature |  | **-25°C ~ 125°C와 일치** | 1 | -25...125°C | 0...125°C (8)<br>-40...125°C (44)<br>-40...85°C (68)<br>-20...125°C<br>0...70°C (12)<br>-40...105°C (7)<br>-25...85°C<br>-40...150°C (9) |
| 33 | TME_32-10 | Operating temperature | 상한 | **70°C 이하** | 12 | 0...70°C (12) | 0...125°C (8)<br>-40...125°C (44)<br>-40...85°C (68)<br>-20...125°C<br>-40...105°C (7)<br>-25...85°C<br>-40...150°C (9)<br>-25...125°C |
| 34 | TME_364-03 | Output voltage |  | **0.8V ~ 30V와 일치** | 2 | 0.8...30V DC (2) | 3.3V (26)<br>5V (4)<br>1.8V (2)<br>3.3V DC<br>1.23...31V DC<br>1.25...29V DC<br>1.25...38V DC<br>1.25...36V DC<br>0.8...3.3V DC<br>1.235...35V DC<br>1.25...40V DC (2)<br>0.8...31V DC<br>1.2...12V DC<br>1...29.4V DC<br>2...5.5V DC<br>5V DC |
| 35 | TME_364-05 | Output voltage |  | **1.2V 값을 포함하는 범위** | 6 | 0.8...30V DC (2)<br>0.8...3.3V DC<br>0.8...31V DC<br>1.2...12V DC<br>1...29.4V DC | 3.3V (26)<br>5V (4)<br>1.8V (2)<br>3.3V DC<br>1.23...31V DC<br>1.25...29V DC<br>1.25...38V DC<br>1.25...36V DC<br>1.235...35V DC<br>1.25...40V DC (2)<br>2...5.5V DC<br>5V DC |
| 36 | TME_364-08 | Output voltage |  | **38V 값을 포함하는 범위** | 3 | 1.25...38V DC<br>1.25...40V DC (2) | 3.3V (26)<br>5V (4)<br>1.8V (2)<br>3.3V DC<br>0.8...30V DC (2)<br>1.23...31V DC<br>1.25...29V DC<br>1.25...36V DC<br>0.8...3.3V DC<br>1.235...35V DC<br>0.8...31V DC<br>1.2...12V DC<br>1...29.4V DC<br>2...5.5V DC<br>5V DC |
| 37 | TME_366-01 | Voltage drop |  | **0.25V** | 1 | 0.25V | 1V (6)<br>1.15V (5)<br>0.4V (3)<br>0.35V (4)<br>0.45V<br>0.16V (2)<br>0.5V<br>1.3V<br>1.2V (5)<br>0.69V<br>55mV<br>0.178V |
| 38 | TME_366-08 | Voltage drop |  | **0.35V 초과** | 23 | 1V (6)<br>1.15V (5)<br>0.4V (3)<br>0.45V<br>0.5V<br>1.3V<br>1.2V (5)<br>0.69V | 0.35V (4)<br>0.25V<br>0.16V (2)<br>55mV<br>0.178V |
| 39 | TME_403-08 | Number of comparators |  | **0 또는 2** | 12 | 2 (11)<br>0 | 1 (15)<br>7 (2)<br>8 |
| 40 | TME_409-01 | Clock frequency |  | **41.667MHz** | 1 | 41.667MHz | 20MHz (11)<br>4MHz (4)<br>16MHz (3)<br>8MHz (2)<br>32MHz (14)<br>25MHz<br>64MHz (5)<br>400kHz (4)<br>1MHz (2)<br>10MHz<br>72MHz (4)<br>168MHz<br>170MHz (3)<br>48MHz (2)<br>180MHz<br>150MHz |
| 41 | TME_409-07 | Clock frequency |  | **41.667MHz 이상 72MHz 이하** | 12 | 64MHz (5)<br>41.667MHz<br>72MHz (4)<br>48MHz (2) | 20MHz (11)<br>4MHz (4)<br>16MHz (3)<br>8MHz (2)<br>32MHz (14)<br>25MHz<br>400kHz (4)<br>1MHz (2)<br>10MHz<br>168MHz<br>170MHz (3)<br>180MHz<br>150MHz |
| 42 | TME_624-04 | Input voltage |  | **2.3V ~ 6V와 일치** | 3 | 2.3...6V (3) | 0...15V (8)<br>4.75...10V (3)<br>2.5...6V<br>1.25...29V<br>4.3...16V<br>3.5...20V<br>2.2...5.5V<br>2.5...18V<br>2.5...13V<br>1.5...10V<br>2.5...5.5V<br>2.6...15V (3)<br>6.5...12V (2)<br>1.6...6V<br>0...16V<br>3.6...18V<br>6...30V<br>0...36V<br>3.8...32V DC (4)<br>4.5...36V DC (2)<br>5.5...36V DC<br>2.6...16V DC<br>85...265V (9)<br>3...40V DC (3)<br>3...36V DC<br>2.9...5.5V DC<br>4.5...28V DC<br>6...42V DC<br>0.35...5.5V DC |
| 43 | TME_624-09 | Input voltage | 하한 | **0.35V 이상** | 48 | 4.75...10V (3)<br>2.5...6V<br>1.25...29V<br>4.3...16V<br>2.3...6V (3)<br>3.5...20V<br>2.2...5.5V<br>2.5...18V<br>2.5...13V<br>1.5...10V<br>2.5...5.5V<br>2.6...15V (3)<br>6.5...12V (2)<br>1.6...6V<br>3.6...18V<br>6...30V<br>3.8...32V DC (4)<br>4.5...36V DC (2)<br>5.5...36V DC<br>2.6...16V DC<br>85...265V (9)<br>3...40V DC (3)<br>3...36V DC<br>2.9...5.5V DC<br>4.5...28V DC<br>6...42V DC<br>0.35...5.5V DC | 0...15V (8)<br>0...16V<br>0...36V |
| 44 | TME_789-02 | Number of inputs/outputs |  | **18** | 5 | 18 (5) | 16 (3)<br>4/3 (5)<br>6/5 (4)<br>6 (8)<br>16/15<br>12/11<br>25 (2)<br>22 (4)<br>12 (2)<br>13 (2)<br>35<br>36/35<br>39 (2)<br>37 (3)<br>82<br>38<br>26<br>43<br>52<br>114<br>15<br>30<br>36<br>28<br>20 (3)<br>72<br>34<br>54<br>160 |
| 45 | TME_793-02 | Number of PWM channels |  | **1** | 1 | 1 | 2 (5)<br>3 (6)<br>4<br>10<br>6 |
| 46 | TME_793-03 | Number of PWM channels |  | **3** | 6 | 3 (6) | 2 (5)<br>1<br>4<br>10<br>6 |
| 47 | TME_793-11 | Number of PWM channels |  | **4 또는 6 또는 10** | 3 | 4<br>10<br>6 | 2 (5)<br>1<br>3 (6) |
| 48 | TME_793-12 | Number of PWM channels |  | **2 또는 3 또는 10** | 12 | 2 (5)<br>3 (6)<br>10 | 1<br>4<br>6 |
