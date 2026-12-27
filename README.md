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
