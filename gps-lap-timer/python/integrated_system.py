"""
TAM ENTEGRASİYON - STM32 + Görsel Arayüz
Gerçek donanım ile çalışmaya hazır sistem
"""

import pygame
import time
import math
import sys
from typing import Optional
from collections import deque

# Modüler katmanları import et
from stm32_communication import STM32Communication, GPSData


class SystemMode:
    """Sistem modları"""
    SETUP = "setup"
    LEARNING = "learning"
    RACING = "racing"


class FinishLineConfig:
    """Bitiş çizgisi"""
    def __init__(self):
        self.point1 = None
        self.point2 = None
        self.is_configured = False
    
    def set_from_position(self, lat, lon, width_m=15.0):
        """Mevcut konumdan çizgi oluştur"""
        km_per_degree = 111.0 * math.cos(math.radians(lat))
        width_deg = (width_m / 1000.0) / km_per_degree
        
        self.point1 = (lat, lon - width_deg / 2)
        self.point2 = (lat, lon + width_deg / 2)
        self.is_configured = True


class LapLogic:
    """Tur algılama mantığı"""
    def __init__(self):
        self.mode = SystemMode.SETUP
        self.finish_line = FinishLineConfig()
        self.lap_count = 0
        self.lap_times = []
        self.best_lap = None
        self.total_distance = 0.0
        self.last_position = None
        self.last_lap_time = None
        self.cooldown = 20.0
        
    def configure_finish_line(self, lat, lon):
        """Bitiş çizgisi ayarla"""
        self.finish_line.set_from_position(lat, lon)
        self.mode = SystemMode.LEARNING
        return True
    
    def process_gps(self, gps_data):
        """GPS verisini işle"""
        result = {
            'lap_detected': False,
            'lap_number': self.lap_count,
            'lap_time': None,
            'speed': gps_data.speed_kmh,
            'mode': self.mode,
            'message': '',
            'gps_quality': 'Excellent' if gps_data.hdop < 1.5 else 'Good' if gps_data.hdop < 2.5 else 'Poor'
        }
        
        if self.mode == SystemMode.SETUP:
            result['message'] = 'Bitiş çizgisi tanımlamak için butona basın'
            self.last_position = (gps_data.latitude, gps_data.longitude)
            return result
        
        if not gps_data.is_valid:
            result['message'] = 'GPS sinyali zayıf'
            return result
        
        if self.last_position is None:
            self.last_position = (gps_data.latitude, gps_data.longitude)
            result['message'] = 'GPS kilidi alındı'
            return result
        
        if gps_data.speed_kmh < 5.0:
            result['message'] = f'Hız düşük: {gps_data.speed_kmh:.1f} km/h'
            self.last_position = (gps_data.latitude, gps_data.longitude)
            return result
        
        # Mesafe
        dist = self._distance(
            self.last_position[0], self.last_position[1],
            gps_data.latitude, gps_data.longitude
        )
        self.total_distance += dist
        
        # Cooldown
        if self.last_lap_time:
            elapsed = gps_data.timestamp - self.last_lap_time
            if elapsed < self.cooldown:
                result['message'] = f'Cooldown: {self.cooldown - elapsed:.1f}s'
                self.last_position = (gps_data.latitude, gps_data.longitude)
                return result
        
        # Kesişim kontrolü
        if self.finish_line.is_configured:
            if self._check_crossing(gps_data):
                self.lap_count += 1
                
                if self.last_lap_time:
                    lap_time = gps_data.timestamp - self.last_lap_time
                    self.lap_times.append(lap_time)
                    result['lap_time'] = lap_time
                    
                    if self.best_lap is None or lap_time < self.best_lap:
                        self.best_lap = lap_time
                        result['message'] = f'🏁 TUR #{self.lap_count} - {lap_time:.2f}s ⭐'
                    else:
                        result['message'] = f'🏁 TUR #{self.lap_count} - {lap_time:.2f}s'
                else:
                    result['message'] = f'🏁 İLK TUR #{self.lap_count}'
                
                self.last_lap_time = gps_data.timestamp
                result['lap_detected'] = True
                result['lap_number'] = self.lap_count
                
                if self.mode == SystemMode.LEARNING:
                    self.mode = SystemMode.RACING
        
        self.last_position = (gps_data.latitude, gps_data.longitude)
        return result
    
    def _distance(self, lat1, lon1, lat2, lon2):
        """Mesafe hesapla"""
        R = 6371
        dlat = math.radians(lat2 - lat1)
        dlon = math.radians(lon2 - lon1)
        a = math.sin(dlat/2)**2 + math.cos(math.radians(lat1)) * \
            math.cos(math.radians(lat2)) * math.sin(dlon/2)**2
        return R * 2 * math.asin(math.sqrt(a))
    
    def _check_crossing(self, gps_data):
        """Çizgi kesişimi kontrol et"""
        if not self.last_position:
            return False
        
        curr = (gps_data.longitude, gps_data.latitude)
        prev = (self.last_position[1], self.last_position[0])
        p1 = (self.finish_line.point1[1], self.finish_line.point1[0])
        p2 = (self.finish_line.point2[1], self.finish_line.point2[0])
        
        def cross(o, a, b):
            return (a[0]-o[0])*(b[1]-o[1]) - (a[1]-o[1])*(b[0]-o[0])
        
        d1 = cross(p1, p2, prev)
        d2 = cross(p1, p2, curr)
        d3 = cross(prev, curr, p1)
        d4 = cross(prev, curr, p2)
        
        if ((d1>0 and d2<0) or (d1<0 and d2>0)) and \
           ((d3>0 and d4<0) or (d3<0 and d4>0)):
            # Yön kontrolü
            line = (p2[0]-p1[0], p2[1]-p1[1])
            move = (curr[0]-prev[0], curr[1]-prev[1])
            return line[0]*move[1] - line[1]*move[0] > 0
        
        return False
    
    def get_stats(self):
        """İstatistikler"""
        avg = sum(self.lap_times)/len(self.lap_times) if self.lap_times else None
        return {
            'total_laps': self.lap_count,
            'best_lap': self.best_lap,
            'average_lap': avg,
            'total_distance': self.total_distance,
            'all_laps': self.lap_times.copy()
        }


