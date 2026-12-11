# VisionDesk

**VisionDesk** is a lightweight, LAN-based classroom management and remote monitoring system built for schools and computer labs. It connects a central **Teacher Console** to **Windows** and **Android** student devices over a local network with zero-configuration auto-discovery.

## Features

- **Live Screen Monitoring:** View real-time thumbnails and full-screen feeds of connected student desktops.
- **Screen & Audio Broadcast:** Stream the teacher's screen, audio, or an interactive **Whiteboard** directly to all student screens.
- **Remote Control:** Take direct mouse and keyboard control of any student workstation for hands-on assistance.
- **Device & Focus Controls:** Lock/unlock student screens, inspect or terminate running processes, and toggle web restrictions.
- **Live Quizzes:** Push multiple-choice quizzes to students and track responses in real time.
- **Classroom Chat:** Two-way messaging between the teacher and individual or grouped students.
- **File Distribution & Collection:** Send materials to student machines and receive file submissions.
- **LAN Auto-Discovery:** Automatic peer discovery via UDP broadcast (`Port 9999`) with persistent TCP sessions (`Port 8888`).
- **Cross-Platform Student Support:** Includes a Windows background agent (with auto-start and standalone `.exe` packaging) and an Android client built with Kotlin & Jetpack Compose.

## Architecture & Tech Stack

- **Desktop (Teacher & Student):** Python 3, PySide6 (Qt), `asyncio`, SQLite
- **Android Student Client:** Kotlin, Jetpack Compose, Android Foreground Service
- **Networking Protocol:** Custom `VD01` binary framing with MessagePack serialization and CRC32 integrity checks over TCP/UDP
- **Packaging:** PyInstaller (`VisionDeskTeacher.exe` & `VisionDeskStudent.exe`)

## Project Structure

- `main_teacher.py` / `teacher/` — Teacher Console UI, broadcast manager, whiteboard, quiz, chat, and file managers
- `main_student.py` / `student/` — Windows Student Agent, screen capture, input simulation, and receiver
- `android_student/` — Native Android student client (Kotlin + Jetpack Compose)
- `common/` — Shared configuration, SQLite database models, logging, and `VD01` protocol implementation
- `installer/` — Installer assets and packaging scripts
- `build_executables.py` — PyInstaller build script for Windows executables

## Getting Started

### Running from Source (Desktop)
1. Install Python 3.10+ and required packages (`PySide6`, `msgpack`, etc.).
2. Launch the Teacher Console:
   ```bash
   python main_teacher.py
   ```
3. Launch the Student Agent on student PCs:
   ```bash
   python main_student.py
   ```

### Building Windows Executables
```bash
python build_executables.py
```

### Building the Android Student App
See [android_student/README.md](android_student/README.md) for Gradle build instructions.
