/*
 * ╔══════════════════════════════════════════════════════════════════╗
 * ║              RAMCOD — Arduino Firmware  v2.0                    ║
 * ║         Myoelectric Control Training System                     ║
 * ╚══════════════════════════════════════════════════════════════════╝
 *
 * Board   : Arduino UNO (ATmega328P, 5 V, 16 MHz)
 * Purpose : ADC acquisition from up to 4 AD8232 EMG sensors,
 *           electrode-contact detection, servo actuation, and
 *           binary streaming to the Python/MATLAB host application.
 *
 * ── UART PROTOCOL (230400 baud, 8N1) ────────────────────────────────
 *
 *   Host → Board:
 *     'C'     Handshake.   Board replies "RAMCOD\r\n"
 *     'A'     Sensor check. Board replies "w,x,y,z\r\n" (1=OK, 0=fail)
 *     '1'–'6' Stream N×10000 samples (N = digit value).
 *             Each sample = 4 × uint16 LSB (S1 S2 S3 S4), 8 bytes total.
 *     'S'     Synthetic sine test stream until any byte received.
 *
 *   Board → Host (during stream, async):
 *     uint8 2–4   → Servo to POSITION_A  (e.g. hand open)
 *     uint8 6–9   → Servo to POSITION_B  (e.g. hand closed)
 *
 * ── HARDWARE CONNECTIONS ────────────────────────────────────────────
 *
 *   Sensor 1  Signal→A0  LO+→D8  LO-→D9
 *   Sensor 2  Signal→A1  LO+→D10 LO-→D11
 *   Sensor 3  Signal→A2  LO+→D12 LO-→D13   (mirrors S1 — 2-sensor builds)
 *   Sensor 4  Signal→A3  LO+→D2  LO-→D4    (mirrors S2 — 2-sensor builds)
 *   Servo PWM → D7
 *   Status LED → D13 (built-in)
 *
 * Author : Alonso Martín Díez · Biomedical Engineering · UEM 2026
 */

#include <Servo.h>

// ── Pin map ───────────────────────────────────────────────────────────
#define S1_SIG  A0
#define S1_LOP   8
#define S1_LON   9

#define S2_SIG  A1
#define S2_LOP  10
#define S2_LON  11

#define S3_SIG  A2
#define S3_LOP  12
#define S3_LON  13

#define S4_SIG  A3
#define S4_LOP   2
#define S4_LON   4

#define SERVO_PIN      7
#define LED_PIN       13

// ── Configuration ─────────────────────────────────────────────────────
#define BAUD_RATE          230400UL
#define SAMPLE_PERIOD_US   1000UL    // 1 ms → ~1 kHz
#define SERVO_POS_A            0     // degrees — activation (e.g. hand open)
#define SERVO_POS_B           90     // degrees — relaxed  (e.g. hand closed)
#define SINE_FREQ_HZ         2.0f   // Test sine wave frequency

// ── Globals ────────────────────────────────────────────────────────────
Servo          g_servo;
unsigned long  g_lastSampleUs = 0;

// ══════════════════════════════════════════════════════════════════════
void setup() {
    Serial.begin(BAUD_RATE);

    pinMode(LED_PIN, OUTPUT);
    digitalWrite(LED_PIN, LOW);

    g_servo.attach(SERVO_PIN);
    g_servo.write(SERVO_POS_B);

    // Activate pull-ups on all LO± pins so disconnected = HIGH = fail
    const uint8_t loPins[] = {
        S1_LOP, S1_LON, S2_LOP, S2_LON,
        S3_LOP, S3_LON, S4_LOP, S4_LON
    };
    for (uint8_t i = 0; i < 8; i++) {
        pinMode(loPins[i], INPUT);
        digitalWrite(loPins[i], HIGH);
    }
}

