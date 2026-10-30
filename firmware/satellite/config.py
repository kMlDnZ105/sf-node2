"""Kat 1 Pico — omurga pinleri ve I2C adresleri.

Güç yazılımda yok. Panel dizisi Mini360 buck'tan geçer, sonra TP4056'ya girer:
8 hücre, 40 mm x 40 mm, 1.5 V / 100 mAh, 4 seri x 2 paralel.
"""

# --- I2C0 (omurga Pin 5/6) ---
I2C_ID = 0
I2C_SDA = 0   # GP0  Pico Pin 1
I2C_SCL = 1   # GP1  Pico Pin 2
I2C_FREQ = 100_000  # katlar arası kablo için güvenli

# --- UART1 GPS NEO-M8N ---
UART_ID = 1
UART_TX = 4   # GP4  Pico Pin 6  -> GPS RX
UART_RX = 5   # GP5  Pico Pin 7  <- GPS TX
UART_BAUD = 9600

# --- SPI1 Ra-02 SX1278 (20 km Uzun Menzil Ayarları) ---
SPI_LORA_ID = 1
LORA_SCK = 10   # GP10 Pico Pin 14
LORA_MOSI = 11  # GP11 Pico Pin 15
LORA_MISO = 12  # GP12 Pico Pin 16
LORA_CS = 13    # GP13 Pico Pin 17
LORA_RST = 14   # GP14 Pico Pin 19
LORA_DIO0 = 15  # GP15 Pico Pin 20
LORA_FREQ_HZ = 433_000_000
LORA_TX_DBM = 20  # 20 dBm (Maksimum çıkış gücü)
LORA_SF = 12      # 20 km saha testi için maksimum menzil (SF12)
LORA_BW = 125000  # 125 kHz Bant Genişliği
LORA_CR = 8       # 4/8 Error Coding (Gürültüye dayanıklılık)

# --- SPI0 MicroSD (omurgaya girmez) ---
SPI_SD_ID = 0
SD_MISO = 16  # GP16 Pico Pin 21
SD_CS = 17    # GP17 Pico Pin 22
SD_SCK = 18   # GP18 Pico Pin 24
SD_MOSI = 19  # GP19 Pico Pin 25
SD_MOUNT = "/sd"

# --- 1-Wire DS18B20 (pil + LoRa gövde, aynı hat) ---
ONEWIRE_PIN = 22  # GP22 Pico Pin 29  omurga Pin 7

# --- I2C adresleri ---
ADDR_INA219 = 0x40
ADDR_QMC5883 = 0x2C  # taramada 0x2C göründü (0x0D değil)
ADDR_QMC5883_ALT = 0x0D
ADDR_HMC5883 = 0x1E
ADDR_BMP580 = 0x47
ADDR_ADS1115 = 0x48
ADDR_MPU6050 = 0x69  # AD0 = 3V3

# --- uçuş zamanlama ---
BEACON_PERIOD_MS = 5000
TLM_PERIOD_MS = 2000
LOG_PERIOD_MS = 2000
START_MODE = 1  # 0 SAFE, 1 NOMINAL
INA219_SHUNT_OHM = 0.1
INA219_MAX_A = 2.0