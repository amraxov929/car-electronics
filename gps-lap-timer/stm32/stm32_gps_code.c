/**
 * STM32 GPS Veri İletim Kodu
 * 
 * Bu kod STM32'de çalışır ve GPS verilerini seri port üzerinden gönderir.
 * Python tarafındaki stm32_communication.py ile uyumludur.
 * 
 * Gereksinimler:
 * - STM32 HAL Library
 * - UART (örn: USART2 @ 115200 baud)
 * - GPS Modülü (UART1'e bağlı)
 */

#include "main.h"
#include "stm32f4xx_hal.h"
#include <string.h>
#include <math.h>

// ============================================================================
// PROTOCOL TANIMLARI
// ============================================================================

#define START_BYTE 0xAA
#define END_BYTE 0x55
#define GPS_DATA_TYPE 0x01

// ============================================================================
// GPS VERİ YAPISI
// ============================================================================

typedef struct {
    float latitude;
    float longitude;
    float speed_kmh;
    float hdop;
    uint8_t satellites;
    uint8_t is_valid;
    double timestamp;
} GPS_Data_t;

// ============================================================================
// GLOBAL DEĞİŞKENLER
// ============================================================================

extern UART_HandleTypeDef huart1;  // GPS modülü
extern UART_HandleTypeDef huart2;  // PC haberleşmesi

GPS_Data_t gps_data;
uint8_t gps_buffer[256];
uint8_t gps_index = 0;

// ============================================================================
// YARDIMCI FONKSİYONLAR
// ============================================================================

/**
 * Basit XOR checksum hesapla
 */
uint8_t calculate_checksum(uint8_t *data, uint16_t length) {
    uint8_t checksum = 0;
    for (uint16_t i = 0; i < length; i++) {
        checksum ^= data[i];
    }
    return checksum;
}

/**
 * GPS NMEA mesajını parse et
 * Basit bir örnek - gerçekte daha kapsamlı olmalı
 */
void parse_nmea_gga(char *nmea_sentence, GPS_Data_t *gps) {
    // Örnek GGA: $GPGGA,123519,4807.038,N,01131.000,E,1,08,0.9,545.4,M,46.9,M,,*47
    
    char *token;
    int field = 0;
    
    token = strtok(nmea_sentence, ",");
    
    while (token != NULL) {
        field++;
        
        switch (field) {
            case 3:  // Latitude (DDMM.MMMM)
            {
                float lat_raw = atof(token);
                int degrees = (int)(lat_raw / 100);
                float minutes = lat_raw - (degrees * 100);
                gps->latitude = degrees + (minutes / 60.0f);
                break;
            }
            
            case 4:  // N/S
                if (token[0] == 'S') {
                    gps->latitude = -gps->latitude;
                }
                break;
            
            case 5:  // Longitude (DDDMM.MMMM)
            {
                float lon_raw = atof(token);
                int degrees = (int)(lon_raw / 100);
                float minutes = lon_raw - (degrees * 100);
                gps->longitude = degrees + (minutes / 60.0f);
                break;
            }
            
            case 6:  // E/W
                if (token[0] == 'W') {
                    gps->longitude = -gps->longitude;
                }
                break;
            
            case 7:  // Fix quality
                gps->is_valid = (atoi(token) > 0);
                break;
            
            case 8:  // Number of satellites
                gps->satellites = atoi(token);
                break;
            
            case 9:  // HDOP
                gps->hdop = atof(token);
                break;
        }
        
        token = strtok(NULL, ",");
    }
}

/**
 * GPS NMEA RMC mesajından hız al
 */
void parse_nmea_rmc(char *nmea_sentence, GPS_Data_t *gps) {
    // Örnek RMC: $GPRMC,123519,A,4807.038,N,01131.000,E,022.4,084.4,230394,003.1,W*6A
    
    char *token;
    int field = 0;
    
    token = strtok(nmea_sentence, ",");
    
    while (token != NULL) {
        field++;
        
        if (field == 8) {  // Speed over ground (knots)
            float speed_knots = atof(token);
            gps->speed_kmh = speed_knots * 1.852f;  // Knots to km/h
        }
        
        token = strtok(NULL, ",");
    }
}

/**
 * GPS verisini paketleyip PC'ye gönder
 */
