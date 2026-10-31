# Üçüncü taraf ve kaynak notları

| Dosya | Not |
|---|---|
| `firmware/satellite/onewire.py`, `ds18x20.py` | MicroPython'un 1-Wire ve DS18X20 sürücülerinden uyarlanmış kısa kopyalar (MicroPython, MIT). |
| `firmware/satellite/sdcard.py` | `ReliableSD` SPI blok sürücüsü. Dosya başlığında "ReliableSD tabanlı" olarak anılıyor; **kaynağı ve lisansı yayınlamadan önce doğrulanmalıdır** (micropython-lib `sdcard.py` ile ilişkiliyse MIT atfı eklenmelidir). |
| `ground_station_gui/` | Çalışma için `pyserial` (BSD), `tkintermapview` (MIT) ve `matplotlib` (PSF tabanlı) kullanır; bu paketler depoya dahil değildir. |
| Harita karoları | `tkintermapview` çevrimiçi harita karoları kullanır; ilgili sağlayıcının kullanım şartları geçerlidir. |
| `cad/*.STEP` | SolidWorks 2026 ile hazırlanmıştır. |

Gizlilik: ham GPS kayıtları ve ev konumu depoya **dahil edilmemiştir**; `data/` altındaki örneklerden konum sütunları çıkarılmıştır.