class VisualUI:
    """Görsel arayüz"""
    def __init__(self, w=1200, h=800):
        pygame.init()
        self.w, self.h = w, h
        self.screen = pygame.display.set_mode((w, h))
        pygame.display.set_caption("GPS Tur Takip - STM32 Entegre")
        
        # Renkler
        self.BLACK = (0,0,0)
        self.WHITE = (255,255,255)
        self.GREEN = (0,255,0)
        self.RED = (255,0,0)
        self.YELLOW = (255,255,0)
        self.BLUE = (0,150,255)
        self.GRAY = (100,100,100)
        self.DGRAY = (50,50,50)
        
        # Font
        self.f_big = pygame.font.Font(None, 48)
        self.f_med = pygame.font.Font(None, 36)
        self.f_sml = pygame.font.Font(None, 24)
        
        # Trail
        self.trail = deque(maxlen=500)
        
        # Bounds
        self.lat_min = self.lat_max = None
        self.lon_min = self.lon_max = None
        
        # Panel
        self.panel_w = 350
        self.map_w = w - self.panel_w
        
        # Buton
        self.btn = pygame.Rect(w-330, 20, 310, 50)
        
        self.clock = pygame.time.Clock()
    
    def update_bounds(self, lat, lon):
        """Sınırları güncelle"""
        if self.lat_min is None:
            self.lat_min = self.lat_max = lat
            self.lon_min = self.lon_max = lon
        else:
            self.lat_min = min(self.lat_min, lat)
            self.lat_max = max(self.lat_max, lat)
            self.lon_min = min(self.lon_min, lon)
            self.lon_max = max(self.lon_max, lon)
        
        if self.lat_max - self.lat_min < 0.001:
            c = (self.lat_max + self.lat_min)/2
            self.lat_min, self.lat_max = c-0.0005, c+0.0005
        
        if self.lon_max - self.lon_min < 0.001:
            c = (self.lon_max + self.lon_min)/2
            self.lon_min, self.lon_max = c-0.0005, c+0.0005
    
    def to_screen(self, lat, lon):
        """GPS -> ekran"""
        if self.lat_min is None:
            return (self.map_w//2, self.h//2)
        
        m = 50
        x = m + ((lon-self.lon_min)/(self.lon_max-self.lon_min)) * (self.map_w-2*m)
        y = m + ((self.lat_max-lat)/(self.lat_max-self.lat_min)) * (self.h-2*m)
        return (int(x), int(y))
    
    def add_trail(self, lat, lon):
        """Trail ekle"""
        self.update_bounds(lat, lon)
        self.trail.append(self.to_screen(lat, lon))
    
    def render(self, gps_data, result, finish_line, stats):
        """Render"""
        self.screen.fill(self.BLACK)
        
        # Grid
        for x in range(0, self.map_w, 50):
            pygame.draw.line(self.screen, self.DGRAY, (x,0), (x,self.h), 1)
        for y in range(0, self.h, 50):
            pygame.draw.line(self.screen, self.DGRAY, (0,y), (self.map_w,y), 1)
        
        # Finish line
        if finish_line.is_configured:
            p1 = self.to_screen(finish_line.point1[0], finish_line.point1[1])
            p2 = self.to_screen(finish_line.point2[0], finish_line.point2[1])
            pygame.draw.line(self.screen, self.WHITE, p1, p2, 6)
            pygame.draw.line(self.screen, self.BLACK, p1, p2, 4)
            pygame.draw.circle(self.screen, self.RED, p1, 6)
            pygame.draw.circle(self.screen, self.RED, p2, 6)
        
        # Trail
        if len(self.trail) > 1:
            points = list(self.trail)
            for i in range(len(points)-1):
                thick = 1 + int((i/len(points))*3)
                pygame.draw.line(self.screen, self.GREEN, points[i], points[i+1], thick)
            
            if points:
                pygame.draw.circle(self.screen, self.YELLOW, points[-1], 8)
                pygame.draw.circle(self.screen, self.RED, points[-1], 4)
        
        # Panel
        px = self.map_w
        pygame.draw.rect(self.screen, self.DGRAY, (px, 0, self.panel_w, self.h))
        pygame.draw.line(self.screen, self.WHITE, (px,0), (px,self.h), 2)
        
        y = 100
        
        # Başlık
        t = self.f_med.render("TUR TAKİP", True, self.YELLOW)
        self.screen.blit(t, (px+70, 20))
        
        # Buton
        bc = self.GREEN if result['mode'] == SystemMode.SETUP else self.GRAY
        pygame.draw.rect(self.screen, bc, self.btn, border_radius=10)
        pygame.draw.rect(self.screen, self.WHITE, self.btn, 3, border_radius=10)
        
        t1 = self.f_sml.render("BAŞLANGIÇ ÇİZGİSİ", True, self.BLACK)
        t2 = self.f_sml.render("TANIMLA", True, self.BLACK)
        self.screen.blit(t1, (self.btn.centerx-t1.get_width()//2, self.btn.y+10))
        self.screen.blit(t2, (self.btn.centerx-t2.get_width()//2, self.btn.y+32))
        
        # Mod
        modes = {SystemMode.SETUP:"KURULUM", SystemMode.LEARNING:"ÖĞRENME", SystemMode.RACING:"YARIŞ"}
        mc = {SystemMode.SETUP:self.YELLOW, SystemMode.LEARNING:self.BLUE, SystemMode.RACING:self.GREEN}
        
        m = self.f_med.render(f"Mod: {modes[result['mode']]}", True, mc[result['mode']])
        self.screen.blit(m, (px+20, y))
        y += 60
        
        # Tur
        lap = self.f_big.render(f"Tur: {stats['total_laps']}", True, self.WHITE)
        self.screen.blit(lap, (px+20, y))
        y += 70
        
        # Hız
        if gps_data:
            sc = self.GREEN if gps_data.speed_kmh>20 else self.YELLOW if gps_data.speed_kmh>5 else self.RED
            spd = self.f_big.render(f"{gps_data.speed_kmh:.1f}", True, sc)
            lbl = self.f_sml.render("km/h", True, self.WHITE)
            self.screen.blit(spd, (px+20, y))
            self.screen.blit(lbl, (px+150, y+20))
            y += 70
        
        # GPS
        qc = self.GREEN if result['gps_quality']=='Excellent' else \
             self.YELLOW if result['gps_quality']=='Good' else self.RED
        q = self.f_sml.render(f"GPS: {result['gps_quality']}", True, qc)
        self.screen.blit(q, (px+20, y))
        
        if gps_data:
            sat = self.f_sml.render(f"Uydu: {gps_data.satellites}", True, self.WHITE)
            self.screen.blit(sat, (px+20, y+25))
        y += 70
        
        # Mesafe
        dt = self.f_med.render("Mesafe:", True, self.WHITE)
        dv = self.f_med.render(f"{stats['total_distance']:.2f} km", True, self.YELLOW)
        self.screen.blit(dt, (px+20, y))
        self.screen.blit(dv, (px+20, y+30))
        y += 85
        
        # Best
        if stats['best_lap']:
            bt = self.f_med.render("En İyi:", True, self.WHITE)
            bv = self.f_med.render(f"{stats['best_lap']:.2f}s", True, self.GREEN)
            self.screen.blit(bt, (px+20, y))
            self.screen.blit(bv, (px+20, y+30))
            y += 75
        
        # Avg
        if stats['average_lap']:
            av = self.f_sml.render(f"Ort: {stats['average_lap']:.2f}s", True, self.WHITE)
            self.screen.blit(av, (px+20, y))
            y += 40
        
        # Mesaj
        if result['message']:
            words = result['message'].split()
            lines = []
            line = ""
            for w in words:
                test = line + " " + w if line else w
                if len(test) <= 20:
                    line = test
                else:
                    if line:
                        lines.append(line)
                    line = w
            if line:
                lines.append(line)
            
            my = self.h - 120
            for ln in lines:
                msg = self.f_sml.render(ln, True, self.YELLOW)
                self.screen.blit(msg, (px+20, my))
                my += 25
        
        pygame.display.flip()
        self.clock.tick(30)
    
    def handle_events(self, logic, comm):
        """Event handler"""
        for e in pygame.event.get():
            if e.type == pygame.QUIT:
                return False
            
            if e.type == pygame.MOUSEBUTTONDOWN:
                if self.btn.collidepoint(e.pos):
                    gps = comm.read_gps_data()
                    if gps and gps.is_valid:
                        logic.configure_finish_line(gps.latitude, gps.longitude)
        
        return True


def main():
    """Ana program"""
    print("=" * 70)
    print("GPS TUR TAKIP SİSTEMİ - STM32 ENTEGRE")
    print("=" * 70)
    
    # Mod seç
    print("\n1. STM32 ile gerçek GPS")
    print("2. Simülasyon modu")
    choice = input("\nSeçim (1/2): ").strip()
    
    if choice == "1":
        # Gerçek STM32
        port = input("Seri port (örn: /dev/ttyUSB0): ").strip() or "/dev/ttyUSB0"
        comm = STM32Communication(port=port, baudrate=115200)
        
        if not comm.connect():
            print("❌ STM32'ye bağlanılamadı!")
            return
        
        sim_mode = False
    else:
        # Simülasyon
        comm = STM32Communication()
        sim_mode = True
        print("📡 Simülasyon modu aktif")
    
    # Katmanları başlat
    logic = LapLogic()
    ui = VisualUI()
    
    # Ana döngü
    running = True
    sim_time = 0
    
    print("\n🏁 Sistem başlatıldı. Görsel arayüz açılıyor...")
    
    try:
        while running:
            # Events
            running = ui.handle_events(logic, comm)
            
            # Simülasyon
            if sim_mode:
                sim_time += 0.033
                lat = 41.0080 + 0.0005 * math.cos(sim_time * 0.5)
                lon = 28.9780 + 0.0005 * math.sin(sim_time * 0.5)
                spd = 30 + 10 * math.sin(sim_time)
                
                gps = GPSData(
                    latitude=lat,
                    longitude=lon,
                    timestamp=time.time(),
                    speed_kmh=max(0, spd),
                    hdop=1.0,
                    is_valid=True,
                    satellites=8
                )
                comm.inject_test_data(gps)
            
            # GPS oku
            gps_data = comm.read_gps_data()
            
            if gps_data:
                # İşle
                result = logic.process_gps(gps_data)
                
                # Trail
                ui.add_trail(gps_data.latitude, gps_data.longitude)
                
                # Render
                stats = logic.get_stats()
                ui.render(gps_data, result, logic.finish_line, stats)
    
    except KeyboardInterrupt:
        print("\n\n⏹️  Program durduruldu")
    
    finally:
        if not sim_mode:
            comm.disconnect()
        
        pygame.quit()
        
        # Final stats
        stats = logic.get_stats()
        print("\n" + "=" * 70)
        print("YARIŞ SONUÇLARI")
        print("=" * 70)
        print(f"Toplam Tur: {stats['total_laps']}")
        print(f"Mesafe: {stats['total_distance']:.2f} km")
        if stats['best_lap']:
            print(f"En İyi: {stats['best_lap']:.2f}s")
        print("=" * 70)


if __name__ == "__main__":
    main()
