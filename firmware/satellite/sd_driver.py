
import time
from machine import Pin, SPI

class ReliableSD:
    
spi = SPI(0, baudrate=1_000_000, polarity=0, phase=0,
          sck=Pin(18), mosi=Pin(19), miso=Pin(16))
sd = ReliableSD(spi, Pin(17, Pin.OUT))
os.mount(sd, "/sd")
print(os.listdir("/sd"))