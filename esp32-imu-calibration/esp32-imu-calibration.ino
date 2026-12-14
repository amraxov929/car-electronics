#include <Wire.h>
#define MPU_ADDR 0x68
#define SDA_PIN 14
#define SCL_PIN 15
int16_t gx, gy, gz;
long toplam = 0;
long gz_offset = 0;
// I2C bus tarama fonksiyonu
void i2cScan() {
  Serial.println("I2C tarama basliyor...");
  int cihazSayisi = 0;
  for (byte adres = 1; adres < 127; adres++) {
    Wire.beginTransmission(adres);
    byte hata = Wire.endTransmission();
    if (hata == 0) {
      Serial.print("  Cihaz bulundu: 0x");
      if (adres < 16) Serial.print("0");
      Serial.println(adres, HEX);
      cihazSayisi++;
    }
  }
  if (cihazSayisi == 0) {
    Serial.println("  HATA: Hicbir I2C cihazi bulunamadi!");
    Serial.println("  Kontrol edin:");
    Serial.println("    - SDA ve SCL kablo baglantilari");
    Serial.println("    - 4.7K pull-up direncler (SDA->3.3V, SCL->3.3V)");
    Serial.println("    - MPU9265 guc baglantisi (VCC=3.3V, GND)");
    Serial.println("    - AD0 pini GND'ye bagli mi (adres 0x68 icin)");
  } else {
    Serial.print("Toplam ");
    Serial.print(cihazSayisi);
    Serial.println(" cihaz bulundu.");
  }
  Serial.println();
}
// MPU baglanti kontrolu
bool mpuBaglantiKontrol() {
  Wire.beginTransmission(MPU_ADDR);
  byte hata = Wire.endTransmission();
  if (hata != 0) {
    Serial.print("HATA: MPU9265 bulunamadi! (hata kodu: ");
    Serial.print(hata);
    Serial.println(")");
    Serial.println("  0=basarili, 1=veri cok uzun, 2=NACK adres, 3=NACK veri, 4=diger hata");
    return false;
  }
  // WHO_AM_I register oku (0x75) - MPU9250/9265 icin 0x71 veya 0x73 donmeli
  Wire.beginTransmission(MPU_ADDR);
  Wire.write(0x75);
  Wire.endTransmission(false);
  Wire.requestFrom((uint8_t)MPU_ADDR, (uint8_t)1, (uint8_t)true);
  if (Wire.available()) {
    byte whoAmI = Wire.read();
    Serial.print("WHO_AM_I = 0x");
    Serial.println(whoAmI, HEX);
    if (whoAmI == 0x71 || whoAmI == 0x73) {
      Serial.println("MPU9250/9265 dogrulandi!");
    } else if (whoAmI == 0x68) {
      Serial.println("MPU6050 tespit edildi.");
    } else {
      Serial.println("Bilinmeyen cihaz, ama baglanti var.");
    }
    return true;
  }
  Serial.println("HATA: WHO_AM_I okunamadi!");
  return false;
}
void setup() {
  Serial.begin(115200);
  delay(1000);  // Serial baglantinin kurulmasi icin bekle
  Serial.println();
  Serial.println("==============================");
  Serial.println("  MPU9265 + ESP32-CAM Basladi");
  Serial.println("==============================");
  Serial.print("SDA = GPIO");
  Serial.print(SDA_PIN);
  Serial.print(" , SCL = GPIO");
  Serial.println(SCL_PIN);
  Serial.println();
  // I2C baslat - ESP32-CAM icin ozel pin atama
  Wire.begin(SDA_PIN, SCL_PIN);
  Wire.setClock(100000);  // 100kHz - daha guvenilir baslangic hizi
  delay(100);
  // Oncelikle I2C bus'ta ne var bakalim
  i2cScan();
  // MPU baglanti kontrolu
  if (!mpuBaglantiKontrol()) {
    Serial.println("MPU9265 baglanti hatasi! Program durdu.");
    Serial.println("Lütfen kablolari ve direnc baglantilarini kontrol edin.");
    while (1) {
      delay(1000);
    }
  }
  Serial.println();
  // MPU uyandır (sleep modundan cik)
  Wire.beginTransmission(MPU_ADDR);
  Wire.write(0x6B);  // PWR_MGMT_1 register
  Wire.write(0x00);  // Sleep = 0, uyan
  byte pwrHata = Wire.endTransmission(true);
  if (pwrHata != 0) {
    Serial.println("HATA: MPU uyandirma basarisiz!");
    while (1) { delay(1000); }
  }
  Serial.println("MPU uyandirildi.");
  delay(100);  // MPU'nun uyanmasi icin bekle
  // Gyro hassasiyet ayari: +-250 deg/s (varsayilan)
  Wire.beginTransmission(MPU_ADDR);
  Wire.write(0x1B);  // GYRO_CONFIG register
  Wire.write(0x00);  // FS_SEL = 0 -> +-250 deg/s
  Wire.endTransmission(true);
  delay(10);
  Serial.println();
  Serial.println("Kalibrasyon basliyor... Karti sabit tutun!");
  delay(2000);
  int basariliOkuma = 0;
  toplam = 0;
  for (int i = 0; i < 1000; i++) {
    Wire.beginTransmission(MPU_ADDR);
    Wire.write(0x43);  // GYRO_XOUT_H register
    byte txHata = Wire.endTransmission(false);
    if (txHata != 0) {
      Serial.print("Okuma hatasi: i=");
      Serial.println(i);
      continue;
    }
    uint8_t alinan = Wire.requestFrom((uint8_t)MPU_ADDR, (uint8_t)6, (uint8_t)true);
    if (alinan == 6) {
      gx = (Wire.read() << 8) | Wire.read();
      gy = (Wire.read() << 8) | Wire.read();
      gz = (Wire.read() << 8) | Wire.read();
      toplam += gz;
      basariliOkuma++;
    } else {
      Serial.print("Eksik veri: ");
      Serial.print(alinan);
      Serial.println(" byte alindi (6 bekleniyor)");
      // Kalan byte'ları oku temizle
      while (Wire.available()) Wire.read();
    }
    delay(3);
  }
  Serial.println();
  if (basariliOkuma > 0) {
    gz_offset = toplam / basariliOkuma;
    Serial.print("Basarili okuma sayisi: ");
    Serial.print(basariliOkuma);
    Serial.println(" / 1000");
    Serial.print("GZ OFFSET = ");
    Serial.println(gz_offset);
    Serial.println();
    Serial.println("Kalibrasyon tamamlandi!");
  } else {
    Serial.println("HATA: Hicbir basarili okuma yapilamadi!");
  }
}
void loop() {
  // Kalibrasyon sonrasi gyro verilerini goster
  Wire.beginTransmission(MPU_ADDR);
  Wire.write(0x43);
  byte err = Wire.endTransmission(false);
  if (err == 0) {
    uint8_t n = Wire.requestFrom((uint8_t)MPU_ADDR, (uint8_t)6, (uint8_t)true);
    if (n == 6) {
      gx = (Wire.read() << 8) | Wire.read();
      gy = (Wire.read() << 8) | Wire.read();
      gz = (Wire.read() << 8) | Wire.read();
      Serial.print("GX=");
      Serial.print(gx);
      Serial.print(" | GY=");
      Serial.print(gy);
      Serial.print(" | GZ=");
      Serial.print(gz - gz_offset);
      Serial.println();
    }
  }
  delay(100);
}
