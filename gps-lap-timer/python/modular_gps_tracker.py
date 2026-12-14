"""
Modüler GPS Tur Takip Sistemi
Katman Mimarisi: Haberleşme -> Mantık -> Görsel
"""

import pygame
import time
import math
from dataclasses import dataclass, field
from typing import List, Optional, Tuple
from collections import deque
from enum import Enum


# ============================================================================
# KATMAN 1: HABERLEŞME KATMANI (Communication Layer)
# ============================================================================

@dataclass
class GPSData:
    """Ham GPS verisi"""
    latitude: float
    longitude: float
    timestamp: float
    speed_kmh: float = 0.0
    hdop: float = 1.0
    is_valid: bool = True
    satellites: int = 0


class CommunicationLayer:
    """
    STM32'den gelen GPS verisini okuyan ve temizleyen katman
    Gerçek uygulamada seri port okuma burada yapılır
    """
    
    def __init__(self, port: str = None):
        self.port = port
        self.last_gps_data: Optional[GPSData] = None
        
    def read_gps_data(self) -> Optional[GPSData]:
        """
        GPS verisini oku (Bu fonksiyon STM32 ile haberleşir)
        Şu anda simülasyon için None döndürüyor
        """
        # Gerçek uygulamada:
        # - Seri porttan NMEA verisi okunur
        # - Parse edilir
        # - GPSData objesine dönüştürülür
        return self.last_gps_data
    
    def inject_test_data(self, gps_data: GPSData):
        """Test için GPS verisi enjekte et"""
        self.last_gps_data = gps_data


# ============================================================================
# KATMAN 2: MANTIK KATMANI (Logic Layer)
# ============================================================================

class SystemMode(Enum):
    """Sistem çalışma modları"""
    SETUP = "setup"              # Kurulum modu (bitiş çizgisi belirleniyor)
    LEARNING = "learning"        # Öğrenme modu (ilk tur)
    RACING = "racing"            # Yarış modu (normal çalışma)


@dataclass
class FinishLineConfig:
    """Bitiş çizgisi konfigürasyonu"""
    point1: Optional[Tuple[float, float]] = None  # (lat, lon)
    point2: Optional[Tuple[float, float]] = None  # (lat, lon)
    is_configured: bool = False
    
    def set_from_current_position(self, lat: float, lon: float, width_meters: float = 10.0):
        """
        Mevcut konumdan bitiş çizgisi oluştur
        width_meters: Çizgi genişliği (metre)
        """
        # Basit yaklaşım: Yatay bir çizgi oluştur
        # 1 derece boylam ≈ 111km * cos(latitude)
        km_per_degree_lon = 111.0 * math.cos(math.radians(lat))
        width_degrees = (width_meters / 1000.0) / km_per_degree_lon
        
        self.point1 = (lat, lon - width_degrees / 2)  # Sol nokta
        self.point2 = (lat, lon + width_degrees / 2)  # Sağ nokta
        self.is_configured = True


