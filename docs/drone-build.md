# Drone Build — Reference Document

> Build approach: off-the-shelf hardware, custom firmware.
> For conceptual learning (why things work), see `drone-tutorial.md`.
> For the weekly schedule, see `study-plan.md`.

---

## 1. Parts Inventory

### ✅ Bench Equipment (DigiKey — received)

| Item | Purpose |
|---|---|
| 2× STM32F407G-DISC1 | Flight controller. Spare board for when you blow a pin. |
| Hakko FX-888DX | Soldering station. |
| T18-D16 tip (1.6mm chisel) | STM32 pins, headers, sensor pads. |
| T18-D24 tip (2.4mm chisel) | Signal wires, medium pads. |
| T18-D32 tip (3.2mm chisel) | ESC power pads, 12-14AWG wire. |
| T18-K tip (knife) | Drag soldering, bridge cleanup. |
| AO486 fume extractor | Carbon filter, desktop. |
| CQ4LF flux pen | No-clean, SMD tacking. |
| SolderWick 2.0mm + 1.5mm | Desoldering. |
| Adafruit 148 solder sucker | Through-hole desoldering. |
| SparkFun BMI270 breakout | External 6-DOF IMU (SPI + I2C). |
| CHP-170 flush cutters | Lead trimming. |
| CSP-30-1 wire strippers | 30-20 AWG. |
| Adafruit 239 breadboard | Prototyping. |

### ✅ Bench Gear (Amazon — received 2026-07-04)

| Item | Purpose | ~Cost |
|---|---|---|
| SainSmart 63/37 0.6mm solder (100g) | Eutectic — no pasty phase during cooling. | $10 |
| Silicone work mat | ESD-safe bench surface. | $15 |
| Helping hands (4-arm + magnifier + LED) | Hold PCB/parts while soldering. | $25 |
| AstroAI DM6000 multimeter | Voltage, continuity, capacitance, temperature. | $30 |
| Thermaltronics tip tinner | Conditions new tips, revives old ones. | $8 |
| *Making Embedded Systems* — Elecia White | Architecture patterns for bare-metal firmware. | $35 |

**Recommended addition (not yet ordered):** USB logic analyzer, 8-channel 24 MHz, sigrok/PulseView-compatible (~$15 on Amazon). Lets you see I2C/UART/SPI traffic on the wire — the most useful debugging tool for Phases 1 and 5. Also ordered: USB-C to Mini-B cable (Insignia NS-DCC2MB26-C) for Mac mini → ST-LINK.

### ❌ Flight Hardware (Amazon — not yet ordered)

| Item | Qty | Spec | Purpose | ~Cost |
|---|---|---|---|---|
| BLHeli_S 30A ESCs | 4 | 2-4S, BEC output preferred | Motor control. All four same model. | $48 |
| 2207 2400KV brushless motors | 4 | CW + CCW prop nuts included (2 of each) | Propulsion. | $60 |
| HQProp 5×4×3 props | 4 sets | 5" diameter, 4.5" pitch, 3-blade, 2 CW + 2 CCW per set | Replaceable. Buy extras. | $40 |
| 4S 1500mAh LiPo 75C+ | 2 | CNHL or Tattu | Flight power. | $50 |
| ISDT Q6 Nano charger | 1 | 1-6S, balance charge, storage charge | LiPo charging. | $40 |
| LiPo charge bag | 1 | Fire containment | Charging safety. | $10 |
| Battery buzzer/checker | 1 | 1-8S, audible alarm at 3.5V/cell | Low voltage warning. | $3 |
| Radiomaster Pocket ELRS | 1 | Built-in ELRS, Mode 2 | Transmitter. | $70 |
| ELRS RP1 or EP1 receiver | 1 | RP1 = ceramic antenna (compact), EP1 = external antenna (range) | Onboard receiver. | $15 |
| XT60 connectors (5 pairs) + 12AWG silicone wire | 1 pack | Male + female, 2m red + 2m black | Battery and power wiring. | $15 |

