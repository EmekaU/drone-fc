# Drone Study Plan — Weekdays: Calculus, Weekends: Drone

> Build approach: **off-the-shelf hardware + custom firmware** (see `drone-build.md` for parts, `drone-tutorial.md` for conceptual learning).
> Textbook: Stewart, *Calculus: Early Transcendentals*, 8th edition (single + multivariable in one volume)
>
> ⚠️ **Order flight hardware + frame (drone-build.md Sections 1.3-1.4) now.** Motors, ESCs, props, frame, LiPo, charger, radio, receiver. Some items ship slowly. You need ESCs + motors by Weekend 5.
>
> **Status 2026-07-04 (Weekend 1):** All bench gear received. Toolchain installed (GCC 15.2 / OpenOCD / stlink). USB-C→Mini-B cable ordered. Pull the blinky forward from Weekend 4 — flash it this weekend to prove the host→target pipeline while the quaternion work happens.

---

## Before Bench Arrives (weeks 1-3, laptop only)

### Weekday Calculus — Stewart pacing

**Daily rhythm:** ~2 hours, weekday mornings. Read the section, work 3-5 problems, move on. Don't grind every exercise.

**Week 1 — Limits + Derivative Foundations**

| Day | Sections | Focus |
|---|---|---|
| Mon | 2.2, 2.3 | Limit of a function, limit laws |
| Tue | 2.5, 2.6 | Continuity, limits at infinity |
| Wed | 3.1, 3.2 | Derivatives of polynomials, product/quotient rules |
| Thu | 3.3, 3.4 | Trig derivatives, **chain rule** ← critical |
| Fri | 3.5, 3.6 | Implicit differentiation, derivatives of log/exp |

Skip 2.1 (motivational only), 2.4 (epsilon-delta, optional).

**Week 2 — Applications + Integration**

| Day | Sections | Focus |
|---|---|---|
| Mon | 4.1, 4.3 | Maximum/minimum values, derivatives + curve shape |
| Tue | 4.4, 4.7 | L'Hôpital's rule, optimization problems |
| Wed | 5.1, 5.2 | Areas, the definite integral |
| Thu | 5.3, 5.4 | **Fundamental Theorem of Calculus** ← load-bearing |
| Fri | 5.5 | Substitution rule |

Skip 4.2, 4.5, 4.6 unless interested. Skip integration techniques (Ch 7) — not needed for the drone or ML.

**Week 3 — Multivariable (the ML/robotics critical chapters)**

| Day | Sections | Focus |
|---|---|---|
| Mon | 12.1, 12.2 | 3D coordinate systems, vectors |
| Tue | 12.3, 12.4 | Dot product, cross product |
| Wed | 14.1, 14.2 | Functions of several variables, limits in 2D |
| Thu | 14.3, 14.4 | **Partial derivatives**, tangent planes ← critical for ML |
| Fri | 14.5, 14.6 | **Chain rule (multivariable)**, directional derivatives + gradient ← critical for ML |

Skip Chapter 13 (vector functions) unless you find time. Skip 14.7+ (Lagrange multipliers, max/min in multiple variables) until you need them.

---

### Weekend 1 (Sat full day, Sun 10:30 AM–): Quaternions (Python)

- Watch 3Blue1Brown "Quaternions and 3D rotation" (30 min)
- Write `quat_mult`, `quat_rotate`, `quat_from_axis_angle` in Python
- Prove to yourself: rotate (1,0,0) by 90° around Z → (0,1,0)
- File: `math/quaternion.py`

### Weekend 2: Madgwick Filter (Python)

- Read Madgwick's paper, Section 4 only (20 lines of pseudocode)
- Port to Python
- Test: feed synthetic sine wave IMU data, verify Euler angles track
- File: `ahrs/madgwick.py`

### Weekend 3: PID + Mixer + SITL (Python)

- Write 1D PID simulator: pendulum, tune Kp/Kd/Ki by hand
- **Hard checkpoint:** simulator holds setpoint ±0.5°, recovers from 10° disturbance in <1s, no oscillation
- Write Quad-X motor mixing matrix
- Software-in-the-loop run: feed sine-wave tilt, verify motor outputs make physical sense
- Files: `control/pid.py`, `control/mixer.py`, `sim/sitl.py`

**Phase Checkpoint:** Three Python files that work against synthetic data. The math is tested before any hardware is touched.

---

## Weekends 4-7 (Bench — Firmware + Motors)

### Weekend 4: Port to C + Flash Discovery

