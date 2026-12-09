import os
import time
import serial
import pynmea2
from test_location import get_offline_address

def read_live_gps():
    # Primary serial port on Raspberry Pi (TX/RX GPIO pins 8/10)
    port = "/dev/serial0"
    baud = 9600

    print(f"Opening serial port {port} at {baud} baud...")
    
    try:
        ser = serial.Serial(port, baudrate=baud, timeout=1)
    except Exception as e:
        print(f"Error opening serial port: {e}")
        return

    print("Listening for GPS fix... (Make sure the GPS antenna is near a window or outdoors)\n")

    while True:
        try:
            line = ser.readline().decode('ascii', errors='replace').strip()
            
            # Check for NMEA sentences containing location data
            if line.startswith('$GNGGA') or line.startswith('$GPGGA') or line.startswith('$GPRMC'):
                msg = pynmea2.parse(line)
                
                # Check if we have a valid GPS coordinate fix
                if getattr(msg, 'latitude', 0) != 0 and getattr(msg, 'longitude', 0) != 0:
                    lat = msg.latitude
                    lon = msg.longitude
                    
                    print("=" * 50)
                    print(f"📍 GPS LAT : {lat:.6f}")
                    print(f"📍 GPS LON : {lon:.6f}")
                    
                    # Convert to offline Islamabad address
                    address = get_offline_address(lat, lon)
                    print(f"🏠 ADDRESS : {address}")
                    print("=" * 50)
                    
                    time.sleep(3) # Pause before printing next update
                else:
                    print("Waiting for GPS fix (Satellite searching...)...", end="\r")

        except pynmea2.ParseError:
            continue
        except KeyboardInterrupt:
            print("\nStopping GPS Reader.")
            ser.close()
            break

if __name__ == "__main__":
    read_live_gps()