### ❌ Frame + PDB (Amazon / JLCPCB — not yet ordered)

| Item | Qty | Spec | Purpose | ~Cost |
|---|---|---|---|---|
| Source One V5 or Martian II frame | 1 | 250mm, 5" arms, 30.5×30.5mm stack | Airframe. | $30 |
| M3 standoffs + screws kit | 1 | M3 hex, 20mm + 25mm, nylon lock nuts | Stack mounting. | $10 |
| M2 screws (motor mount) | 1 pack | M2×6mm, nylon lock nuts | Motor-to-arm mounting. | $6 |
| Battery strap (silicone grip) | 2 | 20×250mm | Battery retention. | $5 |
| Foam landing pads | 1 set | Adhesive-backed | Landing gear. | $3 |

### PDB Options

| Option | Cost | Effort |
|---|---|---|
| **Mateksys PDB-XT60** (buy) | $8 | Solder ESC wires to pads. Done. |
| **JLCPCB** (design in KiCad, order Gerbers) | $5 + shipping + 2 weeks | Teach yourself KiCad. |
| **Perfboard** (hand-wire) | $3 | Quickest. No waiting for shipping. |

**Recommended**: Mateksys PDB-XT60 for the first build. You already have enough to learn. Switch to custom PDB on v2.

---

## 2. Wiring Reference

### BMI270 IMU → Discovery (I2C)

```
Discovery CN5 (right-side female header)
┌────────────────┐
│ 3V3  ── VDD    │  BMI270 breakout
│ GND  ── GND    │
│ PB6  ── SCL    │  (I2C1)
│ PB7  ── SDA    │
└────────────────┘
```

Pull-up resistors are on the breakout board. No external components needed.

### ESC Signal Wires → Discovery

```
Discovery PIN  →  ESC signal wire (white/yellow)
───────────────────────────────────────────────
PA8  (TIM1_CH1)  →  ESC 1 (front-left, CCW)
PA9  (TIM1_CH2)  →  ESC 2 (front-right, CW)
PA10 (TIM1_CH3)  →  ESC 3 (rear-left, CW)
PA11 (TIM1_CH4)  →  ESC 4 (rear-right, CCW)

Discovery GND    →  All ESC GND (black/brown) — daisy chained
```

**Do not connect ESC power (red) to Discovery 3.3V or 5V.** ESCs get power from the PDB/LiPo only.

### ELRS Receiver → Discovery

```
Discovery          ELRS RX
─────────────────────────────
3V3   (from Discovery) →  VCC
GND                     →  GND
PA3   (USART2 RX)       →  TX
PA2   (USART2 TX)       →  RX
```

CRSF runs at 420k baud, non-inverted. Use USART2 — USART1 is shared with the ST-LINK VCP for debug output.

### Discovery Power

The Discovery is self-powered via the ST-LINK mini-USB port. During bench testing, power it from your laptop. During flight, power it from a 5V BEC on the PDB or a small 2S LiPo through the 5V pin.

**Do not power the Discovery from the LiPo's VBAT directly.** The Discovery's voltage regulator has limits.

### PDB Wiring

```
LiPo → XT60 connector
         │
         ├── 1000µF 35V low-ESR capacitor (as close to XT60 as possible)
         │
         ├── ESC 1 pads (+ / -)
         ├── ESC 2 pads (+ / -)
         ├── ESC 3 pads (+ / -)
         ├── ESC 4 pads (+ / -)
         │
         └── 5V BEC/regulator → Discovery 5V pin (or via USB)
```

ESC power wires: 14-16 AWG silicone. Battery lead: 12 AWG. Signal wires: 22-26 AWG.

---

## 3. Build Sequence

### Phase 1: BMI270 + Firmware Foundation (bench only, no motors)

**Hardware:**
1. Solder male pin headers to BMI270 breakout (VDD, GND, SCL, SDA)
2. Plug into breadboard
3. Jumper-wire to Discovery: 3V3, GND, PB6 (SCL), PB7 (SDA)
4. Power Discovery via ST-LINK USB

