# VisionDesk Student Android App

This is the Android version of the **VisionDesk Student** client module.

## Project Structure
- `app/src/main/java/com/visiondesk/student/`
  - `MainActivity.kt`: Jetpack Compose UI Entry point.
  - `network/Protocol.kt`: MessagePack + `VD01` binary framing protocol implementation matching `common/protocol.py`.
  - `network/NetworkManager.kt`: UDP auto-discovery (Port 9999) + TCP connection loop (Port 8888).
  - `service/StudentAgentService.kt`: Foreground service for background activity on Android devices.
  - `ui/DashboardScreen.kt`: Student dashboard UI.

## Building the APK

### Prerequisites
- Android Studio / Android SDK (API 34) installed on your system.

### Build Command
Run the following command inside `android_student` directory:

```bash
./gradlew assembleDebug
```
or on Windows CMD / PowerShell:
```cmd
gradlew.bat assembleDebug
```

The compiled APK file will be output to:
`android_student/app/build/outputs/apk/debug/app-debug.apk`
