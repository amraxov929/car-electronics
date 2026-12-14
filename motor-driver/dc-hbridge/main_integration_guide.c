/* ============================================
   STM32CubeMX'ten üretilen main.c dosyasına
   aşağıdaki kodları ekle
   
   1. include bölümüne ekle:
   #include "motor_driver.h"
   #include "communication.h"
   
   2. main() fonksiyonunun içine ekle:
   
   ============================================ */

// Örnek main() fonksiyonu:

int main(void) {
    HAL_Init();
    SystemClock_Config();
    MX_GPIO_Init();
    MX_USART1_UART_Init();
    MX_TIM1_Init();
    
    /* ============================================
       BAŞLATMA
       ============================================ */
    
    // Motor sürücüsü başlat
    Motor_Init(&htim1);
    
    // Haberleşme başlat
    COMM_Init(&huart1);
    
    // Basit test - motoru yavaş başlat
    HAL_Delay(500);
    Motor_SetDirection(MOTOR_FORWARD);
    Motor_SetSpeed(300);  // %30 hız
    
    /* ============================================
       MAIN LOOP
       ============================================ */
    
    while (1) {
        // Haberleşme işlemlerini yap (Watchdog vb.)
        COMM_Process();
        
        // Acil stop butonunu kontrol et
        Motor_CheckEmergencyButton();
        
        // LED göstergesini güncelle
        if (Motor_IsFault()) {
            // Hata LED'i yanıp sönsün
            static uint32_t last_blink = 0;
            if (HAL_GetTick() - last_blink > 200) {
                HAL_GPIO_TogglePin(STATUS_LED_PORT, STATUS_LED_PIN);
                last_blink = HAL_GetTick();
            }
        } else {
            // Normal durum LED'i sabit yak
            HAL_GPIO_WritePin(STATUS_LED_PORT, STATUS_LED_PIN, GPIO_PIN_SET);
        }
        
        // Kısaca bekleme (CPU'yu rahatlandır)
        HAL_Delay(10);
    }
}

/* ============================================
   STM32CubeMX OTOMATIK ÜRETIM BÖLÜMÜ
   (Değiştirme!)
   ============================================ */

void SystemClock_Config(void) {
    // STM32CubeMX tarafından otomatik üretilir
}

void MX_GPIO_Init(void) {
    // STM32CubeMX tarafından otomatik üretilir
}

void MX_USART1_UART_Init(void) {
    // STM32CubeMX tarafından otomatik üretilir
}

void MX_TIM1_Init(void) {
    // STM32CubeMX tarafından otomatik üretilir
    // ÖNEMLI: PWM Frequency = 16 kHz, Prescaler = 4, ARR = 1125
}
