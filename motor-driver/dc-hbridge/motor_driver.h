#ifndef MOTOR_DRIVER_H
#define MOTOR_DRIVER_H

#include "stm32f1xx_hal.h"

/* ============================================
   PIN TANIMLARI
   ============================================ */
#define MOTOR_PWM_PORT       GPIOA
#define MOTOR_PWM_PIN        GPIO_PIN_8    // TIM1_CH1

#define MOTOR_DIR1_PORT      GPIOA
#define MOTOR_DIR1_PIN       GPIO_PIN_0    // IN1 (Forward)

#define MOTOR_DIR2_PORT      GPIOA
#define MOTOR_DIR2_PIN       GPIO_PIN_1    // IN2 (Reverse)

#define EMERGENCY_STOP_PORT  GPIOA
#define EMERGENCY_STOP_PIN   GPIO_PIN_2

#define STATUS_LED_PORT      GPIOA
#define STATUS_LED_PIN       GPIO_PIN_3

/* ============================================
   MOTOR HIZI SEVIYELERI (0-1000 = %0-100)
   ============================================ */
#define SPEED_MIN            0
#define SPEED_MAX            1000
#define SPEED_STOP           0

/* ============================================
   MOTOR YÖNÜ
   ============================================ */
typedef enum {
    MOTOR_FORWARD = 0,
    MOTOR_REVERSE = 1,
    MOTOR_BRAKE   = 2
} Motor_Direction;

/* ============================================
   MOTOR DURUMU
   ============================================ */
typedef struct {
    uint16_t pwm_value;           // 0-1000 (Duty Cycle)
    Motor_Direction direction;     // Yön
    uint8_t is_running;            // 1 = Çalışıyor, 0 = Durmuş
    uint8_t is_fault;              // Hata bayrağı
    uint16_t current_ma;           // Akım (mA) - İsteğe bağlı
    uint16_t temperature_celsius;  // Sıcaklık - İsteğe bağlı
} Motor_State;

/* ============================================
   FONKSIYON PROTOTIPLER
   ============================================ */

// Başlatma ve Başlangıç
void Motor_Init(TIM_HandleTypeDef *htim);

// Hız Kontrolü
void Motor_SetSpeed(uint16_t speed);  // 0-1000

// Yön Kontrolü
void Motor_SetDirection(Motor_Direction dir);

// Acil Stop
void Motor_EmergencyStop(void);

// Motor Durumu
Motor_State Motor_GetState(void);

// PWM Güncelleme (İç fonksiyon)
static void Motor_UpdatePWM(void);

// Yön Güncelleme (İç fonksiyon)
static void Motor_UpdateDirection(void);

// Watchdog (Sinyal Kaybı Koruması)
void Motor_Watchdog_Kick(void);
void Motor_Watchdog_Check(void);

// Hata Durumu
uint8_t Motor_IsFault(void);
void Motor_ClearFault(void);

#endif // MOTOR_DRIVER_H
