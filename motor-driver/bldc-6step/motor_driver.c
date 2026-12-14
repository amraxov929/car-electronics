#include "motor_driver.h"
#include <string.h>

/* ============================================
   GLOBAL DEĞİŞKENLER
   ============================================ */
static Motor_State motor_state = {
    .current_speed      = 0,
    .target_speed       = 0,
    .direction          = MOTOR_BRAKE,
    .is_running         = 0,
    .is_fault           = 0,
    .commutation_step   = 0,
    .rpm                = 0,
    .current_ma         = 0
};

static TIM_HandleTypeDef *g_htim        = NULL;
static uint32_t           watchdog_timeout = 0;

static const uint32_t WATCHDOG_TIMEOUT_MS = 500; /* 500ms */

/* ============================================
   BAŞLATMA
   CubeMX'in TIM1 yapılandırması eksik olabilir
   (sadece CHxN aktif, CHx yok). Bu yüzden TIM1'i
   doğrudan register seviyesinde kendimiz ayarlıyoruz.
   ============================================ */
void Motor_Init(TIM_HandleTypeDef *htim) {
    g_htim = htim;

    /* ---- GPIO: PA8/9/10 ve PB13/14/15 → AF Push-Pull ---- */
    /* CubeMX sadece CHxN pinlerini AF yapmış olabilir.
       High Side pinlerini (PA8-10) burada zorla AF_PP yapıyoruz. */
    {
        GPIO_InitTypeDef gpio = {0};

        /* PA8, PA9, PA10 → TIM1_CH1/CH2/CH3 (High Side) */
        gpio.Pin   = GPIO_PIN_8 | GPIO_PIN_9 | GPIO_PIN_10;
        gpio.Mode  = GPIO_MODE_AF_PP;
        gpio.Speed = GPIO_SPEED_FREQ_HIGH;
        HAL_GPIO_Init(GPIOA, &gpio);

        /* PB13, PB14, PB15 → TIM1_CH1N/CH2N/CH3N (Low Side) */
        gpio.Pin   = GPIO_PIN_13 | GPIO_PIN_14 | GPIO_PIN_15;
        gpio.Mode  = GPIO_MODE_AF_PP;
        gpio.Speed = GPIO_SPEED_FREQ_HIGH;
        HAL_GPIO_Init(GPIOB, &gpio);
    }

    /* ---- TIM1 Register Yapılandırması ---- */
    {
        /* Timer Base: PSC=3, ARR=999 → 72MHz/4/1000 = 18kHz */
        htim->Instance->PSC  = 3;
        htim->Instance->ARR  = 999;
        htim->Instance->CR1  = TIM_COUNTERMODE_UP | TIM_CLOCKDIVISION_DIV1;
        htim->Instance->RCR  = 0;

        /* Output Compare: CH1, CH2, CH3 → PWM Mode 1 + Preload */
        htim->Instance->CCMR1 = (TIM_OCMODE_PWM1)       | TIM_CCMR1_OC1PE |
                                 (TIM_OCMODE_PWM1 << 8)  | TIM_CCMR1_OC2PE;
        htim->Instance->CCMR2 = (TIM_OCMODE_PWM1)       | TIM_CCMR2_OC3PE;

        /* CCER: Tüm 6 çıkışı aç (CH1/2/3 + CH1N/2N/3N) */
        htim->Instance->CCER = TIM_CCER_CC1E  | TIM_CCER_CC1NE |
                                TIM_CCER_CC2E  | TIM_CCER_CC2NE |
                                TIM_CCER_CC3E  | TIM_CCER_CC3NE;

        /* Başlangıç duty: %20 (kalkış) */
        htim->Instance->CCR1 = 200;
        htim->Instance->CCR2 = 200;
        htim->Instance->CCR3 = 200;

        /* BDTR: Dead Time (72 cycle ≈ 1µs) + MOE */
        htim->Instance->BDTR = TIM_BDTR_MOE | 72;

        /* Timer'ı başlat + preload uygula */
        htim->Instance->CR1 |= TIM_CR1_CEN;
        htim->Instance->EGR  = TIM_EGR_UG;
    }

    /* Watchdog sıfırla */
    watchdog_timeout = HAL_GetTick();

    /* Status LED yak */
    HAL_GPIO_WritePin(STATUS_LED_PORT, STATUS_LED_PIN, GPIO_PIN_SET);
}

/* ============================================
   TÜM PWM KANALLARINI BAŞLAT
   (Fault clear sonrası yeniden başlatma için)
   ============================================ */
