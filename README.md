# SF Node 2 — 1U CubeSat Aviyonik Telemetri Sistemi

RP2040 (Raspberry Pi Pico) tabanlı, 1U CubeSat formunda bir görev yükü ve yer istasyonu prototipi.
Sensör füzyonu, SD kart kaydı, özel ikili LoRa telemetri protokolü (SF12, 433 MHz) ve masaüstü
görev kontrol arayüzünü içerir. Proje, 1U CubeSat **Store & Forward (S&F)** haberleşme uydusu
geliştirme programının **Faz 2** (EM prototip) aşamasıdır.

> **Proje durumu:** Masaüstü (bench) doğrulamalı mühendislik modeli (EM) — **TRL 4**.
> Donanım–yazılım entegrasyonu, protokol tasarımı ve veri kaydı çalışır durumda.
> **Uzun menzil saha testi yapılmadı (Faz 3'te planlı); bu depoda menzil iddiası yoktur.**
> Yerden komut → uydu → ACK yolu şu an **çalışmamaktadır** ve yayın zamanlaması düzeltilmeyi
> beklemektedir. Ayrıntılar için bkz. [Bilinen sorunlar](#bilinen-sorunlar-ve-duzeltme-plani) ve
> [Teknik Rapor SF2-FLT-TR-002](docs/SF2-FLT-TR-002_RevA.pdf).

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
| **Faz 1 — SF Node 1 (FlatSat)** | Breadboard üzerinde I2C/SPI/UART veri yolları, güç tüketimi, 433 MHz bağlantı; 600 m'de 24 saat 38 dakikalık saha testi (SF1-FLT-TR-001) | Tamamlandı; SF1-NCR-001 açık |
| **Faz 2 — SF Node 2 (1U EM)** | Katmanlı 1U prototip, ikili protokol, SD kaydı, yer istasyonu GUI, masaüstü doğrulama (**bu depo**, SF2-FLT-TR-002) | Rapor yayımlandı; bench düzeltmeleri sürüyor |
| **Faz 3 — Kapanış ve kalifikasyon** | Uplink/ACK ve S&F protokolü, kademeli menzil testi, çevresel testler, mevzuat, uçuş modeli (FM) adayı | Planlı |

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
    GLORA[Ra-02 SX1278] --- GPICO[Pico] -->|USB seri| PC[Görev Kontrol GUI v4.3]
  end
  LORA <-. 433 MHz, SF12 .-> GLORA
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
| Güneş sensörü | 4× LDR (+X, −X, +Y, −Y) + ADS1115 (0x48), 10 kΩ gerilim bölücü |
| Güç ölçümü | INA219 (0x40), sistem yüküne seri (yalnızca yük akımı; şarj akımı ölçülmez) |
| Güç | Güneş panelleri (2 karşılıklı yüz) → 1N5819 → TP4056 → Li-Po, RBF (remove-before-flight) anahtarı |
| Sıcaklık | 2× DS18B20 (pil ve LoRa gövdesi), tek 1-Wire hattı, 4,7 kΩ pull-up |
| Konum | u-blox NEO-M8N (UART, NMEA) |
| Telsiz | Ra-02 / SX1278, 433 MHz (PA_BOOST) |
| Kayıt | microSD (SPI0) |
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
> riskini ortadan kaldırmak için `VBAT_SYS` ile Pico `VSYS` arasına bir Schottky diyot eklenmesi
> planlanmaktadır (bkz. sorun 12).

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

**Çalışma modları:** SAFE (yalnızca beacon, 5 s) ve NOMINAL (beacon + TLM). Başlangıç modu `config.py` içindeki `START_MODE`.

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

433 MHz · SF12 · BW 125 kHz · **CR 4/5** · preamble 8 · açık başlık · CRC açık · LowDataRateOptimize açık (`RegModemConfig3` 0x26) · PA_BOOST +20 dBm (`RegPaDac` 0x87, `RegPaConfig` 0x8F).
(Faz 1'de +14 dBm ve SF7/SF9 kullanılmıştı.)

**Havada kalma süresi** (Semtech formülü, BW 125 kHz, preamble 8 — *kuramsal*):

| Ayar | TLM (49 B) | BEACON (12 B) |
|---|---|---|
| **SF12, CR 4/5 (fiilî)** | **2,30 s** | **1,16 s** |
| SF12, CR 4/8 | 3,28 s | 1,45 s |
| SF9, CR 4/5 | 0,33 s | 0,14 s |
| SF7, CR 4/5 | 0,10 s | 0,04 s |

%10 görev çevrimi için asgari aralık (SF12, CR 4/5): TLM ≈ **23 s**, BEACON ≈ **11,6 s**.

**Kuramsal bağlantı bütçesi (serbest uzay — ölçüm değildir):** SX1278 veri sayfası tipik duyarlılığı SF12 / 125 kHz için
yaklaşık −137 dBm. 20 km, 433 MHz için FSPL ≈ 111 dB; 20 dBm çıkış ve 0 dBi antenlerle alınan güç ≈ −91 dBm, yani
kuramsal marj ≈ 46 dB. Gerçek marj arazi, ufuk, anten kazancı/yönelimi, kablo/konnektör kayıpları ve 433 MHz gürültü
tabanına bağlıdır.
Faz 1'in 600 m'lik kentsel hattında ölçülen RSSI (−99 dBm), serbest uzay hesabına göre yaklaşık **32 dB ek kayıp** anlamına gelir
(0 dBi anten varsayımıyla türetilmiş tahmin); bu değer yalnızca Faz 3 menzil planlamasında muhafazakâr referans olarak kullanılacaktır.
**Menzil iddiası, saha testi tamamlanana kadar yapılmamaktadır.**

## Yer istasyonu

Yer istasyonu: Pico + Ra-02, USB seri (115200) üzerinden bilgisayara bağlanır. PC tarafında
[`mission_control_v4_3.py`](ground_station_gui/mission_control_v4_3.py) (Tkinter) üç sekme sunar:

| Sekme | İşlev |
|---|---|
| Canlı operasyon & harita | Paket durumu, güç, sıcaklık, basınç/irtifa (AGL/ASL), ivme, güneş yönü, GPS, komut paneli |
| Canlı grafikler | Son 150 paket: irtifa, gerilim/akım, sıcaklık, ivme |
| SD / log analizi | CSV/LOG yükleme, min/maks özetleri, özel grafik, rota yeniden oynatma, ham veri tablosu, CSV dışa aktarma |

Alım biçimi: yer istasyonu Pico'sunun seriden `aa55<hex> | RSSI | SNR` satırı basması beklenir
(mevcut Pico çıktısı bu biçimle uyuşmuyor — bkz. sorun 5).

<p align="center">
  <img src="docs/img/gui_live_operation.png" width="49%" alt="Canlı operasyon sekmesi (harita gizlenmiştir)">
  <img src="docs/img/gui_log_analysis.png" width="49%" alt="Log analiz sekmesi">
</p>

> Ekran görüntüleri arayüzü bağlantısız hâlde gösterir. Harita, gizlilik nedeniyle kapatılmıştır.
> Arayüzdeki "Simülasyon" konum modu gerçek GPS verisi değildir.

<a id="dogrulananlar"></a>
## Doğrulananlar

Aşağıdakiler masaüstü ortamında, kayıtlı verilerle doğrulanmıştır ([`data/`](data), [`docs/img/data_overview.png`](docs/img/data_overview.png)):

- **Sensör zinciri:** INA219, MPU6050, BMP580, ADS1115, QMC6308, 2× DS18B20, NEO-M8N, SX1278 (`RegVersion = 0x12`) ve microSD tek sistemde çalışır; I2C taramasında 0x2C, 0x40, 0x47, 0x48, 0x69 görülür.
- **GPS:** `sfn2_log.csv` — 7.894 kayıt, 36,4 dakika, %99,9 fix oranı, en fazla 11 uydu.
- **SD kaydı ve uzun süreli çalışma\*:** `flight_telemetry.csv` — 50.813 geçerli kayıt (~14,1 saat), 21 oturum. En uzun kesintisiz oturum **13,14 saat** (47.295 kayıt, en büyük boşluk 2 s): pil gerilimi 3,96 V → 3,73 V, ortalama yük akımı ≈ 54 mA (≈ 208 mW).
- **Basınç/sıcaklık tutarlılığı:** 914–921 hPa; BMP580 ve DS18B20 sıcaklıkları birbiriyle uyumlu.
- **İkili protokol:** kodlayıcı/çözücü çifti ([`protocol.py`](firmware/satellite/protocol.py), [`telemetry.py`](firmware/satellite/telemetry.py)) yazılım düzeyinde doğrulanmıştır.
- **SX1278 sürücüsü:** register seviyesinde, SF12 için LowDataRateOptimize dahil.

> \* **Kayıt kaynağı notu:** 47.295 kayıtlık / 13,14 saatlik oturum ve 3,73 V bitiş gerilimi, Faz 1 raporundaki
> (SF1-FLT-TR-001, Bölüm 5) SD kaydının durduğu segmentle örtüşmektedir. Bu nedenle bu değerler FlatSat
> kampanyasından devralınan kayıtlara dayanıyor olabilir; hangi donanımdan alındıkları Faz 3 başında
> kesinleştirilecek, o zamana kadar Node 2'ye özgü kanıt sayılmamalıdır.
> **54 mA** ortalama akım, o oturumdaki yazılım yapılandırmasına aittir; LoRa yayını bu kayıtlardan ayırt edilemez ve
> yayın yapan bir uçuş yazılımı için temsilî değildir.

**Henüz doğrulanmadı:**
- uzun menzil (km) saha testi ve LoRa bağlantı bütçesi ölçümü,
- kısa mesafe LoRa alımı kaydı (RSSI/SNR/mesafe/anten) — yapıldığı belirtiliyor, kayıt eklenecek,
- yerden komut → uydu → ACK uçtan uca (şu an çalışmıyor),
- güneş yönü (LDR) kalibrasyonu,
- SD yazma hatasından otomatik kurtarma (SF1-NCR-001 kapanışı),
- termal / vakum / titreşim testleri.

<a id="bilinen-sorunlar-ve-duzeltme-plani"></a>
## Bilinen sorunlar ve düzeltme planı

Bu liste kodun ve kayıtların gözden geçirilmesiyle çıkarılmıştır; açık olması bilinçli bir tercihtir.
Numaralar, teknik raporun uygunsuzluk kayıtlarıyla (SF2-NCR-xxx) aynıdır.

| NCR | # | Sorun | Öncelik |
|---|---|---|---|
| SF2-NCR-001 | 1 | Yayın zamanlaması | **Yüksek** |
| SF2-NCR-002 | 2 | Komut uplink'i uçtan uca uyumsuz | **Yüksek** |
| SF2-NCR-003 | 3 | GUI "ACK" gösterimi çıkarımsal | **Yüksek** |
| SF2-NCR-004 | 4 | GUI downlink çözümü protokole uymuyor | Orta |
| SF2-NCR-005 | 5 | Yer istasyonu çıktı biçimi | Orta |
| SF2-NCR-006 | 6 | LoRa CR/BW yapılandırma farkı | Orta |
| SF2-NCR-007 | 7 | IMU kalibrasyonu taşınmadı | Orta |
| SF2-NCR-008 | 8 | LDR bölücüsü doygun | Orta |
| SF2-NCR-009 | 9 | QMC6308 sürücüsü | Düşük |
| SF2-NCR-010 | 10 | `flight_telemetry.csv` karışık şema | Düşük |
| SF2-NCR-011 | 11 | GUI "Simülasyon" konum modu | Düşük |
| SF2-NCR-012 | 12 | `VBAT_SYS`–`VSYS` koruma diyodu yok | Orta |
| SF1-NCR-001 | 13 | (Faz 1'den) SD kaydının sessizce durması | **Yüksek** |

1. **Yayın zamanlaması (yüksek öncelik).** `TLM_PERIOD_MS = 2000` iken bir TLM çerçevesi ~2,3 s sürer ve `send()` bloklayıcıdır. NOMINAL modda verici neredeyse sürekli yayında kalır, uydu komut dinleyemez ve %10'luk tipik görev çevrimi sınırı aşılır (SAFE modunda beacon 5 s aralıkla yayın oranı ≈ %23). Faz 1'de +14 dBm / 1 Hz yayın kullanıldığı için bu durum orada görünmemiş, SF12'ye geçişle ortaya çıkmıştır. Plan: TLM aralığını ≥ 23 s yapmak veya SF/yük boyutunu düşürmek, TX–RX pencerelerini ayırmak.
2. **Komut uplink'i uçtan uca uyumsuz (yüksek öncelik).** GUI `TX <hex>` ile `AA 55 03 02 cmd param CRC8` çerçevesi gönderir; yer istasyonu `main.py` seri girişi okumaz ve yayın yapmaz; uydu ise `TYPE 0x10` + XOR sağlama toplamı ve farklı komut kodları bekler. Plan: tek bir protokol tanımı (ICD), yer istasyonunda seri → LoRa TX köprüsü, komut kimliği ve sıra numarasına göre gerçek ACK/NACK eşleştirmesi.
3. **GUI "ACK" gösterimi çıkarımsaldır (yüksek öncelik).** Komuttan sonraki 6 s içinde gelen herhangi bir paket "onaylandı" diye işaretlenir; gerçek ACK/NACK çerçevesi doğrulanmaz.
4. **GUI downlink çözümü protokol tablosuna uymaz.** Arayüz yük düzenini sezgisel tarama ile çözer (ofset/endian tahmini); `protocol.py` ve `telemetry.decode_tlm` ile aynı düzeni kullanmalıdır. Sağlama toplamı doğrulanmaz.
5. **Yer istasyonu çıktı biçimi.** `firmware/ground_station/main.py` çıktısı (`[GELEN PAKET …] İçerik: b'…'`), GUI'nin beklediği `aa55<hex> | RSSI | SNR` biçimiyle uyuşmaz; canlı veri GUI'de görünmez.
6. **Yapılandırma ile gerçek ayar farkı.** `config.py` içindeki `LORA_CR = 8` ve `LORA_BW` uydu sürücüsüne iletilmez (fiilî CR 4/5). Yer istasyonu sürücüsü `cr=8` ile `RegModemConfig1` alanına geçersiz (rezerve) bir kodlama oranı yazar. Açık başlıklı alımda sorun çıkarmaması beklenir ama düzeltilmelidir; havada kalma hesapları ve bağlantı bütçesi iki uçta register geri okumasıyla doğrulanmalıdır.
7. **IMU kalibrasyonu bu sürüme taşınmadı.** Ham değerlerde Z ≈ 1,14–1,17 g (beklenen ≈ 1 g). 6 yönlü kalibrasyon yöntemi (ofset, ölçek, jiroskop bias) entegre edilecek.
8. **LDR bölücüsü doygun.** 10 kΩ alt dirençle oda ışığında kanallar besleme rayına yaklaşır; güneş yönü hesabı anlamsızdır. Alt direnç düşürülecek (~1 kΩ denenecek), ardından güneş yönü açısı telemetriye eklenecek.
9. **QMC6308 sürücüsü.** `qmc5883.py` 0x2C adresinde QMC5883L yazmaç haritasını kullanır; QMC6308 için ayrı bir harita gerekir. Manyetometre verisi şimdilik telemetriye girmiyor.
10. **`flight_telemetry.csv` karışık şemalar içerir** (15 sütunluk bölüm + sonradan eklenmiş 17/21/23 sütunlu satırlar, 390 tamamen sıfır satır). Analiz araçları yalnızca ilk bölümü okumalıdır; plan: oturum başına ayrı dosya veya şema sürüm sütunu.
11. **Arayüzdeki "Simülasyon" konum modu** ivmeölçerden yapay konum üretir; yalnızca arayüz testi içindir, gerçek veriyle karışmamalıdır.
12. **Ters besleme riski.** `VBAT_SYS` ile Pico `VSYS` arasında koruma diyodu yok; USB takılıyken pil bağlıysa hat USB'den beslenebilir. Plan: Schottky diyot eklemek ve LoRa TX dahil akım bütçesini ölçmek.
13. **SD kaydının sessizce durması (SF1-NCR-001, Faz 1'den devralındı, yüksek öncelik).** Faz 1 saha testinde uçuş içi SD kaydı, genel bir `try: … except: pass` bloğu ve I/O hatasında dosya tanıtıcısının yeniden açılmaması nedeniyle hata kodu vermeden kalıcı olarak durmuştur (RF telemetri etkilenmemiştir). Faz 2 yazılımında özel SD hata yakalama ve yeniden açma mantığının varlığı **doğrulanmamıştır**. Plan: SD hatalarını ayrı yakalamak, dosyayı kapatıp yeniden açmak / kartı yeniden başlatmak, `sd_write_fail_count` ve kayıt sağlığı bitini telemetriye eklemek, bağımsız bir WDT görevi.

## Faz 3 planı

Faz 3'ün amacı, EM prototipi çalışan çift yönlü komut/ACK ve S&F protokolüne, ölçülmüş menzil ve güç bütçesine, çevresel kalifikasyon kanıtına ve izinli bir frekans/güç yapılandırmasına sahip bir **uçuş modeli (FM) adayına** dönüştürmektir (hedef: TRL 5–6).

**Giriş (Faz 2 çıkış) kriterleri:** SF2-NCR-001, 002, 003 ve SF1-NCR-001 kapatılmış ve bench'te doğrulanmış; kısa mesafe RF test kaydı eklenmiş; kayıt kaynağı belirsizliği giderilmiş; yazılım sürümü dondurulmuş ve ICD yayımlanmış olmalı.

| İş paketi | İçerik |
|---|---|
| WP1 — Protokol ve S&F | Uplink/ACK doğrulaması; S&F mesaj kuyruğu (kalıcı depolama, mesaj kimliği, TTL, yeniden iletim); mesaj bütünlüğü ve yetkilendirme; yörünge geçişi simülasyonu |
| WP2 — Güç (EPS) | TX dahil akım bütçesi, güneş paneli şarj akımı, düşük pil davranışı, ters besleme koruması |
| WP3 — Sensör/ADCS verisi | IMU 6 yön kalibrasyonu, QMC6308 sürücüsü, LDR güneş yönü algoritması |
| WP4 — Dayanıklılık | Bağımsız WDT, SD kurtarma, hata sayaçları, 72 saat kesintisiz soak testi |
| WP5 — RF saha testi | Kademeli menzil: 1 → 5 → 10 → 20 km; RSSI/SNR/PER kaydı; isteğe bağlı yüksek irtifa balonu bağlantısı |
| WP6 — Çevresel | Termal döngü, vakum, titreşim ve şok (seviyeler fırlatma sağlayıcısı gereksinimlerinden) |
| WP7 — Mekanik / uyumluluk | Uçuşa uygun şasi malzemesi, RBF ve dağıtım anahtarı, CubeSat şartnamesi uygunluk matrisi |
| WP8 — Yer segmenti | GUI v5 (ortak çözücü, doğrulanmış ACK), geçiş tahmini (TLE), yönlü anten |
| WP9 — Mevzuat ve lisans | 433 MHz kullanım sınırları, frekans koordinasyonu ve ulusal kurum izni |
| WP10 — Konfigürasyon yönetimi | Sürüm etiketleme, birim testleri, tek kayıt şeması, NCR takibi |

**Hedef kabul ölçütleri** (planlanan; nihai değerler gereksinimlerle teyit edilecek):

| Test | Hedef |
|---|---|
| Verici görev çevrimi (NOMINAL) | ≤ %10 (ölçülmüş TX süresi / toplam süre) |
| Komut → ACK (bench) | 100 komutta ≥ %99 doğru ACK; yanlış-pozitif ACK = 0 |
| Sürekli çalışma / SD kaydı | 72 saat, 5 s'den uzun kayıt boşluğu yok; SD hata sayacı telemetride görünür |
| S&F | Kuyruktaki mesajların ≥ %99'u görünürlük penceresinde iletilir; çift teslim yok |
| Menzil (saha) | Her adımda ölçülmüş PER ve RSSI/SNR; iddia yalnızca ölçülen en uzak başarılı mesafe için |

## Kurulum

**Uydu (MicroPython):** `firmware/satellite/` içindeki tüm `.py` dosyalarını Pico'ya kopyalayın, `main.py` açılışta çalışır.
SD kart FAT32 olmalıdır. Başlangıç modu `config.py` içindeki `START_MODE` ile seçilir.
Zamanlama sorunu (sorun 1) giderilene kadar NOMINAL modda sürekli yayın yapılmamalıdır.

**Yer istasyonu Pico'su:** `firmware/ground_station/main.py` dosyasını Pico'ya `main.py` olarak yükleyin (sürücü sınıfı dosyanın içindedir).

**GUI:**
```bash
pip install pyserial tkintermapview matplotlib
python ground_station_gui/mission_control_v4_3.py
```
Harita açılışta nötr bir konumdadır; kendi konumunuzu haritada seçip "Ev Yap" ile ayarlayın.

<a id="depo-yapisi"></a>
## Depo yapısı

```
firmware/satellite/       uydu yazılımı (MicroPython)
firmware/ground_station/  yer istasyonu Pico alıcısı
ground_station_gui/       masaüstü görev kontrol arayüzü (Python / Tkinter)
cad/                      1U iskelet, kapak ve panel yuvası (STEP, SolidWorks 2026)
data/                     örnek kayıtlar (konum bilgisi temizlenmiştir)
docs/                     teknik raporlar (SF2-FLT-TR-002), görseller, üçüncü taraf notları
```

## Yasal not

433 MHz bandında yayın gücü, görev çevrimi ve izin koşulları ülkeye göre değişir (Türkiye'de lisanssız
kısa mesafe cihaz düzenlemeleri veya amatör telsiz lisansı). Varsayılan 20 dBm yalnızca laboratuvar/test
amaçlıdır; kullanmadan önce yürürlükteki mevzuata uygun ayarlayın. Uydu yayını için ayrıca frekans
koordinasyonu ve ulusal kurum izni gerekir (Faz 3, WP9). Antensiz yayın yapmayın (PA hasarı).
Li-Po için koruma devreli şarj modülü kullanın ve düşük sıcaklıkta şarj etmeyin.

## Lisans

Kod [MIT](LICENSE) lisansıyla paylaşılmıştır. Üçüncü taraf notları için [`docs/THIRD_PARTY.md`](docs/THIRD_PARTY.md) dosyasına bakın.

## Faz 2 — Donanım Doğrulama ve Çift Yönlü Haberleşme (Tamamlandı)

### Donanım Düzeltmeleri
- **MicroSD Güç Hattı:** Pil çalışmasında (`RBF` açık, USB çıkık) SD kartın düşmesine yol açan `VBUS` beslemesi iptal edildi; modül regülatörü baypas edilerek Pico `3V3(OUT)` (Pin 36) hattından doğrudan regüleli `3.3 V` beslemeye alındı.
- **LDR Girişleri (`ADS1115`):** Tüm kanallara `1 kΩ` pull-down dirençleri eklendi; boş kanalların `0 mV` sabitliği ve takılı kanalların ışık tepkisi (`~10 mV → 2360 mV`) doğrulandı.

### Yazılım ve Protokol Düzeltmeleri
- **Uydu (`sat/main.py`, `sat/logger.py`):**
  - SF12 yayın süresi (`~2.3 s`) nedeniyle uplink komutlarının havada çarpışmasını önlemek için her yayın sonrası `2100 ms` senkron RX dinleme penceresi eklendi ve `BEACON`/`TLM` paketlerinin ardışık çakışması giderildi.
  - SD başlatma sekansı `100 kHz` başlangıç hızı, `CS=HIGH` uyandırma darbeleri ve 5 yeniden deneme ile hem pil hem soft-reboot için kararlı hâle getirildi.
- **Yer İstasyonu (`gs/main.py`):**
  - Tek yönlü metin çıktısı yerine çift yönlü `RX <hex> <rssi> <snr>` / `TX <hex>` seri köprüsü eklendi.
  - `SX1278` donanım `PayloadCrcError` (`0x20`) kontrolü aktif edilerek bozuk RF paketleri PC'ye ulaşmadan elendi.
- **Görev Kontrol Arayüzü (`pc/mission_control_v4_4.py`):**
  - Protokol çözücü `protocol.py` ile birebir eşitlendi (`Big-Endian` paket yapısı + zorunlu `XOR` checksum doğrulaması).
  - Sahte konum ve harita sıçramalarını engellemek için `flags & 0x40`, `sats >= 4` ve 2 paket doğrulamalı mesafe/hız filtresi eklendi.
  - Analiz sekmesine uydunun `/sd/tlm.csv` formatı ve filtrelenmiş harita rota çizimi eklendi.

### Doğrulama Özeti (Pil Beslemesi — `1S Li-Po`, 433 MHz SF12)
- **Güç & Telemetri:** `3.73–3.78 V`, `+75–93 mA`, tüm alt sistem bayrakları `0xFF` (8/8 OK), `0%` paket kaybı.
- **SD Kayıt:** Pilden açılışta `/sd/tlm.csv` kaydı ve soft-reboot sonrası yeniden bağlanma doğrulandı.
- **Çift Yönlü Uplink (5/5 ACK):** `PING`, `SET_MODE (SAFE / NOMINAL)` ve `GET_TLM` komutlarına `~2.26 s` gidiş-dönüş süresiyle `ACK` alındı.
