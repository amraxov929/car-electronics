"""
Gerçek GPS Modülü Entegrasyonu
NMEA protokolü ile seri port üzerinden GPS verisi okuma
"""

import serial
import pynmea2
import time
from lap_counter import LapCounter, GPSPoint, FinishLine


class GPSReader:
    """
    GPS modülünden NMEA verisi okuma
    Desteklenen modüller: NEO-6M, NEO-7M, NEO-M8N vb.
    """
    
    def __init__(self, port: str = '/dev/ttyUSB0', baudrate: int = 9600):
        """
        Args:
            port: Seri port adı (Linux: /dev/ttyUSB0, Windows: COM3)
            baudrate: Baud rate (genelde 9600)
        """
        self.port = port
        self.baudrate = baudrate
        self.serial_connection = None
        self.last_valid_gps = None
        
    def connect(self) -> bool:
        """GPS modülüne bağlan"""
        try:
            self.serial_connection = serial.Serial(
                port=self.port,
                baudrate=self.baudrate,
                timeout=1
            )
            print(f"✅ GPS modülüne bağlanıldı: {self.port}")
            return True
        except Exception as e:
            print(f"❌ GPS bağlantı hatası: {e}")
            return False
    
    def disconnect(self):
        """Bağlantıyı kapat"""
        if self.serial_connection and self.serial_connection.is_open:
            self.serial_connection.close()
            print("🔌 GPS bağlantısı kapatıldı")
    
    def read_gps_point(self) -> GPSPoint:
        """
        GPS modülünden bir NMEA mesajı oku ve GPSPoint'e çevir
        
        Returns:
            GPSPoint objesi (geçersiz veri durumunda is_valid=False)
        """
        if not self.serial_connection or not self.serial_connection.is_open:
            return GPSPoint(0, 0, time.time(), is_valid=False, hdop=99.9)
        
        try:
            # Seri porttan satır oku
            line = self.serial_connection.readline().decode('ascii', errors='ignore').strip()
            
            # NMEA mesajı mı kontrol et
            if not line.startswith('$'):
                return GPSPoint(0, 0, time.time(), is_valid=False, hdop=99.9)
            
            # NMEA mesajını parse et
            msg = pynmea2.parse(line)
            
            # GGA mesajı (GPS fix verisi)
            if isinstance(msg, pynmea2.types.talker.GGA):
                # GPS fix kalitesi kontrolü
                # 0: Invalid, 1: GPS fix, 2: DGPS fix
                if msg.gps_qual == 0:
                    return GPSPoint(0, 0, time.time(), is_valid=False, hdop=99.9)
                
                # HDOP değeri (düşük=iyi, yüksek=kötü)
                hdop = float(msg.horizontal_dil) if msg.horizontal_dil else 99.9
                
                # Koordinatları al
                lat = msg.latitude if msg.latitude else 0.0
                lon = msg.longitude if msg.longitude else 0.0
                
                gps_point = GPSPoint(
                    latitude=lat,
                    longitude=lon,
                    timestamp=time.time(),
                    is_valid=True,
                    hdop=hdop
                )
                
                self.last_valid_gps = gps_point
                return gps_point
            
            # RMC mesajı (önerilen minimum veri)
            elif isinstance(msg, pynmea2.types.talker.RMC):
                if msg.status != 'A':  # A=Active, V=Void
                    return GPSPoint(0, 0, time.time(), is_valid=False, hdop=99.9)
                
                lat = msg.latitude if msg.latitude else 0.0
                lon = msg.longitude if msg.longitude else 0.0
                
                gps_point = GPSPoint(
                    latitude=lat,
                    longitude=lon,
                    timestamp=time.time(),
                    is_valid=True,
                    hdop=1.0  # RMC'de HDOP yok, varsayılan değer
                )
                
                self.last_valid_gps = gps_point
                return gps_point
            
        except pynmea2.ParseError:
            pass  # Parse hatası, geçersiz mesaj
        except Exception as e:
            print(f"⚠️  GPS okuma hatası: {e}")
        
        # Hata durumunda geçersiz nokta döndür
        return GPSPoint(0, 0, time.time(), is_valid=False, hdop=99.9)
    
    def wait_for_fix(self, timeout_seconds: int = 60):
        """
        GPS fix'i (uydu kilidi) bekle
        
        Args:
            timeout_seconds: Maksimum bekleme süresi
        """
        print("🛰️  GPS fix'i bekleniyor...")
        start_time = time.time()
        
        while (time.time() - start_time) < timeout_seconds:
            gps_point = self.read_gps_point()
            
            if gps_point.is_valid:
                print(f"✅ GPS fix alındı! Konum: {gps_point}")
                print(f"   HDOP: {gps_point.hdop:.1f}")
                return True
            
            time.sleep(1)
            print(".", end="", flush=True)
        
        print(f"\n❌ GPS fix alınamadı ({timeout_seconds}s timeout)")
        return False