void Motor_AllPWM_Start(void) {
    if (g_htim == NULL) return;

    /* CCER: Tüm çıkışları tekrar aç */
    g_htim->Instance->CCER = TIM_CCER_CC1E  | TIM_CCER_CC1NE |
                              TIM_CCER_CC2E  | TIM_CCER_CC2NE |
                              TIM_CCER_CC3E  | TIM_CCER_CC3NE;

    /* MOE tekrar aç */
    g_htim->Instance->BDTR |= TIM_BDTR_MOE;

    /* Timer'ı başlat */
    g_htim->Instance->CR1 |= TIM_CR1_CEN;
}

/* ============================================
   TÜM PWM KANALLARINI KAPAT
   Failsafe ve Emergency Stop için kullanılır.
   ============================================ */
void Motor_AllPWM_Stop(void) {
    if (g_htim == NULL) return;

    /* CCR'leri sıfırla → duty = %0 */
    g_htim->Instance->CCR1 = 0;
    g_htim->Instance->CCR2 = 0;
    g_htim->Instance->CCR3 = 0;

    /* MOE kapat → tüm çıkışlar Hi-Z (güvenli) */
    g_htim->Instance->BDTR &= ~TIM_BDTR_MOE;
}

/* ============================================
   HEDEF HIZ AYARLA (Soft Start ile)
   target_speed'i günceller; Motor_SoftStart_Update()
   current_speed'i adım adım hedefe taşır.
   ============================================ */
void Motor_SetTargetSpeed(uint16_t speed) {
    if (speed > SPEED_MAX) speed = SPEED_MAX;

    /* Hata durumunda hız ayarlanamaz */
    if (motor_state.is_fault) {
        motor_state.target_speed = 0;
        return;
    }

    motor_state.target_speed = speed;
}

/* ============================================
   ANLIK HIZ AYARLA (Soft Start bypass)
   Dikkat: Büyük hız değişimlerinde akım darbesi
   oluşabilir. Sadece test için kullan.
   ============================================ */
void Motor_SetSpeedImmediate(uint16_t speed) {
    if (speed > SPEED_MAX) speed = SPEED_MAX;
    if (motor_state.is_fault) speed = 0;

    motor_state.current_speed = speed;
    motor_state.target_speed  = speed;
    motor_state.is_running    = (speed > 0) ? 1 : 0;

    /* Mevcut komütasyon adımına PWM uygula */
    Motor_SetPhase(motor_state.commutation_step);
}

/* ============================================
   YUMUŞAK KALKIŞ (SOFT START) GÜNCELLEMESİ
   Main loop'da her ~1ms çağrılmalıdır.
   current_speed'i RAMP_STEP adımlarla
   target_speed'e yaklaştırır.
   ============================================ */
void Motor_SoftStart_Update(void) {
    if (motor_state.is_fault) {
        motor_state.current_speed = 0;
        motor_state.target_speed  = 0;
        return;
    }

    /* Hızlanma */
    if (motor_state.current_speed < motor_state.target_speed) {
        uint16_t diff = motor_state.target_speed - motor_state.current_speed;
        if (diff <= SOFT_START_RAMP_STEP) {
            motor_state.current_speed = motor_state.target_speed;
        } else {
            motor_state.current_speed += SOFT_START_RAMP_STEP;
        }
    }
    /* Yavaşlama */
    else if (motor_state.current_speed > motor_state.target_speed) {
        uint16_t diff = motor_state.current_speed - motor_state.target_speed;
        if (diff <= SOFT_START_RAMP_STEP) {
            motor_state.current_speed = motor_state.target_speed;
        } else {
            motor_state.current_speed -= SOFT_START_RAMP_STEP;
        }
    }

    /* Koşu durumunu güncelle */
    motor_state.is_running = (motor_state.current_speed > 0) ? 1 : 0;

    /* Güncel Hall adımına göre PWM uygula */
    uint8_t step = Hall_GetStep();
    if (step >= 1 && step <= 6) {
        motor_state.commutation_step = step;
        Motor_SetPhase(step);
    }

    /* RPM güncelle */
    motor_state.rpm = Hall_GetRPM();
}

/* ============================================
   KOMÜTASYON: HALL ADIMINA GÖRE FAZ ATEŞLEMESİ
   
   Her adımda sadece 2 faz aktif:
     - 1 High Side kanal (CCR = current_speed)
     - 1 Low Side kanal (CCR = ARR, yani tam açık)
   Diğer 4 kanal sıfır duty cycle.
   
   Dead Time donanımsal olarak TIM1 BDTR'de
   uygulandığından yazılımda ek gecikme gerekmez.
   ============================================ */
