# Drone Autonomy — Teaching Your Drone to Fly Itself

> Prerequisite: The drone hovers under manual control. This document covers what happens after that.
> Assumed knowledge: You've completed the flight controller tutorial and understand PID, quaternions, and the control loop. This document teaches ML from zero.

---

## Part 0: What "Self-Flying" Actually Means

A drone that flies itself needs three abilities:

| Ability | What it does | ML? |
|---|---|---|
| **Perception** | "Where am I? What's around me?" | Mostly yes |
| **Planning** | "Where do I want to go, and what path avoids obstacles?" | Sometimes |
| **Control** | "Given a desired trajectory, what motor commands achieve it?" | No (you already have this) |

You've already built the control stack — the PID cascade running at 4 kHz on the STM32. That's the bottom layer. Autonomy is the top layer: perception and planning feeding commands into the control stack.

The architecture becomes:

```
┌─────────────────────────────────────────┐
│         COMPANION COMPUTER              │
│  (Raspberry Pi / Jetson / Laptop)       │
│                                         │
│  Camera → CV/ML → Path Plan → Cmd  ────┐│
└─────────────────────────────────────────┘│
                                           │ UART (115200 baud)
                                           │ "go to x=5,y=0,z=2"
┌──────────────────────────────────────┐   │
│           STM32F4 Discovery          │◄──┘
│                                      │
│  Attitude → Rate PID → Mixer → ESCs │
│  (What you've already built)         │
└──────────────────────────────────────┘
```

The STM32 handles the physics — keeping the drone level, following rate commands. The companion computer handles the thinking — looking at the world and deciding what to do. The two talk over a serial wire.

---

## Part 1: Why You Need a Companion Computer

### The STM32 can't do ML

The STM32F407 has:
- 192 KB of RAM
- 1 MB of flash
- 168 MHz Cortex-M4F

A typical neural network for drone autonomy (even a tiny one) needs:
- **Model size**: 1-50 MB for the weights alone
- **Inference memory**: 10-100 MB for activations and intermediate tensors
- **Compute**: 0.5-10 TFLOPS (the Cortex-M4F does ~0.0003 TFLOPS)

Even if you could fit a model, inference would take seconds per frame. Your control loop needs decisions at 10-30 Hz. The STM32 simply isn't the right tool for this job.

### What can the STM32 do?

The STM32 excels at **guaranteed timing**. Once the companion computer sends a command ("pitch forward at 15°"), the STM32 executes it with microsecond precision. This separation of concerns is the standard architecture in every autonomous drone — you're not cutting corners, you're following the same pattern as Skydio, DJI, and university research labs.

### Companion computer options

| Option | Cost | RAM | GPU | Why choose it |
|---|---|---|---|---|
| **Raspberry Pi 4 (4GB)** | ~$55 | 4 GB | None (CPU inference) | Cheapest. Runs Linux. Can do lightweight CNN inference at 5-15 FPS. Good enough to learn on. |
| **Raspberry Pi 5 (8GB)** | ~$80 | 8 GB | None (CPU only) | Faster CPU. Better for CV + small models. |
| **Jetson Nano (4GB)** | ~$150 | 4 GB | 128-core Maxwell | CUDA GPU. Runs proper deep learning models at 30 FPS. |
| **Jetson Orin Nano (8GB)** | ~$500 | 8 GB | 1024-core Ampere | Overkill for learning. Production-grade. |

**My recommendation**: Raspberry Pi 4 (4GB). It's $55, runs Python natively (same language as your simulations), has a huge ecosystem, and can do enough ML to learn the concepts. When you outgrow it, you'll know exactly why you need a Jetson.

### What else you need for perception

| Item | Cost | Purpose |
|---|---|---|
| **Raspberry Pi Camera Module 3** (or Arducam equivalent) | $25-40 | 12MP, 1080p30, auto-focus. Your drone's eye. |
| **Raspberry Pi 4** | $55 | Companion computer |
| **MicroSD card** (32GB+) | $10 | OS + model storage |
| **5V BEC/regulator** | $5-10 | Power the Pi from the drone's LiPo |
| **UART level shifter** (if needed) | $3 | Pi GPIO is 3.3V, STM32 is 3.3V — may not need it, but good to have |
| **Pi 4 heatsink** | $5 | Passive cooling. The Pi will thermal-throttle during inference without it. |

**Autonomy add-on cost: ~$100-120** on top of the flight hardware.

---

## Part 2: The ML Landscape for Drones — What's Practical

There are three broad approaches to autonomous drone flight. Each teaches different skills.

### Approach 1: Classical CV + Control (No ML)

Use computer vision techniques that don't require training:

| Technique | What it does |
|---|---|
| **AprilTags / Aruco markers** | Printed QR-like patterns. The drone detects them, computes its relative position, and navigates to them. Trivial to implement, extremely reliable. |
| **Optical flow** | Tracks how pixels move between frames to estimate velocity. Used for hovering without GPS. |
| **Color blob tracking** | Follow a red ball. Crude but effective. |
| **Visual-Inertial Odometry (VIO)** | Fuses camera + IMU to estimate position without GPS. Complex but well-understood algorithms exist. |

**What you learn**: Computer vision pipelines, feature detection, coordinate transforms, camera calibration.

**What you don't learn**: Machine learning.

**Difficulty**: Low. This is a solid first step before diving into ML. You can have a drone following AprilTags within a weekend.

### Approach 2: Behavioral Cloning (Supervised Learning)

