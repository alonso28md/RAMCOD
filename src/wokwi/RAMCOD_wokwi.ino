/*
 * ╔══════════════════════════════════════════════════════════════════════╗
 * ║         RAMCOD — Wokwi Simulation Firmware  v2.1                    ║
 * ║         Myoelectric Control Training System                          ║
 * ╚══════════════════════════════════════════════════════════════════════╝
 *
 * PURPOSE
 * -------
 * Wokwi simulation of the RAMCOD Arduino firmware.
 * Two potentiometers replace AD8232 EMG sensors:
 *
 *   pot1 (A0) → Sensor 1 / Muscle 1  (e.g. biceps)
 *   pot2 (A1) → Sensor 2 / Muscle 2  (e.g. triceps)
 *
 * HOW TO RUN WITH THE PYTHON GUI (RFC2217 mode)
 * -----------------------------------------------
 * 1. Compile this sketch with Arduino CLI:
 *      arduino-cli compile --fqbn arduino:avr:uno \
 *        --output-dir src/wokwi/build src/wokwi/RAMCOD_wokwi.ino
 * 2. Open VS Code, press F1 → "Wokwi: Start Simulator"
 *    (wokwi.toml sets rfc2217ServerPort = 4000)
 * 3. Run the Python GUI:
 *      python src/python/main.py
 * 4. Click "Search Board" → GUI auto-detects rfc2217://localhost:4000
 * 5. Select sensors, calibrate, start training.
 *    Turn pot1 or pot2 to simulate muscle contractions.
 *
 * HOW TO RUN IN THE WOKWI WEB EDITOR (no Python GUI)
 * ----------------------------------------------------
 * 1. Paste this file into sketch.ino at wokwi.com/projects/new/arduino-uno
 * 2. Paste diagram.json into the diagram.json tab
 * 3. Press Play, open Serial Monitor
 * 4. Send: C (handshake) | A (sensor check) | 1 (stream) | S (sine test)
 *
 * PROTOCOL — identical to production firmware
 * -------------------------------------------
 *   'C'     → "RAMCOD\r\n"
 *   'A'     → "1,1,1,1\r\n"  (LO pins wired to GND = always OK)
 *   '1'–'6' → N×10000 binary samples (uint16 LE × 4 sensors, 8 bytes each)
 *   'S'     → continuous sine stream until any byte received
 *   uint8 2–4 received mid-stream → servo to 0 deg
 *   uint8 6–9 received mid-stream → servo to 90 deg
 *
 * DIFFERENCES FROM PRODUCTION FIRMWARE
 * --------------------------------------
 *   BAUD_RATE  : 115200  (was 230400 — Wokwi RFC2217 limit)
 *   SAMPLE_PERIOD_MS : 10 ms = 100 Hz  (simulator safe speed)
 *   LO± pins   : wired to GND → always LOW → always report OK
 *   Activation : done inside firmware for standalone web demo
 *   Serial info: human-readable progress lines interspersed with binary
 *
 * Author : Alonso Martin Diez - Biomedical Engineering - UEM 2026
 */

#include <Servo.h>

// ── Pins ──────────────────────────────────────────────────────────────────────
#define S1_SIG   A0
#define S2_SIG   A1
#define S3_SIG   A2
#define S4_SIG   A3

#define S1_LOP    8
#define S1_LON    9
#define S2_LOP   10
#define S2_LON   11
#define S3_LOP   12
#define S3_LON   13
#define S4_LOP    2
#define S4_LON    4

#define SERVO_PIN  7
#define LED_PIN   13

// ── Config ────────────────────────────────────────────────────────────────────
#define BAUD_RATE           115200    // RFC2217 compatible; matches Python GUI
#define SAMPLE_PERIOD_MS        10    // 100 Hz — safe for Wokwi simulator
#define SERVO_POS_A              0    // Muscle 1 → 0 deg
#define SERVO_POS_B             90    // Muscle 2 → 90 deg
#define EMG_THRESHOLD          700    // ADC > 700/1023 = contraction detected
#define REFRACTORY_MS         1000    // 1 s between activations

// ── State ─────────────────────────────────────────────────────────────────────
Servo         g_servo;
unsigned long g_lastSampleMs = 0;
unsigned long g_lastFireMs   = 0;
int           g_nextCmd      = 6;    // 6 = S1 fires next, 2 = S2 fires next

// ══════════════════════════════════════════════════════════════════════════════
void setup() {
    Serial.begin(BAUD_RATE);
    while (!Serial) { ; }

    pinMode(LED_PIN, OUTPUT);
    digitalWrite(LED_PIN, LOW);

    g_servo.attach(SERVO_PIN);
    g_servo.write(SERVO_POS_B);

    // Pull-up on LO± pins. Diagram wires them to GND → reads LOW → OK.
    const uint8_t loPins[] = {
        S1_LOP, S1_LON, S2_LOP, S2_LON,
        S3_LOP, S3_LON, S4_LOP, S4_LON
    };
    for (uint8_t i = 0; i < 8; i++) {
        pinMode(loPins[i], INPUT);
        digitalWrite(loPins[i], HIGH);
    }

    // Boot message — visible in Wokwi Serial Monitor and RFC2217 clients
    Serial.println(F(""));
    Serial.println(F("=============================================="));
    Serial.println(F("  RAMCOD Wokwi Simulation  v2.1"));
    Serial.println(F("  115200 baud | RFC2217 port 4000"));
    Serial.println(F("  Commands: C  A  1-6  S"));
    Serial.println(F("  Python GUI: run main.py -> Search Board"));
    Serial.println(F("=============================================="));
}

