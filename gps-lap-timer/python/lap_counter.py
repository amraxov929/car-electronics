"""
Professional Lap Counting System
Uses line-crossing detection algorithm with GPS filtering and safety checks
"""

import time
import math
from typing import Tuple, Optional, List
from dataclasses import dataclass
from datetime import datetime, timedelta


@dataclass
class GPSPoint:
    """GPS koordinat noktası"""
    latitude: float
    longitude: float
    timestamp: float
    is_valid: bool = True
    hdop: float = 1.0  # Horizontal Dilution of Precision
    
    def __repr__(self):
        return f"GPS({self.latitude:.6f}, {self.longitude:.6f})"


@dataclass
class FinishLine:
    """Bitiş çizgisi tanımı"""
    point1: GPSPoint  # Çizginin sağ noktası
    point2: GPSPoint  # Çizginin sol noktası
    
    def __repr__(self):
        return f"FinishLine({self.point1} -> {self.point2})"


class LapCounter:
    """
    Profesyonel Tur Sayma Sistemi
    
    Özellikler:
    - Vektörel çarpım ile çizgi kesişimi tespiti
    - GPS veri filtreleme
    - Yön kontrolü (saat/saat tersi)
    - Zaman kilidi (double-count önleme)
    - Minimum hız kontrolü
    """
    
    def __init__(
        self,
        finish_line: FinishLine,
        cooldown_seconds: float = 30.0,
        min_speed_kmh: float = 5.0,
        max_hdop: float = 2.0,
        direction_clockwise: bool = True
    ):
        """
        Args:
            finish_line: Bitiş çizgisi koordinatları
            cooldown_seconds: Tur sayımı sonrası bekleme süresi
            min_speed_kmh: Minimum kabul edilebilir hız (km/h)
            max_hdop: Maksimum kabul edilebilir GPS hassasiyet değeri
            direction_clockwise: Saat yönü kontrolü (True=saat yönü)
        """
        self.finish_line = finish_line
        self.cooldown_seconds = cooldown_seconds
        self.min_speed_kmh = min_speed_kmh
        self.max_hdop = max_hdop
        self.direction_clockwise = direction_clockwise
        
        # Durum değişkenleri
        self.lap_count = 0
        self.last_position: Optional[GPSPoint] = None
        self.last_lap_time: Optional[float] = None
        self.lap_times: List[float] = []
        self.best_lap_time: Optional[float] = None
        self.total_distance_km = 0.0
        
        # Hata ayıklama için
        self.debug_mode = False
        
    def _validate_gps_data(self, point: GPSPoint) -> bool:
        """
        GPS verisinin kalitesini kontrol et
        
        Returns:
            True: Veri kullanılabilir
            False: Veri filtrelenmeli
        """
        # 1. Geçerlilik bayrağı kontrolü
        if not point.is_valid:
            if self.debug_mode:
                print(f"❌ GPS Invalid flag set: {point}")
            return False
        
        # 2. HDOP (GPS hassasiyet) kontrolü
        if point.hdop > self.max_hdop:
            if self.debug_mode:
                print(f"❌ Poor GPS accuracy (HDOP={point.hdop:.2f}): {point}")
            return False
        
        # 3. Koordinat sınırları kontrolü
        if not (-90 <= point.latitude <= 90 and -180 <= point.longitude <= 180):
            if self.debug_mode:
                print(f"❌ Invalid coordinates: {point}")
            return False
        
        return True
    
    def _calculate_distance(self, p1: GPSPoint, p2: GPSPoint) -> float:
        """
        İki GPS noktası arasındaki mesafeyi hesapla (Haversine formülü)
        
        Returns:
            Mesafe (kilometre)
        """
        R = 6371  # Dünya yarıçapı (km)
        
        lat1, lon1 = math.radians(p1.latitude), math.radians(p1.longitude)
        lat2, lon2 = math.radians(p2.latitude), math.radians(p2.longitude)
        
        dlat = lat2 - lat1
        dlon = lon2 - lon1
        
        a = math.sin(dlat/2)**2 + math.cos(lat1) * math.cos(lat2) * math.sin(dlon/2)**2
        c = 2 * math.asin(math.sqrt(a))
        
        return R * c
    
    def _calculate_speed(self, p1: GPSPoint, p2: GPSPoint) -> float:
        """
        İki nokta arasındaki ortalama hızı hesapla
        
        Returns:
            Hız (km/h)
        """
        distance_km = self._calculate_distance(p1, p2)
        time_hours = (p2.timestamp - p1.timestamp) / 3600.0
        
        if time_hours <= 0:
            return 0.0
        
        return distance_km / time_hours
    
    def _check_cooldown(self, current_time: float) -> bool:
        """
        Zaman kilidi kontrolü (double-count önleme)
        
        Returns:
            True: Cooldown aktif, tur sayılmamalı
            False: Cooldown bitti, tur sayılabilir
        """
        if self.last_lap_time is None:
            return False
        
        elapsed = current_time - self.last_lap_time
        return elapsed < self.cooldown_seconds
    
    def _cross_product_2d(self, o: Tuple[float, float], 
                          a: Tuple[float, float], 
                          b: Tuple[float, float]) -> float:
        """
        2D vektör çarpımı (Cross Product)
        Pozitif: B, OA'nın solunda
        Negatif: B, OA'nın sağında
        Sıfır: Doğrusal (collinear)
        """
        return (a[0] - o[0]) * (b[1] - o[1]) - (a[1] - o[1]) * (b[0] - o[0])
    
    def _segments_intersect(self, 
                           a1: Tuple[float, float], a2: Tuple[float, float],
                           b1: Tuple[float, float], b2: Tuple[float, float]) -> bool:
        """
        İki doğru parçasının kesişip kesişmediğini kontrol et
        
        A segmenti: a1 -> a2 (aracın hareketi)
        B segmenti: b1 -> b2 (bitiş çizgisi)
        
        Returns:
            True: Kesişiyor
            False: Kesişmiyor
        """
        # Vektör çarpımlarını hesapla
        d1 = self._cross_product_2d(b1, b2, a1)
        d2 = self._cross_product_2d(b1, b2, a2)
        d3 = self._cross_product_2d(a1, a2, b1)
        d4 = self._cross_product_2d(a1, a2, b2)
        
        # Kesişme koşulu: İşaretler farklı olmalı
        if ((d1 > 0 and d2 < 0) or (d1 < 0 and d2 > 0)) and \
           ((d3 > 0 and d4 < 0) or (d3 < 0 and d4 > 0)):
            return True
        
        return False
    
    def _check_crossing_direction(self, 
                                  prev_pos: GPSPoint, 
                                  curr_pos: GPSPoint) -> bool:
        """
        Çizgiyi doğru yönde geçip geçmediğini kontrol et
        
        Returns:
            True: Doğru yön
            False: Yanlış yön
        """
        # Bitiş çizgisi vektörü
        line_vec = (
            self.finish_line.point2.longitude - self.finish_line.point1.longitude,
            self.finish_line.point2.latitude - self.finish_line.point1.latitude
        )
        
        # Hareket vektörü
        movement_vec = (
            curr_pos.longitude - prev_pos.longitude,
            curr_pos.latitude - prev_pos.latitude
        )
        
        # Vektör çarpımı (z bileşeni)
        cross = line_vec[0] * movement_vec[1] - line_vec[1] * movement_vec[0]
        
        # Saat yönü: cross > 0
        # Saat tersi: cross < 0
        if self.direction_clockwise:
            return cross > 0
        else:
            return cross < 0
    
    def process_gps_point(self, point: GPSPoint) -> dict:
        """
        Yeni GPS noktasını işle ve tur kontrolü yap
        
        Returns:
            {
                'lap_detected': bool,
                'lap_number': int,
                'lap_time': float (saniye),
                'speed': float (km/h),
                'total_distance': float (km),
                'message': str
            }
        """
        result = {
            'lap_detected': False,
            'lap_number': self.lap_count,
            'lap_time': None,
            'speed': 0.0,
            'total_distance': self.total_distance_km,
            'message': ''
        }
        
        # 1. GPS veri kalitesi kontrolü
        if not self._validate_gps_data(point):
            result['message'] = 'GPS verisi geçersiz - filtrelendi'
            return result
        
        # İlk nokta ise, sadece kaydet
        if self.last_position is None:
            self.last_position = point
            result['message'] = 'İlk GPS noktası kaydedildi'
            return result
        
        # 2. Hız kontrolü
        speed = self._calculate_speed(self.last_position, point)
        result['speed'] = speed
        
        if speed < self.min_speed_kmh:
            if self.debug_mode:
                print(f"⚠️  Çok düşük hız: {speed:.1f} km/h (min: {self.min_speed_kmh})")
            result['message'] = f'Hız çok düşük: {speed:.1f} km/h'
            self.last_position = point
            return result
        
        # 3. Mesafe güncelle
        distance = self._calculate_distance(self.last_position, point)
        self.total_distance_km += distance
        result['total_distance'] = self.total_distance_km
        
        # 4. Zaman kilidi kontrolü
        if self._check_cooldown(point.timestamp):
            remaining = self.cooldown_seconds - (point.timestamp - self.last_lap_time)
            result['message'] = f'Cooldown aktif: {remaining:.1f}s kaldı'
            self.last_position = point
            return result
        
        # 5. Çizgi kesişimi kontrolü
        prev_coords = (self.last_position.longitude, self.last_position.latitude)
        curr_coords = (point.longitude, point.latitude)
        line_p1 = (self.finish_line.point1.longitude, self.finish_line.point1.latitude)
        line_p2 = (self.finish_line.point2.longitude, self.finish_line.point2.latitude)
        
        if self._segments_intersect(prev_coords, curr_coords, line_p1, line_p2):
            # 6. Yön kontrolü
            if not self._check_crossing_direction(self.last_position, point):
                result['message'] = '❌ Yanlış yönde geçiş - tur sayılmadı'
                if self.debug_mode:
                    print(result['message'])
                self.last_position = point
                return result
            
            # ✅ TUR TAMAMLANDI!
            self.lap_count += 1
            
            # Tur süresi hesapla
            if self.last_lap_time is not None:
                lap_time = point.timestamp - self.last_lap_time
                self.lap_times.append(lap_time)
                result['lap_time'] = lap_time
                
                # En iyi tur kontrolü
                if self.best_lap_time is None or lap_time < self.best_lap_time:
                    self.best_lap_time = lap_time
                    result['message'] = f'🏁 YENİ TUR! #{self.lap_count} - {lap_time:.2f}s ⭐ YENİ REKOR!'
                else:
                    result['message'] = f'🏁 YENİ TUR! #{self.lap_count} - {lap_time:.2f}s'
            else:
                result['message'] = f'🏁 İLK TUR TAMAMLANDI! #{self.lap_count}'
            
            self.last_lap_time = point.timestamp
            result['lap_detected'] = True
            result['lap_number'] = self.lap_count
            
            if self.debug_mode:
                print(result['message'])
        
        # Son konumu güncelle
        self.last_position = point
        return result
    
    def get_statistics(self) -> dict:
        """Tur istatistiklerini getir"""
        avg_lap_time = None
        if self.lap_times:
            avg_lap_time = sum(self.lap_times) / len(self.lap_times)
        
        return {
            'total_laps': self.lap_count,
            'best_lap_time': self.best_lap_time,
            'average_lap_time': avg_lap_time,
            'total_distance_km': self.total_distance_km,
            'lap_times': self.lap_times.copy()
        }
    
    def reset(self):
        """Tüm sayaçları sıfırla"""
        self.lap_count = 0
        self.last_position = None
        self.last_lap_time = None
        self.lap_times = []
        self.best_lap_time = None
        self.total_distance_km = 0.0