Record yourself flying the drone through a task (e.g., fly through a gate, land on a pad). Record camera images + your stick inputs. Train a neural network to predict stick inputs from images.

```
Training data:     (camera image, human pilot stick inputs)
                    ↓
Neural network:    image → CNN → regression → roll/pitch/yaw/throttle
                    ↓
Deployment:        camera feed → network → stick commands → STM32
```

**What you learn**: Convolutional neural networks, dataset collection, regression, sim-to-real gap.

**Catch**: Behavioral cloning only learns what you showed it. If the drone gets into a state it's never seen (e.g., blown sideways by wind), the network has no idea what to do. It doesn't "understand" flying — it memorizes a mapping. This approach works for narrow, repeatable tasks but fails on anything unexpected.

**Difficulty**: Medium. Good introduction to neural networks for control.

### Approach 3: Reinforcement Learning (RL)

The drone learns by doing, not by copying you. You define a **reward function** (stay level = +1, crash = -1000, reach target = +100) and let the drone try random actions in simulation. Over millions of attempts, it discovers which actions lead to reward.

```
Simulation loop:
    1. Drone observes state (position, velocity, orientation, target)
    2. Policy network outputs action (roll/pitch/yaw/throttle commands)
    3. Simulator steps physics forward
    4. Drone receives reward (+1 for staying alive, -1000 for crashing)
    5. RL algorithm updates network weights to maximize future reward
    
    Repeat 1-5 millions of times
```

**What you learn**: Reinforcement learning fundamentals, PPO/SAC algorithms, simulation environments, reward engineering, sim-to-real transfer, domain randomization.

**Difficulty**: High. This is the real thing — it's what university labs do for autonomous drone research. But it's also the most transferable skill. RL for robotics is a growing field.

### Which approach should you take?

Do them in order. Each builds on the last:

1. **AprilTag following first** (1 weekend) — gets you a flying autonomous drone immediately. Teaches you CV basics and the STM32 ↔ Pi communication protocol. You'll have a drone that can navigate to a printed marker within a week.

2. **Behavioral cloning second** (2-3 weekends) — teaches you PyTorch/TensorFlow, CNN architectures, dataset collection. You'll train a network to fly through a simple course.

3. **Reinforcement learning third** (4-8 weekends) — the crown jewel. Teaches you simulation environments, RL algorithms, sim-to-real transfer. You'll train a policy that can navigate and avoid obstacles without any human demonstrations.

---

## Part 3: Architecture — How the Pieces Connect

### Physical wiring

```
┌──────────────────────┐         ┌──────────────────────┐
│   Raspberry Pi 4     │         │   STM32F4 Discovery   │
│                      │         │                      │
│  Camera (CSI)        │         │                      │
│   │                  │         │                      │
│   ▼                  │         │                      │
│  CV/ML pipeline      │         │                      │
│   │                  │         │                      │
│   ▼                  │  UART   │                      │
│  GPIO14 (TXD) ────────────────── PA10 (USART1 RX)     │
│  GPIO15 (RXD) ────────────────── PA9  (USART1 TX)     │
│  GND ─────────────────────────── GND                  │
│                      │         │                      │
│  5V (from PDB BEC)   │         │  3.3V (self-powered  │
│                      │         │    via ST-LINK USB)  │
└──────────────────────┘         └──────────────────────┘
```

The Pi and Discovery share a common ground. Data flows over UART at 115200 baud (or higher). The Pi sends commands; the Discovery sends back telemetry (IMU data, battery voltage) for logging.

### Communication protocol

Define a simple binary protocol. Keep it minimal — you can extend later.

```
Pi → STM32 (command frame, 12 bytes):
┌──────┬────────┬────────┬────────┬────────┬────────┬────────┐
│ 0xA5 │ throttle│  roll  │ pitch  │  yaw   │ flags  │ CRC8   │
│ sync │ float   │ float  │ float  │ float  │ uint8  │ uint8  │
└──────┴────────┴────────┴────────┴────────┴────────┴────────┘

STM32 → Pi (telemetry frame, 36 bytes):
┌──────┬────────┬────────┬────────┬────────┬────────┬────────┬──────┬──────┬──────┐
│ 0x5A │  roll  │ pitch  │  yaw   │  gx    │  gy    │  gz    │ bat  │ flag │ CRC8 │
│ sync │ float  │ float  │ float  │ float  │ float  │ float  │ float│ uint8│ uint8│
└──────┴────────┴────────┴────────┴────────┴────────┴────────┴──────┴──────┴──────┘
```

**Why binary and not JSON?** JSON would be easier to debug, but at 250 Hz it consumes significant bandwidth and requires parsing on the STM32. Binary is fixed-size, fixed-layout, and the STM32 can parse it in a few instructions. You can add a debug mode that switches to human-readable ASCII for testing.

### Modes of operation

The STM32 needs to know who's in control:

```c
typedef enum {
    MODE_DISARMED,      // Motors off
    MODE_MANUAL,        // Pilot controls via ELRS receiver
    MODE_AUTONOMY,      // Pi controls via UART commands
    MODE_FAILSAFE       // No commands from either source → disarm
} FlightMode;
```

In `MODE_AUTONOMY`, the STM32 reads commands from the UART instead of the CRSF receiver. The PID cascade and motor mixing are identical — only the setpoint source changes.

### Failsafe with autonomy

Autonomy introduces a new failure mode: the Pi crashes (software bug, overheating, power loss). The STM32 must detect this:

