"""
STM32 Seri Port Haberleşme Modülü
Gerçek donanım entegrasyonu için
"""

import serial
import struct
import time
from typing import Optional
from dataclasses import dataclass


@dataclass
class GPSData:
    """GPS verisi"""
    latitude: float
    longitude: float
    timestamp: float
    speed_kmh: float = 0.0
    hdop: float = 1.0
    is_valid: bool = True
    satellites: int = 0


class STM32Communication:
    """
    STM32 ile seri port üzerinden haberleşme
    
    Protokol:
    - Start Byte: 0xAA
    - Data Type: 0x01 (GPS)
    - Payload: 24 bytes (latitude, longitude, speed, hdop, satellites)
    - Checksum: 1 byte
    - End Byte: 0x55
    """
    
    START_BYTE = 0xAA
    END_BYTE = 0x55
    GPS_DATA_TYPE = 0x01
    
    def __init__(self, port: str = '/dev/ttyUSB0', baudrate: int = 115200):
        """
        Args:
            port: Seri port adı
            baudrate: Baud rate (STM32'de ayarlı değerle aynı olmalı)
        """
        self.port = port
        self.baudrate = baudrate
        self.serial_conn: Optional[serial.Serial] = None
        self.last_valid_data: Optional[GPSData] = None
        
    def connect(self) -> bool:
        """STM32'ye bağlan"""
        try:
            self.serial_conn = serial.Serial(
                port=self.port,
                baudrate=self.baudrate,
                bytesize=serial.EIGHTBITS,
                parity=serial.PARITY_NONE,
                stopbits=serial.STOPBITS_ONE,
                timeout=0.1
            )
            print(f"✅ STM32'ye bağlanıldı: {self.port} @ {self.baudrate} baud")
            
            # Bağlantıyı temizle
            self.serial_conn.reset_input_buffer()
            self.serial_conn.reset_output_buffer()
            
            return True
            
        except serial.SerialException as e:
            print(f"❌ STM32 bağlantı hatası: {e}")
            return False
    
    def disconnect(self):
        """Bağlantıyı kapat"""
        if self.serial_conn and self.serial_conn.is_open:
            self.serial_conn.close()
            print("🔌 STM32 bağlantısı kapatıldı")
    
    def calculate_checksum(self, data: bytes) -> int:
        """Basit XOR checksum"""
        checksum = 0
        for byte in data:
            checksum ^= byte
        return checksum
    
    def read_gps_data(self) -> Optional[GPSData]:
        """
        STM32'den GPS verisi oku
        
        Paket formatı:
        [0xAA] [0x01] [lat:4] [lon:4] [speed:4] [hdop:4] [sats:1] [valid:1] [timestamp:8] [checksum:1] [0x55]
        Toplam: 30 byte
        
        Returns:
            GPSData objesi veya None (hata durumunda)
        """
        if not self.serial_conn or not self.serial_conn.is_open:
            return None
        
        try:
            # Start byte'ı ara
            while self.serial_conn.in_waiting > 0:
                byte = self.serial_conn.read(1)
                if len(byte) == 0:
                    break
                
                if byte[0] == self.START_BYTE:
                    # Data type oku
                    data_type = self.serial_conn.read(1)
                    if len(data_type) == 0 or data_type[0] != self.GPS_DATA_TYPE:
                        continue
                    
                    # Payload oku (26 bytes)
                    payload = self.serial_conn.read(26)
                    if len(payload) != 26:
                        continue
                    
                    # Checksum oku
                    checksum_byte = self.serial_conn.read(1)
                    if len(checksum_byte) == 0:
                        continue
                    
                    # End byte oku
                    end_byte = self.serial_conn.read(1)
                    if len(end_byte) == 0 or end_byte[0] != self.END_BYTE:
                        continue
                    
                    # Checksum doğrula
                    calculated_checksum = self.calculate_checksum(data_type + payload)
                    if calculated_checksum != checksum_byte[0]:
                        print("⚠️  Checksum hatası")
                        continue
                    
                    # Veriyi parse et
                    try:
                        # Struct format: float, float, float, float, byte, byte, double
                        # f = 4 bytes (float)
                        # B = 1 byte (unsigned char)
                        # d = 8 bytes (double)
                        unpacked = struct.unpack('<ffffBBd', payload)
                        
                        latitude = unpacked[0]
                        longitude = unpacked[1]
                        speed_kmh = unpacked[2]
                        hdop = unpacked[3]
                        satellites = unpacked[4]
                        is_valid = bool(unpacked[5])
                        timestamp = unpacked[6]
                        
                        gps_data = GPSData(
                            latitude=latitude,
                            longitude=longitude,
                            timestamp=timestamp,
                            speed_kmh=speed_kmh,
                            hdop=hdop,
                            is_valid=is_valid,
                            satellites=satellites
                        )
                        
                        self.last_valid_data = gps_data
                        return gps_data
                        
                    except struct.error as e:
                        print(f"⚠️  Veri parse hatası: {e}")
                        continue
            
            # Yeni veri yok, son geçerli veriyi döndür
            return self.last_valid_data
            
        except serial.SerialException as e:
            print(f"⚠️  Seri port okuma hatası: {e}")
            return None
    
    def send_command(self, command_code: int, data: bytes = b'') -> bool:
        """
        STM32'ye komut gönder
        
        Args:
            command_code: Komut kodu
            data: Komut verisi
        
        Returns:
            True: Başarılı, False: Hata
        """
        if not self.serial_conn or not self.serial_conn.is_open:
            return False
        
        try:
            # Paket oluştur
            packet = bytearray()
            packet.append(self.START_BYTE)
            packet.append(command_code)
            packet.extend(data)
            
            # Checksum ekle
            checksum = self.calculate_checksum(bytes([command_code]) + data)
            packet.append(checksum)
            packet.append(self.END_BYTE)
            
            # Gönder
            self.serial_conn.write(packet)
            self.serial_conn.flush()
            
            return True
            
        except serial.SerialException as e:
            print(f"⚠️  Komut gönderme hatası: {e}")
            return False
    
    def reset_device(self) -> bool:
        """STM32'yi sıfırla (reset komutu gönder)"""
        return self.send_command(0xFF)


