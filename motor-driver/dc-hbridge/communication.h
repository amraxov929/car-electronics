#ifndef COMMUNICATION_H
#define COMMUNICATION_H

#include "stm32f1xx_hal.h"
#include "motor_driver.h"

/* ============================================
   HABERLEŞME SABITLERI
   ============================================ */
#define RX_BUFFER_SIZE  64
#define TX_BUFFER_SIZE  32
#define COMMAND_TIMEOUT 500  // ms

/* ============================================
   KOMUT YAPISI
   
   Örnek paketler:
   $SPEED,500*       → Hızı 500 (%50) yap
   $DIR,FWD*         → İleri git
   $DIR,REV*         → Geri git
   $DIR,BRK*         → Fren yap
   $STATUS*          → Durum sor
   $ESTOP*           → Acil stop
   
   ============================================ */

typedef enum {
    CMD_SPEED,
    CMD_DIRECTION,
    CMD_STATUS,
    CMD_EMERGENCY,
    CMD_UNKNOWN
} CommandType;

typedef struct {
    CommandType type;
    uint16_t speed;
    Motor_Direction direction;
    uint8_t valid;
} Command;

/* ============================================
   FONKSIYON PROTOTIPLER
   ============================================ */

void COMM_Init(UART_HandleTypeDef *huart);
void COMM_Process(void);
Command COMM_ParseData(uint8_t *data, uint16_t len);
void COMM_SendStatus(void);
void COMM_SendError(const char *error_msg);
void COMM_HandleCommand(Command cmd);

#endif // COMMUNICATION_H