```c
// In the superloop
if (flight_mode == MODE_AUTONOMY) {
    if (HAL_GetTick() - last_autonomy_command_ms > 200) {
        // No command from Pi in 200ms — something is wrong
        flight_mode = MODE_FAILSAFE;
        motor_all_off();
    }
}
```

The Pi must send commands at a regular interval (50 Hz minimum, 100 Hz ideal). A watchdog on the STM32 monitors this. No commands = motors off.

---

## Part 4: AprilTag Following — Your First Autonomous Behavior

This is the "hello world" of drone autonomy. You print a marker on paper, the drone detects it with the Pi camera, computes its relative position, and flies to it. No ML required.

### Why AprilTags?

AprilTags are fiducial markers — 2D barcodes designed for robust detection. Unlike QR codes, they're optimized for pose estimation: the algorithm returns the tag's 3D position and orientation relative to the camera. The `apriltag` Python library does all the heavy lifting.

### Setup

```bash
# On the Raspberry Pi
pip install apriltag opencv-python pyserial numpy

# Print a tag from the 36h11 family (tag ID 0), 15cm × 15cm
# https://github.com/AprilRobotics/apriltag-imgs
```

### The code

```python
# autonomy/apriltag_tracker.py
import cv2
import numpy as np
import apriltag
import serial
import struct
import time

# --- Camera setup ---
# Pi Camera via libcamera → OpenCV
# On Pi 4: use picamera2 library
from picamera2 import Picamera2

picam2 = Picamera2()
config = picam2.create_preview_configuration(
    main={"size": (640, 480), "format": "RGB888"}
)
picam2.configure(config)
picam2.start()

# --- AprilTag detector ---
detector = apriltag.Detector(apriltag.DetectorOptions(families='tag36h11'))

# --- Camera calibration ---
# You must calibrate your camera. Use OpenCV's chessboard calibration.
# These are placeholder values — YOUR camera will be different.
# Run: python -c "import cv2; print(cv2.__file__)" and find the calibration tutorial
fx, fy = 500.0, 500.0   # focal length in pixels (replace with your calibration)
cx, cy = 320.0, 240.0   # principal point (image center for 640x480)
tag_size = 0.15          # meters (15cm printed tag)

camera_matrix = np.array([[fx, 0, cx],
                           [0, fy, cy],
                           [0,  0,  1]])
dist_coeffs = np.zeros((4, 1))  # assume no distortion for now

# --- Serial connection to STM32 ---
ser = serial.Serial('/dev/ttyAMA0', 115200, timeout=0.01)

# --- PID controller for position ---
class PositionPID:
    def __init__(self, kp, ki, kd, max_out):
        self.kp = kp; self.ki = ki; self.kd = kd
        self.max_out = max_out
        self.integral = 0.0; self.prev_error = 0.0

    def update(self, error, dt):
        self.integral += error * dt
        self.integral = np.clip(self.integral, -self.max_out, self.max_out)
        derivative = (error - self.prev_error) / dt if dt > 0 else 0
        self.prev_error = error
        return np.clip(self.kp*error + self.ki*self.integral + self.kd*derivative,
                       -self.max_out, self.max_out)

# Position PID: takes position error (meters), outputs angle command (radians)
pid_x = PositionPID(kp=0.5, ki=0.05, kd=0.1, max_out=0.35)  # max 20° tilt
pid_y = PositionPID(kp=0.5, ki=0.05, kd=0.1, max_out=0.35)
pid_z = PositionPID(kp=0.3, ki=0.03, kd=0.1, max_out=0.3)   # max 30% throttle range

def send_command(throttle, roll, pitch, yaw, flags=0x01):
    """Send command frame to STM32. flags 0x01 = autonomy mode."""
    frame = struct.pack('<BffffBB', 0xA5, throttle, roll, pitch, yaw, flags, 0)
    crc = sum(frame) & 0xFF  # simple CRC
    ser.write(frame + bytes([crc]))

# --- Target: hover 1 meter from the tag, at same height ---
target_distance = 1.0  # stay 1 meter away
target_z = 0.0         # same height as tag

last_time = time.time()

print("Starting AprilTag tracker. Point camera at tag...")

while True:
    frame = picam2.capture_array()
    gray = cv2.cvtColor(frame, cv2.COLOR_RGB2GRAY)

    tags = detector.detect(gray)

    now = time.time()
    dt = now - last_time
    last_time = now

    if len(tags) > 0:
        tag = tags[0]  # Use the first detected tag

        # Estimate 3D pose of tag relative to camera
        # The tag corners define a planar rectangle of known size
        object_points = np.array([
            [-tag_size/2, -tag_size/2, 0],
            [ tag_size/2, -tag_size/2, 0],
            [ tag_size/2,  tag_size/2, 0],
            [-tag_size/2,  tag_size/2, 0]
        ], dtype=np.float32)

        image_points = tag.corners.astype(np.float32)

        success, rvec, tvec = cv2.solvePnP(
            object_points, image_points,
            camera_matrix, dist_coeffs
        )

        if success:
            # tvec is [x, y, z] — position of the tag relative to the camera
            # x = right, y = down, z = forward (OpenCV convention)
            tx, ty, tz = tvec.flatten()

            # Errors (what we want minus what we have)
            error_x = 0.0 - tx          # want tag centered horizontally
            error_y = 0.0 - (-ty)       # want tag centered vertically (flip y)
            error_z = target_distance - tz  # want to be target_distance away

            # Position PID → angle commands
            # Negative error in x means tag is to the right →
            #   drone needs to roll right → positive roll command
            roll_cmd  = -pid_x.update(error_x, dt)
            pitch_cmd = -pid_y.update(error_y, dt)
            throttle  = 0.5 + pid_z.update(error_z, dt)  # hover baseline + correction

            # Clamp throttle
            throttle = np.clip(throttle, 0.0, 1.0)

            send_command(throttle, roll_cmd, pitch_cmd, 0.0, 0x01)

            print(f"Tag: x={error_x:.2f}m y={error_y:.2f}m z={error_z:.2f}m "
                  f"→ R:{roll_cmd:.2f} P:{pitch_cmd:.2f} T:{throttle:.2f}")

    else:
        # No tag detected → hover in place (send zero commands)
        # But do NOT send 0.5 throttle — that would be dangerous if the Pi
        # misinterprets. Instead, the STM32 should fall back to the last
        # valid command or enter failsafe.
        pass  # STM32 failsafe will handle this after 200ms of no commands

    # Maintain ~30 Hz loop
    time.sleep(max(0, 0.033 - (time.time() - now)))
```