// ══════════════════════════════════════════════════════════════════════
void loop() {
    if (Serial.available() > 0) {
        char cmd = (char)Serial.read();
        switch (cmd) {
            case 'C': cmdHandshake();    break;
            case 'A': cmdSensorCheck();  break;
            case 'S': cmdSineStream();   break;
            case '1': case '2': case '3':
            case '4': case '5': case '6':
                cmdDataStream(cmd);      break;
            default:                     break;
        }
    }
}

// ══════════════════════════════════════════════════════════════════════
// Command handlers
// ══════════════════════════════════════════════════════════════════════

/* 'C' → "RAMCOD\r\n" */
void cmdHandshake() {
    Serial.println(F("RAMCOD"));
}

/* 'A' → "1,0,1,0\r\n"  — one entry per sensor, 1=electrodes OK */
void cmdSensorCheck() {
    for (uint8_t s = 0; s < 4; s++) {
        bool ok = isSensorOk(s);
        if (s < 3) Serial.print(ok ? F("1,") : F("0,"));
        else       Serial.println(ok ? F("1")  : F("0"));
    }
}

/* '1'–'6' → stream N×10000 samples; accept servo bytes mid-stream */
void cmdDataStream(char cmd) {
    const uint32_t total = (uint32_t)(cmd - '0') * 10000UL;
    uint8_t servoCmd = 0;

    for (uint32_t i = 0; i < total; i++) {
        // Wait for sample period
        unsigned long t;
        do { t = micros(); } while (t - g_lastSampleUs < SAMPLE_PERIOD_US);
        g_lastSampleUs = t;

        // Read ADC — S3/S4 intentionally mirror S1/S2 in 2-sensor hardware
        int16_t v1 = (int16_t)analogRead(S1_SIG);
        int16_t v2 = (int16_t)analogRead(S2_SIG);
        int16_t v3 = (int16_t)analogRead(S3_SIG);
        int16_t v4 = (int16_t)analogRead(S4_SIG);

        // Transmit as uint16 LE (2 bytes each)
        writeInt16(v1); writeInt16(v2);
        writeInt16(v3); writeInt16(v4);

        // Check for incoming servo command
        if (Serial.available() >= 1) servoCmd = (uint8_t)Serial.read();
        applyServo(servoCmd);
    }
}

/* 'S' → synthetic sine until any byte received */
void cmdSineStream() {
    while (Serial.available() == 0) {
        unsigned long t = micros();
        if (t - g_lastSampleUs >= SAMPLE_PERIOD_US) {
            g_lastSampleUs = t;
            float seconds  = t / 1000000.0f;
            float y        = sinf(2.0f * PI * SINE_FREQ_HZ * seconds);
            uint16_t s     = (uint16_t)((y + 1.0f) * 32767.5f);
            writeInt16((int16_t)s);
        }
    }
}

// ══════════════════════════════════════════════════════════════════════
// Helpers
// ══════════════════════════════════════════════════════════════════════

/* Both LO pins must be LOW for the sensor to be "OK" */
bool isSensorOk(uint8_t idx) {
    switch (idx) {
        case 0: return (digitalRead(S1_LOP)==LOW) && (digitalRead(S1_LON)==LOW);
        case 1: return (digitalRead(S2_LOP)==LOW) && (digitalRead(S2_LON)==LOW);
        case 2: return (digitalRead(S3_LOP)==LOW) && (digitalRead(S3_LON)==LOW);
        case 3: return (digitalRead(S4_LOP)==LOW) && (digitalRead(S4_LON)==LOW);
    }
    return false;
}

/* Transmit 16-bit value little-endian */
inline void writeInt16(int16_t v) {
    Serial.write((uint8_t*)&v, 2);
}

/* Map servo byte to position */
void applyServo(uint8_t cmd) {
    if (cmd >= 2 && cmd <= 4) {
        g_servo.write(SERVO_POS_A);
        digitalWrite(LED_PIN, HIGH);
    } else if (cmd >= 6 && cmd <= 9) {
        g_servo.write(SERVO_POS_B);
        digitalWrite(LED_PIN, LOW);
    }
}