def run_real_gps_race(gps_port: str = '/dev/ttyUSB0'):
    """
    Gerçek GPS modülü ile tur sayma uygulaması
    
    Args:
        gps_port: GPS modülünün bağlı olduğu seri port
    """
    print("=" * 70)
    print("GERÇEK GPS MODÜLÜ İLE TUR SAYMA SİSTEMİ")
    print("=" * 70)
    
    # GPS okuyucuyu başlat
    gps_reader = GPSReader(port=gps_port)
    
    if not gps_reader.connect():
        print("❌ GPS modülüne bağlanılamadı. Port adını kontrol edin.")
        return
    
    # GPS fix'i bekle
    if not gps_reader.wait_for_fix(timeout_seconds=120):
        gps_reader.disconnect()
        return
    
    print("\n" + "=" * 70)
    print("BİTİŞ ÇİZGİSİ TANIMLAMA")
    print("=" * 70)
    print("Lütfen aracı bitiş çizgisinin SAĞ noktasına götürün ve ENTER'a basın...")
    input()
    
    right_point = gps_reader.last_valid_gps
    if not right_point or not right_point.is_valid:
        print("❌ Geçerli GPS verisi alınamadı!")
        gps_reader.disconnect()
        return
    
    print(f"✅ Sağ nokta kaydedildi: {right_point}")
    
    print("\nŞimdi aracı bitiş çizgisinin SOL noktasına götürün ve ENTER'a basın...")
    input()
    
    left_point = gps_reader.last_valid_gps
    if not left_point or not left_point.is_valid:
        print("❌ Geçerli GPS verisi alınamadı!")
        gps_reader.disconnect()
        return
    
    print(f"✅ Sol nokta kaydedildi: {left_point}")
    
    # Bitiş çizgisi oluştur
    finish_line = FinishLine(
        point1=right_point,
        point2=left_point
    )
    
    # Tur sayacını başlat
    lap_counter = LapCounter(
        finish_line=finish_line,
        cooldown_seconds=30.0,
        min_speed_kmh=5.0,
        max_hdop=3.0,
        direction_clockwise=True
    )
    lap_counter.debug_mode = True
    
    print("\n" + "=" * 70)
    print("YARIŞ BAŞLIYOR!")
    print("=" * 70)
    print("Durdurmak için Ctrl+C'ye basın\n")
    
    try:
        while True:
            # GPS verisini oku
            gps_point = gps_reader.read_gps_point()
            
            # Tur kontrolü yap
            result = lap_counter.process_gps_point(gps_point)
            
            # Sonuçları göster
            if result['lap_detected']:
                print("\n" + "🏁" * 30)
                print(result['message'])
                print(f"Hız: {result['speed']:.1f} km/h")
                print(f"Toplam Mesafe: {result['total_distance']:.3f} km")
                print("🏁" * 30 + "\n")
            elif result['message']:
                print(f"[{time.strftime('%H:%M:%S')}] {result['message']}")
            
            time.sleep(0.5)  # 2 Hz GPS okuma hızı
            
    except KeyboardInterrupt:
        print("\n\n⏹️  Yarış durduruldu")
    
    finally:
        # İstatistikleri göster
        stats = lap_counter.get_statistics()
        print("\n" + "=" * 70)
        print("YARIŞ İSTATİSTİKLERİ")
        print("=" * 70)
        print(f"🏁 Toplam Tur: {stats['total_laps']}")
        if stats['best_lap_time']:
            print(f"⭐ En İyi Tur: {stats['best_lap_time']:.2f}s")
        if stats['average_lap_time']:
            print(f"📊 Ortalama Tur: {stats['average_lap_time']:.2f}s")
        print(f"🛣️  Toplam Mesafe: {stats['total_distance_km']:.3f} km")
        print("=" * 70)
        
        gps_reader.disconnect()