### What this teaches you

- **Camera calibration**: Intrinsic parameters (focal length, principal point, distortion). Every computer vision project starts here.
- **Pose estimation**: Converting 2D image points + known geometry → 3D position. The foundation of visual odometry.
- **Cascaded control**: Position PID (on the Pi) → angle commands → rate PID (on the STM32) → motors. You've added another outer loop.
- **Serial communication**: Binary protocol between two processors. Same pattern used in every robot.

### AprilTag limitations

- Requires a printed marker in view
- Doesn't handle obstacles
- Marker must be large enough to be visible at the desired distance
- Lighting changes affect detection

These limitations are exactly why ML is the next step — you want the drone to navigate without artificial markers, in environments it hasn't been explicitly programmed for.

---

## Part 5: Behavioral Cloning — Learning from Your Flights

### The idea

You fly the drone manually through a task (e.g., fly toward a red ball, fly through a gate, land on a pad). The Pi records camera images and your stick inputs. You train a convolutional neural network (CNN) to map images → stick commands.

### Data collection

```python
# autonomy/collect_dataset.py
import cv2
import numpy as np
import serial
import struct
import time
import os
from datetime import datetime

# Create dataset directory
dataset_dir = f"dataset_{datetime.now().strftime('%Y%m%d_%H%M%S')}"
os.makedirs(dataset_dir, exist_ok=True)

ser = serial.Serial('/dev/ttyAMA0', 115200)
from picamera2 import Picamera2
picam2 = Picamera2()
config = picam2.create_preview_configuration(main={"size": (320, 240), "format": "RGB888"})
picam2.configure(config)
picam2.start()

samples = []
print("Recording. Fly the drone manually. Ctrl+C to stop.")

try:
    while True:
        # Capture image
        frame = picam2.capture_array()

        # Read stick inputs from STM32 telemetry
        # (STM32 sends back the actual roll/pitch/yaw/throttle commands being executed)
        if ser.in_waiting >= 36:
            data = ser.read(36)
            if data[0] == 0x5A:  # telemetry sync byte
                roll, pitch, yaw, gx, gy, gz, bat, flags = \
                    struct.unpack('<ffffffB', data[1:33])

                # Save sample: (image, commands)
                timestamp = time.time()
                filename = f"{dataset_dir}/{timestamp:.6f}.npy"
                np.save(filename, frame)
                samples.append((timestamp, roll, pitch, yaw))

        time.sleep(0.033)  # ~30 Hz

except KeyboardInterrupt:
    # Save labels
    np.save(f"{dataset_dir}/labels.npy", np.array(samples))
    print(f"Saved {len(samples)} samples to {dataset_dir}")
```

### Training the network