# ============================================================================
# ÖRNEK KULLANIM VE TEST
# ============================================================================

def simulate_race():
    """
    Gerçekçi bir yarış simülasyonu
    """
    print("=" * 70)
    print("PROFESYONEL TUR SAYMA SİSTEMİ - DEMO")
    print("=" * 70)
    
    # Bitiş çizgisi tanımla (örnek: bir pistin start/finish çizgisi)
    # Gerçek kullanımda buraya kendi pist koordinatlarınızı gireceksiniz
    finish_line = FinishLine(
        point1=GPSPoint(latitude=41.0082, longitude=28.9784, timestamp=0),  # Sağ nokta
        point2=GPSPoint(latitude=41.0085, longitude=28.9784, timestamp=0)   # Sol nokta
    )
    
    # Tur sayacını başlat
    lap_counter = LapCounter(
        finish_line=finish_line,
        cooldown_seconds=20.0,  # 20 saniye cooldown
        min_speed_kmh=10.0,     # Minimum 10 km/h
        max_hdop=2.5,
        direction_clockwise=True
    )
    lap_counter.debug_mode = True
    
    # Simüle edilmiş GPS verileri (pistte dönüş)
    # Gerçek kullanımda GPS modülünden gelecek
    simulated_gps_data = [
        # İlk pozisyon (çizginin gerisinde)
        GPSPoint(41.0070, 28.9784, time.time(), is_valid=True, hdop=1.2),
        
        # Pistte ilerleme
        GPSPoint(41.0075, 28.9790, time.time() + 2, is_valid=True, hdop=1.1),
        GPSPoint(41.0078, 28.9795, time.time() + 4, is_valid=True, hdop=1.3),
        
        # Bitiş çizgisini geç (1. tur)
        GPSPoint(41.0083, 28.9784, time.time() + 6, is_valid=True, hdop=1.0),
        GPSPoint(41.0088, 28.9784, time.time() + 8, is_valid=True, hdop=1.1),
        
        # Pistte devam et
        GPSPoint(41.0090, 28.9780, time.time() + 10, is_valid=True, hdop=1.2),
        GPSPoint(41.0085, 28.9775, time.time() + 12, is_valid=True, hdop=1.0),
        GPSPoint(41.0078, 28.9770, time.time() + 14, is_valid=True, hdop=1.1),
        
        # Pistin arka tarafı
        GPSPoint(41.0070, 28.9775, time.time() + 16, is_valid=True, hdop=1.3),
        GPSPoint(41.0065, 28.9780, time.time() + 18, is_valid=True, hdop=1.2),
        
        # Bitiş çizgisine yaklaş (2. tur)
        GPSPoint(41.0070, 28.9784, time.time() + 28, is_valid=True, hdop=1.0),
        GPSPoint(41.0080, 28.9784, time.time() + 30, is_valid=True, hdop=1.1),
        GPSPoint(41.0083, 28.9784, time.time() + 32, is_valid=True, hdop=0.9),
        GPSPoint(41.0087, 28.9784, time.time() + 34, is_valid=True, hdop=1.0),
        
        # Kötü GPS verisi (filtrelenecek)
        GPSPoint(41.0090, 28.9790, time.time() + 36, is_valid=False, hdop=5.0),
        
        # Devam et
        GPSPoint(41.0092, 28.9780, time.time() + 38, is_valid=True, hdop=1.2),
    ]
    
    print(f"\n📍 Bitiş Çizgisi: {finish_line}\n")
    print("🏎️  Yarış başlıyor...\n")
    
    for i, gps_point in enumerate(simulated_gps_data):
        print(f"[{i+1}] GPS: {gps_point}")
        
        result = lap_counter.process_gps_point(gps_point)
        
        if result['message']:
            print(f"    → {result['message']}")
        
        if result['lap_detected']:
            print(f"    🏁 Tur #{result['lap_number']} - Süre: {result['lap_time']:.2f}s")
        
        print(f"    📊 Hız: {result['speed']:.1f} km/h | Toplam Mesafe: {result['total_distance']:.3f} km")
        print()
        
        time.sleep(0.5)  # Demo için bekleme
    
    # Final istatistikler
    stats = lap_counter.get_statistics()
    print("\n" + "=" * 70)
    print("YARIŞ SONUÇLARI")
    print("=" * 70)
    print(f"🏁 Toplam Tur: {stats['total_laps']}")
    print(f"⭐ En İyi Tur: {stats['best_lap_time']:.2f}s" if stats['best_lap_time'] else "⭐ En İyi Tur: -")
    print(f"📊 Ortalama Tur: {stats['average_lap_time']:.2f}s" if stats['average_lap_time'] else "📊 Ortalama Tur: -")
    print(f"🛣️  Toplam Mesafe: {stats['total_distance_km']:.3f} km")
    
    if stats['lap_times']:
        print(f"\n📋 Tur Süreleri:")
        for i, lap_time in enumerate(stats['lap_times'], 1):
            marker = " ⭐" if lap_time == stats['best_lap_time'] else ""
            print(f"   Tur {i}: {lap_time:.2f}s{marker}")
    
    print("=" * 70)


if __name__ == "__main__":
    simulate_race()
