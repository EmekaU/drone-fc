# Building a Drone From Scratch — A Tutorial for People Who Know Nothing

> You don't need an engineering degree. You need curiosity, a soldering iron, and the willingness to be confused for a while before things click. This document explains **why** every piece exists before telling you **how** to build it.

---

## Part 0: What Even Is a Drone?

### The drone is four problems stacked in a trenchcoat.

A quadcopter flies because four motors spin four propellers. That's it. The entire complexity of a flight controller is answering one question 4,000 times per second:

> "Am I tilted wrong? If yes, which motors do I speed up to fix it?"

To answer that question, the flight controller solves four math problems, one after the other:

| Problem | What it does | Why it exists |
|---|---|---|
| **Attitude estimation** | Figures out which way the drone is tilted | The IMU (gyro + accelerometer) gives raw numbers. Those numbers are noisy, drift over time, and need to be fused into a single correct answer. |
| **PID control** | Says "you're 5° off — here's how hard to correct" | If you correct too hard, the drone oscillates. Too soft, it's sluggish. PID is the math that finds the sweet spot. |
| **Motor mixing** | Converts "tilt left" into four motor speeds | A quadcopter can't just speed up one motor. Tilting requires speeding up some motors and slowing others in a specific pattern. |
| **PWM generation** | Sends the speed commands to the ESCs as electrical pulses | ESCs don't speak English. They speak pulse widths: 1000 microseconds = stop, 2000 = full throttle. |

### Why build one yourself when you can buy a flight controller for $30?

A Betaflight flight controller works perfectly. It has better filtering than you'll write this year, better tuning than you'll achieve by hand, and costs less than the MOSFETs you'd blow up building your own ESCs.

But you won't learn what a PID controller is by flashing Betaflight. You won't understand why quaternions exist by copy-pasting a library. You won't feel the visceral satisfaction of your own code keeping a motor spinning at exactly 15,000 RPM while you tilt a breadboard in your hand.

This project teaches you:
- **Embedded C** — registers, interrupts, timers, DMA, memory-mapped I/O
- **Control theory** — PID, cascaded loops, sensor fusion
- **Electronics** — I2C, SPI, PWM, MOSFETs, power distribution
- **Real-time systems** — what "hard real-time" means and why missing a 250-microsecond deadline crashes your drone
- **Physics** — rotational kinematics, thrust-to-weight, vibration, aerodynamics

Every line of code in this tutorial runs on real hardware. There are no simulators to hide behind. When your PID oscillates, you'll hear it. When your mixer sign is wrong, you'll see the drone flip on takeoff. That's the point.

---

## Part 1: What You Already Have

You've bought the bench equipment. Here's what each item is for:

### The Brain — STM32F407 Discovery Board

Your laptop has an Intel or Apple processor running at 3 GHz with 16 GB of RAM. The Discovery board has an ARM Cortex-M4F running at 168 MHz with 192 KB of RAM.

**Why not use a Raspberry Pi?** Because a Pi runs Linux, and Linux can decide to flush its disk cache for 50 milliseconds whenever it wants. For a drone updating its control loop 4,000 times per second, a 50 ms pause means "the drone has completed 200 uncontrolled rotations into the ground." The STM32 has no operating system. Your code owns the processor. Nothing interrupts you unless you let it.

**Why this specific chip?**
- **Cortex-M4F**: The "F" means it has a hardware floating-point unit. Quaternion math and PID calculations use `float` heavily. Without the FPU, every multiplication takes 50+ CPU cycles instead of 1. Your 4 kHz loop would be impossible.
- **168 MHz**: Fast enough to run the Madgwick filter in ~200 cycles — about 1.2 microseconds, leaving plenty of time for everything else.
- **Discovery board**: Comes with a built-in ST-Link debugger/programmer. You plug it into USB, and it powers the board, programs the chip, and gives you a serial console. No external programmer needed.

### The Eyes — BMI270 IMU

IMU = Inertial Measurement Unit. It contains two sensors on one chip:

