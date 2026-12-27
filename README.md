# SF Node 2 — 1U CubeSat Aviyonik Telemetri Sistemi

RP2040 (Raspberry Pi Pico) tabanlı, 1U CubeSat formunda bir görev yükü ve yer istasyonu prototipi.
Sensör füzyonu, SD kart kaydı, özel ikili LoRa telemetri protokolü (SF12, 433 MHz) ve masaüstü
görev kontrol arayüzünü içerir. Proje, 1U CubeSat **Store & Forward (S&F)** haberleşme uydusu
geliştirme programının **Faz 2** (EM prototip) aşamasıdır.

> **Proje durumu:** Masaüstü (bench) doğrulamalı mühendislik modeli (EM) — **TRL 4**.
> Donanım–yazılım entegrasyonu, **çift yönlü LoRa uplink/ACK**, **<%10 görev çevrimi**, **SD kart
> sıcak çıkar-tak (hot-swap) kurtarma** ve **11,95 saat kesintisiz pil testi** doğrulanmıştır.
> **Uzun menzil saha testi yapılmadı (Faz 3'te planlı); bu depoda menzil iddiası yoktur.**
> Ayrıntılar için bkz. [Doğrulananlar](#dogrulananlar), [Bilinen sorunlar](#bilinen-sorunlar-ve-duzeltme-plani)
> ve [Teknik Rapor SF2-FLT-TR-002](docs/SF2-FLT-TR-002_RevA.pdf).

<p align="center">
  <img src="docs/img/satellite_assembled_solar.jpg" height="320" alt="Monte edilmiş 1U uydu, güneş paneli yüzü">
  <img src="docs/img/satellite_top_gps.jpg" height="320" alt="Uydu üst kapağı, GPS anteni">
  <img src="docs/img/ground_station_enclosure.jpg" height="320" alt="Yer istasyonu kutusu ve anten">
</p>

## İçindekiler
- [Program fazları](#program-fazlari)
- [Sistem mimarisi](#sistem-mimarisi)
- [Donanım](#donanim)
- [Pin haritası](#pin-haritasi)
- [Haberleşme protokolü](#haberlesme-protokolu)
- [LoRa bağlantı parametreleri](#lora-baglanti-parametreleri)
- [Yer istasyonu](#yer-istasyonu)
- [Doğrulananlar](#dogrulananlar)
- [Bilinen sorunlar ve düzeltme planı](#bilinen-sorunlar-ve-duzeltme-plani)
- [Faz 3 planı](#faz-3-plani)
- [Kurulum](#kurulum)
- [Depo yapısı](#depo-yapisi)
- [Yasal not](#yasal-not)
- [Lisans](#lisans)

<a id="program-fazlari"></a>
## Program fazları

| Faz | Kapsam | Durum |
|---|---|---|
| **Faz 1 — SF Node 1 (FlatSat)** | Breadboard üzerinde I2C/SPI/UART veri yolları, güç tüketimi, 433 MHz bağlantı; 600 m'de 24 saat 38 dakikalık saha testi (SF1-FLT-TR-001) | Tamamlandı (`SF1-NCR-001` Faz 2'de kapatıldı) |
| **Faz 2 — SF Node 2 (1U EM)** | Katmanlı 1U prototip, ikili protokol, çift yönlü uplink/ACK, SD hot-swap, yer istasyonu GUI v4.4, 12 saat pil doğrulaması (**bu depo**, SF2-FLT-TR-002) | Bench doğrulaması tamamlandı; saha testine hazır |
| **Faz 3 — Kapanış ve kalifikasyon** | S&F mesaj kuyruğu, kademeli menzil testi (1→20 km), çevresel testler, mevzuat, uçuş modeli (FM) adayı | Planlı |

<a id="sistem-mimarisi"></a>
## Sistem mimarisi

```mermaid
flowchart LR
  subgraph SAT[Uydu — 1U, 4 katman]
    PV[Güneş panelleri<br/>+ 1N5819] --> CH[TP4056]
    CH --> BAT[(Li-Po)]
    BAT --> SW[RBF anahtarı] --> INA[INA219<br/>seri akım ölçümü]
    INA --> PICO[Raspberry Pi Pico<br/>MicroPython]
    PICO --- IMU[MPU6050]
    PICO --- BARO[BMP580]
    PICO --- MAG[QMC6308 / GY-271]
    PICO --- ADS[ADS1115 + 4× LDR]
    PICO --- DS[2× DS18B20]
    PICO --- GPS[NEO-M8N]
    PICO --- SD[(microSD)]
    PICO --- LORA[Ra-02 SX1278]
  end
  subgraph GND[Yer istasyonu]
    GLORA[Ra-02 SX1278] --- GPICO[Pico] -->|USB seri| PC[Görev Kontrol GUI v4.4]
  end
  LORA <-. 433 MHz, SF12, CR 4/5 .-> GLORA
```

Her cihaz bağımsız başlatılır (`bus.init_all()`): bir sensör yanıt vermezse diğerleri çalışmaya
devam eder ve eksik cihaz telemetri bayraklarında görünür.

<a id="donanim"></a>
## Donanım

| Alt sistem | Parça |
|---|---|
| MCU | Raspberry Pi Pico (RP2040) |
| IMU | MPU6050 (0x69, AD0 = 3V3) |
| Barometre | BMP580 (0x47) |
| Manyetometre | GY-271 kartı üzerinde QMC6308 (0x2C) |
| Güneş sensörü | 4× LDR (+X, −X, +Y, −Y) + ADS1115 (0x48), 1 kΩ pull-down gerilim bölücü |
| Güç ölçümü | INA219 (0x40), sistem yüküne seri (yalnızca yük akımı; şarj akımı ölçülmez) |
| Güç | Güneş panelleri (2 karşılıklı yüz) → 1N5819 → TP4056 → Li-Po, RBF (remove-before-flight) anahtarı |
| Sıcaklık | 2× DS18B20 (pil ve LoRa gövdesi), tek 1-Wire hattı, 4,7 kΩ pull-up |
| Konum | u-blox NEO-M8N (UART, NMEA) |
| Telsiz | Ra-02 / SX1278, 433 MHz (PA_BOOST) |
| Kayıt | microSD (SPI0, Pico `3V3(OUT)` Pin 36 doğrudan regüleli besleme) |
| Mekanik | 1U iskelet, PETG baskı, 4 adet delikli PCB katmanı; CAD: [`cad/`](cad) (STEP) |

| Katman | İçerik |
|---|---|
| 1 | Pil, TP4056 şarj modülü, INA219 |
| 2 | Raspberry Pi Pico, microSD modülü |
| 3 | MPU6050, BMP580, QMC6308, ADS1115 (I2C sensör barası, LDR bölücüleri) |
| 4 | NEO-M8N GPS, Ra-02 LoRa, DS18B20 |

<p align="center">
  <img src="docs/img/layer1_power_top.jpg" height="230" alt="Katman 1">
  <img src="docs/img/layer2_pico_sd_top.jpg" height="230" alt="Katman 2: Pico ve microSD">
  <img src="docs/img/layer3_sensors_top.jpg" height="230" alt="Katman 3: sensörler">
  <img src="docs/img/layer4_gps_lora_top.jpg" height="230" alt="Katman 4: GPS ve LoRa">
</p>

Katmanlar 16 pinlik dikey bir omurga ile bağlanır (GND, VBAT_SYS, 3V3, GND, I2C SDA/SCL, 1-Wire,
UART TX/RX, SPI1 SCK/MOSI/MISO, LoRa CS/RST/DIO0, RBF_SW). MicroSD, omurgaya girmeden doğrudan Pico'ya bağlıdır.

**Güç yolu:** TP4056 çıkışı RBF anahtarından geçer, INA219'a seri girer ve `VBAT_SYS` hattını besler;
Pico `VSYS` pininden beslenir, `3V3_OUT` diğer katmanlara dağıtılır. RBF anahtarı açıkken tüm uydu
elektriği kesilir.

> **Dikkat:** USB takılıyken `VBAT_SYS` hattı USB'den beslenebilir. Pil bağlıyken ters besleme
> riskini ortadan kaldırmak için `VBAT_SYS` ile Pico `VSYS` arasına bir Schottky diyot (1N5819)
> eklenmesi planlanmaktadır (bkz. `SF2-NCR-012`).

<a id="pin-haritasi"></a>
## Pin haritası

| Fonksiyon | Pico GPIO |
|---|---|
| I2C0 SDA / SCL | GP0 / GP1 (100 kHz) |
| GPS UART1 TX / RX | GP4 / GP5 (9600 baud) |
| 1-Wire (DS18B20) | GP22 |
| LoRa SPI1 SCK / MOSI / MISO | GP10 / GP11 / GP12 |
| LoRa CS / RST / DIO0 | GP13 / GP14 / GP15 |
| microSD SPI0 MISO / CS / SCK / MOSI | GP16 / GP17 / GP18 / GP19 |

I2C adresleri: `0x2C` QMC6308 · `0x40` INA219 · `0x47` BMP580 · `0x48` ADS1115 · `0x69` MPU6050.

<a id="haberlesme-protokolu"></a>
## Haberleşme protokolü

Faz 1'deki metin tabanlı paket yerine kompakt ikili çerçeve kullanılır (~147 baytlık metin çerçevesi →
49 baytlık TLM çerçevesi; SF12'de bu fark havada kalma süresini doğrudan etkiler).

Çerçeve: `AA 55 | TYPE | LEN | PAYLOAD | CSUM` — `CSUM = TYPE ⊕ LEN ⊕ payload baytları` (XOR). Çok baytlı alanlar **Big-Endian**.
`unpack_one` bozuk çerçevede bir sonraki `AA 55` başlığını arayarak senkronizasyonu yeniden kurar.

| TYPE | Anlam | Yük |
|---|---|---|
| `0x01` | BEACON | 7 bayt: mod u8, bayraklar u8, Vbus u16 (mV), pil sıcaklığı i16 (×10), sıra u8 |
| `0x02` | TLM (tam telemetri) | 44 bayt |
| `0x10` | CMD | `[komut, argümanlar…]` |
| `0x11` / `0x12` | ACK / NACK | `[komut(, değer)]` |

Komutlar: `0x01` PING · `0x02` GET_TLM · `0x03` SET_MODE (0 = SAFE, 1 = NOMINAL) · `0x04` RESET.

**Çalışma modları:** SAFE (yalnızca beacon, 24 s) ve NOMINAL (beacon 24 s + TLM 46 s; her yayın sonrası 2,1 s senkron uplink RX penceresi). Başlangıç modu `config.py` içindeki `START_MODE`.

**TLM yükü (44 bayt):**

| Ofset | Alan | Tip |
|---|---|---|
| 0–3 | uptime (s) | u32 |
| 4 | mod | u8 |
| 5 | bayraklar: b0 INA, b1 IMU, b2 BMP, b3 ADS, b4 MAG, b5 DS18B20, b6 GPS fix, b7 SD | u8 |
| 6–7 | Vbus (mV) | u16 |
| 8–9 | akım (mA) | i16 |
| 10–11 | pil sıcaklığı (×10 °C) | i16 |
| 12–13 | LoRa sıcaklığı (×10 °C) | i16 |
| 14–15 | IMU sıcaklığı (×10 °C) | i16 |
| 16–19 | basınç (Pa) | u32 |
| 20–25 | ax, ay, az (mg) | 3× i16 |
| 26–33 | LDR +X, −X, +Y, −Y (mV) | 4× u16 |
| 34–37 | enlem (°×10⁷) | i32 |
| 38–41 | boylam (°×10⁷) | i32 |
| 42 | uydu sayısı | u8 |
| 43 | sıra numarası | u8 |

Referans kodlayıcı/çözücü: [`firmware/satellite/protocol.py`](firmware/satellite/protocol.py), [`telemetry.py`](firmware/satellite/telemetry.py).

<a id="lora-baglanti-parametreleri"></a>
## LoRa bağlantı parametreleri

433 MHz · SF12 · BW 125 kHz · **CR 4/5 (`RegModemConfig1 = 0x72`)** · preamble 8 · açık başlık · CRC açık (`RegModemConfig2 = 0xC4`) · LowDataRateOptimize açık (`RegModemConfig3 = 0x0C`) · PA_BOOST +20 dBm (`RegPaDac = 0x87`, `RegPaConfig = 0x8F`).

**Havada kalma süresi ve görev çevrimi** (Semtech formülü, BW 125 kHz, preamble 8):

| Ayar | TLM (49 B) | BEACON (12 B) | Yapılandırılan Periyot / Görev Çevrimi |
|---|---|---|---|
| **SF12, CR 4/5 (aktif)** | **2,30 s** | **1,16 s** | TLM 46 s (~%4,8) + BCN 24 s (~%4,6) = **~%9,4 (<%10)** |
| SF12, CR 4/8 | 3,28 s | 1,45 s | — |
| SF9, CR 4/5 | 0,33 s | 0,14 s | — |
| SF7, CR 4/5 | 0,10 s | 0,04 s | — |

**Kuramsal bağlantı bütçesi (serbest uzay — ölçüm değildir):** SX1278 veri sayfası tipik duyarlılığı SF12 / 125 kHz için
yaklaşık −137 dBm. 20 km, 433 MHz için FSPL ≈ 111 dB; 20 dBm çıkış ve 0 dBi antenlerle alınan güç ≈ −91 dBm, yani
kuramsal marj ≈ 46 dB. Gerçek marj arazi, ufuk, anten kazancı/yönelimi, kablo/konnektör kayıpları ve 433 MHz gürültü
tabanına bağlıdır.
Faz 1'in 600 m'lik kentsel hattında ölçülen RSSI (−99 dBm), serbest uzay hesabına göre yaklaşık **32 dB ek kayıp** anlamına gelir;
bu değer Faz 3 menzil planlamasında muhafazakâr referans olarak kullanılacaktır.
**Menzil iddiası, saha testi tamamlanana kadar yapılmamaktadır.**

<a id="yer-istasyonu"></a>
## Yer istasyonu

Yer istasyonu: Pico + Ra-02, USB seri (115200) üzerinden bilgisayara bağlanır ve çift yönlü `RX <hex> <rssi> <snr>` / `TX <hex>` köprüsüyle çalışır (`PayloadCrcError` donanım filtreli). PC tarafında
[`mission_control_v4_4.py`](pc/mission_control_v4_4.py) (Tkinter) üç sekme sunar:

| Sekme | İşlev |
|---|---|
| Canlı operasyon & harita | Gerçek ikili protokol çözümü (`XOR` doğrulamalı), güç, sıcaklık, basınç/irtifa (AGL/ASL), ivme, güneş yönü, 2 paket doğrulamalı GPS filtresi, çift yönlü komut/ACK paneli |
| Canlı grafikler | Son 200 TLM paketi: irtifa (AGL/ASL), gerilim/akım, sıcaklık, ivme |
| SD / log analizi | Doğrudan `/sd/tlm.csv` ve PC CSV yükleme, min/maks özetleri, özel çift eksenli grafik, filtrelenmiş harita rota çizimi, ham veri tablosu, temiz CSV dışa aktarma |

<p align="center">
  <img src="docs/img/gui_live_operation.png" width="49%" alt="Canlı operasyon sekmesi (harita gizlenmiştir)">
  <img src="docs/img/gui_log_analysis.png" width="49%" alt="Log analiz sekmesi">
</p>

> Harita görselleri gizlilik nedeniyle kapatılmıştır.

<a id="dogrulananlar"></a>
## Doğrulananlar

Aşağıdakiler SF Node 2 donanımı üzerinde pil beslemesiyle (`1S Li-Po`) doğrudan test edilip kayıt altına alınmıştır:

- **11,95 Saat Kesintisiz Pil ve RF Kararlılık Testi (`27.12.2026`):**
  - `00:01:55` – `11:58:43` arası **10.746 telemetri/beacon paketi**, **0 reset**, **%0,000 paket kaybı** (`Seq` atlaması yok).
  - Ortalama `RSSI: −71,2 dBm`, `SNR: +11,3 dB`; GPS **%100 3D kilit** (ortalama `12,0`, min `8` uydu).
  - Yarı dolu pille (`3,724 V` → `3,284 V`) toplam **972,7 mAh (`3,451 Wh`)** tüketim; ortalama yük akımı **81,4 mA** (`0,289 W`, aktif RF yayını dahil).
- **Çift Yönlü Uplink & ACK Doğrulaması (433 MHz, SF12, CR 4/5):**
  - Düzenli seride **26/26 (%100)** `PING` → `ACK` başarısı (genel toplam 31/35), ortalama gidiş-dönüş süresi (RTT) **2080 ms** (medyan `2076 ms`, std `30,9 ms`).
  - `GET_TLM` (`2067 ms` ACK + anlık TLM), `SET_MODE SAFE` (`2068 ms`) ve `SET_MODE NOMINAL` (`2084 ms`) komutları uçtan uca doğrulandı.
- **SD Kart Sıcak Çıkar-Tak (Hot-Swap) Kurtarma (`SF1-NCR-001` Kapanışı):**
  - Çalışma sırasında kart çıkarıldığında `Flags: 0xFF → 0x7F` (bit 7 temiz düşüş); kart yokken RF ve telemetride sıfır kesinti.
  - Kart geri takıldığında 30 sn toparlanma döngüsüyle `Flags: 0x7F → 0xFF` otomatik dönüş (0 reset, kesintisiz `Uptime`).
- **Görev Çevrimi ve Sensör Zinciri:**
  - `BEACON 24 s` + `TLM 46 s` ile toplam görev çevrimi **~%9,4 (<%10)**.
  - Tüm alt sistemler (`INA219`, `MPU6050`, `BMP580`, `ADS1115`, `QMC6308`, `2× DS18B20`, `NEO-M8N`, `SX1278`, `microSD`) pilden `0xFF` (8/8 OK) ile doğrulanmıştır.
  - IMU Z/Y/X sabit ofsetleri (`−13 / +93 / +149 mg`) 12 saatlik durgun test medyanlarına göre `mpu6050.py` içine işlenmiştir.

**Henüz doğrulanmadı (Faz 3 kapsamı):**
- Uzun menzil (1 → 20 km) saha testi ve gerçek bağlantı bütçesi ölçümü,
- 4 kanallı LDR tam güneş yönü kalibrasyonu (mevcut testte Y ekseni LDR'leri takılı değil),
- `VBAT_SYS`–`VSYS` Schottky koruma diyodu montajı (`SF2-NCR-012`),
- QMC6308 manyetometre yazmaç haritası entegrasyonu (`SF2-NCR-009`),
- Termal / vakum / titreşim çevresel testleri.

<a id="bilinen-sorunlar-ve-duzeltme-plani"></a>
## Bilinen sorunlar ve düzeltme planı

Numaralar, teknik raporun uygunsuzluk kayıtlarıyla (`SF2-NCR-xxx`) aynıdır.

| NCR | # | Sorun | Öncelik | Durum |
|---|---|---|---|---|
| SF2-NCR-001 | 1 | Yayın zamanlaması (`< %10` görev çevrimi & RX penceresi) | **Yüksek** | ✅ Kapatıldı (`24 s / 46 s`, ~%9,4) |
| SF2-NCR-002 | 2 | Komut uplink'i uçtan uca uyumsuz | **Yüksek** | ✅ Kapatıldı (`TYPE 0x10`, `TX <hex>` köprüsü) |
| SF2-NCR-003 | 3 | GUI "ACK" gösterimi çıkarımsal | **Yüksek** | ✅ Kapatıldı (gerçek `0x11/0x12` ACK/NACK) |
| SF2-NCR-004 | 4 | GUI downlink çözümü protokole uymuyor | Orta | ✅ Kapatıldı (`v4.4` birebir `struct` + XOR) |
| SF2-NCR-005 | 5 | Yer istasyonu çıktı biçimi | Orta | ✅ Kapatıldı (`RX <hex> <rssi> <snr>`) |
| SF2-NCR-006 | 6 | LoRa CR/BW yapılandırma farkı | Orta | ✅ Kapatıldı (iki uçta `CR 4/5`, `0x1D = 0x72`) |
| SF2-NCR-007 | 7 | IMU kalibrasyonu taşınmadı | Orta | ✅ Kapatıldı (`mpu6050.py` ofset düzeltmesi) |
| SF2-NCR-008 | 8 | LDR bölücüsü doygun | Orta | 🟡 Kısmen (`1 kΩ` takıldı; Y ekseni LDR montajı bekliyor) |
| SF2-NCR-009 | 9 | QMC6308 sürücüsü | Düşük | ⏳ Açık (Faz 3 WP3) |
| SF2-NCR-010 | 10 | Eski `flight_telemetry.csv` karışık şema | Düşük | ⏳ Açık (yeni kayıtlar temiz şemada) |
| SF2-NCR-011 | 11 | GUI "Simülasyon" konum modu | Düşük | ✅ Kapatıldı (`v4.4`'te kaldırıldı, GPS filtresi eklendi) |
| SF2-NCR-012 | 12 | `VBAT_SYS`–`VSYS` koruma diyodu yok | Orta | ⏳ Açık (`1N5819` montajı planlı) |
| SF1-NCR-001 | 13 | (Faz 1'den) SD kaydının sessizce durması | **Yüksek** | ✅ Kapatıldı (30 sn hot-swap kurtarma doğrulandı) |

<a id="faz-3-plani"></a>
## Faz 3 planı

Faz 3'ün amacı, EM prototipi çalışan S&F protokolüne, ölçülmüş menzil ve güç bütçesine, çevresel kalifikasyon kanıtına ve izinli bir frekans/güç yapılandırmasına sahip bir **uçuş modeli (FM) adayına** dönüştürmektir (hedef: TRL 5–6).

| İş paketi | İçerik |
|---|---|
| WP1 — Protokol ve S&F | S&F mesaj kuyruğu (kalıcı depolama, mesaj kimliği, TTL, yeniden iletim); mesaj bütünlüğü ve yetkilendirme; yörünge geçişi simülasyonu |
| WP2 — Güç (EPS) | Güneş paneli şarj akımı, düşük pil davranışı, `1N5819` ters besleme koruması (`SF2-NCR-012`) |
| WP3 — Sensör/ADCS verisi | IMU 6 yön ölçek kalibrasyonu, QMC6308 sürücüsü (`SF2-NCR-009`), 4× LDR güneş yönü algoritması |
| WP4 — Dayanıklılık | Bağımsız WDT, hata sayaçları, 72 saat kesintisiz soak testi |
| WP5 — RF saha testi | Kademeli menzil: 1 → 5 → 10 → 20 km; RSSI/SNR/PER kaydı; isteğe bağlı yüksek irtifa balonu bağlantısı |
| WP6 — Çevresel | Termal döngü, vakum, titreşim ve şok |
| WP7 — Mekanik / uyumluluk | Uçuşa uygun şasi malzemesi, RBF ve dağıtım anahtarı, CubeSat şartnamesi uygunluk matrisi |
| WP8 — Yer segmenti | Geçiş tahmini (TLE), yönlü anten, otomatik oturum kaydı |
| WP9 — Mevzuat ve lisans | 433 MHz kullanım sınırları, frekans koordinasyonu ve ulusal kurum izni |
| WP10 — Konfigürasyon yönetimi | Sürüm etiketleme, birim testleri, tek kayıt şeması, NCR takibi |

<a id="kurulum"></a>
## Kurulum

**Uydu (MicroPython):** `firmware/satellite/` içindeki tüm `.py` dosyalarını Pico'ya kopyalayın; `main.py` açılışta çalışır.
SD kart FAT32 olmalıdır. Başlangıç modu `config.py` içindeki `START_MODE` ile seçilir.

**Yer istasyonu Pico'su:** `firmware/ground_station/main.py` dosyasını Pico'ya `main.py` olarak yükleyin (sürücü sınıfı dosyanın içindedir).

**GUI:**
```bash
pip install pyserial tkintermapview matplotlib
python pc/mission_control_v4_4.py
```
Harita açılışta nötr bir konumdadır; kendi konumunuzu haritada seçip **"Ev (0m) Yap"** ile ayarlayın.

<a id="depo-yapisi"></a>
## Depo yapısı

```
firmware/satellite/       uydu yazılımı (MicroPython)
firmware/ground_station/  yer istasyonu Pico alıcı/verici köprüsü
pc/                       masaüstü görev kontrol arayüzü (mission_control_v4_4.py)
cad/                      1U iskelet, kapak ve panel yuvası (STEP, SolidWorks 2026)
data/                     örnek kayıtlar (konum bilgisi temizlenmiştir)
docs/                     teknik raporlar (SF2-FLT-TR-002), görseller, üçüncü taraf notları
```

<a id="yasal-not"></a>
## Yasal not

433 MHz bandında yayın gücü, görev çevrimi ve izin koşulları ülkeye göre değişir (Türkiye'de lisanssız
kısa mesafe cihaz düzenlemeleri veya amatör telsiz lisansı). Varsayılan 20 dBm yalnızca laboratuvar/test
amaçlıdır; kullanmadan önce yürürlükteki mevzuata uygun ayarlayın. Uydu yayını için ayrıca frekans
koordinasyonu ve ulusal kurum izni gerekir (Faz 3, WP9). Antensiz yayın yapmayın (PA hasarı).
Li-Po için koruma devreli şarj modülü kullanın ve düşük sıcaklıkta şarj etmeyin.

<a id="lisans"></a>
## Lisans

Kod [MIT](LICENSE) lisansıyla paylaşılmıştır. Üçüncü taraf notları için [`docs/THIRD_PARTY.md`](docs/THIRD_PARTY.md) dosyasına bakın.
