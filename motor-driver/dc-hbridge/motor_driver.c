#include "motor_driver.h"

/* ============================================
   GLOBAL DEĞİŞKENLER
   ============================================ */
static Motor_State motor_state = {
    .pwm_value = 0,
    .direction = MOTOR_BRAKE,
    .is_running = 0,
    .is_fault = 0,
    .current_ma = 0,
    .temperature_celsius = 25
};

static TIM_HandleTypeDef *g_htim = NULL;
static uint32_t watchdog_timeout = 0;
static const uint32_t WATCHDOG_TIMEOUT_MS = 500; // 500ms

/* ============================================
   BAŞLATMA FONKSIYONU
   ============================================ */
void Motor_Init(TIM_HandleTypeDef *htim) {
    g_htim = htim;
    
    // PWM başlat (TIM1, Channel 1)
    HAL_TIM_PWM_Start(htim, TIM_CHANNEL_1);
    
    // Başlangıçta motoru durdur
    Motor_SetSpeed(SPEED_STOP);
    Motor_SetDirection(MOTOR_BRAKE);
    
    // Watchdog zamanını sıfırla
    watchdog_timeout = HAL_GetTick();
    
    // Status LED'i yak (başarılı başlama)
    HAL_GPIO_WritePin(STATUS_LED_PORT, STATUS_LED_PIN, GPIO_PIN_SET);
}

/* ============================================
   HIZ KONTROLÜ (PWM)
   ============================================ */
void Motor_SetSpeed(uint16_t speed) {
    // Limitler kontrol et
    if (speed > SPEED_MAX) {
        speed = SPEED_MAX;
    }
    
    // Motor durmuşsa ve yeni hız 0 değilse, duruş kontrol et
    if (speed > 0 && motor_state.is_fault) {
        // Hata durumunda motoru çalıştırma
        speed = 0;
    }
    
    motor_state.pwm_value = speed;
    Motor_UpdatePWM();
    
    // Koşu durumunu güncelle
    motor_state.is_running = (speed > 0) ? 1 : 0;
}

/* ============================================
   MOTORUN PWM DEĞERINI UYGULA
   ============================================ */
static void Motor_UpdatePWM(void) {
    if (g_htim == NULL) return;
    
    // ARR (Auto-Reload) = 1125 için:
    // CCR1 = (pwm_value * 1125) / 1000
    uint32_t ccr_value = (motor_state.pwm_value * 1125) / 1000;
    
    // Kenar durumlar
    if (ccr_value > 1125) ccr_value = 1125;
    if (ccr_value < 0)    ccr_value = 0;
    
    __HAL_TIM_SET_COMPARE(g_htim, TIM_CHANNEL_1, ccr_value);
}

/* ============================================
   YÖN KONTROLÜ (FORWARD / REVERSE / BRAKE)
   ============================================ */
void Motor_SetDirection(Motor_Direction dir) {
    motor_state.direction = dir;
    Motor_UpdateDirection();
}

/* ============================================
   YÖN DEĞİŞTİRMESİ İŞLEM
   ============================================ */
static void Motor_UpdateDirection(void) {
    switch (motor_state.direction) {
        case MOTOR_FORWARD:
            // IN1 = 1, IN2 = 0
            HAL_GPIO_WritePin(MOTOR_DIR1_PORT, MOTOR_DIR1_PIN, GPIO_PIN_SET);
            HAL_GPIO_WritePin(MOTOR_DIR2_PORT, MOTOR_DIR2_PIN, GPIO_PIN_RESET);
            break;
            
        case MOTOR_REVERSE:
            // IN1 = 0, IN2 = 1
            HAL_GPIO_WritePin(MOTOR_DIR1_PORT, MOTOR_DIR1_PIN, GPIO_PIN_RESET);
            HAL_GPIO_WritePin(MOTOR_DIR2_PORT, MOTOR_DIR2_PIN, GPIO_PIN_SET);
            break;
            
        case MOTOR_BRAKE:
            // IN1 = IN2 = 1 (Her iki pin aktif)
            HAL_GPIO_WritePin(MOTOR_DIR1_PORT, MOTOR_DIR1_PIN, GPIO_PIN_SET);
            HAL_GPIO_WritePin(MOTOR_DIR2_PORT, MOTOR_DIR2_PIN, GPIO_PIN_SET);
            break;
            
        default:
            Motor_SetDirection(MOTOR_BRAKE);
            break;
    }
}

/* ============================================
   ACİL STOP (EMERGENCY STOP)
   ============================================ */
void Motor_EmergencyStop(void) {
    // PWM'i sıfırla
    Motor_SetSpeed(SPEED_STOP);
    
    // Yön kontrolünü frene al
    Motor_SetDirection(MOTOR_BRAKE);
    
    // Hata bayrağını kaldır
    motor_state.is_fault = 1;
    
    // Status LED'i söndür (Hata göstergesi)
    HAL_GPIO_WritePin(STATUS_LED_PORT, STATUS_LED_PIN, GPIO_PIN_RESET);
}

/* ============================================
   MOTOR DURUMU SORGUSU
   ============================================ */
Motor_State Motor_GetState(void) {
    return motor_state;
}

/* ============================================
   WATCHDOG MEKANIZMASI
   Sinyal kaybından koruma
   ============================================ */
void Motor_Watchdog_Kick(void) {
    // Her veri paketinde çağrılır
    watchdog_timeout = HAL_GetTick();
}

void Motor_Watchdog_Check(void) {
    uint32_t current_time = HAL_GetTick();
    
    // Timeout geçtiyse acil stop
    if ((current_time - watchdog_timeout) > WATCHDOG_TIMEOUT_MS) {
        Motor_EmergencyStop();
    }
}

/* ============================================
   HATA KONTROLÜ
   ============================================ */
uint8_t Motor_IsFault(void) {
    return motor_state.is_fault;
}

void Motor_ClearFault(void) {
    motor_state.is_fault = 0;
    // Status LED'i yak (Normal durum)
    HAL_GPIO_WritePin(STATUS_LED_PORT, STATUS_LED_PIN, GPIO_PIN_SET);
}

/* ============================================
   ACIL STOP BUTTONUNUN KONTROL İŞLEMİ
   Main loop'da periyodik olarak çağrılır
   ============================================ */
void Motor_CheckEmergencyButton(void) {
    // Acil stop pinine basılmış mı kontrol et
    if (HAL_GPIO_ReadPin(EMERGENCY_STOP_PORT, EMERGENCY_STOP_PIN) == GPIO_PIN_RESET) {
        Motor_EmergencyStop();
    }
}