**Firmware (write and flash):**
1. `math/quaternion.c` — `quat_multiply`, `quat_rotate_vector`, `quat_from_axis_angle`, `quat_to_euler`
2. `ahrs/madgwick.c` — port from Python, test with synthetic data first
3. `control/pid.c` — PID with anti-windup
4. `control/mixer.c` — Quad-X motor mixing
5. `drivers/bmi270.c` — I2C init, config upload, `bmi270_read()`. **Heads up:** the BMI270 stays dead until you burst-write Bosch's ~8KB config blob at init — it is not just register pokes. Budget a real weekend for this driver; it's a genuine real-world driver exercise.
6. `src/main.c` — superloop + TIM2 ISR at 1 kHz (see Key Numbers), stream Euler angles over debug UART

**Test on the host first:** compile `math/`, `ahrs/`, and `control/` with regular `gcc` on the Mac and check outputs against the Python references from Weekends 1-3 — same C files, two compilers. Debugging logic on the host is 10× faster than on-target, and host-testable firmware is standard professional practice.

**Verify:** Serial Plotter shows roll/pitch/yaw tracking hand movements. No drift after 60+ seconds.

### Phase 2: Single Motor Bench Test

**Hardware:**
1. Solder XT60 connector to ESC power leads (red → +, black → -)
2. Solder bullet connectors or direct-solder motor phase wires to ESC (order doesn't matter — swap any two to reverse direction)
3. Connect ESC signal (white/yellow) to Discovery PA8
4. Connect ESC GND (black/brown) to Discovery GND
5. Mount motor in a clamp or vise — **NO PROPS**

**Firmware:**
1. Write `drivers/motor.c` — TIM1 PWM at 400 Hz, 1000-2000 µs
2. Flash, calibrate ESC (see Section 4)
3. Write test routine: ramp 0→50%→0 throttle over 10 seconds

**Verify:** Motor spins smoothly. No stuttering, no grinding. Repeat at 100% throttle briefly.

### Phase 3: All Four Motors

1. Repeat ESC+motor assembly for remaining 3 units
2. Wire all 4 signal wires to PA8-PA11
3. Common GND for all ESC signal grounds
4. **NO PROPS.** Test all four simultaneously — verify each spins in the correct direction:
   - M1 (front-left): CCW
   - M2 (front-right): CW
   - M3 (rear-left): CW
   - M4 (rear-right): CCW
5. If a motor spins the wrong way, swap any two of its three phase wires

### Phase 4: Frame Assembly

1. Assemble frame per included instructions
2. Mount motors to arms with M2 screws (use threadlocker)
3. Route ESC power wires along arms to center stack (zip-tie every 3cm)
4. Mount PDB to center stack with M3 standoffs
5. Mount Discovery to center stack above PDB (M3 standoffs, nylon spacers for clearance)
6. Solder ESC power leads to PDB pads
7. Connect XT60 pigtail to PDB
8. Strap LiPo to top or bottom plate

### Phase 5: Radio Integration

1. Flash ELRS firmware to receiver (via WiFi or passthrough)
2. Bind receiver to Radiomaster Pocket
3. Wire receiver to Discovery USART2
4. Write `drivers/crsf.c` — sync byte detection, CRC8 validation, channel extraction
5. Implement failsafe: no valid frame in 500ms → motors off
6. Test: arm via switch, verify stick movements change motor speeds on Serial Plotter

### Phase 6: First Hover

1. **Pre-flight checklist** (see Section 5)
2. Outdoors, props on
3. Arm, throttle to 50-55%, lift 1 foot, land immediately
4. Inspect: hot motors? loose hardware? unusual sounds?
5. Repeat: 5-second hover → 30-second hover → gentle maneuvers

### Phase 7: PID Tuning

1. Enable blackbox logging (SDIO to MicroSD on Discovery)
2. Fly, land, pull SD card
3. Analyze in Python: plot gyro vs setpoint
4. Tune in order: P → D → I
   - Increase P until oscillation, back off 30%
   - Increase D until oscillations stop
   - Add just enough I to hold angle in wind

### Phase 8: Autonomy (see `drone-autonomy.md`)

Add Raspberry Pi 4 + camera after manual flight is stable.

---

## 4. ESC Calibration Procedure

**Remove props before calibrating.**

1. Flash firmware with `motor_set(0-3, 1.0)` — all motors at 100% (2000 µs pulse)
2. Power on ESCs (connect LiPo)
3. ESCs emit initialization beeps, then a confirmation tone (high endpoint recorded)
4. Immediately call `motor_set(0-3, 0.0)` — all motors at 0% (1000 µs pulse)
5. ESCs emit confirmation tone (low endpoint recorded)
6. Calibration complete. ESCs now map 1000-2000 µs → 0-100% throttle

**Calibrate all four ESCs simultaneously.** If one ESC is out of calibration, it will arm at a different throttle point, causing a flip on takeoff.

Recalibrate if you change firmware, change the PWM frequency, or notice one motor spinning at a noticeably different speed at the same throttle input.

---

## 5. Pre-Flight Checklist

Execute in order. Every flight. No exceptions.

- [ ] **Props removed or securely fastened?** Prop nuts tight. Correct direction (CW prop on CW motor, CCW prop on CCW motor).
- [ ] **Battery charged and balanced?** All cells > 3.7V, within 0.05V of each other. Battery not puffy or damaged.
- [ ] **Battery secured?** Strap tight. Battery cannot shift during flight.
- [ ] **Failsafe verified?** Arm drone. Power off transmitter. All motors must stop within 500ms.
- [ ] **Motor directions correct?** Arm briefly (no props, or props off). Visually confirm each motor spins the direction marked on its prop.
- [ ] **Control surfaces respond correctly?** With props off, arm and move sticks. Verify:
  - Roll right → right motors slow down, left motors speed up
  - Pitch forward → front motors slow down, rear motors speed up
  - Yaw right → CW motors speed up, CCW motors slow down
- [ ] **Kill switch accessible?** Arm switch is mapped and working. You know exactly where it is.
- [ ] **Area clear?** No people, pets, or windows within 30 feet. Flat, open ground. Grass preferred.
- [ ] **Battery buzzer connected?** Plugged into balance lead, alarm set.
- [ ] **SD card inserted?** For blackbox logging (post-flight analysis).
- [ ] **First flight plan:** Lift to 1 foot, hold 5 seconds, land. Inspect. No maneuvers.

---

## 6. Pin Allocation (STM32F407 Discovery)

| Pin | Peripheral | Function |
|---|---|---|
| PB6 | I2C1_SCL | BMI270 clock |
| PB7 | I2C1_SDA | BMI270 data |
| PA8 | TIM1_CH1 | ESC 1 PWM |
| PA9 | TIM1_CH2 | ESC 2 PWM |
| PA10 | TIM1_CH3 | ESC 3 PWM |
| PA11 | TIM1_CH4 | ESC 4 PWM |
| PA3 | USART2_RX | ELRS receiver TX |
| PA2 | USART2_TX | ELRS receiver RX |
| PD8 | USART3_TX | Debug serial to ST-LINK VCP |
| PD9 | USART3_RX | Debug serial from ST-LINK VCP |
| PC10 | SDIO_D2 | MicroSD (blackbox) |
| PC11 | SDIO_D3 | MicroSD |
| PD2 | SDIO_CMD | MicroSD |
| PC12 | SDIO_CK | MicroSD |
| PC8 | SDIO_D0 | MicroSD |
| PC9 | SDIO_D1 | MicroSD |
| PD12 | GPIO | Buzzer (optional) |
| PD13 | GPIO | Status LED (optional) |
| PA0 | GPIO (EXTI0) | BMI270 DRDY interrupt (optional) |

---

## 7. Firmware Directory Structure

```
drone-fc/
├── Makefile
├── STM32F407VGTx_FLASH.ld     # Linker script
├── src/
│   ├── main.c                 # Entry point, superloop, TIM2 ISR
│   ├── math/
│   │   ├── quaternion.h
│   │   └── quaternion.c
│   ├── ahrs/
│   │   ├── madgwick.h
│   │   └── madgwick.c
│   ├── control/
│   │   ├── pid.h
│   │   ├── pid.c
│   │   ├── mixer.h
│   │   └── mixer.c
│   ├── drivers/
│   │   ├── bmi270.h
│   │   ├── bmi270.c
│   │   ├── motor.h
│   │   ├── motor.c
│   │   ├── crsf.h
│   │   └── crsf.c
│   └── system/
│       ├── clock.h
│       └── clock.c
├── tools/
│   ├── sitl.py                # Software-in-the-loop test
│   └── pid_analyzer.py        # Blackbox log analyzer
└── build/                     # Object files and binaries
```

---

## 8. Toolchain Commands (macOS)

```bash
# Install (✅ done 2026-07-04: GCC 15.2, OpenOCD 0.12.0, stlink 1.8.0)
brew install --cask gcc-arm-embedded
brew install openocd stlink

# Build
cd drone-fc && make

# Flash
make flash
# Or manually:
openocd -f board/stm32f4discovery.cfg -c "program build/fc.elf verify reset exit"

# Serial monitor (debug output)
screen /dev/tty.usbmodem* 115200

# Serial plotter (Euler angles)
python -c "
import serial, matplotlib.pyplot as plt
# ... plot roll/pitch/yaw in real time
"
```

---

## 9. Key Numbers

| Parameter | Value |
|---|---|
| CPU clock | 168 MHz |
| Rate loop | 1 kHz (TIM2, 1 ms period) — matched to what 400 Hz PWM ESCs can consume; raise only if moving to DShot |
| Angle loop | 250 Hz (every 4th rate loop) |
| PWM frequency | 400 Hz |
| PWM pulse range | 1000-2000 µs |
| I2C speed | 400 kHz |
| CRSF baud rate | 420,000 baud |
| Gyro full-scale | ±2000°/s |
| Accel full-scale | ±16g |
| Madgwick beta | 0.041 (tune after first hover) |
| Motor KV | 2400 |
| Prop | 5×4.5×3 (5" diameter) |
| Battery | 4S (14.8V nominal, 16.8V full) |
| Motor diagonal | 250mm |
| Frame stack height | 25mm minimum |
| Target thrust:weight | > 2:1 |

---

## 10. Troubleshooting Quick Reference

| Symptom | Likely Cause | Check |
|---|---|---|
| Motor stutters, won't start | ESC not calibrated | Recalibrate |
| | Loose phase wire | Check bullet connectors or solder joints |
| | Battery low | Check voltage per cell |
| Motor spins wrong direction | Phase wires swapped | Swap any two of the three motor wires |
| Drone flips on takeoff | Wrong motor direction | Verify each motor spins the direction its prop requires |
| | Props on wrong motors | CW prop on CW motor, CCW prop on CCW motor |
| | Mixer sign error | Run SITL, verify motor outputs against tilt direction |
| | Motor order wrong | PA8 must go to physical M1 (front-left), etc. |
| Drone oscillates (fast buzz) | P gain too high | Halve Kp, retest |
| Drone wobbles slowly | I gain too high | Cut Ki, retest |
| Drone drifts consistently | I gain too low | Increase Ki gradually |
| | Weight imbalance | Center battery, check frame symmetry |
| | Accelerometer not calibrated | Calibrate accel offsets |
| Euler angles drift over time | Madgwick beta too low | Increase beta (more accel correction) |
| | Gyro bias not calibrated | Sample gyro at rest, subtract bias |
| No CRSF data | Wrong baud rate | Must be 420,000 |
| | RX not bound | Re-bind receiver to transmitter |
| | TX/RX swapped | Swap PA2 and PA3 |
| ESC won't arm | Calibration lost | Recalibrate |
| | Signal wire disconnected | Check continuity from PA8 to ESC signal pad |
| | No common ground | ESC signal GND must connect to Discovery GND |