void Motor_SetPhase(uint8_t step) {
    if (g_htim == NULL) return;
    if (step < 1 || step > 6) return;

    /* Duty cycle hesapla */
    uint32_t ccr = ((uint32_t)motor_state.current_speed * TIM1_ARR_VALUE) / SPEED_MAX;

    /* Önce tüm kanalları sıfırla (güvenlik) */
    __HAL_TIM_SET_COMPARE(g_htim, TIM_CHANNEL_1, 0);
    __HAL_TIM_SET_COMPARE(g_htim, TIM_CHANNEL_2, 0);
    __HAL_TIM_SET_COMPARE(g_htim, TIM_CHANNEL_3, 0);

    /* Komütasyon tablosundan aktif kanalları al */
    Commutation_Step com = Hall_GetCommutation(step);

    /* Yön: REVERSE ise high/low kanalları ters çevir */
    if (motor_state.direction == MOTOR_REVERSE) {
        uint8_t tmp = com.high_ch;
        com.high_ch = com.low_ch;
        com.low_ch  = tmp;
    }

    /* High Side kanalını ayarla */
    switch (com.high_ch) {
        case 1: __HAL_TIM_SET_COMPARE(g_htim, TIM_CHANNEL_1, ccr); break;
        case 2: __HAL_TIM_SET_COMPARE(g_htim, TIM_CHANNEL_2, ccr); break;
        case 3: __HAL_TIM_SET_COMPARE(g_htim, TIM_CHANNEL_3, ccr); break;
        default: break;
    }

    /* Low Side (Complementary) zaten TIM1 tarafından
       otomatik üretilir. CCR = 0 olan kanalların
       complementary çıkışı da 0 olur.
       Low side kanalı tam açık bırakmak için
       ilgili kanalın CCR'sini ARR'ye eşitle. */
    switch (com.low_ch) {
        case 1: __HAL_TIM_SET_COMPARE(g_htim, TIM_CHANNEL_1, TIM1_ARR_VALUE); break;
        case 2: __HAL_TIM_SET_COMPARE(g_htim, TIM_CHANNEL_2, TIM1_ARR_VALUE); break;
        case 3: __HAL_TIM_SET_COMPARE(g_htim, TIM_CHANNEL_3, TIM1_ARR_VALUE); break;
        default: break;
    }
}

/* ============================================
   YÖN KONTROLÜ
   ============================================ */
void Motor_SetDirection(Motor_Direction dir) {
    motor_state.direction = dir;

    if (dir == MOTOR_BRAKE || dir == MOTOR_COAST) {
        Motor_SetTargetSpeed(SPEED_STOP);
    }
}

/* ============================================
   ACİL STOP (EMERGENCY STOP)
   Tüm 6 PWM kanalını anında kapatır.
   HAL_TIM_PWM_Stop() çağrısı ile donanım
   seviyesinde güvenli kapatma yapılır.
   ============================================ */
void Motor_EmergencyStop(void) {
    /* Hedef ve anlık hızı sıfırla */
    motor_state.target_speed  = 0;
    motor_state.current_speed = 0;
    motor_state.is_running    = 0;
    motor_state.is_fault      = 1;
    motor_state.direction     = MOTOR_BRAKE;

    /* TÜM 6 PWM KANALINI KAPAT */
    Motor_AllPWM_Stop();

    /* Status LED söndür (hata göstergesi) */
    HAL_GPIO_WritePin(STATUS_LED_PORT, STATUS_LED_PIN, GPIO_PIN_RESET);
}

/* ============================================
   MOTOR DURUMU SORGULAMA
   ============================================ */
Motor_State Motor_GetState(void) {
    return motor_state;
}

uint8_t Motor_IsFault(void) {
    return motor_state.is_fault;
}

void Motor_ClearFault(void) {
    motor_state.is_fault = 0;

    /* PWM kanallarını yeniden başlat */
    Motor_AllPWM_Start();

    /* Status LED yak */
    HAL_GPIO_WritePin(STATUS_LED_PORT, STATUS_LED_PIN, GPIO_PIN_SET);
}

/* ============================================
   WATCHDOG MEKANİZMASI
   Her gelen CAN/UART paketinde Kick çağrılır.
   Check, main loop'da periyodik çağrılır.
   ============================================ */
void Motor_Watchdog_Kick(void) {
    watchdog_timeout = HAL_GetTick();
}

void Motor_Watchdog_Check(void) {
    uint32_t now = HAL_GetTick();
    if ((now - watchdog_timeout) > WATCHDOG_TIMEOUT_MS) {
        if (motor_state.is_running) {
            Motor_EmergencyStop();
        }
    }
}

/* ============================================
   ACİL STOP BUTONU KONTROLÜ
   Main loop'da periyodik çağrılır.
   ============================================ */
void Motor_CheckEmergencyButton(void) {
    if (HAL_GPIO_ReadPin(EMERGENCY_STOP_PORT, EMERGENCY_STOP_PIN) == GPIO_PIN_RESET) {
        Motor_EmergencyStop();
    }
}