// ══════════════════════════════════════════════════════════════════════════════
void loop() {
    if (Serial.available() > 0) {
        char cmd = (char)Serial.read();
        switch (cmd) {
            case 'C': cmdHandshake();       break;
            case 'A': cmdSensorCheck();     break;
            case 'S': cmdSineStream();      break;
            case '1': cmdDataStream(10000); break;
            case '2': cmdDataStream(20000); break;
            case '3': cmdDataStream(30000); break;
            case '4': cmdDataStream(40000); break;
            case '5': cmdDataStream(50000); break;
            case '6': cmdDataStream(60000); break;
            default: break;
        }
    }
}

// ══════════════════════════════════════════════════════════════════════════════
// Handshake
// ══════════════════════════════════════════════════════════════════════════════
void cmdHandshake() {
    Serial.println(F("RAMCOD"));
}

// ══════════════════════════════════════════════════════════════════════════════
// Sensor check
// ══════════════════════════════════════════════════════════════════════════════
void cmdSensorCheck() {
    bool s1ok = (digitalRead(S1_LOP)==LOW) && (digitalRead(S1_LON)==LOW);
    bool s2ok = (digitalRead(S2_LOP)==LOW) && (digitalRead(S2_LON)==LOW);
    bool s3ok = (digitalRead(S3_LOP)==LOW) && (digitalRead(S3_LON)==LOW);
    bool s4ok = (digitalRead(S4_LOP)==LOW) && (digitalRead(S4_LON)==LOW);

    // Protocol response — Python parses this line
    char buf[16];
    snprintf(buf, sizeof(buf), "%d,%d,%d,%d", s1ok, s2ok, s3ok, s4ok);
    Serial.println(buf);
}

// ══════════════════════════════════════════════════════════════════════════════
// EMG data stream
// Transmits binary uint16 LE samples + handles servo commands from host.
// Also fires servo locally when potentiometer threshold crossed (web demo mode).
// ══════════════════════════════════════════════════════════════════════════════
void cmdDataStream(uint32_t totalSamples) {
    g_nextCmd    = 6;
    g_lastFireMs = 0;

    for (uint32_t i = 0; i < totalSamples; i++) {

        // Stop if host sends 'C' or 'Q'
        if (Serial.available() > 0) {
            char incoming = (char)Serial.peek();
            if (incoming == 'C' || incoming == 'Q') {
                Serial.read();
                return;
            }
            // Otherwise treat as servo command byte
            uint8_t servoCmd = (uint8_t)Serial.read();
            applyServo(servoCmd);
        }

        // Timing — 100 Hz
        while (millis() - g_lastSampleMs < SAMPLE_PERIOD_MS) { /* wait */ }
        g_lastSampleMs = millis();

        // ADC read — S3/S4 mirror S1/S2 (2-sensor hardware config)
        int16_t v1 = (int16_t)analogRead(S1_SIG);
        int16_t v2 = (int16_t)analogRead(S2_SIG);
        int16_t v3 = v1;
        int16_t v4 = v2;

        // Transmit binary packet — 8 bytes per sample
        writeUint16(v1);
        writeUint16(v2);
        writeUint16(v3);
        writeUint16(v4);

        // Local activation (web demo / standalone mode)
        // When connected to Python GUI, the GUI handles activation instead.
        unsigned long now = millis();
        if ((now - g_lastFireMs) >= REFRACTORY_MS) {
            if (v1 > EMG_THRESHOLD && g_nextCmd == 6) {
                applyServo(6);
                g_lastFireMs = now;
                g_nextCmd    = 2;
            } else if (v2 > EMG_THRESHOLD && g_nextCmd == 2) {
                applyServo(2);
                g_lastFireMs = now;
                g_nextCmd    = 6;
            }
        }
    }
}

// ══════════════════════════════════════════════════════════════════════════════
// Sine test stream — 2 Hz, stops on any incoming byte
// ══════════════════════════════════════════════════════════════════════════════
void cmdSineStream() {
    unsigned long t0 = millis();

    while (Serial.available() == 0) {
        while (millis() - g_lastSampleMs < SAMPLE_PERIOD_MS) { /* wait */ }
        g_lastSampleMs = millis();

        float  secs = (millis() - t0) / 1000.0f;
        float  y    = sinf(2.0f * PI * 2.0f * secs);
        uint16_t s  = (uint16_t)((y + 1.0f) * 511.5f);

        // Send same value on all 4 channels so Python plots them all
        writeUint16(s); writeUint16(s);
        writeUint16(s); writeUint16(s);
    }
    Serial.read();   // consume stop byte
}

// ══════════════════════════════════════════════════════════════════════════════
// Helpers
// ══════════════════════════════════════════════════════════════════════════════
inline void writeUint16(int16_t v) {
    Serial.write((uint8_t*)&v, 2);
}

void applyServo(uint8_t cmd) {
    if (cmd >= 2 && cmd <= 4) {
        g_servo.write(SERVO_POS_A);
        digitalWrite(LED_PIN, HIGH);
    } else if (cmd >= 6 && cmd <= 9) {
        g_servo.write(SERVO_POS_B);
        digitalWrite(LED_PIN, LOW);
    }
}
