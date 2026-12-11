<p align="center">
  <img src="assets/logo.png" alt="VisionDesk Logo" width="140" />
</p>

<h1 align="center">VisionDesk</h1>

<p align="center">
  <strong>LAN-Based Classroom Management, Live Screen Monitoring &amp; Broadcasting Suite</strong>
</p>

<p align="center">
  <img src="https://img.shields.io/badge/Python-3.10%2B-3776AB?style=for-the-badge&logo=python&logoColor=white" alt="Python 3.10+" />
  <img src="https://img.shields.io/badge/GUI-PySide6%20(Qt)-41CD52?style=for-the-badge&logo=qt&logoColor=white" alt="PySide6" />
  <img src="https://img.shields.io/badge/Android-Kotlin%20%2B%20Compose-7F52FF?style=for-the-badge&logo=kotlin&logoColor=white" alt="Kotlin & Jetpack Compose" />
  <img src="https://img.shields.io/badge/Protocol-VD01%20%7C%20MessagePack-orange?style=for-the-badge" alt="VD01 Protocol" />
  <img src="https://img.shields.io/badge/Platform-Windows%20%7C%20Android-0078D6?style=for-the-badge&logo=windows&logoColor=white" alt="Windows & Android" />
</p>

---

**VisionDesk** is a lightweight, zero-configuration classroom management and remote monitoring suite built for schools, computer labs, and training centers. It connects a central **Teacher Console** to **Windows** and **Android** student devices over a local area network (LAN)—no internet connection or cloud server required.

## Table of Contents

