# SF NODE 2

Pico üzerinde çalışan küp uydu prototipi: katlı gövde, 433 MHz LoRa telemetri, SD kaydı ve masaüstü görev ekranı.

**SF NODE 2** is a stacked CubeSat prototype. A Raspberry Pi Pico flies the sensors, a second Pico is the ground radio, and a desktop app shows the link.

![Dış görünüş](images/satellite-exterior.jpg)

## Ne yapıyor

Uydu belirli aralıklarla beacon ve tam telemetri basar, aynı çerçeveyi microSD’ye yazar, yerden gelen komutlara cevap verir. Yer istasyonu arayüzü paketi çözer, haritada konum tutar, canlı grafik çizer ve CSV kaydeder.

Radyo **433 MHz**, **SF12**, **125 kHz**, **CR 4/8**, **+20 dBm**. Bu ayar uzun menzil saha testi içindir.

## Güç

Güneş dizisi şarj entegresine doğrudan girmez.

| | |
| --- | --- |
| Hücre | 40 mm × 40 mm, 1.5 V, 100 mAh |
| Bağlantı | **4 seri × 2 paralel** (8 hücre) |
| Dizi | 6.0 V nominal, iki kol akımı |
| Sıra | **dizi → Mini360 (buck) → TP4056 → anahtar → INA219 → Pico VSYS** |

4 seri kol açık devrede yaklaşık 7–8 V görür. Bu, TP4056 giriş aralığının üst sınırıdır. Mini360 gerilimi şarj entegresinden **önce** düşürür. TP4056 lineer şarj eder; giriş yüksek kaldıkça (giriş − pil) × şarj akımı ısıya gider. Buck bu düşümü şarj çipinin dışında yapar. Yazılım bu hatta karışmaz. INA219 bara gerilimini ve akımı okur.

![Güneş paneli bağlantısı](images/solar-array-wiring.jpg)

## Katlar

| Kat | Donanım |
| --- | --- |
| Güç | TP4056, Mini360, 3.7 V Li-Po, RBF anahtar, INA219 |
| 1 | Pico, microSD (SPI0) |
| 2 | BMP580, MPU6050 (0x69), ADS1115 (0x48), GY-271, 4× LDR |
| 3 | Ra-02 (SX1278), NEO-M8N, iki DS18B20 (pil ve LoRa gövdesi, aynı 1-Wire) |

Yer istasyonu arayüzündeki kalan süre hesabı **2500 mAh** kabul eder.

![İç katlar](images/satellite-interior.jpg)

## Pico pinleri

| Sinyal | Pico | GP |
| --- | --- | --- |
| I2C0 SDA | Pin 1 | GP0 |
| I2C0 SCL | Pin 2 | GP1 |
| GPS TX← | Pin 6 | GP4 |
| GPS RX→ | Pin 7 | GP5 |
| LoRa SCK | Pin 14 | GP10 |
| LoRa MOSI | Pin 15 | GP11 |
| LoRa MISO | Pin 16 | GP12 |
| LoRa CS | Pin 17 | GP13 |
| LoRa RST | Pin 19 | GP14 |
| LoRa DIO0 | Pin 20 | GP15 |
| SD MISO | Pin 21 | GP16 |
| SD CS | Pin 22 | GP17 |
| SD SCK | Pin 24 | GP18 |
| SD MOSI | Pin 25 | GP19 |
| 1-Wire | Pin 29 | GP22 |

I2C: `0x40` INA219, `0x2C` GY-271 (yedek `0x0D`), `0x47` BMP580, `0x48` ADS1115, `0x69` MPU6050.

## Çalıştırma

Uydu Pico, Thonny:

1. `firmware/satellite/` altındaki bütün `.py` dosyalarını yükle.
2. `i2c_scan.py` çalıştır.
3. `main.py` çalıştır. Konsolda `OK` / `FAIL` satırları çıkar.

SD kart FAT32. Log: `/sd/tlm.csv`. İki DS18B20 aynı hattedır; boot’ta ROM sırası yazılır. `temp_batt` ilk ROM, `temp_lora` ikinci ROM.

Yer Pico: `firmware/ground/` dosyaları, Ra-02 aynı pinlerde.

Masaüstü görev ekranı:

```bash
pip install -r requirements.txt
python ground-station/sf_node2_gui.py
```

Arayüz seri hatta `aa55` ile başlayan hex çerçeve arar, uplink’i `TX <hex>` satırı olarak yollar. Örnek kayıtlar `logs/` altında.

![Görev ekranı](images/ground-gui.png)

## Repodaki diğer şeyler

- `images/` — uydu, kat kartları, yer istasyonu, arayüz
- `cad/` — PETG iskelet, yan duvar, üst kapak, panel yuvası (STEP)
- `logs/` — SD ve yer istasyonu kayıtları (`flight_telemetry.csv`, `sfn2_log.csv`, `tlm.csv`)

![Yer istasyonu](images/ground-station.jpg)
