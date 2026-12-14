"""
Basit ve Çalışan Demo - Tur Geçişi Garantili
"""

import time
from lap_counter import LapCounter, GPSPoint, FinishLine


def simple_working_demo():
    """
    Basit çalışan demo - tur geçişi garantili
    """
    print("\n" + "=" * 70)
    print("🏁 PROFESYONEL TUR SAYMA SİSTEMİ - ÇALIŞAN DEMO")
    print("=" * 70 + "\n")
    
    # Bitiş çizgisi: Yatay bir çizgi (doğu-batı yönünde)
    # Sol nokta: (41.0085, 28.9770)
    # Sağ nokta: (41.0085, 28.9790)
    finish_line = FinishLine(
        point1=GPSPoint(latitude=41.0085, longitude=28.9770, timestamp=0),  # Sol
        point2=GPSPoint(latitude=41.0085, longitude=28.9790, timestamp=0)   # Sağ
    )
    
    print("📍 Bitiş Çizgisi:")
    print(f"   Sol : Lat=41.0085, Lon=28.9770")
    print(f"   Sağ : Lat=41.0085, Lon=28.9790")
    print(f"   (Yatay çizgi - doğu-batı ekseni)\n")
    
    # Tur sayacı
    lap_counter = LapCounter(
        finish_line=finish_line,
        cooldown_seconds=3.0,  # Kısa cooldown demo için
        min_speed_kmh=5.0,
        max_hdop=2.5,
        direction_clockwise=True  # Kuzeyden geçiş pozitif
    )
    
    print("🏎️  Yarış Simülasyonu Başlıyor...\n")
    print("=" * 70)
    
    # 3 tur simülasyonu - basit rota
    lap_number = 0
    
    for lap in range(3):
        lap_number += 1
        print(f"\n{'▬' * 70}")
        print(f"TUR {lap_number} ROTASI")
        print(f"{'▬' * 70}\n")
        
        # Her tur için GPS noktaları
        # Rota: Güney → Kuzey (çizgiyi kes) → Doğu → Güney → Batı → Tekrar başa
        
        route = [
            # Çizginin güneyinden başla
            (41.0080, 28.9780, "Çizginin güneyinde (başlangıç)"),
            (41.0082, 28.9780, "Kuzeye doğru ilerleme..."),
            (41.0084, 28.9780, "Çizgiye yaklaşma..."),
            
            # ÇİZGİYİ KES (41.0085'i geç)
            (41.0086, 28.9780, "🏁 ÇİZGİYİ GEÇİYOR!"),
            (41.0088, 28.9780, "Çizgiyi geçti, kuzeyde"),
            
            # Pistte dön
            (41.0090, 28.9785, "Doğuya dönüş"),
            (41.0092, 28.9790, "Pistin doğu tarafı"),
            (41.0090, 28.9795, "Güneye dönmeye başla"),
            (41.0088, 28.9795, "Güneye devam..."),
            (41.0086, 28.9795, "Daha güneye..."),
            (41.0084, 28.9795, "Çizginin güneyine yaklaş"),
            (41.0082, 28.9792, "Batıya dön"),
            (41.0080, 28.9788, "Pistin batı tarafı"),
            (41.0078, 28.9783, "Başlangıca dön"),
        ]
        
        for i, (lat, lon, description) in enumerate(route):
            # GPS noktası oluştur
            gps_point = GPSPoint(
                latitude=lat,
                longitude=lon,
                timestamp=time.time(),
                is_valid=True,
                hdop=1.0
            )
            
            # İşle
            result = lap_counter.process_gps_point(gps_point)
            
            # Durumu göster
            status_icon = "🏎️ "
            if result['lap_detected']:
                status_icon = "🏁 "
            elif "Cooldown" in result.get('message', ''):
                status_icon = "⏳ "
            elif "düşük" in result.get('message', '').lower():
                status_icon = "🐌 "
            
            print(f"{status_icon} [{i+1:2d}] Lat={lat:.4f}, Lon={lon:.4f} | {description}")
            
            if result['speed'] > 0:
                print(f"        Hız: {result['speed']:.1f} km/h | Mesafe: {result['total_distance']:.3f} km")
            
            if result['message'] and not result['lap_detected']:
                print(f"        ℹ️  {result['message']}")
            
            # Tur tamamlandı!
            if result['lap_detected']:
                print("\n" + "🎉" * 35)
                print(f"✨✨✨ {result['message']} ✨✨✨")
                if result['lap_time'] is not None:
                    print(f"⏱️  Tur Süresi: {result['lap_time']:.2f} saniye")
                print(f"🚀 Hız: {result['speed']:.1f} km/h")
                print(f"🛣️  Toplam Mesafe: {result['total_distance']:.3f} km")
                print("🎉" * 35 + "\n")
                time.sleep(0.5)
                break
            
            time.sleep(0.2)
    
    # Final istatistikleri
    print("\n" + "╔" + "═" * 68 + "╗")
    print("║" + " " * 20 + "🏁 YARIŞ İSTATİSTİKLERİ 🏁" + " " * 23 + "║")
    print("╠" + "═" * 68 + "╣")
    
    stats = lap_counter.get_statistics()
    
    print(f"║                                                                    ║")
    print(f"║  Toplam Tur: {stats['total_laps']:<54} ║")
    print(f"║  Toplam Mesafe: {stats['total_distance_km']:.3f} km{' ' * 42} ║")
    
    if stats['best_lap_time']:
        print(f"║  En İyi Tur: {stats['best_lap_time']:.2f} saniye ⭐{' ' * 37} ║")
    
    if stats['average_lap_time']:
        print(f"║  Ortalama Tur: {stats['average_lap_time']:.2f} saniye{' ' * 38} ║")
    
    print(f"║                                                                    ║")
    
    if stats['lap_times']:
        print("╠" + "═" * 68 + "╣")
        print("║" + " " * 23 + "📋 TUR DETAYLARI" + " " * 30 + "║")
        print("╠" + "═" * 68 + "╣")
        
        for i, lap_time in enumerate(stats['lap_times'], 1):
            is_best = " ⭐ EN İYİ!" if lap_time == stats['best_lap_time'] else ""
            padding = 52 - len(is_best)
            print(f"║  Tur {i}: {lap_time:6.2f} saniye{is_best}{' ' * padding} ║")
    
    print("╚" + "═" * 68 + "╝")
    
    # Ekstra bilgiler
    if len(stats['lap_times']) >= 2:
        print("\n📊 Performans Analizi:")
        improvement = stats['lap_times'][0] - stats['best_lap_time']
        print(f"   • İyileşme: {improvement:.2f} saniye (İlk tur → En iyi tur)")
        
        max_time = max(stats['lap_times'])
        min_time = min(stats['lap_times'])
        print(f"   • Fark: {max_time - min_time:.2f} saniye (En yavaş - En hızlı)")
    
    print("\n" + "=" * 70)
    print("✅ Demo başarıyla tamamlandı!")
    print("=" * 70 + "\n")


if __name__ == "__main__":
    simple_working_demo()