# ============================================================================
# STM32 TEST PROGRAMI
# ============================================================================

def test_stm32_communication():
    """STM32 haberleşmesini test et"""
    print("=" * 70)
    print("STM32 HABERLEŞME TESTİ")
    print("=" * 70)
    
    # Port seç
    print("\nKullanılabilir portlar:")
    print("  Linux: /dev/ttyUSB0, /dev/ttyACM0")
    print("  Windows: COM3, COM4, COM5, vb.")
    
    port = input("\nSeri port adı girin (örn: /dev/ttyUSB0): ").strip()
    if not port:
        port = "/dev/ttyUSB0"
    
    baudrate = input("Baud rate girin (örn: 115200): ").strip()
    if not baudrate:
        baudrate = 115200
    else:
        baudrate = int(baudrate)
    
    # Bağlan
    stm32 = STM32Communication(port=port, baudrate=baudrate)
    
    if not stm32.connect():
        print("❌ STM32'ye bağlanılamadı!")
        return
    
    print("\n📡 GPS verileri alınıyor... (Durdurmak için Ctrl+C)")
    print("=" * 70 + "\n")
    
    try:
        count = 0
        while True:
            gps_data = stm32.read_gps_data()
            
            if gps_data:
                count += 1
                print(f"[{count:04d}] GPS Verisi:")
                print(f"   Konum: {gps_data.latitude:.6f}, {gps_data.longitude:.6f}")
                print(f"   Hız: {gps_data.speed_kmh:.1f} km/h")
                print(f"   HDOP: {gps_data.hdop:.1f}")
                print(f"   Uydu: {gps_data.satellites}")
                print(f"   Geçerli: {'✅' if gps_data.is_valid else '❌'}")
                print(f"   Zaman: {gps_data.timestamp:.3f}")
                print()
            
            time.sleep(0.1)  # 10 Hz okuma
            
    except KeyboardInterrupt:
        print("\n\n⏹️  Test durduruldu")
    
    finally:
        stm32.disconnect()
    
    print("\n" + "=" * 70)
    print(f"Toplam {count} GPS paketi alındı")
    print("=" * 70)


if __name__ == "__main__":
    test_stm32_communication()