class LogicLayer:
    """
    Tur algılama mantığını içeren katman
    GPS verisini işleyip tur tespiti yapar
    """
    
    def __init__(self):
        self.mode = SystemMode.SETUP
        self.finish_line = FinishLineConfig()
        
        # Tur istatistikleri
        self.lap_count = 0
        self.lap_times: List[float] = []
        self.best_lap_time: Optional[float] = None
        self.total_distance_km = 0.0
        
        # İç durum
        self.last_position: Optional[Tuple[float, float]] = None
        self.last_lap_timestamp: Optional[float] = None
        self.cooldown_seconds = 20.0
        self.min_speed_kmh = 5.0
        
    def configure_finish_line_from_position(self, lat: float, lon: float):
        """Bitiş çizgisini mevcut konumdan ayarla"""
        self.finish_line.set_from_current_position(lat, lon, width_meters=15.0)
        self.mode = SystemMode.LEARNING
        print(f"🏁 Bitiş çizgisi ayarlandı: {self.finish_line.point1} - {self.finish_line.point2}")
        
    def process_gps_data(self, gps_data: GPSData) -> dict:
        """
        GPS verisini işle ve tur kontrolü yap
        
        Returns:
            {
                'lap_detected': bool,
                'lap_number': int,
                'lap_time': float,
                'speed': float,
                'mode': SystemMode,
                'message': str
            }
        """
        result = {
            'lap_detected': False,
            'lap_number': self.lap_count,
            'lap_time': None,
            'speed': gps_data.speed_kmh,
            'mode': self.mode,
            'message': '',
            'gps_quality': 'Excellent' if gps_data.hdop < 1.5 else 'Good' if gps_data.hdop < 2.5 else 'Poor'
        }
        
        # Kurulum modundaysa, sadece veriyi kaydet
        if self.mode == SystemMode.SETUP:
            result['message'] = 'Bitiş çizgisini ayarlamak için "BAŞLANGIÇ ÇİZGİSİ TANIMLA" butonuna basın'
            self.last_position = (gps_data.latitude, gps_data.longitude)
            return result
        
        # Geçersiz GPS
        if not gps_data.is_valid or gps_data.hdop > 3.0:
            result['message'] = 'GPS sinyali zayıf'
            return result
        
        # İlk konum
        if self.last_position is None:
            self.last_position = (gps_data.latitude, gps_data.longitude)
            result['message'] = 'GPS kilidi alındı, hareket başlayabilir'
            return result
        
        # Hız kontrolü
        if gps_data.speed_kmh < self.min_speed_kmh:
            result['message'] = f'Hız çok düşük: {gps_data.speed_kmh:.1f} km/h'
            self.last_position = (gps_data.latitude, gps_data.longitude)
            return result
        
        # Mesafe hesapla
        distance_km = self._calculate_distance(
            self.last_position[0], self.last_position[1],
            gps_data.latitude, gps_data.longitude
        )
        self.total_distance_km += distance_km
        
        # Cooldown kontrolü
        if self.last_lap_timestamp is not None:
            elapsed = gps_data.timestamp - self.last_lap_timestamp
            if elapsed < self.cooldown_seconds:
                result['message'] = f'Cooldown: {self.cooldown_seconds - elapsed:.1f}s'
                self.last_position = (gps_data.latitude, gps_data.longitude)
                return result
        
        # Çizgi kesişimi kontrolü
        if self.finish_line.is_configured:
            current_pos = (gps_data.longitude, gps_data.latitude)
            prev_pos = (self.last_position[1], self.last_position[0])
            
            p1 = (self.finish_line.point1[1], self.finish_line.point1[0])
            p2 = (self.finish_line.point2[1], self.finish_line.point2[0])
            
            if self._segments_intersect(prev_pos, current_pos, p1, p2):
                # Yön kontrolü
                if self._check_direction(prev_pos, current_pos, p1, p2):
                    self.lap_count += 1
                    
                    # Tur süresi hesapla
                    if self.last_lap_timestamp is not None:
                        lap_time = gps_data.timestamp - self.last_lap_timestamp
                        self.lap_times.append(lap_time)
                        result['lap_time'] = lap_time
                        
                        if self.best_lap_time is None or lap_time < self.best_lap_time:
                            self.best_lap_time = lap_time
                            result['message'] = f'🏁 YENİ TUR #{self.lap_count} - {lap_time:.2f}s ⭐ REKOR!'
                        else:
                            result['message'] = f'🏁 YENİ TUR #{self.lap_count} - {lap_time:.2f}s'
                    else:
                        result['message'] = f'🏁 İLK TUR TAMAMLANDI! #{self.lap_count}'
                    
                    self.last_lap_timestamp = gps_data.timestamp
                    result['lap_detected'] = True
                    result['lap_number'] = self.lap_count
                    
                    # Öğrenme modundan yarış moduna geç
                    if self.mode == SystemMode.LEARNING:
                        self.mode = SystemMode.RACING
                        result['mode'] = self.mode
        
        self.last_position = (gps_data.latitude, gps_data.longitude)
        return result
    
    def _calculate_distance(self, lat1: float, lon1: float, lat2: float, lon2: float) -> float:
        """İki GPS noktası arası mesafe (Haversine)"""
        R = 6371
        dlat = math.radians(lat2 - lat1)
        dlon = math.radians(lon2 - lon1)
        a = math.sin(dlat/2)**2 + math.cos(math.radians(lat1)) * math.cos(math.radians(lat2)) * math.sin(dlon/2)**2
        c = 2 * math.asin(math.sqrt(a))
        return R * c
    
    def _cross_product_2d(self, o: Tuple[float, float], a: Tuple[float, float], b: Tuple[float, float]) -> float:
        """2D vektör çarpımı"""
        return (a[0] - o[0]) * (b[1] - o[1]) - (a[1] - o[1]) * (b[0] - o[0])
    
    def _segments_intersect(self, a1: Tuple[float, float], a2: Tuple[float, float],
                           b1: Tuple[float, float], b2: Tuple[float, float]) -> bool:
        """İki doğru parçası kesişiyor mu?"""
        d1 = self._cross_product_2d(b1, b2, a1)
        d2 = self._cross_product_2d(b1, b2, a2)
        d3 = self._cross_product_2d(a1, a2, b1)
        d4 = self._cross_product_2d(a1, a2, b2)
        
        return ((d1 > 0 and d2 < 0) or (d1 < 0 and d2 > 0)) and \
               ((d3 > 0 and d4 < 0) or (d3 < 0 and d4 > 0))
    
    def _check_direction(self, prev: Tuple[float, float], curr: Tuple[float, float],
                        p1: Tuple[float, float], p2: Tuple[float, float]) -> bool:
        """Doğru yönde mi geçiyor?"""
        line_vec = (p2[0] - p1[0], p2[1] - p1[1])
        movement_vec = (curr[0] - prev[0], curr[1] - prev[1])
        cross = line_vec[0] * movement_vec[1] - line_vec[1] * movement_vec[0]
        return cross > 0  # Saat yönü pozitif
    
    def get_statistics(self) -> dict:
        """İstatistikleri getir"""
        avg_lap = sum(self.lap_times) / len(self.lap_times) if self.lap_times else None
        return {
            'total_laps': self.lap_count,
            'best_lap': self.best_lap_time,
            'average_lap': avg_lap,
            'total_distance': self.total_distance_km,
            'all_laps': self.lap_times.copy()
        }


