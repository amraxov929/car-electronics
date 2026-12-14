# Car Electronics

Embedded software and tools written for a student vehicle project: an IMU calibration sketch, a GPS lap timer and two STM32 motor driver versions. The parts are independent of each other and are at different stages (see [Status](#status)).

Code comments, serial messages and the Python UI are in Turkish.

```
esp32-imu-calibration/   ESP32 sketch: MPU9250/6500 gyro check and Z-axis calibration
gps-lap-timer/
  stm32/                 STM32F4: reads NMEA from a GPS module, sends binary packets over UART
  python/                PC side: packet reader, lap detection, pygame track display, demos
  docs/                  User guides (Turkish)
motor-driver/
  dc-hbridge/            STM32F103: DC motor via H-bridge (PWM + direction pins), UART commands
  bldc-6step/            STM32F103: Hall-sensored 6-step BLDC drive with TIM1 complementary PWM (incomplete)
```

## ESP32 IMU calibration

`esp32-imu-calibration.ino` (Arduino IDE, ESP32 board package) for an ESP32-CAM with an MPU9250-family sensor on I2C (SDA = GPIO14, SCL = GPIO15):

1. Scans the I2C bus and checks the sensor's `WHO_AM_I` register.
2. Wakes the sensor and sets the gyro range to ±250 °/s.
3. Averages 1000 samples with the board at rest to get the Z-axis gyro offset.
4. Prints raw X/Y and offset-corrected Z gyro values every 100 ms.

## GPS lap timer

```
GPS module --NMEA/UART--> STM32 --binary packets/UART--> PC (Python)
```

**STM32** (`stm32/stm32_gps_code.c`): parses `GGA` (position, fix, satellites, HDOP) and `RMC` (speed) sentences and sends a 30-byte packet every 100 ms:

```
0xAA | type 0x01 | lat f32 | lon f32 | speed km/h f32 | hdop f32 | sats u8 | valid u8 | timestamp f64 | XOR checksum | 0x55
```

**Python** (`python/`):

| File | Purpose |
|---|---|
| `stm32_communication.py` | Reads and validates the packets above (`pyserial`) |
| `lap_counter.py` | `LapCounter`: finish-line crossing by segment intersection, crossing direction check, GPS quality filter (valid flag, HDOP), minimum speed, cooldown against double counts, best/average lap, distance (haversine) |
| `integrated_system.py` | pygame app connected to the STM32: set the finish line at the current position, learning and racing modes, track trail |
| `modular_gps_tracker.py` | pygame track display with a built-in simulation mode |
| `gps_integration.py` | Reads NMEA directly from a USB GPS module (`pynmea2`) and feeds `LapCounter` |
| `simple_demo.py` | Console demo of `LapCounter` with simulated points |

```bash
cd gps-lap-timer/python
pip install -r requirements.txt
python simple_demo.py              # no hardware needed
python modular_gps_tracker.py      # simulation mode, no hardware needed
python integrated_system.py        # needs the STM32 on a serial port
```

## Motor driver

### `dc-hbridge/` (complete)

DC motor control for an STM32F103 with an H-bridge driver (L298N / BTS7960 class):

- `motor_driver.c/.h`: PWM speed 0–1000 on TIM1 CH1, forward / reverse / brake with two direction pins, emergency stop, watchdog that stops the motor when commands stop arriving (500 ms), emergency stop button input.
- `communication.c/.h`: UART text commands such as `$SPEED,300*`, `$DIR,FWD*`, `$STATUS*`, `$ESTOP*`.
- `main_integration_guide.c`: how to call the modules from a CubeMX-generated `main.c`.
- `docs/`: architecture, CubeMX setup, project plan and test plan (Turkish).

### `bldc-6step/` (incomplete, do not run on hardware)

A later version that drives a three-phase BLDC motor from Hall sensors using TIM1 complementary outputs (configured at register level, 18 kHz, ~1 µs dead time) with soft start. Only `main.c` and `motor_driver.c` are here; `motor_driver.h`, `hall_sensor.c/.h` and the CAN-enabled `communication` module are missing, so it does not build as is.

## Status

These are working drafts. Known issues, found in review and not fixed yet:

**BLDC driver**
- With complementary PWM, a channel with `CCR = 0` turns its **low-side** switch fully on and `CCR = ARR` turns its **high-side** switch fully on. `Motor_SetPhase` sets the "low" phase to `CCR = ARR` and the floating phase to `CCR = 0`, so (with active-high gate driver inputs) the motor sees full bus voltage between those two phases regardless of the speed setting, even at speed 0. The low phase should be `CCR = 0` and the floating phase should have its outputs disabled in `CCER`.
- In `main.c` the watchdog is kicked every loop and never checked, and the emergency stop button and command processing are commented out, so there is no way to stop the motor from software.
- Hall steps are polled in the main loop (~2 ms); at higher speeds commutation should run in the Hall interrupt.

**GPS lap timer**
- `stm32_gps_code.c` uses `atof` without including `<stdlib.h>`; without a prototype the result is read as an `int` and coordinates come out wrong.
- `strtok` skips empty NMEA fields (common without a fix), which shifts the field numbers; NMEA checksums are not verified.
- NMEA is parsed inside the UART interrupt and `gps_data` is read by the main loop without protection, so a packet can mix old and new values.
- Packets go out at 10 Hz while a typical GPS updates at 1 Hz, so `LapCounter` sees repeated positions; its own speed estimate then alternates between 0 and too high (`integrated_system.py` uses the GPS speed and is not affected).
- Lap times are taken at the first GPS point after the line (±1 s at 1 Hz); interpolating the crossing time would be more accurate.
- The simulation inside `lap_counter.py` counts 0 laps because its sample path runs along the finish line instead of across it. `simple_demo.py` is a working demo.

**DC driver**
- `motor_driver.h` declares `static` functions, and both `communication.c` and `stm32_gps_code.c` define `HAL_UART_RxCpltCallback`, so they cannot be linked into the same firmware without merging the callbacks.

## License

MIT
