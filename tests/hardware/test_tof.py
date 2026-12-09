import time, board, busio, adafruit_vl53l0x
i2c = busio.I2C(board.SCL, board.SDA)
sensor = adafruit_vl53l0x.VL53L0X(i2c)
while True:
    print(f"{sensor.range} mm")
    time.sleep(0.5)
