# 🏁 GPS Tur Takip Sistemi - Kullanım Kılavuzu

## 📋 İçindekiler

1. [Sistem Mimarisi](#sistem-mimarisi)
2. [Kurulum](#kurulum)
3. [STM32 Konfigürasyonu](#stm32-konfigürasyonu)
4. [Yazılım Kullanımı](#yazılım-kullanımı)
5. [Öğrenme Modu](#öğrenme-modu)
6. [Sorun Giderme](#sorun-giderme)
7. [Gelişmiş Özellikler](#gelişmiş-özellikler)

---

## 🏗️ Sistem Mimarisi

### Katmanlı Mimari

```
┌─────────────────────────────────────────┐
│  KATMAN 3: GÖRSEL KATMAN (UI)          │
│  - Pygame ile görselleştirme            │
│  - Boş harita modu (trail çizimi)      │
│  - Bilgi paneli                         │
│  - Butonlar ve kontroller               │
└──────────────┬──────────────────────────┘
               │
┌──────────────▼──────────────────────────┐
│  KATMAN 2: MANTIK KATMANI (Logic)      │
│  - Tur algılama algoritması             │
│  - GPS veri işleme                      │
│  - İstatistik hesaplama                 │
│  - Mod yönetimi                         │
└──────────────┬──────────────────────────┘
               │
┌──────────────▼──────────────────────────┐
│  KATMAN 1: HABERLEŞME (Communication)  │
│  - STM32 seri port iletişimi           │
│  - GPS veri alma/gönderme               │
│  - Protokol yönetimi                    │
└─────────────────────────────────────────┘
```

### Veri Akışı

```
GPS Modülü → STM32 → Seri Port → Python → Görsel Arayüz
                ↑                    ↓
                └── Komutlar ────────┘
```

---

## 🔧 Kurulum

### Donanım Gereksinimleri

1. **STM32 Geliştirme Kartı**
   - STM32F4 serisi (örn: STM32F407, STM32F411)
   - Minimum 64KB RAM
   - 2x UART portu

2. **GPS Modülü**
   - NEO-6M (ekonomik)
   - NEO-7M (orta seviye)
   - NEO-M8N (önerilir, profesyonel)

3. **Bağlantı**
   - USB-Serial dönüştürücü (ST-Link veya FTDI)
   - Jumper kablolar
   - Güç kaynağı (5V, 1A)

### Yazılım Gereksinimleri

```bash
# Python 3.8 veya üzeri
python --version

# Gerekli kütüphaneler
pip install pygame pyserial
```

### Pin Bağlantıları

```
┌─────────────┐        ┌──────────────┐
│  GPS NEO-6M │        │   STM32F4    │
├─────────────┤        ├──────────────┤
│ VCC (3.3V)  │───────▶│ 3.3V         │
│ GND         │───────▶│ GND          │
│ TX          │───────▶│ PA10 (RX1)   │
│ RX          │◀───────│ PA9  (TX1)   │
└─────────────┘        └──────────────┘

┌──────────────┐       ┌──────────────┐
│  USB-Serial  │       │   STM32F4    │
├──────────────┤       ├──────────────┤
│ RX           │◀──────│ PA2  (TX2)   │
│ TX           │──────▶│ PA3  (RX2)   │
│ GND          │───────│ GND          │
└──────────────┘       └──────────────┘
           │
           ▼
       Bilgisayar (USB)
```

---

## 🔩 STM32 Konfigürasyonu

### STM32CubeMX Ayarları

1. **USART1 (GPS Modülü)**
   ```
   Mode: Asynchronous
   Baud Rate: 9600
   Word Length: 8 Bits
   Parity: None
   Stop Bits: 1
   ```

2. **USART2 (PC Haberleşmesi)**
   ```
   Mode: Asynchronous
   Baud Rate: 115200
   Word Length: 8 Bits
   Parity: None
   Stop Bits: 1
   ```

3. **GPIO (Opsiyonel LED göstergesi)**
   ```
   PC13: Output (GPS kilidi LED'i)
   PC14: Output (Tur LED'i)
   ```

### Kod Yükleme

1. STM32CubeMX'ten kod üret
2. `stm32_gps_code.c` dosyasını projeye ekle
3. `main.c` içinde:
   ```c
   GPS_Init();
   
   while(1) {
       GPS_Task();
       HAL_Delay(10);
   }
   ```
4. Derle ve yükle

---

## 💻 Yazılım Kullanımı

### İlk Başlatma

```bash
# Simülasyon modunda test
python integrated_system.py
# → "2. Simülasyon modu" seç

# Gerçek STM32 ile
python integrated_system.py
# → "1. STM32 ile gerçek GPS" seç
# → Port adı gir (örn: /dev/ttyUSB0 veya COM3)
```

### Arayüz Bileşenleri

```
┌─────────────────────────────────────────────────────────────┐
│                    HARITA ALANI                             │
│  ┌───────────────────────────────────────────────────┐      │
│  │                                                   │      │
│  │   • Siyah arka plan                               │      │
│  │   • Grid çizgileri                                │      │
│  │   • Yeşil trail (araç izi)                        │      │
│  │   • Sarı nokta (araç konumu)                      │      │
│  │   • Beyaz çizgi (bitiş çizgisi)                   │      │
│  │                                                   │      │
│  └───────────────────────────────────────────────────┘      │
│                                                              │
│  ┌──────────────────────────────────────┐                  │
│  │      BİLGİ PANELİ                    │                  │
│  ├──────────────────────────────────────┤                  │
│  │ [BAŞLANGIÇ ÇİZGİSİ TANIMLA]         │ ← Buton         │
│  │                                      │                  │
│  │ Mod: KURULUM / ÖĞRENME / YARIŞ      │                  │
│  │ Tur: 0                               │                  │
│  │ 125.3 km/h                           │                  │
│  │ GPS: Excellent | Uydu: 8             │                  │
│  │ Mesafe: 12.45 km                     │                  │
│  │ En İyi: 45.32s                       │                  │
│  │ Ort: 47.18s                          │                  │
│  │                                      │                  │
│  │ Mesaj: Cooldown: 5.2s                │                  │
│  └──────────────────────────────────────┘                  │
└─────────────────────────────────────────────────────────────┘
```

---

## 🎓 Öğrenme Modu

### Bitiş Çizgisi Tanımlama (Adım Adım)

#### Yöntem 1: Manuel Tanımlama (Önerilen)

1. **Hazırlık**
   - Aracı pistin başlangıç çizgisine park et
   - GPS sinyalinin iyi olduğundan emin ol (Uydu: 6+, GPS: Good/Excellent)

2. **Çizgi Tanımlama**
   - "BAŞLANGIÇ ÇİZGİSİ TANIMLA" butonuna bas
   - Sistem otomatik olarak:
     - Mevcut konumu merkez olarak alır
     - 15 metre genişliğinde yatay bir çizgi oluşturur
     - Mod "ÖĞRENME" moduna geçer

3. **İlk Tur**
   - Aracı hareket ettir
   - Normal şekilde pistte dön
   - Başlangıç çizgisini geç
   - İlk tur sayıldığında mod "YARIŞ" moduna geçer

4. **Devam**
   - Artık her tur otomatik sayılır
   - Süreler kaydedilir
   - En iyi tur takip edilir

#### Yöntem 2: Kod ile Tanımlama

```python
# Bitiş çizgisini kod ile belirle
logic.finish_line.point1 = (41.0085, 28.9770)  # Sol nokta
logic.finish_line.point2 = (41.0085, 28.9790)  # Sağ nokta
logic.finish_line.is_configured = True
logic.mode = SystemMode.RACING
```

### Öğrenme Modu Özellikleri

- ✅ GPS koordinatları otomatik kaydedilir
- ✅ İlk turda çizgi konumu doğrulanır
- ✅ Yön otomatik algılanır
- ✅ İlk tur sonrası yarış moduna geçilir
- ✅ Tekrar konfigüre etmek için butona basılabilir

---

## 🐛 Sorun Giderme

### GPS Bağlantı Sorunları

**Problem:** GPS verisi gelmiyor  
**Çözümler:**
```bash
# Linux: Port izinlerini kontrol et
ls -l /dev/ttyUSB*
sudo chmod 666 /dev/ttyUSB0

# Baud rate'i kontrol et
python -c "import serial; s=serial.Serial('/dev/ttyUSB0', 115200); print(s)"

# Test programını çalıştır
python stm32_communication.py
```

**Problem:** "GPS sinyali zayıf" mesajı  
**Çözümler:**
- Açık alana çıkın (uydu görüşü gerekir)
- GPS antenini yukarı bakacak şekilde yerleştirin
- Metalik yüzeylerden uzak tutun
- En az 4 uydu kilidi bekleyin

### Tur Sayılmama Sorunları

**Problem:** Çizgiyi geçmesine rağmen tur sayılmıyor  
**Kontrol Listesi:**
1. ✅ GPS kalitesi yeterli mi? (HDOP < 2.5)
2. ✅ Hız yeterli mi? (> 5 km/h)
3. ✅ Bitiş çizgisi tanımlı mı?
4. ✅ Cooldown süresi doldu mu?
5. ✅ Doğru yönde mi geçiliyor?

**Debug Modu:**
```python
# integrated_system.py içinde
logic.debug_mode = True  # Detaylı loglar
```

### Çift Sayım (Double Count) Sorunları

**Problem:** Aynı tur 2 kez sayılıyor  
**Çözüm:**
```python
# Cooldown süresini artır
logic.cooldown = 30.0  # 30 saniye
```

### Ekran Donma / FPS Düşüklüğü

**Problem:** Arayüz yavaş çalışıyor  
**Çözümler:**
```python
# Trail nokta sayısını azalt
self.trail = deque(maxlen=200)  # 500 → 200

# FPS'i düşür
self.clock.tick(20)  # 30 → 20
```

---

## 🚀 Gelişmiş Özellikler

### 1. Veri Loglama

```python
# CSV formatında kaydetme
import csv
from datetime import datetime

class DataLogger:
    def __init__(self):
        self.filename = f"race_{datetime.now().strftime('%Y%m%d_%H%M%S')}.csv"
        with open(self.filename, 'w', newline='') as f:
            writer = csv.writer(f)
            writer.writerow(['Timestamp', 'Lat', 'Lon', 'Speed', 'Lap', 'LapTime'])
    
    def log(self, gps_data, result):
        with open(self.filename, 'a', newline='') as f:
            writer = csv.writer(f)
            writer.writerow([
                gps_data.timestamp,
                gps_data.latitude,
                gps_data.longitude,
                gps_data.speed_kmh,
                result['lap_number'],
                result['lap_time']
            ])

# Kullanım
logger = DataLogger()
# Her GPS verisi geldiğinde
logger.log(gps_data, result)
```

### 2. Gerçek Zamanlı Grafik

```python
import matplotlib.pyplot as plt
from matplotlib.animation import FuncAnimation

class LivePlotter:
    def __init__(self):
        self.fig, self.ax = plt.subplots()
        self.lap_times = []
        
    def update(self, frame):
        self.ax.clear()
        self.ax.plot(self.lap_times, marker='o')
        self.ax.set_xlabel('Tur')
        self.ax.set_ylabel('Süre (s)')
        self.ax.set_title('Tur Performansı')
    
    def add_lap(self, lap_time):
        self.lap_times.append(lap_time)
    
    def show(self):
        ani = FuncAnimation(self.fig, self.update, interval=1000)
        plt.show()
```

### 3. Wi-Fi Üzerinden Veri İletimi

```python
import socket
import json

class WiFiTransmitter:
    def __init__(self, ip='192.168.1.100', port=5000):
        self.sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        self.address = (ip, port)
    
    def send_lap_data(self, result, stats):
        data = {
            'lap': result['lap_number'],
            'time': result['lap_time'],
            'speed': result['speed'],
            'best': stats['best_lap']
        }
        self.sock.sendto(json.dumps(data).encode(), self.address)

# Kullanım
wifi = WiFiTransmitter(ip='192.168.1.100')
if result['lap_detected']:
    wifi.send_lap_data(result, stats)
```

### 4. Ses Uyarıları

```python
import pygame.mixer

class SoundAlerts:
    def __init__(self):
        pygame.mixer.init()
        # Ses dosyaları yükle
        self.lap_sound = pygame.mixer.Sound('lap_complete.wav')
        self.record_sound = pygame.mixer.Sound('new_record.wav')
    
    def play_lap_complete(self):
        self.lap_sound.play()
    
    def play_new_record(self):
        self.record_sound.play()

# Kullanım
sounds = SoundAlerts()
if result['lap_detected']:
    if 'REKOR' in result['message']:
        sounds.play_new_record()
    else:
        sounds.play_lap_complete()
```

### 5. Özel Pist Haritası Ekleme

```python
class TrackMapRenderer:
    def __init__(self, map_image_path):
        self.map_image = pygame.image.load(map_image_path)
        # GPS sınırlarını haritaya göre ayarla
        self.map_bounds = {
            'lat_min': 41.0070,
            'lat_max': 41.0090,
            'lon_min': 28.9770,
            'lon_max': 28.9790
        }
    
    def render_map(self, screen):
        # Haritayı arka plana çiz
        screen.blit(self.map_image, (0, 0))

# Kullanım (integrated_system.py'de)
track_map = TrackMapRenderer('my_track.png')
# render() fonksiyonunda
track_map.render_map(self.screen)
```

---

## 📊 Performans İpuçları

### GPS Hassasiyet Artırma

1. **Uydu Kilidi**
   - Açık alanda en az 6 uydu
   - HDOP < 2.0 hedefle
   - İlk fix'e 1-2 dakika bekle

2. **Güncelleme Hızı**
   - Düşük hız: 1 Hz yeterli
   - Yüksek hız: 5-10 Hz önerilir
   - STM32'de update rate ayarla

3. **Filtreleme**
   - HDOP eşiğini ayarla
   - Minimum hız kontrolü
   - Kalman filtresi (gelişmiş)

### Pil Ömrü Optimizasyonu

```python
# Güç tasarrufu modu
class PowerSaver:
    def __init__(self):
        self.screen_brightness = 1.0
        self.update_rate = 30
    
    def enable_low_power(self):
        self.screen_brightness = 0.5
        self.update_rate = 15
        # Ekran parlaklığını azalt
        # FPS'i düşür
```

---

## 📞 Destek ve İletişim

### Sık Sorulan Sorular

**S: Kapalı alanda çalışır mı?**  
C: Hayır, GPS uydu sinyali gerektirir. Kapalı alanlarda kullanılamaz.

**S: Birden fazla araç takip edebilir miyim?**  
C: Mevcut sistem tek araç içindir. Çoklu araç için her araç için ayrı STM32 gerekir.

**S: Bluetooth destekli GPS kullanabilir miyim?**  
C: Evet, Bluetooth GPS'i de seri port olarak tanımlayarak kullanabilirsiniz.

**S: Pist haritasını nasıl eklerim?**  
C: PNG formatında harita ekleyip `TrackMapRenderer` sınıfını kullanın.

### Topluluk

- GitHub: [proje-repository]
- Forum: [community-forum]
- E-posta: support@example.com

---

## 📝 Lisans

MIT License - Açık kaynak, ticari kullanım serbest

---

**Versiyon:** 2.0.0  
**Son Güncelleme:** Şubat 2025  
**Dil:** Python 3.8+, C (STM32)

🏁 **Başarılı yarışlar dileriz!** 🏁
