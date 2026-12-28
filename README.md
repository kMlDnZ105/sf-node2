# SF Node 2 — 1U CubeSat Aviyonik, RF Telemetri ve Yer İstasyonu (EM)

**Geliştirici:** Kemal Deniz Civelek · Uzay Mühendisliği 3. Sınıf (THKÜ) · Amatör Telsiz: **TB2CDF** (KEGM C Sınıfı)  
**Olgunluk Seviyesi:** Faz 2 Tamamlandı (**TRL 4** — Mühendislik Modeli, kısa mesafe sabit ortam & pil doğrulamalı) → Faz 3 Planlı (**Hedef TRL 5**)

---

## Dokümantasyon

| Doküman | Sürüm | Kapsam |
| :--- | :---: | :--- |
| **[SF_Node_2_Proje_Portfoyu_2027.pdf](docs/SF_Node_2_Proje_Portfoyu_2027.pdf)** | Güncel | 2 sayfalık görsel sistem özeti, blok şema, doğrulanmış metrikler ve Faz 3 yol haritası |
| **[SF2-FLT-TR-002_RevC_Final.pdf](docs/SF2-FLT-TR-002_RevC_Final.pdf)** | **Rev. C** | Faz 2 tam teknik raporu: 4 kartlı donanım yığını, MicroPython yazılımı, protokol, görev çevrimi analizi, ham test kanıtları ve 13 maddelik NCR kapanış tablosu |
| **[SF3-PLN-001_RevB_Final.pdf](docs/SF3-PLN-001_RevB_Final.pdf)** | **Rev. B** | Faz 3 mimari planı: CDS Rev. 13 & PC/104 (90,17×95,89 mm) 4 kartlı özel PCB, kalıcı S&F protokolü, 1–20 km saha & HAB testleri (TÜBİTAK 2209-A 2027 çağrısı hedefi) |

*(Depodaki `docs/` klasörüne yukarıdaki güncel PDF dosyalarını ekleyip bu dosyayı `README.md` adıyla ana dizine koyabilirsiniz; eski Rev. A / Rev. B bağlantıları ve kırık görsel yolları temizlenmiştir.)*

---

## Sistem Mimarisi (4 Kartlı 1U Yığın + Yer Segmenti)

* **Kart 1 (EPS):** 1S Li-Po pil, TP4056 şarj modülü, yan güneş panelleri (1N5819 Schottky), INA219 (0x40), RBF emniyet anahtarı.
* **Kart 2 (OBC & Kayıt):** Raspberry Pi Pico (RP2040, MicroPython) ve doğrudan regüleli `3V3_OUT` (Pin 36) beslemeli microSD modülü (SPI0, 30 s hot-swap kurtarma).
* **Kart 3 (Sensörler):** MPU6050 (IMU), BMP580 (barometre), QMC6308, ADS1115 (1 kΩ pull-down LDR bölücüleri).
* **Kart 4 (RF & GNSS):** SX1278 Ra-02 (433 MHz LoRa, SF12, BW 125 kHz, CR 4/5, LDRO/CRC açık), NEO-M8N GPS (UART1), 2× DS18B20 (1-Wire).
* **Yer Segmenti:** Pico + SX1278 çift yönlü USB-Seri köprüsü (115200 baud, donanım CRC filtreli) + Python/Tkinter Görev Kontrol Arayüzü (**GUI v4.4**).

---

## Faz 2 Doğrulanmış Test Özeti (`SF2-FLT-TR-002 Rev. C`)

| Test / Parametre | Profil & Koşul | Sonuç |
| :--- | :--- | :--- |
| **Uzun Süreli Pil & RF Testi** | 1S Li-Po, kısa mesafe sabit, **ilk yayın profili** (8 s döngü, %43,2 DC) | **11,95 saat**, **10.746** doğrulanmış RF veri paketi (5.373 TLM + 5.373 BEACON) + 10 ACK, **0 reset**, **%0,000** *Seq* kaybı; ort. RSSI −73,1 dBm / SNR +11,6 dB |
| **Gönderimler Arası Akım** | 11,95 sa test, INA219 (bloklayan TX aralarında okunur) | **Ort. 81,4 mA** (min. 70, maks. 97 mA; pil 3,724→3,284 V). *Not: RF TX patlama akımını kapsamaz.* |
| **GPS 3D Kilit** | 11,95 sa test (5.373 TLM) | TLM'lerde **%100 3D fix** (ort. 12,0 uydu, min. 8); 1 BEACON'da (#10649) anlık `0xBF` |
| **<%10 Görev Çevrimi (NCR-001)** | SF12, BW 125 kHz, CR 4/5 (Semtech ToA hesabı & `config.py`) | **BEACON 24 s / TLM 46 s** → **%9,82** (başlangıçtan başlangıca) / **%9,36** (etkin TX-sonrası) < %10; 26/26 PING/ACK serisi bu modda koşuldu |
| **Çift Yönlü Uplink & ACK** | 433 MHz SF12 CR 4/5, 24 s / 46 s modunda, 2,1 s RX penceresi | Düzenli seride **26/26 (%100) PING → ACK** (genel 31/35), ort. RTT **2080 ms**; `GET_TLM` ve `SET_MODE` doğrulandı |
| **SD Kart Hot-Swap** | Çalışırken çıkar-tak, `SD_RETRY_MS = 30000` | `0xFF → 0x7F → 0xFF` otomatik kurtarma, **0 reset**, kesintisiz RF |
| **NCR Kapanışı** | 13 kayıt (12× SF2-NCR + SF1-NCR-001) | **9 Kapalı** (4/4 yüksek öncelikli dahil), 1 Kısmen, 3 Açık (Faz 3) |

---

## Kapsam Sınırları ve Faz 3 Öncelikleri

* **Store & Forward Ayrımı:** Faz 2, S&F mimarisi için gerekli çift yönlü ikili RF protokolü ve microSD kayıt altyapısını doğrular; kalıcı S&F mesaj kuyruğu (mesaj ID, TTL, yeniden iletim) Faz 3 WP2 kapsamındadır.
* **Menzil Beyanı:** Faz 2 testleri kısa mesafe sabit ortamda yapılmıştır; 1 → 5 → 10 → 20 km kademeli saha menzil ölçümleri ve yüksek irtifa balon (HAB) testi Faz 3 WP4'te gerçekleştirilecektir.
* **Faz 3 Öncelik Sırası (`SF3-PLN-001 Rev. B`):**
  1. **WP1:** CDS Rev. 13 & PC/104 (90,17×95,89 mm) 4 kartlı özel PCB yığını, 1N5819 koruma diyodu, donanım WDT, RF TX dahil gerçek güç ölçümü ve P-MOSFET yük anahtarlama.
  2. **WP2:** Kalıcı S&F mesaj kuyruğu ve ICD v1.0.
  3. **WP3:** Y ekseni LDR, QMC6308 sürücüsü, 6 yön IMU kalibrasyonu ve 24 s/46 s modunda 72 saat soak testi.
  4. **WP4:** 1–20 km kademeli saha menzil ölçümü ve stratosferik balon (HAB) ortam doğrulaması (TRL 5).
  5. **WP5:** Kamera modülü, TB2CDF APRS modülü, RTL-SDR V4 paralel Doppler kaydı ve Modbus TCP Server (port 502).