void send_gps_packet(GPS_Data_t *gps) {
    uint8_t packet[30];
    uint16_t index = 0;
    
    // Start byte
    packet[index++] = START_BYTE;
    
    // Data type
    packet[index++] = GPS_DATA_TYPE;
    
    // Payload (26 bytes)
    // Latitude (4 bytes)
    memcpy(&packet[index], &gps->latitude, 4);
    index += 4;
    
    // Longitude (4 bytes)
    memcpy(&packet[index], &gps->longitude, 4);
    index += 4;
    
    // Speed (4 bytes)
    memcpy(&packet[index], &gps->speed_kmh, 4);
    index += 4;
    
    // HDOP (4 bytes)
    memcpy(&packet[index], &gps->hdop, 4);
    index += 4;
    
    // Satellites (1 byte)
    packet[index++] = gps->satellites;
    
    // Valid (1 byte)
    packet[index++] = gps->is_valid ? 1 : 0;
    
    // Timestamp (8 bytes) - HAL_GetTick() / 1000.0
    double timestamp = HAL_GetTick() / 1000.0;
    memcpy(&packet[index], &timestamp, 8);
    index += 8;
    
    // Checksum (1 byte)
    uint8_t checksum = calculate_checksum(&packet[1], index - 1);
    packet[index++] = checksum;
    
    // End byte
    packet[index++] = END_BYTE;
    
    // Gönder
    HAL_UART_Transmit(&huart2, packet, index, 100);
}

/**
 * UART callback - GPS modülünden veri geldiğinde
 */
void HAL_UART_RxCpltCallback(UART_HandleTypeDef *huart) {
    if (huart->Instance == USART1) {  // GPS UART
        uint8_t received_byte = gps_buffer[gps_index];
        
        // NMEA sentence buffer'a ekle
        static char nmea_buffer[256];
        static uint8_t nmea_index = 0;
        
        if (received_byte == '$') {
            // Yeni NMEA cümlesi başlıyor
            nmea_index = 0;
            nmea_buffer[nmea_index++] = received_byte;
        }
        else if (received_byte == '\n') {
            // NMEA cümlesi tamamlandı
            nmea_buffer[nmea_index] = '\0';
            
            // Parse et
            if (strstr(nmea_buffer, "$GPGGA") || strstr(nmea_buffer, "$GNGGA")) {
                parse_nmea_gga(nmea_buffer, &gps_data);
            }
            else if (strstr(nmea_buffer, "$GPRMC") || strstr(nmea_buffer, "$GNRMC")) {
                parse_nmea_rmc(nmea_buffer, &gps_data);
            }
            
            nmea_index = 0;
        }
        else if (nmea_index < 255) {
            nmea_buffer[nmea_index++] = received_byte;
        }
        
        // Yeni byte almaya devam et
        HAL_UART_Receive_IT(&huart1, &gps_buffer[gps_index], 1);
    }
}

/**
 * Ana döngüde çağrılacak fonksiyon
 */
void GPS_Task(void) {
    static uint32_t last_send_time = 0;
    uint32_t current_time = HAL_GetTick();
    
    // Her 100ms'de bir veri gönder (10 Hz)
    if (current_time - last_send_time >= 100) {
        send_gps_packet(&gps_data);
        last_send_time = current_time;
    }
}

/**
 * Başlatma fonksiyonu
 */
void GPS_Init(void) {
    // GPS verisini sıfırla
    memset(&gps_data, 0, sizeof(GPS_Data_t));
    
    // UART interrupt'ı başlat
    HAL_UART_Receive_IT(&huart1, &gps_buffer[0], 1);
    
    HAL_Delay(100);
}

// ============================================================================
// MAIN.C İÇİNDE KULLANIM ÖRNEĞİ
// ============================================================================

/*
int main(void)
{
    // HAL Init
    HAL_Init();
    SystemClock_Config();
    
    // Peripheral init
    MX_GPIO_Init();
    MX_USART1_UART_Init();  // GPS modülü
    MX_USART2_UART_Init();  // PC haberleşmesi
    
    // GPS'i başlat
    GPS_Init();
    
    while (1)
    {
        // GPS task'ı çalıştır
        GPS_Task();
        
        // Diğer görevler...
        HAL_Delay(10);
    }
}
*/

// ============================================================================
// UART KONFIGÜRASYON ÖRNEĞİ (STM32CubeMX)
// ============================================================================

/*
USART1 (GPS Modülü):
- Baud Rate: 9600 (GPS modülüne göre)
- Word Length: 8 Bits
- Stop Bits: 1
- Parity: None
- Mode: Asynchronous
- Hardware Flow Control: None

USART2 (PC Haberleşmesi):
- Baud Rate: 115200
- Word Length: 8 Bits
- Stop Bits: 1
- Parity: None
- Mode: Asynchronous
- Hardware Flow Control: None
*/

// ============================================================================
// PİN BAĞLANTILARI
// ============================================================================

/*
GPS Modülü (NEO-6M/7M/8N):
- VCC  -> 3.3V veya 5V
- GND  -> GND
- TX   -> PA10 (USART1_RX)
- RX   -> PA9  (USART1_TX)

PC Haberleşmesi:
- TX   -> PA2  (USART2_TX)
- RX   -> PA3  (USART2_RX)

USB-Serial dönüştürücü üzerinden PC'ye bağlan
*/