# ============================================================================
# KATMAN 3: GÖRSEL KATMAN (UI Layer)
# ============================================================================

class UILayer:
    """
    Pygame ile görsel arayüz katmanı
    Boş harita modunda trail çizimi ve bilgi paneli
    """
    
    def __init__(self, width: int = 1200, height: int = 800):
        pygame.init()
        self.width = width
        self.height = height
        self.screen = pygame.display.set_mode((width, height))
        pygame.display.set_caption("GPS Tur Takip Sistemi - Boş Harita Modu")
        
        # Renkler
        self.BLACK = (0, 0, 0)
        self.WHITE = (255, 255, 255)
        self.GREEN = (0, 255, 0)
        self.RED = (255, 0, 0)
        self.YELLOW = (255, 255, 0)
        self.BLUE = (0, 150, 255)
        self.GRAY = (100, 100, 100)
        self.DARK_GRAY = (50, 50, 50)
        
        # Font'lar
        self.font_large = pygame.font.Font(None, 48)
        self.font_medium = pygame.font.Font(None, 36)
        self.font_small = pygame.font.Font(None, 24)
        
        # Trail (iz) sistemi
        self.trail_points = deque(maxlen=500)  # Son 500 nokta
        self.trail_color = self.GREEN
        
        # Koordinat dönüşümü için sınırlar
        self.lat_min = None
        self.lat_max = None
        self.lon_min = None
        self.lon_max = None
        
        # Panel boyutları
        self.panel_width = 350
        self.map_area_width = width - self.panel_width
        
        # Buton
        self.button_rect = pygame.Rect(width - 330, 20, 310, 50)
        
        # FPS
        self.clock = pygame.time.Clock()
        
    def update_bounds(self, lat: float, lon: float):
        """GPS sınırlarını güncelle (otomatik zoom için)"""
        if self.lat_min is None:
            self.lat_min = self.lat_max = lat
            self.lon_min = self.lon_max = lon
        else:
            self.lat_min = min(self.lat_min, lat)
            self.lat_max = max(self.lat_max, lat)
            self.lon_min = min(self.lon_min, lon)
            self.lon_max = max(self.lon_max, lon)
        
        # Minimum genişlik (çok yakın noktalar için)
        if self.lat_max - self.lat_min < 0.001:
            center = (self.lat_max + self.lat_min) / 2
            self.lat_min = center - 0.0005
            self.lat_max = center + 0.0005
        
        if self.lon_max - self.lon_min < 0.001:
            center = (self.lon_max + self.lon_min) / 2
            self.lon_min = center - 0.0005
            self.lon_max = center + 0.0005
    
    def gps_to_screen(self, lat: float, lon: float) -> Tuple[int, int]:
        """GPS koordinatlarını ekran koordinatlarına çevir"""
        if self.lat_min is None or self.lat_max == self.lat_min:
            return (self.map_area_width // 2, self.height // 2)
        
        # Normalize et (margin ekle)
        margin = 50
        x = margin + ((lon - self.lon_min) / (self.lon_max - self.lon_min)) * (self.map_area_width - 2 * margin)
        y = margin + ((self.lat_max - lat) / (self.lat_max - self.lat_min)) * (self.height - 2 * margin)
        
        return (int(x), int(y))
    
    def add_trail_point(self, lat: float, lon: float):
        """Trail'e nokta ekle"""
        self.update_bounds(lat, lon)
        screen_pos = self.gps_to_screen(lat, lon)
        self.trail_points.append(screen_pos)
    
    def draw_grid(self):
        """Arka plan grid çiz"""
        grid_spacing = 50
        
        # Dikey çizgiler
        for x in range(0, self.map_area_width, grid_spacing):
            pygame.draw.line(self.screen, self.DARK_GRAY, (x, 0), (x, self.height), 1)
        
        # Yatay çizgiler
        for y in range(0, self.height, grid_spacing):
            pygame.draw.line(self.screen, self.DARK_GRAY, (0, y), (self.map_area_width, y), 1)
    
    def draw_trail(self):
        """Araç izini çiz"""
        if len(self.trail_points) < 2:
            return
        
        # Tüm trail noktalarını yeniden hesapla (zoom değiştiğinde)
        screen_points = []
        for point in self.trail_points:
            screen_points.append(point)
        
        # Çizgiyi çiz (kalınlık değişken)
        for i in range(len(screen_points) - 1):
            # Eskiden yeniye doğru kalınlık artar
            thickness = 1 + int((i / len(screen_points)) * 3)
            pygame.draw.line(self.screen, self.trail_color, 
                           screen_points[i], screen_points[i + 1], thickness)
        
        # En son nokta (araç konumu)
        if screen_points:
            pygame.draw.circle(self.screen, self.YELLOW, screen_points[-1], 8)
            pygame.draw.circle(self.screen, self.RED, screen_points[-1], 4)
    
    def draw_finish_line(self, finish_line: FinishLineConfig):
        """Bitiş çizgisini çiz"""
        if not finish_line.is_configured:
            return
        
        p1 = self.gps_to_screen(finish_line.point1[0], finish_line.point1[1])
        p2 = self.gps_to_screen(finish_line.point2[0], finish_line.point2[1])
        
        # Checker pattern için çizgi
        pygame.draw.line(self.screen, self.WHITE, p1, p2, 6)
        pygame.draw.line(self.screen, self.BLACK, p1, p2, 4)
        
        # Noktalar
        pygame.draw.circle(self.screen, self.RED, p1, 6)
        pygame.draw.circle(self.screen, self.RED, p2, 6)
    
    def draw_info_panel(self, gps_data: Optional[GPSData], logic_result: dict, stats: dict):
        """Sağ tarafta bilgi paneli çiz"""
        panel_x = self.map_area_width
        
        # Panel arka planı
        pygame.draw.rect(self.screen, self.DARK_GRAY, 
                        (panel_x, 0, self.panel_width, self.height))
        pygame.draw.line(self.screen, self.WHITE, 
                        (panel_x, 0), (panel_x, self.height), 2)
        
        y_offset = 100
        
        # Başlık
        title = self.font_medium.render("TUR TAKİP", True, self.YELLOW)
        self.screen.blit(title, (panel_x + 70, 20))
        
        # Buton
        button_color = self.GREEN if logic_result['mode'] == SystemMode.SETUP else self.GRAY
        pygame.draw.rect(self.screen, button_color, self.button_rect, border_radius=10)
        pygame.draw.rect(self.screen, self.WHITE, self.button_rect, 3, border_radius=10)
        
        button_text = "BAŞLANGIÇ ÇİZGİSİ"
        button_text2 = "TANIMLA"
        text1 = self.font_small.render(button_text, True, self.BLACK)
        text2 = self.font_small.render(button_text2, True, self.BLACK)
        self.screen.blit(text1, (self.button_rect.centerx - text1.get_width()//2, 
                                 self.button_rect.y + 10))
        self.screen.blit(text2, (self.button_rect.centerx - text2.get_width()//2, 
                                 self.button_rect.y + 32))
        
        # Mod
        mode_text = {
            SystemMode.SETUP: "KURULUM",
            SystemMode.LEARNING: "ÖĞRENME",
            SystemMode.RACING: "YARIŞ"
        }
        mode_color = {
            SystemMode.SETUP: self.YELLOW,
            SystemMode.LEARNING: self.BLUE,
            SystemMode.RACING: self.GREEN
        }
        
        mode = self.font_medium.render(f"Mod: {mode_text[logic_result['mode']]}", 
                                       True, mode_color[logic_result['mode']])
        self.screen.blit(mode, (panel_x + 20, y_offset))
        y_offset += 60
        
        # Tur sayısı
        lap_text = self.font_large.render(f"Tur: {stats['total_laps']}", True, self.WHITE)
        self.screen.blit(lap_text, (panel_x + 20, y_offset))
        y_offset += 70
        
        # Hız
        if gps_data:
            speed_color = self.GREEN if gps_data.speed_kmh > 20 else self.YELLOW if gps_data.speed_kmh > 5 else self.RED
            speed = self.font_large.render(f"{gps_data.speed_kmh:.1f}", True, speed_color)
            speed_label = self.font_small.render("km/h", True, self.WHITE)
            self.screen.blit(speed, (panel_x + 20, y_offset))
            self.screen.blit(speed_label, (panel_x + 150, y_offset + 20))
            y_offset += 70
        
        # GPS Kalitesi
        quality_color = self.GREEN if logic_result['gps_quality'] == 'Excellent' else \
                       self.YELLOW if logic_result['gps_quality'] == 'Good' else self.RED
        quality = self.font_small.render(f"GPS: {logic_result['gps_quality']}", 
                                        True, quality_color)
        self.screen.blit(quality, (panel_x + 20, y_offset))
        
        if gps_data:
            sat_text = self.font_small.render(f"Uydu: {gps_data.satellites}", True, self.WHITE)
            self.screen.blit(sat_text, (panel_x + 20, y_offset + 25))
        y_offset += 70
        
        # Mesafe
        dist_text = self.font_medium.render(f"Mesafe:", True, self.WHITE)
        dist_val = self.font_medium.render(f"{stats['total_distance']:.2f} km", True, self.YELLOW)
        self.screen.blit(dist_text, (panel_x + 20, y_offset))
        self.screen.blit(dist_val, (panel_x + 20, y_offset + 30))
        y_offset += 85
        
        # En iyi tur
        if stats['best_lap']:
            best = self.font_medium.render("En İyi:", True, self.WHITE)
            best_val = self.font_medium.render(f"{stats['best_lap']:.2f}s", True, self.GREEN)
            self.screen.blit(best, (panel_x + 20, y_offset))
            self.screen.blit(best_val, (panel_x + 20, y_offset + 30))
            y_offset += 75
        
        # Ortalama
        if stats['average_lap']:
            avg = self.font_small.render(f"Ort: {stats['average_lap']:.2f}s", True, self.WHITE)
            self.screen.blit(avg, (panel_x + 20, y_offset))
            y_offset += 40
        
        # Mesaj
        if logic_result['message']:
            # Mesajı satırlara böl
            words = logic_result['message'].split()
            lines = []
            current_line = ""
            
            for word in words:
                test_line = current_line + " " + word if current_line else word
                if len(test_line) <= 20:
                    current_line = test_line
                else:
                    if current_line:
                        lines.append(current_line)
                    current_line = word
            
            if current_line:
                lines.append(current_line)
            
            # Çiz
            msg_y = self.height - 120
            for line in lines:
                msg = self.font_small.render(line, True, self.YELLOW)
                self.screen.blit(msg, (panel_x + 20, msg_y))
                msg_y += 25
    
    def handle_events(self, logic_layer: LogicLayer, comm_layer: CommunicationLayer):
        """Kullanıcı olaylarını işle"""
        for event in pygame.event.get():
            if event.type == pygame.QUIT:
                return False
            
            if event.type == pygame.MOUSEBUTTONDOWN:
                if self.button_rect.collidepoint(event.pos):
                    # Bitiş çizgisi tanımla butonu
                    gps_data = comm_layer.read_gps_data()
                    if gps_data and gps_data.is_valid:
                        logic_layer.configure_finish_line_from_position(
                            gps_data.latitude, gps_data.longitude
                        )
        
        return True
    
    def render(self, gps_data: Optional[GPSData], logic_result: dict, 
               finish_line: FinishLineConfig, stats: dict):
        """Tam ekranı render et"""
        # Siyah arka plan
        self.screen.fill(self.BLACK)
        
        # Grid çiz
        self.draw_grid()
        
        # Bitiş çizgisi
        self.draw_finish_line(finish_line)
        
        # Trail çiz
        self.draw_trail()
        
        # Bilgi paneli
        self.draw_info_panel(gps_data, logic_result, stats)
        
        # Ekranı güncelle
        pygame.display.flip()
        self.clock.tick(30)  # 30 FPS


# ============================================================================
# ANA UYGULAMA
# ============================================================================

def main():
    """Ana uygulama döngüsü"""
    print("=" * 70)
    print("MODÜLER GPS TUR TAKİP SİSTEMİ")
    print("=" * 70)
    print("Katman 1: Haberleşme (STM32 Simülasyonu)")
    print("Katman 2: Mantık (Tur Algılama)")
    print("Katman 3: Görsel (Boş Harita Modu)")
    print("=" * 70)
    
    # Katmanları oluştur
    comm_layer = CommunicationLayer()
    logic_layer = LogicLayer()
    ui_layer = UILayer()
    
    # Simülasyon verisi
    simulation_mode = True
    sim_time = 0
    
    running = True
    while running:
        # Kullanıcı olayları
        running = ui_layer.handle_events(logic_layer, comm_layer)
        
        # Simülasyon: GPS verisi üret
        if simulation_mode:
            sim_time += 0.033  # ~30 Hz
            
            # Dairesel hareket simülasyonu
            center_lat = 41.0080
            center_lon = 28.9780
            radius = 0.0005
            angle = sim_time * 0.5  # Yavaş dönüş
            
            lat = center_lat + radius * math.cos(angle)
            lon = center_lon + radius * math.sin(angle)
            speed = 30 + 10 * math.sin(sim_time)  # Varyasyonlu hız
            
            gps_data = GPSData(
                latitude=lat,
                longitude=lon,
                timestamp=time.time(),
                speed_kmh=max(0, speed),
                hdop=1.0 + 0.5 * math.sin(sim_time * 2),
                is_valid=True,
                satellites=8 + int(2 * math.sin(sim_time * 3))
            )
            
            comm_layer.inject_test_data(gps_data)
        
        # GPS verisini al
        gps_data = comm_layer.read_gps_data()
        
        if gps_data:
            # Mantık katmanında işle
            logic_result = logic_layer.process_gps_data(gps_data)
            
            # Trail'e ekle
            ui_layer.add_trail_point(gps_data.latitude, gps_data.longitude)
            
            # İstatistikleri al
            stats = logic_layer.get_statistics()
            
            # Render
            ui_layer.render(gps_data, logic_result, logic_layer.finish_line, stats)
    
    pygame.quit()
    
    # Final istatistikler
    stats = logic_layer.get_statistics()
    print("\n" + "=" * 70)
    print("YARIŞ İSTATİSTİKLERİ")
    print("=" * 70)
    print(f"Toplam Tur: {stats['total_laps']}")
    print(f"Toplam Mesafe: {stats['total_distance']:.2f} km")
    if stats['best_lap']:
        print(f"En İyi Tur: {stats['best_lap']:.2f}s")
    if stats['average_lap']:
        print(f"Ortalama: {stats['average_lap']:.2f}s")
    print("=" * 70)


if __name__ == "__main__":
    main()
