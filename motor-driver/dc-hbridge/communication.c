#include "communication.h"
#include <string.h>
#include <stdio.h>

/* ============================================
   GLOBAL DEĞİŞKENLER
   ============================================ */
static UART_HandleTypeDef *g_huart = NULL;
static uint8_t rx_buffer[RX_BUFFER_SIZE] = {0};
static uint8_t rx_index = 0;
static uint32_t last_command_time = 0;

/* ============================================
   BAŞLATMA
   ============================================ */
void COMM_Init(UART_HandleTypeDef *huart) {
    g_huart = huart;
    rx_index = 0;
    last_command_time = HAL_GetTick();
    
    // Interrupt ile UART başlat
    HAL_UART_Receive_IT(huart, rx_buffer, 1);
}

/* ============================================
   UART INTERRUPT CALLBACK
   Her bayt geldiğinde çağrılır
   ============================================ */
void HAL_UART_RxCpltCallback(UART_HandleTypeDef *huart) {
    if (huart->Instance == USART1) {
        // Son alınan bayt
        uint8_t byte = rx_buffer[rx_index];
        
        // Paket sonu kontrol (*'ye kadar oku)
        if (byte == '*') {
            // Komutu işle
            Command cmd = COMM_ParseData(rx_buffer, rx_index);
            COMM_HandleCommand(cmd);
            
            // Buffer'ı sıfırla
            rx_index = 0;
            last_command_time = HAL_GetTick();
            Motor_Watchdog_Kick();
        } 
        else if (byte == '$') {
            // Yeni paket başlangıcı
            rx_index = 0;
            rx_buffer[rx_index++] = byte;
        }
        else if (rx_index < RX_BUFFER_SIZE - 1) {
            // Buffer'ı doldur
            rx_buffer[rx_index++] = byte;
        }
        
        // Sonraki bayt için dinle
        HAL_UART_Receive_IT(huart, &rx_buffer[rx_index], 1);
    }
}

/* ============================================
   KOMUT AYRIŞTIRICISI (Parser)
   ============================================ */
Command COMM_ParseData(uint8_t *data, uint16_t len) {
    Command cmd = {
        .type = CMD_UNKNOWN,
        .speed = 0,
        .direction = MOTOR_BRAKE,
        .valid = 0
    };
    
    if (len < 2 || data[0] != '$') {
        return cmd;
    }
    
    // Komut tipini belirle
    if (strncmp((char*)&data[1], "SPEED", 5) == 0) {
        cmd.type = CMD_SPEED;
        
        // Virgülden sonraki sayıyı oku
        // Örnek: $SPEED,750*
        int speed = 0;
        if (sscanf((char*)data, "$SPEED,%d*", &speed) == 1) {
            if (speed >= 0 && speed <= 1000) {
                cmd.speed = speed;
                cmd.valid = 1;
            }
        }
    }
    else if (strncmp((char*)&data[1], "DIR", 3) == 0) {
        cmd.type = CMD_DIRECTION;
        
        // Yönü oku: FWD, REV, BRK
        if (strstr((char*)data, "FWD") != NULL) {
            cmd.direction = MOTOR_FORWARD;
            cmd.valid = 1;
        }
        else if (strstr((char*)data, "REV") != NULL) {
            cmd.direction = MOTOR_REVERSE;
            cmd.valid = 1;
        }
        else if (strstr((char*)data, "BRK") != NULL) {
            cmd.direction = MOTOR_BRAKE;
            cmd.valid = 1;
        }
    }
    else if (strncmp((char*)&data[1], "STATUS", 6) == 0) {
        cmd.type = CMD_STATUS;
        cmd.valid = 1;
    }
    else if (strncmp((char*)&data[1], "ESTOP", 5) == 0) {
        cmd.type = CMD_EMERGENCY;
        cmd.valid = 1;
    }
    
    return cmd;
}

/* ============================================
   KOMUT İŞLETİCİ
   ============================================ */
void COMM_HandleCommand(Command cmd) {
    if (!cmd.valid) {
        COMM_SendError("INVALID_COMMAND");
        return;
    }
    
    switch (cmd.type) {
        case CMD_SPEED:
            Motor_SetSpeed(cmd.speed);
            break;
            
        case CMD_DIRECTION:
            Motor_SetDirection(cmd.direction);
            break;
            
        case CMD_STATUS:
            COMM_SendStatus();
            break;
            
        case CMD_EMERGENCY:
            Motor_EmergencyStop();
            COMM_SendError("EMERGENCY_STOP_ACTIVATED");
            break;
            
        default:
            COMM_SendError("UNKNOWN_COMMAND");
            break;
    }
}

/* ============================================
   DURUM GÖNDER
   ============================================ */
void COMM_SendStatus(void) {
    Motor_State state = Motor_GetState();
    
    char buffer[TX_BUFFER_SIZE];
    snprintf(buffer, TX_BUFFER_SIZE,
             "$STATUS,PWM:%d,DIR:%d,RUN:%d,FAULT:%d*\r\n",
             state.pwm_value,
             state.direction,
             state.is_running,
             state.is_fault);
    
    if (g_huart != NULL) {
        HAL_UART_Transmit(g_huart, (uint8_t*)buffer, strlen(buffer), 100);
    }
}

/* ============================================
   HATA GÖNDER
   ============================================ */
void COMM_SendError(const char *error_msg) {
    char buffer[TX_BUFFER_SIZE];
    snprintf(buffer, TX_BUFFER_SIZE, "$ERROR,%s*\r\n", error_msg);
    
    if (g_huart != NULL) {
        HAL_UART_Transmit(g_huart, (uint8_t*)buffer, strlen(buffer), 100);
    }
}

/* ============================================
   HABERLEŞME İŞLEMİ
   Main loop'da periyodik olarak çağrılır
   ============================================ */
void COMM_Process(void) {
    // Watchdog kontrolü
    Motor_Watchdog_Check();
    
    // Son komuttan 500ms geçmişse acil stop
    if ((HAL_GetTick() - last_command_time) > COMMAND_TIMEOUT) {
        if (Motor_GetState().is_running) {
            Motor_EmergencyStop();
            COMM_SendError("COMMAND_TIMEOUT");
        }
    }
}