```python
# autonomy/train_behavioral.py
import torch
import torch.nn as nn
import torch.optim as optim
from torch.utils.data import Dataset, DataLoader
import numpy as np
import cv2
import os

class DroneDataset(Dataset):
    def __init__(self, dataset_dir):
        self.labels = np.load(f"{dataset_dir}/labels.npy")
        self.dataset_dir = dataset_dir

    def __len__(self):
        return len(self.labels)

    def __getitem__(self, idx):
        timestamp, roll, pitch, yaw = self.labels[idx]
        image = np.load(f"{self.dataset_dir}/{timestamp:.6f}.npy")

        # Preprocess: resize, normalize to [0,1], channels-first (C,H,W)
        image = cv2.resize(image, (160, 120))  # Downsample for fast training
        image = image.transpose(2, 0, 1).astype(np.float32) / 255.0

        # Target: [roll, pitch, yaw] — skip throttle for now (we want to fly, not hover)
        target = np.array([roll, pitch, yaw], dtype=np.float32)

        return torch.from_numpy(image), torch.from_numpy(target)

class PilotNet(nn.Module):
    """
    Lightweight CNN for predicting stick commands from images.
    Inspired by NVIDIA's PilotNet (2016).
    """
    def __init__(self):
        super().__init__()
        self.conv = nn.Sequential(
            # Input: (3, 120, 160)
            nn.Conv2d(3, 24, 5, stride=2), nn.ReLU(),   # (24, 58, 78)
            nn.Conv2d(24, 36, 5, stride=2), nn.ReLU(),  # (36, 27, 37)
            nn.Conv2d(36, 48, 5, stride=2), nn.ReLU(),  # (48, 12, 17)
            nn.Conv2d(48, 64, 3), nn.ReLU(),             # (64, 10, 15)
            nn.Conv2d(64, 64, 3), nn.ReLU(),             # (64, 8, 13)
            nn.AdaptiveAvgPool2d((1, 1))                 # (64, 1, 1)
        )
        self.fc = nn.Sequential(
            nn.Flatten(),
            nn.Linear(64, 100), nn.ReLU(),
            nn.Dropout(0.5),
            nn.Linear(100, 50), nn.ReLU(),
            nn.Linear(50, 3)  # Output: roll, pitch, yaw
        )

    def forward(self, x):
        x = self.conv(x)
        return self.fc(x)

# --- Training ---
device = torch.device('cuda' if torch.cuda.is_available() else 'cpu')
model = PilotNet().to(device)
criterion = nn.MSELoss()
optimizer = optim.Adam(model.parameters(), lr=0.001)

dataset = DroneDataset("dataset_20260623_120000")  # Your recorded dataset
dataloader = DataLoader(dataset, batch_size=32, shuffle=True)

for epoch in range(50):
    total_loss = 0
    for images, targets in dataloader:
        images, targets = images.to(device), targets.to(device)
        optimizer.zero_grad()
        outputs = model(images)
        loss = criterion(outputs, targets)
        loss.backward()
        optimizer.step()
        total_loss += loss.item()
    print(f"Epoch {epoch+1}: loss = {total_loss/len(dataloader):.6f}")

# Save model
torch.save(model.state_dict(), "pilot_net.pth")
```

### Deployment — running inference on the Pi

```python
# autonomy/deploy_behavioral.py
import torch
import numpy as np
import cv2
import serial
import struct
import time
from picamera2 import Picamera2

# Load model
model = PilotNet()
model.load_state_dict(torch.load("pilot_net.pth", map_location='cpu'))
model.eval()

# Camera and serial setup (same as AprilTag example)
picam2 = Picamera2()
picam2.configure(picam2.create_preview_configuration(
    main={"size": (320, 240), "format": "RGB888"}))
picam2.start()
ser = serial.Serial('/dev/ttyAMA0', 115200)

throttle = 0.55  # Fixed throttle for now (learn this later)

while True:
    frame = picam2.capture_array()
    image = cv2.resize(frame, (160, 120))
    image = image.transpose(2, 0, 1).astype(np.float32) / 255.0
    image_tensor = torch.from_numpy(image).unsqueeze(0)  # Add batch dim

    with torch.no_grad():
        roll, pitch, yaw = model(image_tensor)[0].numpy()

    # Clamp outputs to safe ranges
    roll = np.clip(roll, -0.35, 0.35)    # ±20°
    pitch = np.clip(pitch, -0.35, 0.35)  # ±20°
    yaw = np.clip(yaw, -0.5, 0.5)        # ±28°/s

    send_command(throttle, roll, pitch, yaw, 0x01)
    time.sleep(0.033)  # 30 Hz
```

### Why behavioral cloning usually fails (and what you learn from it)

1. **Distribution shift**: The network only saw "normal flight." When it drifts slightly off-course, it encounters an image it's never seen before and makes a bad decision. That bad decision pushes it further off-course. Cascade failure.

2. **Causal confusion**: The network learns spurious correlations. If you always flew toward a red ball with the same background, it learns "red blob → fly forward" regardless of where the blob actually is.

3. **No recovery**: If the drone gets into trouble (too tilted, too close to an obstacle), the network has never seen recovery maneuvers in your training data.

**The fix is RL** — where the drone learns recovery by crashing thousands of times in simulation. But behavioral cloning teaches you the ML pipeline (data collection, training, deployment) without the complexity of RL. It's a stepping stone.

---

## Part 6: Reinforcement Learning — Letting the Drone Teach Itself

### The RL setup

```
Environment (Simulator)              Agent (Policy Network)
┌─────────────────────┐              ┌─────────────────────┐
│                     │   state      │                     │
│  Drone physics      │─────────────→│  Neural network     │
│  Camera render      │              │  (Actor + Critic)   │
│  Reward function    │   action     │                     │
│                     │←─────────────│  Output: thrust,    │
│  Step → new state   │              │  roll, pitch, yaw   │
│       → reward      │              │                     │
└─────────────────────┘              └─────────────────────┘
```

### The simulator

You cannot train RL directly on a physical drone — it needs millions of trials, and your drone would be destroyed in the first hundred. Simulation is non-negotiable.

**Options:**

| Simulator | Pros | Cons |
|---|---|---|
| **Gymnasium + custom physics** | Fast, simple, pure Python | No visuals (no CV). Only learns from state vectors, not images. |
| **PyBullet** | Free, Python API, built-in drone model | Graphics are basic. Physics fidelity is moderate. |
| **Gazebo + PX4 SITL** | High-fidelity physics, PX4 autopilot in loop | Complex setup. PX4 has its own control stack — you're not using yours. |
| **MuJoCo** | Free, fast, excellent physics | No built-in drone model. You build it yourself. |
| **Isaac Sim (NVIDIA)** | Photorealistic, fast GPU physics, built for RL | Requires NVIDIA GPU. Overkill for learning. |

**My recommendation**: Start with **Gymnasium + a simple quadcopter model** you write yourself. This forces you to understand the physics. Later, move to PyBullet for visual training.