**Gyroscope** — Measures angular velocity (how fast you're rotating) in degrees per second. If you spin the board, the gyro numbers go up. If you hold it still, they go to zero.

The gyro is fast and precise for short-term motion, but it has a fatal flaw: **drift**. Even when the board is perfectly still, the gyro reports a tiny non-zero value. Integrate that tiny error over 30 seconds, and your flight controller thinks it's done a slow backflip. In flight, after 2 minutes, the drone would be convinced it's upside down.

**Accelerometer** — Measures acceleration, including gravity. When the board is flat on a table, the accelerometer reads approximately `(0, 0, 9.8)` meters/second² — gravity pulling straight down. Tilt the board, and the gravity vector tilts with it.

The accelerometer tells you which way is down, and it never drifts. But it's noisy and slow. When the drone's motors vibrate, the accelerometer readings become garbage. You can't fly on accelerometer alone.

**The fundamental insight**: Gyro is fast but drifts. Accelerometer is slow but absolute. A filter combines them — trust the gyro for rapid movement, gently correct it with the accelerometer over time. That's the Madgwick filter.

### The Muscles — ESCs and Motors (to be purchased)

**What is an ESC?** Electronic Speed Controller. It takes a low-power signal from your flight controller (a 3.3V pulse) and converts it into the high-power 3-phase AC that a brushless motor needs. An ESC is a miniature 3-phase inverter.

**What is a brushless motor?** A normal DC motor has brushes that physically touch the spinning part to deliver current. They wear out. A brushless motor has no brushes — instead, electronics switch the current through three sets of coils (phases) in sequence, creating a rotating magnetic field that the permanent magnets on the rotor chase.

**Why 2400KV?** KV is RPM per volt with no load. A 2400KV motor on a 4S battery (14.8V nominal) spins at ~35,000 RPM unloaded. Under load with a 5" prop, it settles around 25,000-30,000 RPM. Higher KV = more RPM but less torque. 2207 means the stator is 22mm wide and 7mm tall — the physical size determines how much torque (and therefore how big a prop) it can spin.

### The Nervous System — ELRS Radio Link

ELRS = ExpressLRS. It's an open-source radio protocol that sends control data from your transmitter (the controller in your hands) to the receiver on the drone. It operates at 2.4 GHz.

**Why not Bluetooth or WiFi?** Range and latency. Bluetooth range is ~10 meters. WiFi latency is unpredictable. ELRS has <5 ms latency and can reach several kilometers. For a drone, 5 ms vs 50 ms of latency is the difference between "responsive" and "unflyable."

**CRSF** = Crossfire Serial Protocol. It's the data format ELRS uses. Your flight controller receives a stream of bytes over a UART (serial port) at 420,000 bits per second, each packet containing the current positions of your transmitter's sticks.

---

## Part 2: How a Drone Actually Flies

### The four axes of control

A quadcopter controls four things simultaneously:

| Axis | What it means | How you achieve it |
|---|---|---|
| **Throttle** | Go up or down | All four motors speed up or slow down together |
| **Roll** | Tilt left or right | Left motors speed up, right slow down (or vice versa) |
| **Pitch** | Tilt forward or backward | Front motors speed up, rear slow down (or vice versa) |
| **Yaw** | Rotate in place (like a spinning top) | Two diagonal motors speed up, the other two slow down |

Roll and pitch work by creating a torque imbalance — one side lifts more than the other, and the drone tilts. Once tilted, some of the thrust points sideways, and the drone moves laterally.

Yaw works differently. Every spinning propeller creates a reaction torque on the motor — the motor wants to spin the drone in the opposite direction. On a quadcopter, two motors spin clockwise (CW) and two spin counter-clockwise (CCW). Their yaw torques cancel out. To yaw left, you speed up the CW motors and slow down the CCW motors — the net torque spins the drone.

### Quad-X motor layout

Looking down from above, the arms form an X:

```
      M1 (front-left)      M2 (front-right)
      CCW                   CW
          \                 /
           \               /
            X─────────────X
            /               \
           /                 \
      M3 (rear-left)       M4 (rear-right)
      CW                    CCW
```

M1 and M4 spin CCW. M2 and M3 spin CW. Opposite corners spin the same direction. This cancels yaw torque at hover.

### The motor mixing matrix

When your PID controller says "apply +10% roll to the right," you need to know exactly what each motor should do. For a Quad-X:

```
M1 = throttle + roll + pitch - yaw    (front-left)
M2 = throttle - roll + pitch + yaw    (front-right)
M3 = throttle + roll - pitch + yaw    (rear-left)
M4 = throttle - roll - pitch - yaw    (rear-right)
```

Let's trace an example. Throttle = 0.5 (hovering), we want +0.1 roll (tilt right), +0.0 pitch, +0.0 yaw:

```
M1 = 0.5 + 0.1 + 0.0 - 0.0 = 0.6    → speeds up (lifts left side)
M2 = 0.5 - 0.1 + 0.0 + 0.0 = 0.4    → slows down (drops right side)
M3 = 0.5 + 0.1 - 0.0 + 0.0 = 0.6    → speeds up
M4 = 0.5 - 0.1 - 0.0 - 0.0 = 0.4    → slows down
```

Left motors speed up, right motors slow down. The drone tilts right. **This is the single most common source of "drone flips on takeoff."** If any sign is wrong in the mixing matrix, the drone will immediately flip and crash. The SITL (software-in-the-loop) test — running your mixer against synthetic inputs and verifying outputs make physical sense — catches this before you ever arm a motor.

---

## Part 3: Why Quaternions Exist

### The problem with Euler angles

You could represent orientation with three angles: roll, pitch, yaw. This is intuitive. Pilots have used it for a century.

Here's why you can't: **gimbal lock.**

Tilt your phone to pitch = 90° (pointing straight up). Now try to describe a roll. Is it roll, or is it yaw? At 90° pitch, roll and yaw describe the same rotation. Your three numbers have collapsed to two degrees of freedom. Mathematically, the equations become singular — you're dividing by zero.

In a drone, if you do a flip (pitch passes through 90°), the math that converts Euler angles to motor commands breaks. The drone loses track of its orientation mid-flip.

### What a quaternion actually is

A quaternion is four numbers: `(w, x, y, z)`. Here's the intuition, stripped of 4D mysticism:

- **`w`** (the scalar part) = `cos(θ/2)` where θ is the rotation angle
- **`(x, y, z)`** (the vector part) = the rotation axis, scaled by `sin(θ/2)`

So to represent a 90° rotation around the Z-axis: `w = cos(45°) ≈ 0.707`, `x = 0`, `y = 0`, `z = sin(45°) ≈ 0.707`. Quaternion: `(0.707, 0, 0, 0.707)`.

A quaternion always has exactly three degrees of freedom (because `w² + x² + y² + z² = 1` for a unit quaternion — that one constraint turns 4 numbers into 3 independent values). Gimbal lock is mathematically impossible.

### The two things you need to do with quaternions

**1. Compose two rotations** — multiply two quaternions:

If quaternion `q1` represents "tilt forward 30°" and `q2` represents "roll right 20°", then `q_result = quat_mult(q2, q1)` represents "tilt forward 30° then roll right 20°". Quaternion multiplication is NOT commutative — order matters, just like physical rotations.

The multiplication rule (don't memorize this, you'll implement it once):

```
Given q = (w1, x1, y1, z1) and r = (w2, x2, y2, z2):

q * r = (
    w1*w2 - x1*x2 - y1*y2 - z1*z2,
    w1*x2 + x1*w2 + y1*z2 - z1*y2,
    w1*y2 - x1*z2 + y1*w2 + z1*x2,
    w1*z2 + x1*y2 - y1*x2 + z1*w2
)
```

**2. Rotate a vector** — apply a quaternion to a 3D point:

To rotate vector `v` by quaternion `q`, you compute: `q * (0, v) * q_inverse`. The middle term treats the vector as a quaternion with `w=0`. The result's `(x, y, z)` components are your rotated vector.

### What about the fourth dimension?

A quaternion is mathematically a 4D number (like a complex number has 2 dimensions). The 3Blue1Brown video visualizes this beautifully. But for this project, you don't need the 4D intuition. You need:

- A quaternion stores a rotation
- Multiply two quaternions = compose two rotations
- Multiply quaternion by vector = rotate the vector
- No gimbal lock, ever

That's it. Implement those two functions, test them in Python with known rotations (90° around Z should map `(1,0,0)` to `(0,1,0)`), and you're done with quaternions.

---

## Part 4: How the Madgwick Filter Works

### The two inputs

**Gyro** → measures angular velocity `(gx, gy, gz)` in radians per second. If you know your orientation `q` at time `t`, and the gyro tells you how fast you're rotating, you can predict your orientation at time `t + dt`:

```
q_dot = 0.5 * q * (0, gx, gy, gz)     // the derivative of a quaternion
q_new = q + q_dot * dt                  // Euler integration step
```

This is called **gyro integration**. It's fast, responsive, and works during aggressive maneuvers. But it drifts — every small gyro bias error accumulates forever.

**Accelerometer** → measures `(ax, ay, az)` including gravity. When the drone isn't accelerating (hovering or slow movement), the accelerometer points to gravity. From the gravity vector, you can compute what the "down" direction is, and from that, you can derive what the reference quaternion should be.

But the accelerometer is noisy (motor vibrations look like acceleration) and useless during aggressive flight (centripetal acceleration during a flip confuses it entirely).

### The fusion: gradient descent correction

Madgwick's insight: treat the gyro integration as the "prediction" step, and use the accelerometer to compute a "correction" step.

1. **Predict**: Integrate the gyro to get `q_gyro`
2. **Measure error**: From `q_gyro`, compute what the gravity vector should be. Compare it to what the accelerometer actually measures. The difference is an error function `f(q)`.
3. **Compute gradient**: Calculate how `f(q)` changes as you change `q` — this is the Jacobian `J(q)`. The gradient `∇f = Jᵀ * f` tells you which direction to nudge `q` to reduce the error.
4. **Fuse**: `q_new = q_gyro - β * (∇f / |∇f|) * dt`

The parameter **β** (beta) controls how much you trust the accelerometer. High β = trust the accelerometer more (corrects drift faster, but noisier). Low β = trust the gyro more (smoother, but drifts). Madgwick recommends β ≈ 0.041 for typical IMUs (the BMI270's lower noise lets you go lower).

The actual algorithm in Madgwick's paper Section 4 is about 20 lines of arithmetic. It contains no matrices, no Kalman gain, no covariance. It's a gradient descent on one error function. You will port it directly.

### Why not a Kalman filter?

A Kalman filter is mathematically optimal if you know the noise characteristics of your sensors perfectly. It's also 10× more code, requires matrix inversions on every iteration, and needs careful tuning of process and measurement covariance matrices.

For a drone running at 4 kHz on a 168 MHz microcontroller, Madgwick is the pragmatic choice: minimal CPU, minimal tuning, well-tested in the drone community. The STM32F4's FPU runs the full Madgwick update in about 200 cycles — 1.2 microseconds.

---

## Part 5: PID Control — The Three Terms

### The problem PID solves

Your drone is at 15° pitch. You want it at 0° (level). How much correction do you apply?

Too little → the drone slowly drifts back to level, sluggish and unresponsive.
Too much → the drone overshoots, oscillates, and crashes.
Just right → snappy correction that settles exactly at 0° without oscillating.

PID is a formula that computes the "just right" correction.

### The three terms, with physical analogies

**P — Proportional**: "I'm far off, correct hard."

```
P_out = Kp * error
```

If you're 15° off, apply a big correction. If you're 1° off, apply a small one. `Kp` is a tuning knob — how aggressive are you?

**Physical analogy**: A spring. The farther you stretch it, the harder it pulls back. A spring with only P will oscillate forever — it has no damping.

**D — Derivative**: "I'm approaching the target, slow down."

```
D_out = Kd * (error - previous_error) / dt
```

The derivative is the rate of change of the error. If the error is shrinking quickly (you're approaching the setpoint), D opposes the movement — it acts as a brake. D prevents overshoot.

**Physical analogy**: Friction or a shock absorber. It resists velocity, not position. Without D, P alone overshoots and oscillates. With D, the system settles smoothly.

**I — Integral**: "There's been a small error for a long time, fix it."

```
I_out = Ki * ∫ error dt
```

The integral accumulates error over time. If the drone has been 1° off for 3 seconds, the I term grows and grows until the error is zero. I cancels steady-state offsets — like a slight weight imbalance, or wind pushing the drone consistently in one direction.

**Physical analogy**: Your patience. A small persistent annoyance that eventually forces action. Without I, the drone might hover at 2° tilt forever and you'd never notice until you tried to fly forward and it drifted.

### The cascade structure

Your flight controller actually runs **two nested PID loops**:

```
RC command (desired rate)
       │
       ▼
┌─────────────────┐
│  ANGLE PID      │  ← Outer loop: 500 Hz
│  Error = target │     "I want to be at 15° pitch"
│  angle - actual │
│  angle          │
└────────┬────────┘
         │ outputs: desired rotation rate
         ▼
┌─────────────────┐
│  RATE PID       │  ← Inner loop: 4 kHz
│  Error = desired│     "I need to rotate at 300°/s"
│  rate - actual  │
│  rate (gyro)    │
└────────┬────────┘
         │ outputs: motor correction
         ▼
     Motor mixer
```

Why two loops? Because angular rate changes 8× faster than angle. The rate loop needs to run at 4 kHz to keep up with motor dynamics. The angle loop can run slower (500 Hz) because angular position changes slower.

The angle loop says "I want 15° pitch." The rate loop says "OK, here's how fast to rotate to get there." The gyro directly measures rate, so the inner loop gets immediate feedback.

### The tuning recipe

1. **Set Ki = 0, Kd = 0.** Increase Kp until the drone oscillates. Back off to 60-70% of that value.
2. **Increase Kd** until oscillations stop. The drone should feel "locked in" — it stops exactly where you tell it to.
3. **Increase Ki** slowly. Just enough to hold angle against wind and weight imbalance. Too much Ki causes slow oscillations (integral windup).

### Anti-windup

If the motor is saturated at 100% throttle but still can't achieve the desired rate (e.g., you commanded a 900°/s flip that the motors can't physically produce), the I term will keep accumulating error forever. When the saturation ends, the I term is enormous and causes a violent correction.

The fix: **clamp the integral term.** If the output is saturated, stop accumulating I. Simple and essential.

---

## Part 6: How ESCs and Brushless Motors Actually Work

### The problem: DC in, three-phase AC out

Your battery provides DC (direct current) — electrons flow in one direction at a constant voltage. A brushless motor requires three-phase AC (alternating current) — three wires, each getting a sinusoidal or trapezoidal voltage waveform, 120° out of phase with each other. The ESC generates this.

### The half-bridge

The fundamental building block: two MOSFETs (switches) in series between VBAT and GND. The midpoint connects to one motor phase.

```
   VBAT
    │
 ┌──┴──┐
 │  Q1 │  High-side MOSFET
 └──┬──┘
    ├────────── Motor phase A
 ┌──┴──┐
 │  Q2 │  Low-side MOSFET
 └──┬──┘
    │
   GND
```

- **Q1 on, Q2 off**: Phase A = VBAT → current flows into the motor
- **Q1 off, Q2 on**: Phase A = GND → current flows out of the motor
- **Both off**: Phase A floats (used during commutation dead-time)
- **Both on**: **Never do this.** It shorts VBAT directly to GND through the MOSFETs. The MOSFETs instantly vaporize. This is called "shoot-through."

Three half-bridges (one per phase) = 6 MOSFETs total per ESC.

### Commutation

A brushless motor has permanent magnets on the rotor and electromagnets (coils) on the stator. By energizing the coils in sequence, you create a rotating magnetic field. The magnets chase it.

The sequence for one electrical revolution (simplified):

| Step | Phase A | Phase B | Phase C |
|---|---|---|---|
| 1 | VBAT | GND | Float |
| 2 | VBAT | Float | GND |
| 3 | Float | VBAT | GND |
| 4 | GND | VBAT | Float |
| 5 | GND | Float | VBAT |
| 6 | Float | GND | VBAT |

This is called **six-step commutation** or **trapezoidal control**. The BLHeli_S firmware does exactly this, but much faster and smarter — it uses the back-EMF from the floating phase to detect when the rotor has moved past the magnet and it's time to commutate. This is called **sensorless control** (no Hall effect sensors needed).

### Why BLHeli_S exists and why you buy it pre-flashed

BLHeli_S is open-source ESC firmware optimized for multirotors. It handles:

- Sensorless commutation with BEMF zero-crossing detection
- Motor startup (open-loop ramp-up before BEMF is detectable)
- PWM input decoding (1000-2000 µs standard, or DShot digital protocol)
- Bidirectional DShot (the ESC can report RPM back to the flight controller)
- Timing advance, demag compensation, temperature protection

Writing your own ESC firmware is a separate project equal in scope to the flight controller. Buying pre-flashed BLHeli_S ESCs means you focus on the flight controller — the part you're actually building.

### PWM: How the flight controller tells the ESC what to do

The flight controller sends a pulse to the ESC on a signal wire:

- **1000 microseconds** (1 ms) pulse width = 0% throttle, motors stopped
- **1500 µs** = 50% throttle
- **2000 µs** = 100% throttle

This pulse repeats at a fixed frequency — typically 400 Hz for multirotors (a new pulse every 2.5 ms). The ESC measures the pulse width and sets its output accordingly.

On the STM32, you generate PWM using a timer. Timer 1 (TIM1) is a 16-bit hardware timer connected to specific GPIO pins (PA8, PA9, PA10, PA11 for the Discovery). You configure it once, set a duty cycle register, and the hardware generates the pulse automatically — no CPU cycles wasted in a loop.

---

## Part 7: Firmware Architecture — What Runs When

### Bare-metal superloop with a timer ISR

Your code has two contexts:

**1. The superloop** (in `main()`): Runs once at startup, sets up peripherals (I2C, SPI, timers, UART), then enters an infinite loop. The loop handles slow tasks: reading the radio receiver, logging to SD card, checking battery voltage. It runs whenever the processor is idle.

**2. The TIM2 interrupt service routine (ISR)**: Fires exactly 4,000 times per second (every 250 µs). The ISR:
1. Reads the BMI270 gyro data (SPI at 8 MHz — 2 µs)
2. Runs the Madgwick filter update (~1.2 µs)
3. Runs the rate PID loop (~5 µs)
4. Every 8th call (500 Hz), runs the angle PID loop
5. Runs the motor mixer (~2 µs)
6. Updates the PWM duty cycles (hardware auto-applies at the next period)

Total ISR execution: ~15 µs. In a 250 µs window, that's 6% CPU load. The remaining 94% goes to the superloop.

**Why an ISR and not a thread?** There is no operating system. An ISR is a hardware-triggered function that interrupts whatever the CPU is doing. The timer peripheral counts clock cycles, and when it hits a threshold, it triggers the ISR. This is guaranteed timing — no scheduler, no context switches, no jitter. For a flight controller, jitter in the control loop timing translates directly to instability.

**Why 4 kHz?** Motor dynamics change significantly in less than 1 millisecond. At 30,000 RPM, a motor completes one revolution every 2 ms. Your control loop must be faster than the thing it's controlling — at least 5-10× faster. 4 kHz means a new correction every 250 µs, or roughly 8 corrections per motor revolution.

### Memory map — registers, not variables

On a normal computer, you write `digitalWrite(pin, HIGH)` and the operating system eventually sets a voltage. On bare metal, you write directly to hardware registers:

```c
// Set PA8 (TIM1_CH1) to high
GPIOA->BSRR = GPIO_BSRR_BS8;  // Bit Set/Reset Register, set bit 8

// Configure TIM1 for 400 Hz PWM
TIM1->PSC = 84 - 1;       // Prescaler: 84 MHz / 84 = 1 MHz timer clock
TIM1->ARR = 2500 - 1;     // Auto-reload: 1 MHz / 2500 = 400 Hz
TIM1->CCR1 = 1500;        // Capture/Compare: 1500 µs pulse = 50% throttle
```

Every register has an address. `GPIOA->BSRR` is at `0x40020018`. The `->` dereferences a pointer to that address. The compiler generates a single `STR` (store) instruction. There is no function call, no stack frame, no safety check. It's raw.

This is intimidating at first, but liberating once it clicks. You have absolute control. Nothing happens unless you make it happen.

### The HAL (Hardware Abstraction Layer)

STM32 provides the HAL library — functions like `HAL_I2C_Master_Transmit()` that wrap the register manipulation. The HAL adds overhead (function calls, error checking, timeout handling), but it's the standard way to use STM32 peripherals and it's well-tested.

For the flight controller ISR, you'll use a mix: HAL for initialization (where readability matters), direct register access for the hot path (where every cycle counts). The SPI read in the ISR, for example, will use LL (Low Layer) functions or direct register writes to minimize overhead.

---

## Part 8: Tutorial — Python Simulation Phase

Before touching hardware, you simulate everything in Python. This is free, instant, and catches math errors that would crash a physical drone.

### Step 1: Quaternion Library

Create `math/quaternion.py`:

```python
import numpy as np

def quat_multiply(q, r):
    """Multiply two quaternions. q*r means rotation r then rotation q."""
    w1, x1, y1, z1 = q
    w2, x2, y2, z2 = r
    return (
        w1*w2 - x1*x2 - y1*y2 - z1*z2,
        w1*x2 + x1*w2 + y1*z2 - z1*y2,
        w1*y2 - x1*z2 + y1*w2 + z1*x2,
        w1*z2 + x1*y2 - y1*x2 + z1*w2
    )

def quat_rotate_vector(q, v):
    """Rotate a 3D vector v by quaternion q."""
    qv = (0.0, v[0], v[1], v[2])
    q_inv = (q[0], -q[1], -q[2], -q[3])
    result = quat_multiply(quat_multiply(q, qv), q_inv)
    return np.array([result[1], result[2], result[3]])

def quat_from_axis_angle(axis, angle_rad):
    """Create quaternion representing rotation by angle_rad around axis."""
    axis = np.array(axis, dtype=float)
    axis = axis / np.linalg.norm(axis)
    half = angle_rad / 2.0
    return (np.cos(half), axis[0]*np.sin(half), axis[1]*np.sin(half), axis[2]*np.sin(half))

def quat_to_euler(q):
    """Convert quaternion to roll, pitch, yaw (ZYX convention)."""
    w, x, y, z = q
    # Roll (x-axis rotation)
    sinr = 2.0 * (w*x + y*z)
    cosr = 1.0 - 2.0 * (x*x + y*y)
    roll = np.arctan2(sinr, cosr)
    # Pitch (y-axis rotation)
    sinp = 2.0 * (w*y - z*x)
    if abs(sinp) >= 1.0:
        pitch = np.copysign(np.pi/2, sinp)
    else:
        pitch = np.arcsin(sinp)
    # Yaw (z-axis rotation)
    siny = 2.0 * (w*z + x*y)
    cosy = 1.0 - 2.0 * (y*y + z*z)
    yaw = np.arctan2(siny, cosy)
    return np.array([roll, pitch, yaw])
```

**Test it immediately:**

```python
# Rotate (1,0,0) by 90 degrees around Z-axis → should become (0,1,0)
q = quat_from_axis_angle([0,0,1], np.pi/2)  # 90 degrees
v = np.array([1.0, 0.0, 0.0])
result = quat_rotate_vector(q, v)
print(f"Expected (0,1,0), got {result}")
```

If this test doesn't produce `(0, 1, 0)` within floating-point tolerance, something is wrong with your quat_multiply. Fix it before moving on. The most common bug is getting the multiplication order wrong (it's `q*result`, not `result*q` — quaternion multiplication is not commutative).

### Step 2: Madgwick Filter

Create `ahrs/madgwick.py`:

```python
import numpy as np
from math.quaternion import quat_multiply, quat_to_euler

class MadgwickAHRS:
    def __init__(self, beta=0.041):
        self.beta = beta
        self.q = np.array([1.0, 0.0, 0.0, 0.0])  # identity quaternion

    def update(self, gx, gy, gz, ax, ay, az, dt):
        """
        gx, gy, gz: gyroscope in rad/s
        ax, ay, az: accelerometer in g (1.0 = 9.81 m/s²)
        dt: time step in seconds
        Updates self.q in place.
        """
        q1, q2, q3, q4 = self.q  # w, x, y, z

        # Normalize accelerometer measurement
        norm = np.sqrt(ax*ax + ay*ay + az*az)
        if norm == 0:
            return
        ax, ay, az = ax/norm, ay/norm, az/norm

        # --- Gradient descent correction from accelerometer ---
        # Error function: difference between estimated gravity and measured gravity
        # f(q, a) = [2*(q2*q4 - q1*q3) - ax,
        #            2*(q1*q2 + q3*q4) - ay,
        #            2*(0.5 - q2^2 - q3^2) - az]

        # Gradient (Jacobian transpose * error)
        # Derived analytically in Madgwick's paper, simplified for accel only
        _2q1 = 2.0 * q1
        _2q2 = 2.0 * q2
        _2q3 = 2.0 * q3
        _2q4 = 2.0 * q4
        _4q1 = 4.0 * q1
        _4q2 = 4.0 * q2
        _4q3 = 4.0 * q3

        # f vector (objective function)
        f1 = _2q2*q4 - _2q1*q3 - ax
        f2 = _2q1*q2 + _2q3*q4 - ay
        f3 = 1.0 - _2q2*q2 - _2q3*q3 - az

        # Jacobian transpose * f (the gradient)
        s1 = -_2q3*f1 + _2q2*f2
        s2 =  _2q4*f1 + _2q1*f2 - _4q2*f3
        s3 = -_2q1*f1 + _2q4*f2 - _4q3*f3
        s4 =  _2q2*f1 + _2q3*f2

        # Normalize gradient
        norm_grad = np.sqrt(s1*s1 + s2*s2 + s3*s3 + s4*s4)
        if norm_grad == 0:
            return
        s1, s2, s3, s4 = s1/norm_grad, s2/norm_grad, s3/norm_grad, s4/norm_grad

        # --- Gyroscope integration ---
        # q_dot = 0.5 * q * omega
        q_dot_w = 0.5 * (-q2*gx - q3*gy - q4*gz)
        q_dot_x = 0.5 * ( q1*gx + q3*gz - q4*gy)
        q_dot_y = 0.5 * ( q1*gy - q2*gz + q4*gx)
        q_dot_z = 0.5 * ( q1*gz + q2*gy - q3*gx)

        # --- Fuse ---
        # q_new = q + (q_dot - beta * gradient) * dt
        self.q[0] += (q_dot_w - self.beta * s1) * dt
        self.q[1] += (q_dot_x - self.beta * s2) * dt
        self.q[2] += (q_dot_y - self.beta * s3) * dt
        self.q[3] += (q_dot_z - self.beta * s4) * dt

        # Normalize quaternion
        norm_q = np.linalg.norm(self.q)
        self.q /= norm_q

    def get_euler(self):
        return quat_to_euler(self.q)
```

**Test it with synthetic data:**

```python
import numpy as np
import matplotlib.pyplot as plt
from ahrs.madgwick import MadgwickAHRS

# Simulate a sinusoidal pitch motion
t = np.arange(0, 10, 0.002)  # 10 seconds at 500 Hz (matches angle loop)
dt = 0.002

ahrs = MadgwickAHRS(beta=0.041)
pitch_estimate = []

for i in range(len(t)):
    # Simulate: drone pitches ±20° at 1 Hz
    true_pitch = 20.0 * np.sin(2 * np.pi * 1.0 * t[i])
    true_pitch_rate = 20.0 * 2 * np.pi * np.cos(2 * np.pi * 1.0 * t[i])

    # Gyro: measures pitch rate + small bias + noise
    gy = np.radians(true_pitch_rate) + 0.01 + np.random.normal(0, 0.002)

    # Accel: gravity tilts with pitch + vibration noise
    ax = np.sin(np.radians(true_pitch)) + np.random.normal(0, 0.05)
    ay = 0.0 + np.random.normal(0, 0.05)
    az = np.cos(np.radians(true_pitch)) + np.random.normal(0, 0.05)

    ahrs.update(0, gy, 0, ax, ay, az, dt)
    roll, pitch, yaw = ahrs.get_euler()
    pitch_estimate.append(np.degrees(pitch))

plt.plot(t, 20.0 * np.sin(2*np.pi*1.0*t), 'b-', label='True pitch')
plt.plot(t, pitch_estimate, 'r--', label='Madgwick estimate')
plt.legend()
plt.xlabel('Time (s)')
plt.ylabel('Pitch (degrees)')
plt.show()
```

**What to look for:** The red dashed line should track the blue solid line closely. There will be some noise and a slight delay — that's the filter's tradeoff between responsiveness and smoothness. If the red line drifts away from the blue line over time, your Madgwick implementation has a bug (most likely: the quaternion isn't being normalized, or the gradient sign is flipped).

### Step 3: PID Controller

Create `control/pid.py`:

```python
class PIDController:
    def __init__(self, kp, ki, kd, output_min=-1.0, output_max=1.0):
        self.kp = kp
        self.ki = ki
        self.kd = kd
        self.output_min = output_min
        self.output_max = output_max
        self.integral = 0.0
        self.prev_error = 0.0

    def update(self, setpoint, measurement, dt):
        """setpoint: desired value, measurement: actual value, dt: time step"""
        error = setpoint - measurement

        # Proportional
        p_out = self.kp * error

        # Integral with anti-windup
        self.integral += error * dt
        # Clamp integral to prevent windup
        self.integral = max(min(self.integral, self.output_max), self.output_min)
        i_out = self.ki * self.integral

        # Derivative (on measurement, not error — avoids derivative kick)
        derivative = (measurement - self.prev_error) / dt if dt > 0 else 0.0
        d_out = -self.kd * derivative  # Negative: D opposes change

        self.prev_error = measurement

        # Sum and clamp
        output = p_out + i_out + d_out
        output = max(min(output, self.output_max), self.output_min)
        return output

    def reset(self):
        self.integral = 0.0
        self.prev_error = 0.0
```

**Why derivative on measurement, not error?**

If you take the derivative of the error, and the setpoint changes suddenly (e.g., you snap the stick from 0° to 30°), the error jumps instantly. The derivative of a step is infinite — you get a massive spike in motor output. This is called "derivative kick." Taking the derivative of measurement instead (which changes smoothly) eliminates the spike while still providing damping.

**Test it — the pendulum simulator (hard checkpoint):**

```python
import numpy as np
import matplotlib.pyplot as plt
from control.pid import PIDController

# Simulate a 1D pendulum (like a drone rotating about one axis)
# Physics: I * theta_ddot = -m*g*L*sin(theta) + u
# Simplified: theta_ddot = -g/L * sin(theta) + u/I

class Pendulum:
    def __init__(self, theta=0.0, omega=0.0):
        self.theta = theta        # angle (radians)
        self.omega = omega        # angular velocity (rad/s)
        self.g = 9.81             # gravity
        self.L = 1.0              # length (m)
        self.I = 1.0              # moment of inertia

    def step(self, torque, dt):
        alpha = -self.g/self.L * np.sin(self.theta) + torque/self.I
        self.omega += alpha * dt
        self.theta += self.omega * dt
        return self.theta, self.omega

# Tune these by hand — this is the entire exercise
pid = PIDController(kp=8.0, ki=0.5, kd=2.0)
pendulum = Pendulum(theta=np.radians(10.0))  # Start at 10° offset

dt = 0.002  # 500 Hz
t = np.arange(0, 5, dt)
theta_history = []
setpoint = 0.0

for time in t:
    theta, omega = pendulum.step(torque, dt)
    torque = pid.update(setpoint, theta, dt)
    theta_history.append(np.degrees(theta))

plt.plot(t, theta_history)
plt.axhline(y=0, color='k', linestyle='--')
plt.xlabel('Time (s)')
plt.ylabel('Angle (degrees)')
plt.title('PID Pendulum Response')

# Check the hard checkpoint conditions
steady_state = theta_history[-1000:]  # Last 2 seconds
max_steady_error = max(abs(s) for s in steady_state)
recovery_time = next((t[i] for i, th in enumerate(theta_history)
                      if abs(th) < 0.5), None)
print(f"Max steady-state error: {max_steady_error:.2f}° (target: < ±0.5°)")
print(f"Recovery to ±0.5°: {recovery_time:.2f}s (target: < 1.0s)")
plt.show()
```

**Hard checkpoint:** Your pendulum must:
- Hold the setpoint within ±0.5° at steady state
- Recover from a 10° disturbance in under 1 second
- Not oscillate (no visible ringing in the plot)

If it doesn't pass, debug in Python. Change Kp, Kd, Ki one at a time. Watch what each does. Once it passes, you understand PID well enough to tune a real drone.

**Tuning intuition you should develop:**
- Increase Kp until you see oscillation, then cut to 60% → that's your P
- Increase Kd until oscillations die → that's your D
- Increase Ki slowly until steady-state error vanishes → that's your I
- If the trace wiggles around the setpoint without settling: too much P or too little D
- If it settles but drifts slowly back: too little I
- If it slowly oscillates with a long period: too much I (integral windup)

### Step 4: Motor Mixer + SITL

Create `control/mixer.py`:

```python
import numpy as np

def mix_quadx(throttle, roll, pitch, yaw):
    """
    Quad-X motor mixing.
    throttle, roll, pitch, yaw: [-1.0, 1.0] or [0.0, 1.0] for throttle
    Returns: [m1, m2, m3, m4] each in [0.0, 1.0]
    """
    m1 = throttle + roll + pitch - yaw
    m2 = throttle - roll + pitch + yaw
    m3 = throttle + roll - pitch + yaw
    m4 = throttle - roll - pitch - yaw

    # Clamp to valid range
    m1 = max(0.0, min(1.0, m1))
    m2 = max(0.0, min(1.0, m2))
    m3 = max(0.0, min(1.0, m3))
    m4 = max(0.0, min(1.0, m4))
    return np.array([m1, m2, m3, m4])
```

Create `sim/sitl.py` — Software In The Loop:

```python
import numpy as np
from math.quaternion import quat_from_axis_angle, quat_rotate_vector
from ahrs.madgwick import MadgwickAHRS
from control.pid import PIDController
from control.mixer import mix_quadx

# Simulate a drone responding to a pitch-forward command
dt = 0.00025  # 4 kHz (rate loop)
ahrs = MadgwickAHRS(beta=0.041)

# PID controllers
rate_pid = PIDController(kp=0.15, ki=0.02, kd=0.01)
angle_pid = PIDController(kp=10.0, ki=0.1, kd=0.0)

# Drone state
pitch = np.radians(5.0)  # Start at 5° pitch
pitch_rate = 0.0
throttle = 0.5
desired_pitch = np.radians(0.0)  # Want to be level

t = np.arange(0, 2, dt)
motor_outputs = np.zeros((len(t), 4))

for i, time in enumerate(t):
    # --- IMU simulation (simplified) ---
    # Gyro measures pitch rate
    gy = pitch_rate + np.random.normal(0, 0.001)
    # Accel measures gravity tilted by pitch
    ax = np.sin(pitch) + np.random.normal(0, 0.01)
    ay = 0.0
    az = np.cos(pitch) + np.random.normal(0, 0.01)

    # --- Madgwick update ---
    ahrs.update(0, gy, 0, ax, ay, az, dt)
    roll, pitch_est, yaw_est = ahrs.get_euler()

    # --- Angle PID (every 8th cycle = 500 Hz) ---
    if i % 8 == 0:
        desired_rate = angle_pid.update(desired_pitch, pitch_est, dt * 8)
    else:
        desired_rate = desired_rate if 'desired_rate' in locals() else 0.0

    # --- Rate PID ---
    roll_cmd = 0.0
    pitch_cmd = rate_pid.update(desired_rate, pitch_rate, dt)
    yaw_cmd = 0.0

    # --- Mixer ---
    motors = mix_quadx(throttle, roll_cmd, pitch_cmd, yaw_cmd)
    motor_outputs[i] = motors

    # --- Drone physics (simplified: pitch responds to motor differential) ---
    motor_diff = (motors[0] + motors[2]) - (motors[1] + motors[3])  # front - rear
    pitch_accel = motor_diff * 50.0  # Scale factor (how much torque the motors produce)
    pitch_rate += pitch_accel * dt
    pitch += pitch_rate * dt

# Verify: at +5° pitch, rear motors should speed up, front slow down
# M1 (front-left) + M2 (front-right) vs M3 (rear-left) + M4 (rear-right)
front_avg = (motor_outputs[0,0] + motor_outputs[0,1]) / 2
rear_avg  = (motor_outputs[0,2] + motor_outputs[0,3]) / 2
print(f"Front motors avg: {front_avg:.3f}, Rear motors avg: {rear_avg:.3f}")
print(f"Expected: rear > front (pushing nose down to correct +5° pitch)")

import matplotlib.pyplot as plt
plt.plot(t, motor_outputs[:, 0], label='M1 (front-left)')
plt.plot(t, motor_outputs[:, 1], label='M2 (front-right)')
plt.plot(t, motor_outputs[:, 2], label='M3 (rear-left)')
plt.plot(t, motor_outputs[:, 3], label='M4 (rear-right)')
plt.legend()
plt.xlabel('Time (s)')
plt.ylabel('Motor output [0-1]')
plt.title('SITL: Motor response to +5° pitch error')
plt.show()
```

**What this test verifies:**

The drone starts at +5° pitch (nose up). To correct, the rear motors must speed up and the front motors must slow down. Your plot should show M3 and M4 above M1 and M2. If the opposite happens (front speeds up), you have a sign error in the mixer — the drone will flip backward on first throttle-up.

This is the most important test in the entire project. **Do not flash hardware until the SITL produces correct motor directions for all four axes (pitch, roll, yaw, and throttle).**

---

## Part 9: Tutorial — Porting to C (Discovery Board)

### Toolchain setup (macOS)

```bash
# Install the ARM compiler and debug tools
brew install arm-none-eabi-gcc openocd

# Verify
arm-none-eabi-gcc --version
openocd --version
```

### Project structure

```
drone-fc/
├── Makefile
├── src/
│   ├── main.c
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
└── build/
```

### quaternion.c — your first embedded C module

```c
// math/quaternion.h
#ifndef QUATERNION_H
#define QUATERNION_H

typedef struct {
    float w, x, y, z;
} Quaternion;

void quat_multiply(const Quaternion* q, const Quaternion* r, Quaternion* result);
void quat_rotate_vector(const Quaternion* q, const float v[3], float result[3]);
void quat_from_axis_angle(const float axis[3], float angle_rad, Quaternion* result);
void quat_to_euler(const Quaternion* q, float* roll, float* pitch, float* yaw);
float quat_normalize(Quaternion* q);

#endif
```

```c
// math/quaternion.c
#include "quaternion.h"
#include <math.h>

void quat_multiply(const Quaternion* q, const Quaternion* r, Quaternion* result) {
    result->w = q->w*r->w - q->x*r->x - q->y*r->y - q->z*r->z;
    result->x = q->w*r->x + q->x*r->w + q->y*r->z - q->z*r->y;
    result->y = q->w*r->y - q->x*r->z + q->y*r->w + q->z*r->x;
    result->z = q->w*r->z + q->x*r->y - q->y*r->x + q->z*r->w;
}

void quat_rotate_vector(const Quaternion* q, const float v[3], float result[3]) {
    Quaternion qv = {0.0f, v[0], v[1], v[2]};
    Quaternion q_inv = {q->w, -q->x, -q->y, -q->z};
    Quaternion temp, rotated;
    quat_multiply(q, &qv, &temp);
    quat_multiply(&temp, &q_inv, &rotated);
    result[0] = rotated.x;
    result[1] = rotated.y;
    result[2] = rotated.z;
}

void quat_from_axis_angle(const float axis[3], float angle_rad, Quaternion* result) {
    float half = angle_rad * 0.5f;
    float s = sinf(half);
    // Assume axis is already normalized
    result->w = cosf(half);
    result->x = axis[0] * s;
    result->y = axis[1] * s;
    result->z = axis[2] * s;
}

void quat_to_euler(const Quaternion* q, float* roll, float* pitch, float* yaw) {
    float w = q->w, x = q->x, y = q->y, z = q->z;

    // Roll (x-axis)
    float sinr = 2.0f * (w*x + y*z);
    float cosr = 1.0f - 2.0f * (x*x + y*y);
    *roll = atan2f(sinr, cosr);

    // Pitch (y-axis)
    float sinp = 2.0f * (w*y - z*x);
    if (fabsf(sinp) >= 1.0f)
        *pitch = copysignf(M_PI_2, sinp);
    else
        *pitch = asinf(sinp);

    // Yaw (z-axis)
    float siny = 2.0f * (w*z + x*y);
    float cosy = 1.0f - 2.0f * (y*y + z*z);
    *yaw = atan2f(siny, cosy);
}

float quat_normalize(Quaternion* q) {
    float norm = sqrtf(q->w*q->w + q->x*q->x + q->y*q->y + q->z*q->z);
    if (norm > 0.0f) {
        float inv = 1.0f / norm;
        q->w *= inv;
        q->x *= inv;
        q->y *= inv;
        q->z *= inv;
    }
    return norm;
}
```

**Key C things to notice:**
- `float` instead of `double` — the FPU is single-precision. Using `double` is 10× slower (software emulation).
- `const` on input pointers — tells the compiler and the reader "I won't modify this." Prevents bugs.
- `*result` passed as output — C doesn't return structs efficiently on ARM. Output parameters avoid stack copies.
- `sinf`, `cosf`, `atan2f` — the `f` suffix means `float` versions. On the M4F, these are single hardware instructions.

### main.c — the skeleton

```c
// src/main.c
#include <stdio.h>
#include <math.h>
#include "math/quaternion.h"
#include "ahrs/madgwick.h"
#include "control/pid.h"
#include "control/mixer.h"

// Global state
static Quaternion attitude = {1.0f, 0.0f, 0.0f, 0.0f};
static PIDState rate_pid_x, rate_pid_y, rate_pid_z;
static PIDState angle_pid_x, angle_pid_y;

// Forward declarations
void SystemClock_Config(void);
void USART2_Init(void);
void TIM2_Init(void);

int main(void) {
    // Initialize hardware
    SystemClock_Config();  // Set CPU to 168 MHz
    USART2_Init();         // Serial for debugging
    TIM2_Init();           // 4 kHz control loop timer

    // Initialize PID controllers
    pid_init(&rate_pid_x, 0.15f, 0.02f, 0.01f, -1.0f, 1.0f);
    pid_init(&rate_pid_y, 0.15f, 0.02f, 0.01f, -1.0f, 1.0f);
    pid_init(&rate_pid_z, 0.20f, 0.05f, 0.005f, -1.0f, 1.0f);
    pid_init(&angle_pid_x, 10.0f, 0.1f, 0.0f, -8.72f, 8.72f);  // ±500°/s
    pid_init(&angle_pid_y, 10.0f, 0.1f, 0.0f, -8.72f, 8.72f);

    printf("DroneFC ready. Waiting for IMU...\r\n");

    while (1) {
        // Superloop: handle slow tasks
        // - Check CRSF receiver for new frames
        // - Update battery voltage telemetry
        // - Write blackbox data to SD card
        // - Toggle status LED

        // Everything fast happens in the TIM2 ISR (below)
    }
}

// Called 4000 times per second by TIM2
void TIM2_IRQHandler(void) {
    // Clear interrupt flag
    TIM2->SR &= ~TIM_SR_UIF;

    // 1. Read gyro data from BMI270
    float gx = 0, gy = 0, gz = 0;
    float ax = 0, ay = 0, az = 0;
    // bmi270_read(&gx, &gy, &gz, &ax, &ay, &az);

    // 2. Madgwick update
    madgwick_update(gx, gy, gz, ax, ay, az, 0.00025f, &attitude);

    // 3. Convert to Euler (for angle PID)
    float roll, pitch, yaw;
    quat_to_euler(&attitude, &roll, &pitch, &yaw);

    // 4. Angle PID (every 8th call = 500 Hz)
    static uint8_t angle_counter = 0;
    static float angle_out_x = 0, angle_out_y = 0;

    if (++angle_counter >= 8) {
        angle_counter = 0;
        angle_out_x = pid_update(&angle_pid_x, 0.0f, roll, 0.002f);
        angle_out_y = pid_update(&angle_pid_y, 0.0f, pitch, 0.002f);
    }

    // 5. Rate PID (every call, 4 kHz)
    float roll_out  = pid_update(&rate_pid_x, angle_out_x, gx, 0.00025f);
    float pitch_out = pid_update(&rate_pid_y, angle_out_y, gy, 0.00025f);
    float yaw_out   = pid_update(&rate_pid_z, 0.0f, gz, 0.00025f);

    // 6. Motor mixing
    float throttle = 0.0f;  // From CRSF (0.0 while testing)
    float motors[4];
    mix_quadx(throttle, roll_out, pitch_out, yaw_out, motors);

    // 7. Update PWM outputs
    // motor_set(0, motors[0]);
    // motor_set(1, motors[1]);
    // motor_set(2, motors[2]);
    // motor_set(3, motors[3]);
}
```

**What you're looking at:**
- The `while(1)` loop runs forever at whatever speed the CPU can manage. It handles slow, non-time-critical tasks.
- The `TIM2_IRQHandler` is the ISR — it fires exactly 4,000 times per second, guaranteed by hardware. This is where the flight control math lives.
- All the PID states and the attitude quaternion are global variables. This isn't great software engineering in general, but for a bare-metal ISR it's correct — you cannot allocate memory, block on a mutex, or call most library functions inside an ISR. Globals are the pragmatic choice.

### Building and flashing

```makefile
# Makefile
CC = arm-none-eabi-gcc
CFLAGS = -mcpu=cortex-m4 -mthumb -mfloat-abi=hard -mfpu=fpv4-sp-d16 \
         -O2 -g -Wall -Wextra \
         -DSTM32F407xx -DUSE_HAL_DRIVER
LDFLAGS = -TSTM32F407VGTx_FLASH.ld -specs=nosys.specs

SRC = $(wildcard src/*.c src/**/*.c)
OBJ = $(SRC:src/%.c=build/%.o)

all: build/fc.elf

build/fc.elf: $(OBJ)
	$(CC) $(CFLAGS) $(LDFLAGS) -o $@ $^

build/%.o: src/%.c
	mkdir -p $(dir $@)
	$(CC) $(CFLAGS) -c -o $@ $<

flash: build/fc.elf
	openocd -f board/stm32f4discovery.cfg \
	        -c "program build/fc.elf verify reset exit"

clean:
	rm -rf build/
```

**What each flag means:**
- `-mcpu=cortex-m4 -mthumb`: Target the ARM Cortex-M4 in Thumb mode (16-bit instructions — more compact code)
- `-mfloat-abi=hard -mfpu=fpv4-sp-d16`: Use the hardware FPU. Float arguments passed in FPU registers, not the stack. Critical for performance.
- `-O2`: Optimize for speed. The compiler rearranges and inlines code. Without this, your ISR takes 5× longer.
- `-g`: Include debug symbols. Lets you step through code with a debugger.
- `-Wall -Wextra`: Enable all compiler warnings. Fix them — embedded bugs that would be a crash report on desktop are a smoking crater on a drone.

### Flashing the Discovery

Connect the Discovery to your laptop via the mini-USB port labeled "ST-LINK" (not the micro-USB "USER" port). The ST-LINK port provides power, programming, and a virtual COM port for serial output — all over one cable.

```bash
make flash
```

The STM32's flash memory is persistent — your code survives power cycles. The Discovery boots your firmware every time you plug it in.

### Streaming Euler angles — your first real-time feedback

After flashing, open the serial port (the ST-LINK virtual COM port):

```bash
# On macOS
screen /dev/tty.usbmodem* 115200

# Or use a Python script to plot
python -m serial.tools.miniterm /dev/tty.usbmodem* 115200
```

You should see lines like:
```
roll:-0.12 pitch:1.34 yaw:45.21
roll:-0.13 pitch:1.35 yaw:45.20
```

Pick up the Discovery. Tilt it. The numbers should track in real time. If they do, your Madgwick filter works on real hardware.

---

## Part 10: Tutorial — Soldering the BMI270

### What you're building

```
Discovery board          BMI270 breakout
┌──────────────┐        ┌──────────┐
│              │        │          │
│  3V3 ────────────────── VDD      │
│  GND ────────────────── GND      │
│  PB6 (SCL) ──────────── SCL      │
│  PB7 (SDA) ──────────── SDA      │
│              │        │          │
└──────────────┘        └──────────┘
```

Four wires. That's it. The BMI270 communicates over I2C — a 2-wire protocol where one wire carries a clock signal (SCL) and the other carries data (SDA).

### Why I2C and not SPI?

SPI is faster (8 MHz vs 400 kHz for I2C), uses 4 wires, and is full-duplex. For a production flight controller, SPI is the right choice — you need the bandwidth to read gyro + accel at 1.6 kHz+.

But for your first embedded project, I2C is simpler:
- Only 2 pins to wire
- Only 2 pull-up resistors needed (the breakout board includes them)
- HAL library support is straightforward
- 400 kHz is fast enough for debugging and streaming

You can switch to SPI later if you need the speed.

### Step-by-step soldering

1. **Cut two 3-pin male headers** from the breadboard kit. Solder them to the BMI270 breakout: one for VDD/GND/SCL, one for SDA (leave spare pins for future use).

2. **Plug the breakout into your breadboard.** The breadboard has internal connections — vertical columns are connected. Plug the breakout's pins into different columns.

3. **Cut and strip four jumper wires** (22 AWG, using your new wire strippers). Solder male header pins to one end (Discovery side), leave the other end bare to plug into the breadboard.

4. **Connections:**
   - Discovery 3V3 pin → breadboard column with breakout VDD
   - Discovery GND pin → breadboard column with breakout GND
   - Discovery PB6 → breadboard column with breakout SCL
   - Discovery PB7 → breadboard column with breakout SDA

5. **Before powering on:** Use your multimeter in continuity mode. Check:
   - No short between 3V3 and GND
   - PB6 and PB7 are not shorted to each other or to power
   - Each wire connects where you think it connects

### The I2C driver

```c
// drivers/bmi270.h
#ifndef BMI270_H
#define BMI270_H

#include <stdint.h>

#define BMI270_I2C_ADDR    0x68  // 7-bit address (SDO pin to GND)
#define BMI270_CHIP_ID     0x24

// Register addresses
#define BMI270_REG_CHIP_ID     0x00
#define BMI270_REG_ERR_REG     0x02
#define BMI270_REG_STATUS      0x03
#define BMI270_REG_ACC_DATA    0x0C  // Accel X LSB (6 bytes: X, Y, Z)
#define BMI270_REG_GYR_DATA    0x12  // Gyro X LSB (6 bytes)
#define BMI270_REG_PWR_CTRL    0x7D
#define BMI270_REG_PWR_CONF    0x7C
#define BMI270_REG_INIT_CTRL   0x59
#define BMI270_REG_INIT_DATA   0x5E
#define BMI270_REG_ACC_CONF    0x40
#define BMI270_REG_GYR_CONF    0x42
#define BMI270_REG_ACC_RANGE   0x41
#define BMI270_REG_GYR_RANGE   0x43

// BMI270 requires uploading a configuration file at startup.
// This is a 8KB blob provided by Bosch. We'll include it as a header.
// For now, assume bmi270_config_file[] is defined.

int  bmi270_init(I2C_HandleTypeDef* hi2c);
void bmi270_read(float* accel, float* gyro);

#endif
```

**Why does the BMI270 need a config file?** Unlike simpler IMUs (MPU6050, ICM-20602) where you just set a few registers, the BMI270's internal signal processing (filters, power modes, sensor synchronization) is controlled by a configuration blob you upload at startup. Bosch provides this as a C array. The SparkFun library includes it. For the tutorial, you'll adapt the SparkFun Arduino library's upload sequence to bare-metal HAL calls.

**The read function — what it actually does:**

```c
// Inside bmi270_read():
uint8_t buf[12];
HAL_I2C_Mem_Read(hi2c, BMI270_I2C_ADDR << 1, BMI270_REG_ACC_DATA,
                 I2C_MEMADD_SIZE_8BIT, buf, 12, 100);

// Parse: accel data starts at 0x0C, gyro at 0x12
// Each is 3 axes × 2 bytes (LSB, MSB) = 6 bytes each
int16_t ax_raw = (int16_t)(buf[1] << 8 | buf[0]);
int16_t ay_raw = (int16_t)(buf[3] << 8 | buf[2]);
int16_t az_raw = (int16_t)(buf[5] << 8 | buf[4]);
int16_t gx_raw = (int16_t)(buf[7] << 8 | buf[6]);
int16_t gy_raw = (int16_t)(buf[9] << 8 | buf[8]);
int16_t gz_raw = (int16_t)(buf[11] << 8 | buf[10]);

// Convert to physical units
// Accel: ±16g range → 16-bit signed → 32768 LSB/g → divide by 2048
// Gyro:  ±2000°/s → 32768 LSB per 2000°/s → divide by 16.384
accel[0] = ax_raw / 2048.0f;  // in g
accel[1] = ay_raw / 2048.0f;
accel[2] = az_raw / 2048.0f;
gyro[0]  = gx_raw / 16.384f * (M_PI / 180.0f);  // in rad/s
gyro[1]  = gy_raw / 16.384f * (M_PI / 180.0f);
gyro[2]  = gz_raw / 16.384f * (M_PI / 180.0f);
```

**What's happening in `HAL_I2C_Mem_Read`:**

1. The STM32 sends a START condition on the I2C bus
2. It sends the BMI270's address (0x68) with the write bit
3. It sends the register address (0x0C — "I want to read starting from ACC_DATA")
4. It sends a REPEATED START condition
5. It sends the BMI270's address with the read bit
6. The BMI270 sends 12 bytes — the STM32 clocks them in
7. The STM32 sends a STOP condition

All of this happens at 400 kHz — the entire read takes about 300 microseconds.

---

## Part 11: Tutorial — Motor PWM

Once your ESCs arrive, you connect them to the Discovery:

```
Discovery                  ESC #1
┌──────────────┐        ┌──────────┐
│  PA8 (TIM1_CH1) ──────── Signal (white/yellow)│
│  GND ─────────────────── GND (black/brown) │
└──────────────┘        └──────────┘
                         │  Battery (red) ── LiPo +│
                         │  Battery (black)── LiPo -│
                         │  Motor A/B/C ── Motor phase wires│
                         └──────────┘
```

**Important:** Only connect the signal wire and GND between Discovery and ESC. The ESC gets its main power from the LiPo, NOT from the Discovery. The Discovery's 3.3V cannot power a motor.

### Configuring TIM1 for PWM

```c
// drivers/motor.c
#include "motor.h"
#include "stm32f4xx_hal.h"

static TIM_HandleTypeDef htim1;

void motor_init(void) {
    // Enable TIM1 and GPIOA clocks
    __HAL_RCC_TIM1_CLK_ENABLE();
    __HAL_RCC_GPIOA_CLK_ENABLE();

    // Configure PA8, PA9, PA10, PA11 as TIM1 CH1-4 alternate function
    GPIO_InitTypeDef gpio = {0};
    gpio.Pin = GPIO_PIN_8 | GPIO_PIN_9 | GPIO_PIN_10 | GPIO_PIN_11;
    gpio.Mode = GPIO_MODE_AF_PP;
    gpio.Pull = GPIO_NOPULL;
    gpio.Speed = GPIO_SPEED_FREQ_LOW;
    gpio.Alternate = GPIO_AF1_TIM1;
    HAL_GPIO_Init(GPIOA, &gpio);

    // Configure TIM1 for 400 Hz PWM
    htim1.Instance = TIM1;
    htim1.Init.Prescaler = 84 - 1;        // 84 MHz / 84 = 1 MHz
    htim1.Init.CounterMode = TIM_COUNTERMODE_UP;
    htim1.Init.Period = 2500 - 1;         // 1 MHz / 2500 = 400 Hz
    htim1.Init.ClockDivision = TIM_CLOCKDIVISION_DIV1;
    htim1.Init.RepetitionCounter = 0;
    htim1.Init.AutoReloadPreload = TIM_AUTORELOAD_PRELOAD_ENABLE;
    HAL_TIM_PWM_Init(&htim1);

    // Configure channels
    TIM_OC_InitTypeDef oc = {0};
    oc.OCMode = TIM_OCMODE_PWM1;
    oc.Pulse = 1000;  // Start at 0% throttle (1000 µs pulse)
    oc.OCPolarity = TIM_OCPOLARITY_HIGH;
    oc.OCFastMode = TIM_OCFAST_DISABLE;
    HAL_TIM_PWM_ConfigChannel(&htim1, &oc, TIM_CHANNEL_1);
    HAL_TIM_PWM_ConfigChannel(&htim1, &oc, TIM_CHANNEL_2);
    HAL_TIM_PWM_ConfigChannel(&htim1, &oc, TIM_CHANNEL_3);
    HAL_TIM_PWM_ConfigChannel(&htim1, &oc, TIM_CHANNEL_4);

    // Start PWM
    HAL_TIM_PWM_Start(&htim1, TIM_CHANNEL_1);
    HAL_TIM_PWM_Start(&htim1, TIM_CHANNEL_2);
    HAL_TIM_PWM_Start(&htim1, TIM_CHANNEL_3);
    HAL_TIM_PWM_Start(&htim1, TIM_CHANNEL_4);
}

void motor_set(uint8_t index, float value) {
    // value in [0.0, 1.0] → pulse in [1000, 2000] µs
    uint16_t pulse = 1000 + (uint16_t)(value * 1000.0f);
    if (pulse > 2000) pulse = 2000;
    if (pulse < 1000) pulse = 1000;

    switch (index) {
        case 0: TIM1->CCR1 = pulse; break;  // PA8
        case 1: TIM1->CCR2 = pulse; break;  // PA9
        case 2: TIM1->CCR3 = pulse; break;  // PA10
        case 3: TIM1->CCR4 = pulse; break;  // PA11
    }
}
```

**What each register means:**
- **PSC (Prescaler)**: Divides the 84 MHz APB2 clock down to 1 MHz. One timer tick = 1 µs. This is convenient because our pulse widths are in microseconds.
- **ARR (Auto-Reload)**: The timer counts up to this value, then resets. 2500 ticks × 1 µs = 2500 µs period = 400 Hz. One full PWM cycle every 2.5 ms.
- **CCR1-4 (Capture/Compare)**: When the counter reaches this value, the output pin toggles. Set CCR1 = 1500, and PA8 goes high at count 0 and low at count 1500 — a 1500 µs pulse. The hardware does this automatically, forever, without any CPU involvement.

**ESC calibration procedure:**

Before an ESC will respond to PWM, it must learn your pulse range:
1. Set all motors to 2000 µs (full throttle)
2. Power on the ESC (connect LiPo)
3. ESC beeps — it has recorded the "high" endpoint
4. Immediately set all motors to 1000 µs (zero throttle)
5. ESC beeps again — it has recorded the "low" endpoint
6. Done. The ESC now maps 1000-2000 µs to 0-100% throttle.

**Always remove props before calibrating or bench-testing motors.**

---

## Part 12: Tutorial — CRSF Radio Protocol

### What the receiver sends

The ELRS receiver outputs a stream of bytes at 420,000 baud over a single UART wire (plus ground). Each frame looks like:

```
┌──────┬──────┬──────┬─────────────┬──────┐
│ 0xC8 │ Length│ Type │   Payload   │ CRC8 │
│(sync)│ (1B)  │ (1B) │ (length-2 B)│ (1B) │
└──────┴──────┴──────┴─────────────┴──────┘
```

- **Sync byte**: Always `0xC8`. This is how you find frame boundaries.
- **Length**: Number of bytes in the frame (including type and payload, excluding CRC), max 62
- **Type**: `0x16` = RC channels packet (the one you care about)
- **Payload**: For type 0x16, 11-bit RC channels, big-endian packed
- **CRC8**: Dallas/Maxim 1-Wire CRC-8 of the preceding bytes

### Parsing in C

```c
// drivers/crsf.c
#include "crsf.h"
#include <string.h>

#define CRSF_SYNC_BYTE  0xC8
#define CRSF_TYPE_RC    0x16

typedef struct {
    uint8_t buf[64];
    uint8_t index;
    CRSFChannels channels;
    uint32_t last_frame_ms;
} CRSFState;

static CRSFState crsf;

void crsf_init(void) {
    memset(&crsf, 0, sizeof(crsf));
}

// Call this for every byte received from the UART
void crsf_parse_byte(uint8_t byte) {
    // Find sync byte
    if (crsf.index == 0) {
        if (byte == CRSF_SYNC_BYTE) {
            crsf.buf[0] = byte;
            crsf.index = 1;
        }
        return;
    }

    // Read length
    if (crsf.index == 1) {
        if (byte > 62) {  // Invalid length
            crsf.index = 0;
            return;
        }
        crsf.buf[1] = byte;
        crsf.index = 2;
        return;
    }

    // Read rest of frame
    crsf.buf[crsf.index++] = byte;

    uint8_t frame_len = crsf.buf[1];
    if (crsf.index >= frame_len + 2) {  // +2 for sync and length bytes
        // Verify CRC
        uint8_t crc = crc8_dvb_s2(crsf.buf, frame_len + 1);  // exclude CRC byte
        if (crc == crsf.buf[frame_len + 1]) {
            crsf_parse_frame(&crsf);
        }
        crsf.index = 0;  // Reset for next frame
    }
}

static void crsf_parse_frame(CRSFState* state) {
    uint8_t type = state->buf[2];
    uint8_t* payload = &state->buf[3];

    if (type == CRSF_TYPE_RC) {
        // 11-bit channels, big-endian packed
        // Bytes: [ch0_hi][ch0_lo+ch1_hi][ch1_lo+ch2_hi]...
        state->channels.roll     = ((payload[0] << 3) | (payload[1] >> 5)) & 0x7FF;
        state->channels.pitch    = ((payload[1] << 6) | (payload[2] >> 2)) & 0x7FF;
        state->channels.throttle = ((payload[2] << 9) | (payload[3] << 1) | (payload[4] >> 7)) & 0x7FF;
        state->channels.yaw      = ((payload[4] << 4) | (payload[5] >> 4)) & 0x7FF;

        state->last_frame_ms = HAL_GetTick();
    }
}

// In main loop, convert CRSF channels to flight controller inputs:
float roll_input     = (crsf.channels.roll - 992) / 409.5f;  // → [-1, 1]
float pitch_input    = (crsf.channels.pitch - 992) / 409.5f;
float throttle_input = (crsf.channels.throttle - 172) / 1639.0f;  // → [0, 1]
float yaw_input      = (crsf.channels.yaw - 992) / 409.5f;
```

### Failsafe — the most important safety feature

If the receiver stops sending data (transmitter turned off, out of range, interference), the drone must disarm immediately:

```c
// Check in superloop (not ISR)
if (HAL_GetTick() - crsf.last_frame_ms > 500) {
    // Failsafe: no valid frame in 500ms
    motor_set(0, 0.0f);
    motor_set(1, 0.0f);
    motor_set(2, 0.0f);
    motor_set(3, 0.0f);
    // Activate buzzer
}
```

**Never fly without verifying failsafe works.** Arm the drone, power off the transmitter, and confirm all motors stop within 500ms. If they don't, your drone becomes a flyaway hazard.

---

## Part 13: Safety — Read This Section Twice

### LiPo batteries

Lithium polymer batteries store enormous energy in a small package. They can discharge 75× their capacity in current (a 1500 mAh battery can deliver 112 amps). If punctured, overcharged, or short-circuited, they catch fire — and lithium fires are self-oxidizing. A fire extinguisher won't stop them. Sand or a Class D extinguisher might.

**Rules:**
- Always charge in a LiPo charger bag on a non-flammable surface
- Never charge unattended
- Never charge a battery that is puffy, damaged, or has been below 3.0V per cell
- Store at 3.8V per cell (storage charge)
- Dispose of damaged batteries at a battery recycling facility, not in the trash

### Bench safety

- **Carbon fiber dust**: Wet-cut and wet-sand only. Wear N95 minimum (P100 preferred). Work outdoors. Carbon fiber dust causes the same kind of lung damage as asbestos.
- **Ferric chloride**: Etch PCBs outdoors with nitrile gloves and eye protection. It stains everything it touches and corrodes metal. Neutralize with baking soda before disposal.
- **Rotating propellers**: A 5" prop at 30,000 RPM can slice skin to the bone. Never test motors with props indoors. Never stand in the plane of the propellers.
- **First hover**: No people, pets, or windows within 30 feet. One hand on the kill switch. Throttle to hover, 5 seconds, land. Inspect.

---

## Part 14: The Build Phases — What You Actually Do

### Phase 1: Python Simulation (Weekends 1-3, no hardware)

1. Write `math/quaternion.py` → test with 90° rotation
2. Write `ahrs/madgwick.py` → test with synthetic sine wave
3. Write `control/pid.py` → **hard checkpoint**: pendulum simulator
4. Write `control/mixer.py` + `sim/sitl.py` → verify motor directions

**Done when**: All four Python files pass their tests. You can explain to someone what each one does and why.

### Phase 2: Discovery + BMI270 (Weekend 4)

1. Solder headers to BMI270 breakout
2. Wire to Discovery on breadboard
3. Port math + AHRS + PID + mixer to C
4. Write BMI270 I2C driver
5. Flash to Discovery
6. Stream Euler angles over USART, tilt board, verify tracking

**Done when**: The Serial Plotter shows roll/pitch/yaw that tracks your hand movements in real time. No drift over 60 seconds.

### Phase 3: Single Motor (Weekend 5)

When ESCs and motors arrive:
1. Solder bullet connectors or direct-solder motor to ESC
2. Wire ESC signal + GND to Discovery PA8
3. Write motor PWM driver
4. Calibrate ESC endpoints
5. Spin motor under software control: 0-100% throttle ramp, verify smooth operation
6. Test with a known-good reference ESC/motor if your build doesn't work

**Done when**: Motor spins smoothly at all throttle levels. No stuttering, no unexpected stops.

### Phase 4: Frame + PDB + All Motors (Weekends 6-7)

1. Buy a Source One or Martian II frame (~$30) — skip carbon fiber fabrication for first build
2. Design PDB in KiCad, order from JLCPCB (~$5 + 2 weeks shipping)
3. Or wire a simple PDB on perfboard: XT60 input → capacitor → 4 ESC pads + 5V regulator for Discovery
4. Mount Discovery, PDB, 4 ESCs, 4 motors to frame
5. Wire all signal wires to Discovery TIM1 channels
6. Test all 4 motors simultaneously (NO PROPS)

### Phase 5: Radio + Integration (Weekend 8)

1. Flash ELRS firmware to receiver (via WiFi or UART passthrough)
2. Bind receiver to Radiomaster Pocket transmitter
3. Wire receiver to Discovery USART1 (TX → PA10 RX)
4. Write CRSF parser
5. Implement failsafe
6. Single-axis tuning rig: mount frame on a wooden dowel through bearings, one axis free
7. Arm, throttle up, verify PID corrects manual tilts

### Phase 6: First Flight (Weekend 9)

1. **Pre-flight checklist** — every item, every time:
   - [ ] Failsafe verified (power off TX, motors stop)
   - [ ] Motor directions correct (each motor spins the way its prop needs)
   - [ ] Props seated, nuts tight
   - [ ] Battery > 3.7V/cell
   - [ ] No people/pets/windows within 30 ft
   - [ ] Kill switch accessible
2. First hover: outdoors, 1 foot altitude, 5 seconds, land
3. Inspect: hot motors? loose hardware? visible damage?
4. Repeat, gradually increasing duration and altitude

### Phase 7: Tuning (Weekends 10+)

1. Enable blackbox logging (SDIO to MicroSD on Discovery)
2. Fly, land, pull SD card
3. Analyze in Python: plot gyro vs setpoint
4. Tune PID: P → D → I (in that order)
5. Add features: barometer altitude hold, rate profiles, battery telemetry

---

## Part 15: Debugging — When Things Go Wrong

### Motor stutters or won't start

1. Check PWM signal with oscilloscope. Is it 1000-2000 µs at 400 Hz?
2. Check ESC calibration. Recalibrate if unsure.
3. Check battery voltage. Below 3.5V/cell → ESC enters low-voltage protection.
4. Swap to a known-good motor or ESC. Does the problem follow the motor or the ESC?

### Drone flips on takeoff

1. **Motor direction**: Each motor must spin the direction its prop requires. CW prop on a CCW-spinning motor = immediate flip.
2. **Prop orientation**: The higher edge of the prop blade faces the direction of rotation. A flipped prop produces almost no thrust.
3. **Mixer signs**: The most common firmware bug. Verify in SITL before flight. Verify again by tilting the armed drone by hand — the motors on the low side should speed up.
4. **Motor order**: M1 must be physically in the front-left position. If you wired motor 3 to TIM1_CH1 and motor 1 to TIM1_CH3, the mixer output goes to the wrong physical motor.

### PID oscillations

1. Too much P → fast, constant oscillation (sounds like an angry bee)
2. Too much D → slow wobble, motors run hot (D amplifies gyro noise)
3. Too much I → very slow oscillation with long period (integral windup)

**Fix**: Cut P by half. If oscillation stops, increase P gradually. If it persists, check for mechanical issues (bent motor shaft, unbalanced prop, loose frame).

### Drone drifts in one direction

1. Check accelerometer calibration — is "level" actually level?
2. Trim on transmitter — use transmitter trim to center sticks, not to compensate for drift
3. Too little I gain — the I term corrects steady-state offsets. Increase Ki slowly.
4. Weight imbalance — battery not centered, frame not symmetric

---

## Part 16: What Comes After

Once the drone hovers and you've tuned the PID, you have a functional flight controller you wrote from scratch. From here:

- **Add altitude hold**: Wire a BMP280 barometer over I2C, add a cascaded altitude-velocity PID loop
- **Add GPS**: UBlox NEO-M8N over UART, position hold, return-to-home
- **Rate profiles**: Acro mode (rate control only, no self-leveling) vs Angle mode
- **Optimize**: Move I2C to SPI, use DMA for sensor reads, push rate loop to 8 kHz
- **Read Elecia White's *Making Embedded Systems***: The architecture patterns book you bought. It will make sense now that you've lived the problems.
- **Build the custom ESCs**: Now that you understand what an ESC does and have a flying reference drone, the perfboard ESC project is a self-contained challenge you can tackle without blocking the main project

The drone is not the destination. It's a vehicle for learning embedded systems. By the time it hovers, you'll have written device drivers, run a hard real-time control loop, tuned a cascaded PID, parsed a binary protocol, and debugged a system where software bugs have physical consequences. Those skills transfer to every other embedded project you'll ever do.

---

## Appendix: Full Shopping List

### Already Have (DigiKey)

| Item | Purpose |
|---|---|
| 2× STM32F407 Discovery | Flight controller brain |
| Hakko FX-888DX + 4 tips | Soldering |
| AO486 fume extractor | Soldering safety |
| CQ4LF flux pen | SMD soldering |
| 2× solder wick | Desoldering |
| Solder sucker | Through-hole desoldering |
| BMI270 breakout | 6-DOF IMU |
| CHP-170 flush cutters | Wire/lead trimming |
| CSP-30-1 wire strippers | Wire prep |
| Breadboard | Prototyping |

### Need to Buy — Flight Hardware (Amazon ~$250)

| Item | Qty | Approx Cost |
|---|---|---|
| BLHeli_S 30A ESCs | 4 | ~$48 |
| 2207 2400KV brushless motors | 4 | ~$60 |
| HQProp 5×4×3 props | 2 sets | ~$20 |
| 4S 1500mAh LiPo 75C+ | 2 | ~$50 |
| ISDT Q6 Nano charger | 1 | ~$40 |
| LiPo charger bag | 1 | ~$10 |
| Battery buzzer | 1 | ~$3 |
| Radiomaster Pocket ELRS | 1 | ~$70 |
| ELRS RP1/EP1 receiver | 1 | ~$15 |
| XT60 connectors + 12AWG wire | 1 pack | ~$10 |

### Need to Buy — Bench Support (Amazon ~$100)

| Item | Approx Cost |
|---|---|
| AstroAI DM6000 multimeter | ~$30 |
| Silicone work mat | ~$15 |
| Helping hands (4-arm + magnifier) | ~$25 |
| SainSmart 63/37 0.6mm solder | ~$10 |
| Thermaltronics tip tinner | ~$8 |
| *Making Embedded Systems* — Elecia White | ~$35 |

### Frame + PDB (when ready)

| Option | Cost |
|---|---|
| Source One or Martian II frame | ~$30 |
| PDB from JLCPCB | ~$5 + shipping |
| M3 standoffs + screws kit | ~$10 |

---

## Quick Reference: Key Numbers

| What | Value |
|---|---|
| CPU clock | 168 MHz |
| Rate loop frequency | 4 kHz (every 250 µs) |
| Angle loop frequency | 500 Hz (every 2 ms) |
| PWM frequency | 400 Hz |
| PWM pulse range | 1000-2000 µs |
| I2C speed | 400 kHz (standard) or 1 MHz (fast-mode+) |
| CRSF baud rate | 420,000 |
| Gyro full-scale | ±2000°/s |
| Accel full-scale | ±16g |
| Madgwick beta | 0.041 (starting point) |
| Motor KV | 2400 |
| Prop size | 5×4.5×3 (5" diameter, 4.5" pitch, 3 blades) |
| Battery | 4S (14.8V nominal) |
| Target thrust/weight | > 2:1 (for control authority) |
| Motor-to-motor diagonal | 250mm |
| Madgwick execution time | ~200 cycles (~1.2 µs) |
| Full ISR execution | ~15 µs (6% CPU at 4 kHz) |