- [Key Features](#-key-features)
- [System Architecture](#-system-architecture)
- [VD01 Network Protocol](#-vd01-network-protocol)
- [Project Structure](#-project-structure)
- [Getting Started](#-getting-started)
  - [1. Desktop (From Source)](#1-desktop-from-source)
  - [2. Building Windows Executables & Installer](#2-building-windows-executables--installer)
  - [3. Building the Android Student App](#3-building-the-android-student-app)
- [Configuration & Network Ports](#-configuration--network-ports)
- [Tech Stack](#-tech-stack)

---

## ✨ Key Features

### 🖥️ Monitoring & Broadcasting
- **Live Screen Monitoring:** View real-time grid thumbnails of all connected student desktops and double-click to inspect any workstation in full detail.
- **Screen & Audio Broadcast:** Stream the teacher's display and audio live to all connected student screens.
- **Interactive Whiteboard:** Draw, annotate, and teach using a built-in whiteboard broadcastable directly to the class.

### 🎮 Remote Control & Lab Enforcement
- **Full Remote Control:** Take direct mouse (move, click, scroll) and keyboard control of any student PC for hands-on troubleshooting.
- **Screen Lock / Unlock:** Instantly lock student screens during lectures, instructions, or exams.
- **Process Manager:** Inspect running applications on student machines and remotely terminate distracting processes.
- **Web Restrictions:** Toggle web access restrictions on student workstations directly from the Teacher Console.

### 💬 Classroom Engagement
- **Live Quizzes:** Push timed multiple-choice quizzes to students and track real-time responses and accuracy in SQLite.
- **Classroom Chat:** Two-way messaging between the teacher and individual students or the entire lab.
- **File Distribution & Collection:** Distribute assignments/resources to all student machines and collect submitted work seamlessly.

### 🌐 Networking & Cross-Platform Clients
- **Zero-Config LAN Auto-Discovery:** Automatic student/teacher discovery over UDP broadcast (`Port 9999`) with automatic TCP reconnection (`Port 8888`).
- **Windows Student Agent:** Runs quietly in the background with optional Windows Startup auto-launch and PyInstaller `.exe` packaging.
- **Android Student App:** Native Kotlin + Jetpack Compose client with a foreground service and full `VD01` protocol compatibility.

---

## 🏗️ System Architecture

```mermaid
flowchart LR
    subgraph Teacher["Teacher PC (PySide6 + asyncio)"]
        TC["Teacher Console UI"]
        DS["UDP Discovery Server\n(Port 9999)"]
        TS["TCP Teacher Server\n(Port 8888)"]
        DB[("SQLite DB\nschool.db")]
        TC <--> TS
        TC <--> DS
        TS <--> DB
    end

    subgraph Students["Connected Student Devices (LAN)"]
        WIN["Windows Student Agent\n(Python / PySide6)"]
        AND["Android Student App\n(Kotlin / Jetpack Compose)"]
    end

    DS -. "UDP Auto-Discovery\n& Heartbeats" .-> WIN
    DS -. "UDP Auto-Discovery\n& Heartbeats" .-> AND
    TS <== "VD01 Binary Framing\n(MessagePack + CRC32)" ==> WIN
    TS <== "VD01 Binary Framing\n(MessagePack + CRC32)" ==> AND
```

---

## 📡 VD01 Network Protocol

VisionDesk uses a custom, cross-language binary framing protocol (`common/protocol.py` & `Protocol.kt`) over TCP to guarantee message integrity and low overhead:

| Field | Size | Type | Description |
| :--- | :---: | :---: | :--- |
| **Magic** | 4 bytes | `4s` | Fixed protocol signature (`VD01`) |
| **Command** | 16 bytes | `16s` | UTF-8 command identifier, null-padded (e.g., `BROADCAST_FRAME`, `LOCK_SCREEN`, `START_QUIZ`) |
| **Payload Length** | 4 bytes | `uint32` | Length of the serialized payload in bytes (big-endian) |
| **Checksum** | 4 bytes | `uint32` | `CRC32` checksum of the payload for corruption detection |
| **Payload** | Variable | `bytes` | MessagePack-serialized payload or raw JPEG/audio frame bytes |

---

## 📂 Project Structure

```text
VisionDesk/
├── main_teacher.py          # Entry point for the Teacher Console
├── main_student.py          # Entry point for the Windows Student Agent
├── build_executables.py     # PyInstaller build script for Windows .exe binaries
├── teacher/                 # Teacher Console UI, broadcast, whiteboard, quiz, chat & file managers
├── student/                 # Student Agent, screen capture, input simulator, display & quiz UI
├── common/                  # Shared VD01 protocol, SQLite models, logging & config management
├── android_student/         # Native Android Student app (Kotlin, Jetpack Compose, Gradle)
├── installer/               # Inno Setup script (VisionDesk_Setup.iss) & PowerShell helpers
└── assets/                  # Application icons and branding assets
```

---

## 🚀 Getting Started

### 1. Desktop (From Source)

**Prerequisites:** Python 3.10+ on Windows

1. Clone the repository:
   ```bash
   git clone https://github.com/bkmathannagan/VisionDesk.git
   cd VisionDesk
   ```
2. Install required Python packages:
   ```bash
   pip install PySide6 msgpack mss Pillow opencv-python numpy
   ```
3. Launch the **Teacher Console**:
   ```bash
   python main_teacher.py
   ```
   > **Default Login Password:** `admin` (can be changed in Teacher Console settings).

4. Launch the **Student Agent** on student PCs:
   ```bash
   python main_student.py
   ```

### 2. Building Windows Executables & Installer

Compile standalone Windows binaries (`VisionDeskTeacher.exe` and `VisionDeskStudent.exe`) using PyInstaller:

```bash
pip install pyinstaller
python build_executables.py
```

To package both executables into a single Windows installer with automatic Firewall rules and Student startup registration, compile `installer/VisionDesk_Setup.iss` using **Inno Setup**.

### 3. Building the Android Student App

**Prerequisites:** Android Studio or Android SDK (Compile/Target SDK 34, Min SDK 24)

```bash
cd android_student
./gradlew assembleDebug        # macOS / Linux
gradlew.bat assembleDebug      # Windows
```

The compiled APK is generated at `android_student/app/build/outputs/apk/debug/app-debug.apk`. See [`android_student/README.md`](android_student/README.md) for more details.

---

## ⚙️ Configuration & Network Ports

Ensure your local firewall allows traffic on the following LAN ports (automatically configured by the Inno Setup installer):

| Port | Protocol | Purpose |
| :---: | :---: | :--- |
| **8888** | TCP | Primary Teacher–Student control, screen frames, audio, chat, quizzes & file transfers |
| **9999** | UDP | Automatic LAN discovery and student presence heartbeats |

Configuration files and the SQLite database (`school.db`) are automatically initialized on first run with sensible defaults (`fps: 5`, `jpeg_quality: 60`, `theme: dark`, `teacher_ip: auto`).

---

## 🛠️ Tech Stack

- **Desktop Application:** Python 3, PySide6 (Qt 6), `asyncio`, SQLite
- **Capture & Imaging:** `mss`, OpenCV (`cv2`), Pillow, NumPy
- **Android Client:** Kotlin, Jetpack Compose (Material 3), Kotlin Coroutines, Jackson MessagePack
- **Serialization:** MessagePack + CRC32 binary framing (`VD01`)
- **Distribution:** PyInstaller & Inno Setup

---

<p align="center">
  Built for modern classrooms &amp; computer labs.
</p>