### A minimal drone simulator in Python

```python
# autonomy/drone_env.py
import numpy as np
import gymnasium as gym
from gymnasium import spaces

class QuadcopterEnv(gym.Env):
    """
    A 2D quadcopter (simplified to planar flight for learning).
    State: [x, z, vx, vz, theta, omega]
    Action: [thrust_left, thrust_right] (two motors in 2D)
    Goal: reach target position while staying upright.
    """
    def __init__(self, render_mode=None):
        super().__init__()

        # State: x, z (position), vx, vz (velocity), theta (angle), omega (angular vel)
        self.observation_space = spaces.Box(
            low=-np.inf, high=np.inf, shape=(6,), dtype=np.float32
        )

        # Action: [left_motor, right_motor] in [0, 1]
        self.action_space = spaces.Box(
            low=0.0, high=1.0, shape=(2,), dtype=np.float32
        )

        # Physics constants
        self.dt = 0.02        # 50 Hz control
        self.mass = 1.0       # kg
        self.I = 0.02         # moment of inertia (kg·m²)
        self.arm_length = 0.15  # meters (distance from center to motor)
        self.max_thrust = 15.0  # Newtons per motor at full throttle
        self.g = 9.81

        self.target = np.array([5.0, 2.0])  # target x, z position
        self.max_steps = 500

    def reset(self, seed=None, options=None):
        super().reset(seed=seed)

        # Start near origin, slightly tilted
        self.state = np.array([
            np.random.uniform(-1, 1),   # x
            np.random.uniform(0.5, 1.5),# z
            0.0, 0.0,                   # vx, vz
            np.random.uniform(-0.2, 0.2),# theta (rad)
            0.0                         # omega
        ], dtype=np.float32)

        self.target = np.array([
            np.random.uniform(3, 8),    # target x
            np.random.uniform(1, 3)     # target z
        ])

        self.steps = 0
        return self._get_obs(), {}

    def _get_obs(self):
        # Observation includes relative position to target
        rel_pos = self.target - self.state[:2]
        return np.concatenate([self.state, rel_pos]).astype(np.float32)

    def step(self, action):
        left, right = action

        # Total thrust and differential torque
        total_thrust = (left + right) * self.max_thrust
        torque = (right - left) * self.max_thrust * self.arm_length

        # Extract state
        x, z, vx, vz, theta, omega = self.state

        # Angular acceleration
        alpha = torque / self.I
        omega += alpha * self.dt
        theta += omega * self.dt

        # Linear acceleration (in world frame)
        ax = total_thrust * np.sin(theta) / self.mass
        az = total_thrust * np.cos(theta) / self.mass - self.g

        vx += ax * self.dt
        vz += az * self.dt
        x += vx * self.dt
        z += vz * self.dt

        # Update state
        self.state = np.array([x, z, vx, vz, theta, omega], dtype=np.float32)
        self.steps += 1

        # Reward function
        distance_to_target = np.linalg.norm(self.target - self.state[:2])
        angle_penalty = abs(theta)

        reward = 0.0
        reward += 1.0 / (1.0 + distance_to_target)  # closer = better
        reward += 0.5 * np.exp(-angle_penalty)       # upright = better
        reward -= 0.01  # time penalty (encourages efficiency)

        # Termination conditions
        terminated = False
        truncated = self.steps >= self.max_steps

        # Crash: hit ground or go too far
        if z < 0.0 or z > 10.0 or abs(theta) > np.pi/2 or abs(x) > 15.0:
            terminated = True
            reward -= 100.0  # heavy penalty for crashing

        # Success: within 0.3m of target
        if distance_to_target < 0.3 and abs(theta) < 0.2:
            reward += 50.0  # success bonus
            terminated = True

        return self._get_obs(), reward, terminated, truncated, {}

    def render(self):
        # For debugging: print state
        x, z, vx, vz, theta, omega = self.state
        print(f"pos=({x:.2f},{z:.2f}) vel=({vx:.2f},{vz:.2f}) "
              f"θ={np.degrees(theta):.1f}° ω={omega:.2f}")
```

### Training with Stable-Baselines3 (PPO)

```python
# autonomy/train_rl.py
import gymnasium as gym
from stable_baselines3 import PPO
from stable_baselines3.common.callbacks import EvalCallback
from stable_baselines3.common.monitor import Monitor
from drone_env import QuadcopterEnv

# Create environment
env = QuadcopterEnv()
env = Monitor(env)

# PPO — Proximal Policy Optimization
# A stable, widely-used RL algorithm that works well for continuous control
model = PPO(
    "MlpPolicy",          # Multi-layer perceptron (no vision, state vector only)
    env,
    learning_rate=3e-4,
    n_steps=2048,         # Steps per rollout
    batch_size=64,
    n_epochs=10,
    gamma=0.99,           # Discount factor
    gae_lambda=0.95,      # GAE lambda
    clip_range=0.2,       # PPO clip range
    ent_coef=0.01,        # Entropy coefficient (encourages exploration)
    verbose=1,
    tensorboard_log="./ppo_drone_tensorboard/"
)

# Train
model.learn(total_timesteps=1_000_000)

# Save
model.save("ppo_drone_policy")

# Evaluate
obs, _ = env.reset()
for _ in range(500):
    action, _ = model.predict(obs, deterministic=True)
    obs, reward, terminated, truncated, _ = env.step(action)
    if terminated or truncated:
        obs, _ = env.reset()
```