- Port quaternion + Madgwick + PID + mixer from Python to C
- Unit-test the C files on the Mac with regular `gcc` against the Python versions BEFORE flashing
- Compile for STM32F407 with `arm-none-eabi-gcc`
- Flash blinky first, then the full binary
- Solder BMI270 breakout to Discovery (I2C)
- Stream Euler angles over USART to Serial Plotter — tilt the board, verify tracking

**Done when:** Serial Plotter shows roll/pitch/yaw tracking hand movements in real time. No drift after 60+ seconds.

### Weekend 5: Single Motor Bench Test

- Solder XT60 connector + bullet connectors to ESC and motor
- Wire ESC signal (white) → Discovery PA8, ESC GND → Discovery GND
- Write `drivers/motor.c` — TIM1 PWM at 400 Hz, 1000-2000 µs pulse
- Calibrate ESC (see drone-build.md Section 4)
- **NO PROPS.** Ramp throttle 0→50%→0 over 10 seconds. Verify smooth spin.

**Done when:** One motor spins smoothly at all throttle levels. No stuttering.

### Weekend 6: All Four Motors

- Repeat ESC + motor assembly for remaining 3 units
- Wire all 4 signal wires to PA8-PA11
- **NO PROPS.** Verify each motor spins the correct direction:
  - M1 (front-left): CCW
  - M2 (front-right): CW
  - M3 (rear-left): CW
  - M4 (rear-right): CCW
- If wrong direction: swap any two phase wires on that motor
- Test all four simultaneously at low throttle

**Done when:** All four motors spin correctly, solder joints are solid, no loose connections.

### Weekend 7: Frame + PDB Assembly

- Assemble frame (Source One / Martian II) per instructions
- Mount motors to arms (M2 screws + threadlocker)
- Route ESC power wires along arms (zip-tie every 3cm)
- Mount PDB + Discovery to center stack (M3 standoffs)
- Solder ESC power leads to PDB
- Connect XT60 pigtail to PDB
- Verify continuity: no shorts between VBAT and GND
- Strap LiPo to frame

---

## Weekends 8-9: Radio + First Flight

### Weekend 8: Radio Integration

- Flash ELRS firmware to receiver (via WiFi passthrough)
- Bind receiver to Radiomaster Pocket transmitter
- Wire receiver → Discovery USART2 (PA3 RX, PA2 TX)
- Write `drivers/crsf.c` — sync byte detection, CRC8, channel extraction
- Implement failsafe: no CRSF frame in 500ms → motors off
- **Test failsafe:** Arm, power off transmitter, verify all motors stop
- Map transmitter channels to roll/pitch/yaw/throttle commands
- Arm switch: two-position switch, arm on high

### Weekend 9: First Flight

- Pre-flight checklist (see drone-build.md Section 5) — every item
- Outdoors, props on, flat open grass
- First hover: lift to 1 foot, 5 seconds, land
- Inspect: hot motors? loose hardware? unusual sounds?
- Repeat: 30-second hover → gentle pitch/roll nudges
- Land and inspect between each flight

---

## Weekends 10-11: Tuning + Polish

### Weekend 10: PID Tuning

- Enable blackbox logging to MicroSD (SDIO on Discovery)
- Fly → land → pull SD card → analyze in Python (`tools/pid_analyzer.py`)
- Plot gyro vs setpoint — look for oscillations
- Tune in order: P → D → I
  - P: increase until fast oscillation, back off 30%
  - D: increase until oscillations stop, back off 20%
  - I: just enough to hold angle in wind, stop before slow oscillation appears

**Done when:** Drone feels locked in. No visible wobble. Recovers cleanly from stick inputs.

### Weekend 11: Polish

- Barometer altitude hold (wire BMP280 over I2C, cascaded altitude-velocity PID)
- Rate profiles: acro mode (rate control only) vs angle mode (self-leveling)
- Battery voltage telemetry over CRSF to transmitter
- Range test in open field

---

## Weekend 12+: Autonomy (optional — see drone-autonomy.md)

- Add Raspberry Pi 4 + Pi Camera to the stack
- AprilTag following → first autonomous flight
- Behavioral cloning → train a CNN to copy your flying
- Reinforcement learning in simulation → full visual navigation

---

## Notes

- **Don't grind every Stewart problem.** Do 3-5 per section. The book has 50+ per section for classroom drilling, not self-study.
- **Chapter 14 (partial derivatives) is the most important calculus material for your trajectory.** Don't skimp on it because it comes late.
- **If a weekend slips, skip ahead, don't catch up.** Catch-up never works. Move forward, fill gaps as they bite.
- **Calculus chapters 6-11 are not on this plan.** Integration techniques, series, polar coords. Useful but not load-bearing for drone/ML. Come back if interested.
