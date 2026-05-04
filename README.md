# Kassandra IA

This repository provides a multimodal desktop assistant with voice, gesture, face, and real-time object recognition workflows.

## Language

- [English](#english)
- [Deutsch](#deutsch)

---

## English

### Overview

Kassandra IA is a local-first Python assistant with:

- voice recognition (VOSK) and text-to-speech
- gesture-based desktop control (MediaPipe + PyAutoGUI)
- user authentication (password and face login)
- real-time object recognition in the **Dead Eyes** tab (YOLO)
- chat with Wikipedia-first response flow

The main UI is built with PySide6 in `kassandra_qt.py`.

### Project structure

- `kassandra_qt.py`: main PySide6 application and tabs.
- `kassandra.py`: core logic (voice, gestures, DB, face, wiki, local actions).
- `kassandra.db`: SQLite user database.
- `models/`: voice and vision models.
- `README.md`: project documentation.

### Requirements

- Python 3.10 recommended.
- Windows 10/11 recommended (current primary environment).
- Webcam and microphone.
- Permission for camera/microphone and mouse control.

### Installation

```powershell
python -m venv venv
.\venv\Scripts\Activate.ps1
python -m pip install --upgrade pip
pip install pyside6 opencv-python mediapipe vosk sounddevice pyttsx3 pyautogui pillow requests face-recognition pywin32 ultralytics
```

If you hit a `mediapipe` and `numpy` conflict:

```powershell
pip install "numpy<2"
```

### Model setup

#### Voice model (required)

Place the VOSK PT model at:

```text
models/vosk-model-small-pt-0.3/
```

#### Dead Eyes model (required for object recognition)

Supported model paths:

- `models/knife_detector.onnx`
- `models/knife_detector.pt`
- `models/yolov8n.pt`

Label file:

```text
models/knife_labels.txt
```

Generate labels from `coco.yaml`:

```powershell
$src="C:\path\to\coco.yaml"
$dst="D:\kassandra\models\knife_labels.txt"
Get-Content $src |
  Where-Object { $_ -match '^\s*\d+\s*:\s*' } |
  ForEach-Object { ($_ -replace '^\s*\d+\s*:\s*','').Trim() } |
  Set-Content $dst -Encoding UTF8
```

### Run

Main app:

```powershell
python .\kassandra_qt.py
```

Legacy fallback app:

```powershell
python .\kassandra.py
```

### Current features

- Initial auth screen before system access.
- Account area in the top-right after login.
- Tabs: Voice, Gestures, Dead Eyes, Users, Chat, Admin.
- Chat and voice action commands:
  - `abra o google`
  - `abra o youtube`

### Dead Eyes target classes (current config)

- `knife` (COCO 43)
- `banana` (COCO 46)
- `apple` (COCO 47)
- `orange` (COCO 49)
- `cell phone` (COCO 67)

### Gesture controls

- index finger: cursor move
- pinch: click/drag + voice trigger
- peace sign: screenshot
- fist: scroll mode toggle

### Data and security notes

- Local SQLite DB (`kassandra.db`)
- Passwords stored as SHA-256 hash
- Face embeddings stored as BLOB
- Admin credentials are currently hardcoded and should be replaced for production use

### Troubleshooting

1. Camera not starting:
- close other apps using the camera
- retry start/stop for the affected tab
- test with another camera index/device

2. Low-light accuracy drops:
- add frontal light
- use a better sensor/webcam
- keep camera focus stable

3. VOSK model error:
- verify `models/vosk-model-small-pt-0.3` path

4. `numpy` / `mediapipe` conflict:
- reinstall `numpy<2` in the active virtual environment

---

## Deutsch

### Ueberblick

Kassandra IA ist ein lokal ausgelegter Python-Assistent mit:

- Spracherkennung (VOSK) und Text-to-Speech
- Gestensteuerung fuer den Desktop (MediaPipe + PyAutoGUI)
- Benutzerauthentifizierung (Passwort und Face-Login)
- Echtzeit-Objekterkennung im Tab **Dead Eyes** (YOLO)
- Chat mit Wikipedia-basierter Antwortprioritaet

Die Hauptoberflaeche ist in PySide6 umgesetzt (`kassandra_qt.py`).

### Projektstruktur

- `kassandra_qt.py`: Hauptanwendung (PySide6) und Tabs.
- `kassandra.py`: Kernlogik (Sprache, Gesten, DB, Face, Wiki, lokale Aktionen).
- `kassandra.db`: SQLite-Datenbank fuer Benutzer.
- `models/`: Modelle fuer Sprache und Vision.
- `README.md`: Projektdokumentation.

### Voraussetzungen

- Python 3.10 empfohlen.
- Windows 10/11 empfohlen (aktuelles Hauptzielsystem).
- Webcam und Mikrofon.
- Berechtigungen fuer Kamera/Mikrofon und Maussteuerung.

### Installation

```powershell
python -m venv venv
.\venv\Scripts\Activate.ps1
python -m pip install --upgrade pip
pip install pyside6 opencv-python mediapipe vosk sounddevice pyttsx3 pyautogui pillow requests face-recognition pywin32 ultralytics
```

Bei Konflikt zwischen `mediapipe` und `numpy`:

```powershell
pip install "numpy<2"
```

### Modell-Setup

#### Sprachmodell (Pflicht)

VOSK-Modell unter:

```text
models/vosk-model-small-pt-0.3/
```

#### Dead Eyes Modell (Pflicht fuer Objekterkennung)

Unterstuetzte Modellpfade:

- `models/knife_detector.onnx`
- `models/knife_detector.pt`
- `models/yolov8n.pt`

Label-Datei:

```text
models/knife_labels.txt
```

### Start

Hauptanwendung:

```powershell
python .\kassandra_qt.py
```

Legacy-Fallback:

```powershell
python .\kassandra.py
```

### Aktuelle Funktionen

- Initialer Login/Registrierungsscreen vor Systemzugriff.
- Konto-Bereich oben rechts nach Login.
- Tabs: Voice, Gestures, Dead Eyes, Users, Chat, Admin.
- Aktionsbefehle in Chat und Sprache:
  - `abra o google`
  - `abra o youtube`

### Dead Eyes Zielklassen (aktuelle Konfiguration)

- `knife` (COCO 43)
- `banana` (COCO 46)
- `apple` (COCO 47)
- `orange` (COCO 49)
- `cell phone` (COCO 67)

### Gestensteuerung

- Zeigefinger: Maus bewegen
- Pinch: Klick/Drag + Sprachtrigger
- Peace-Zeichen: Screenshot
- Faust: Scroll-Modus umschalten

### Daten und Sicherheit

- Lokale SQLite-Datenbank (`kassandra.db`)
- Passwoerter als SHA-256 Hash
- Face-Embeddings als BLOB gespeichert
- Admin-Zugangsdaten sind aktuell im Code hinterlegt und sollten fuer Produktion ersetzt werden

### Fehlerbehebung

1. Kamera startet nicht:
- andere Apps mit Kamerazugriff schliessen
- Tab stoppen/starten
- anderes Kamera-Geraet oder Index testen

2. Schlechte Erkennung bei wenig Licht:
- frontales Licht verbessern
- bessere Kamera verwenden
- Fokus stabil halten

3. VOSK-Fehler:
- Pfad `models/vosk-model-small-pt-0.3` pruefen

4. `numpy` / `mediapipe` Konflikt:
- `numpy<2` im aktiven Virtual Environment installieren