### What PPO is doing (the intuition)

1. **Collect experience**: Run the current policy in the environment for 2048 steps. Record (state, action, reward, next state).

2. **Compute advantages**: For each step, how much better was this action than the average action in this state? This uses the **critic** network, which predicts the expected future reward from each state.

3. **Update policy**: Adjust the **actor** network weights to increase the probability of good actions (high advantage) and decrease bad actions (low advantage). The PPO "clip" prevents the policy from changing too much in a single update (unlike older algorithms that would catastrophically forget).

4. **Update critic**: Train the critic network to better predict future rewards.

5. **Repeat** from step 1, millions of times.

### Sim-to-real transfer — the hard part

A policy trained in simulation will fail on the real drone because:

1. **Physics mismatch**: Your simulator's mass, inertia, and motor dynamics are approximations. The real drone has slightly different parameters.

2. **Sensor noise**: Your simulator adds Gaussian noise to state observations. Real IMU noise is not perfectly Gaussian.

3. **Latency**: In simulation, actions take effect instantly. On the real drone, there's communication delay (Pi → STM32 → ESC → motor → thrust).

4. **Visual gap**: If you train on rendered images, the real camera sees different lighting, textures, and backgrounds.

**Techniques to bridge the gap:**

**Domain randomization**: During training, randomize physics parameters (mass ±10%, thrust ±15%), sensor noise levels, lighting conditions, and background textures. The policy learns to be robust to variation.

```python
# In your environment reset():
self.mass = np.random.uniform(0.9, 1.1)           # Randomized mass
self.max_thrust = np.random.uniform(13.0, 17.0)    # Randomized thrust
self.arm_length = np.random.uniform(0.14, 0.16)   # Randomized arm length
```

**Action repeat and latency simulation**: Buffer actions and apply them with a delay to simulate real-world latency.

**Observation noise**: Add realistic noise models based on your actual BMI270 measurements.

**Progressive training**: Start in perfect simulation, progressively add noise and randomization, then transfer to real hardware.

### From state vectors to vision

The 2D drone simulator uses ground-truth state `[x, z, vx, vz, theta, omega]` as input. The real drone has a camera, not a state oracle. To use vision:

1. **Train in state space first** — get the RL pipeline working
2. **Add a renderer** — use PyBullet to render RGB images from the drone's perspective
3. **Train a visual encoder** — either end-to-end (CNN processes images → policy) or two-stage (CNN estimates state → state-based policy)

The two-stage approach (train a state estimator, then use the state-based policy) is easier to debug and often works better in practice.

---

## Part 7: What to Do, In Order

### Phase A: AprilTag Following (2 weekends)

**Weekend 1 — Setup**
- Flash Raspberry Pi OS, connect camera, test OpenCV + apriltag
- Wire Pi ↔ STM32 UART
- Implement binary protocol on both sides
- Test: Pi sends commands, STM32 acknowledges

**Weekend 2 — Flight**
- Print AprilTag, mount on wall
- Implement position PID on Pi
- First autonomous flight: drone flies to tag and hovers
- Tune position PID gains

**Done when**: Drone reliably navigates to and hovers in front of a printed tag. You can place the tag anywhere and the drone finds it.

### Phase B: Behavioral Cloning (3 weekends)

**Weekend 1 — Data collection**
- Fly the drone manually through a simple maneuver (fly toward an object, land on a pad)
- Record 10-20 minutes of (image, stick input) pairs
- Label and clean the dataset

**Weekend 2 — Training**
- Train PilotNet (or your own CNN) on collected data
- Evaluate on held-out validation set
- Iterate on architecture and hyperparameters

**Weekend 3 — Deployment**
- Run inference on the Pi at 30 Hz
- Test on the real drone with a human ready to take over
- Expect it to fail spectacularly. Debug what it learned (saliency maps, confusion matrices)
- This is where you learn the most — why models fail in the real world

### Phase C: Reinforcement Learning (6-8 weekends)

**Weeks 1-2 — Simulator + state-based RL**
- Build the 2D drone environment
- Train PPO to hover and navigate to targets
- Visualize trajectories, debug reward function

**Weeks 3-4 — 3D simulation**
- Port to PyBullet with a 3D quadcopter model
- Train in 3D with state vectors
- Add domain randomization

**Weeks 5-6 — Vision-based RL**
- Add camera rendering to the simulator
- Train visual encoder + policy (end-to-end or two-stage)
- Domain randomization for vision (textures, lighting, backgrounds)

**Weeks 7-8 — Sim-to-real transfer**
- Deploy trained policy to Pi
- Progressive testing: tethered hover → free hover → navigation
- Collect real-world data, fine-tune in simulation
- Final milestone: drone navigates to target without AprilTags, using only camera

---

## Part 8: Key ML Concepts You'll Learn

| Concept | When you'll encounter it | Why it matters |
|---|---|---|
| **Convolutional neural networks** | Behavioral cloning | The architecture behind all modern computer vision. You'll understand kernels, feature maps, receptive fields. |
| **Sim-to-real gap** | RL deployment | The fundamental challenge of robot learning. Why robots trained in simulation fail in the real world, and how to fix it. |
| **Domain randomization** | Sim-to-real transfer | Train on varied simulations → policy generalizes to real world. The technique that made robot RL practical. |
| **Reward engineering** | RL training | The art of designing reward functions. Too sparse → never learns. Too dense → exploits loopholes. The hardest part of RL. |
| **PPO / Actor-Critic** | RL algorithm | The industry-standard RL algorithm. You'll implement it, use it, and understand why the clip matters. |
| **Cascaded control** | AprilTag → PID | Position loop (Pi) → attitude loop (STM32) → rate loop (STM32). Understanding layered control systems. |
| **Latency in control systems** | Real deployment | 50ms of delay can make a stable controller unstable. You'll measure it, simulate it, and compensate for it. |
| **Overfitting in control** | Behavioral cloning | Your model memorized the training trajectories but can't recover from deviations. The control analog of overfitting. |