# ============================================================================
# RASPBERRY PI / ARDUINO İÇİN SİMÜLASYON MODU
# ============================================================================

def run_simulation_mode():
    """
    GPS modülü olmadan test için simülasyon modu
    Gerçek GPS verisi gibi davranır
    """
    import random
    
    print("=" * 70)
    print("SİMÜLASYON MODU - GPS Modülü Olmadan Test")
    print("=" * 70)
    
    # Sanal bitiş çizgisi
    finish_line = FinishLine(
        point1=GPSPoint(latitude=41.0082, longitude=28.9784, timestamp=0),
        point2=GPSPoint(latitude=41.0085, longitude=28.9784, timestamp=0)
    )
    
    lap_counter = LapCounter(
        finish_line=finish_line,
        cooldown_seconds=25.0,
        min_speed_kmh=8.0,
        max_hdop=2.5,
        direction_clockwise=True
    )
    lap_counter.debug_mode = False  # Daha temiz çıktı için
    
    # Sanal pist rotası
    track_points = [
        (41.0070, 28.9784), (41.0075, 28.9790), (41.0080, 28.9795),
        (41.0085, 28.9798), (41.0090, 28.9795), (41.0093, 28.9788),
        (41.0093, 28.9780), (41.0090, 28.9773), (41.0085, 28.9770),
        (41.0080, 28.9768), (41.0075, 28.9770), (41.0070, 28.9775),
    ]
    
    print("\n🏎️  Yarış başlıyor...\n")
    
    try:
        lap_times_display = []
        
        for lap_num in range(1, 6):  # 5 tur simülasyonu
            print(f"━━━ Tur {lap_num} ━━━")
            
            for i, (lat, lon) in enumerate(track_points):
                # GPS noktası oluştur (küçük varyasyonlarla)
                noisy_lat = lat + random.uniform(-0.00005, 0.00005)
                noisy_lon = lon + random.uniform(-0.00005, 0.00005)
                hdop = random.uniform(0.8, 1.5)
                
                gps_point = GPSPoint(
                    latitude=noisy_lat,
                    longitude=noisy_lon,
                    timestamp=time.time(),
                    is_valid=True,
                    hdop=hdop
                )
                
                result = lap_counter.process_gps_point(gps_point)
                
                if result['lap_detected']:
                    print(f"\n✨ {result['message']}")
                    print(f"   Hız: {result['speed']:.1f} km/h")
                    print(f"   Mesafe: {result['total_distance']:.2f} km\n")
                    lap_times_display.append(result['lap_time'])
                    break
                
                time.sleep(0.3)  # Her nokta arasında bekleme
        
        # Son istatistikler
        stats = lap_counter.get_statistics()
        print("\n" + "═" * 70)
        print("🏁 YARIŞ BİTTİ!")
        print("═" * 70)
        print(f"Toplam Tur: {stats['total_laps']}")
        print(f"En İyi Tur: {stats['best_lap_time']:.2f}s ⭐")
        print(f"Ortalama: {stats['average_lap_time']:.2f}s")
        print(f"Toplam Mesafe: {stats['total_distance_km']:.2f} km")
        print("\nTur Süreleri:")
        for i, t in enumerate(lap_times_display, 1):
            marker = " ⭐" if t == stats['best_lap_time'] else ""
            print(f"  Tur {i}: {t:.2f}s{marker}")
        print("═" * 70)
        
    except KeyboardInterrupt:
        print("\n\n⏹️  Yarış durduruldu")


if __name__ == "__main__":
    import sys
    
    print("\n🏁 TUR SAYMA SİSTEMİ")
    print("Hangi modu çalıştırmak istiyorsunuz?\n")
    print("1. Gerçek GPS modülü ile çalıştır")
    print("2. Simülasyon modu (GPS olmadan test)")
    
    choice = input("\nSeçiminiz (1/2): ").strip()
    
    if choice == "1":
        port = input("GPS seri port (örn: /dev/ttyUSB0, COM3): ").strip()
        if not port:
            port = "/dev/ttyUSB0"  # Linux varsayılan
        run_real_gps_race(port)
    else:
        run_simulation_mode()