---

## Part 9: What You Don't Need (Yet)

| Thing | Why skip it for now |
|---|---|
| **GPS-based navigation** | GPS won't teach you perception. It's also boring compared to vision. Add it after visual autonomy works. |
| **SLAM (Simultaneous Localization and Mapping)** | Building a map while navigating is a PhD-level problem. Start with known environments and work up. |
| **Obstacle avoidance with depth sensors** | Adding an Intel RealSense or stereo camera is great, but it's another hardware integration. Master monocular vision first. |
| **Multi-agent RL** | Swarms of drones are cool. They're also 10× harder than single-drone autonomy. |
| **Transformer-based policies** | Transformers need data and compute that don't match a first RL project. CNNs and MLPs are fine. |

---

## Part 10: Required Software Stack

### On the Raspberry Pi

```bash
# OS
# Flash Raspberry Pi OS Lite (64-bit, no desktop) for faster inference

# Python packages
pip install \
    torch torchvision \          # Deep learning
    opencv-python \              # Computer vision
    apriltag \                   # Fiducial detection
    picamera2 \                  # Pi Camera interface
    pyserial \                   # UART communication
    numpy \                      # Numerical computing
    matplotlib \                 # Plotting (optional, for debugging)

# Optional: ONNX Runtime for faster CPU inference
pip install onnxruntime
```

### On your laptop (for training)

```bash
# Python packages
pip install \
    torch torchvision \          # Deep learning with GPU support
    stable-baselines3 \          # RL algorithms (PPO, SAC, TD3)
    gymnasium \                  # RL environment interface
    pybullet \                   # 3D physics simulator
    tensorboard \                # Training visualization
    opencv-python \              # CV for dataset preprocessing
    jupyter \                    # Experimentation notebooks
```

### GPU requirements for training

- **Behavioral cloning**: A CPU is fine. Training PilotNet takes <30 minutes.
- **RL with state vectors**: CPU is fine for the 2D environment. Training takes 1-2 hours.
- **RL with vision**: You need a GPU. Any NVIDIA GPU with 4GB+ VRAM (GTX 1060 or better). Training takes 8-24 hours.
- **No GPU?** Use Google Colab (free GPU) or rent cloud GPUs by the hour (~$0.50/hr).

---

## Part 11: Safety for Autonomous Flight

Autonomous flight introduces new failure modes:

1. **Runaway**: The policy commands full throttle in an unexpected direction. The drone flies away at high speed.

2. **Oscillation**: The position PID or RL policy enters a feedback loop, causing the drone to oscillate with increasing amplitude until it crashes.

3. **Vision failure**: Sun glare, low light, or a smudged camera lens blinds the drone. It flies blind.

### Safety measures

| Measure | Implementation |
|---|---|
| **Geofence** | STM32 enforces a virtual box (e.g., 10m × 10m × 5m). If the drone exits, motors cut. |
| **Tilt limit** | STM32 caps maximum tilt to 30°. If the Pi commands more, it's clamped. |
| **Kill switch** | Physical switch on the transmitter. Overrides autonomy mode, forces disarm. |
| **Altitude floor** | If altitude < 0.5m and descending, cut throttle. Prevents ground strikes. |
| **Arming procedure** | Two-step arm: Pi sends arm command + pilot holds a switch. Both must agree. |
| **Logging** | STM32 logs all received commands + actual state to SD card. Post-mortem analysis. |
| **Simulation validation** | Every policy is tested in simulation for 100+ episodes before touching hardware. |
| **Progressive deployment** | Tethered → 1m hover → 2m box → free navigation. Don't skip steps. |

---

## Part 12: The Meta-Skill You're Actually Learning

Autonomous drones sit at the intersection of:

- **Embedded systems** — the STM32 running hard real-time control
- **Control theory** — PID, cascaded loops, stability margins
- **Computer vision** — camera geometry, pose estimation, feature detection
- **Machine learning** — CNNs, reinforcement learning, domain adaptation
- **Robotics** — sensor fusion, sim-to-real transfer, safety engineering

No single course teaches all of this. You're building the integration skill — knowing enough about each layer to make them work together. That's the skill people get hired for.

---

## Quick Reference: Autonomy Shopping List

| Item | Cost | Priority |
|---|---|---|
| Raspberry Pi 4 (4GB) | $55 | Phase A |
| Pi Camera Module 3 | $25-40 | Phase A |
| MicroSD card (32GB+) | $10 | Phase A |
| 5V BEC/regulator | $5-10 | Phase A |
| Pi 4 heatsink | $5 | Phase A |
| UART level shifter (optional) | $3 | Phase A |
| **Autonomy subtotal** | **~$100-120** | |

The autonomy hardware can wait until the drone flies under manual control. AprilTags and the behavioral cloning pipeline can be prototyped on your laptop with a USB webcam before the Pi is even ordered.
