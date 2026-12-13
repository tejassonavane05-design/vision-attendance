# VisionAttendance 🎓
### Advanced Face Recognition Attendance System
**Branch:** Computer Science / Information Technology  
**Technology Stack:** Python 3, OpenCV (Haar Cascades + LBPH Recognizer), SQLite3, Flask, HTML5 WebRTC, Vanilla CSS  
**Difficulty Level:** Intermediate

---

## 🌟 Overview
**VisionAttendance** is a computer vision-powered attendance system designed for universities, schools, and corporate institutions. It eliminates traditional manual roll calls and RFID badge proxy attendance through real-time facial recognition.

### Key Capabilities
- **Dual Operating Modes**:
  1. **Web Dashboard Portal**: Modern, responsive single-page web app with WebRTC camera streaming, real-time bounding boxes, live attendance logs, and interactive analytics.
  2. **Native OpenCV Desktop GUI**: Standalone terminal scripts (`recognize_cli.py` & `register_cli.py`) with native `cv2.imshow()` display.
- **Accurate Face Recognition**: Built on OpenCV's Local Binary Pattern Histograms (**LBPH**) combined with Haar Cascade face detection, histogram equalization, and normalized 200x200 ROI pre-processing.
- **Robust SQLite Database**: Schema indexing students, daily check-in timestamps, match confidence percentages, and anti-duplicate check-in protection.
- **Reporting & Export**: Filter attendance logs by date, department, or student ID, with 1-click **CSV** and **Printable PDF/HTML** report generation.
- **Pre-Seeded Demo Data**: Includes enrolled students (*Alex Chen*, *Marcus Vance*, *Priya Patel*) and 1-click face simulation buttons so you can test recognition immediately without physical camera dependencies.

---

## 📐 System Architecture

```
                                  +------------------------------------+
                                  |   Webcam Video Feed (WebRTC/CV2)   |
                                  +-----------------+------------------+
                                                    |
                                                    v
                                  +------------------------------------+
                                  |    OpenCV Haar Cascade Classifier  |
                                  |   (haarcascade_frontalface_default)|
                                  +-----------------+------------------+
                                                    | (Cropped Face ROI)
                                                    v
                                  +------------------------------------+
                                  |        Face Preprocessing          |
                                  |  Grayscale + EqualizeHist + 200x200|
                                  +-----------------+------------------+
                                                    |
                                                    v
                                  +------------------------------------+
                                  |      OpenCV LBPH Face Recognizer   |
                                  |       (cv2.face.LBPHFaceRecognizer)|
                                  +-----------------+------------------+
                                                    |
                     +------------------------------+-------------------------------+
                     |                                                              |
                     v (Recognized Face)                                            v (Unknown Face)
      +------------------------------+                              +-------------------------------+
      | Check Cooldown / Anti-Spam   |                              |  Bounding Box: Red            |
      | Insert SQLite Attendance Log |                              |  Label: "Unknown Face"        |
      | Trigger Chime & Green Box    |                              +-------------------------------+
      +------------------------------+
```

---

## 🚀 Quick Start Guide

### 1. Prerequisites
Ensure you have Python 3.8+ installed (compatible with Python 3.10, 3.11, 3.12, 3.13, and 3.14).

### 2. Automatic One-Click Launch
Run the startup script:
```bash
./run.sh
```

Or run manually:
```bash
# 1. Activate virtual environment
source .venv/bin/activate

# 2. Install dependencies
pip install -r requirements.txt

# 3. Seed demo data (optional, already seeded)
python seed_demo_data.py

# 4. Start the Web Portal
python app.py
```
Open **[http://localhost:5000](http://localhost:5000)** in your web browser.

---

## 💻 Operating Modes

### Option A: Web Dashboard (Recommended)
1. Navigate to **[http://localhost:5000](http://localhost:5000)**.
2. In the **Live Scanner** tab:
   - Click **"Launch Camera Feed"** to activate your webcam.
   - Or click **"⚡ 1-Click Simulation"** buttons (*Alex Chen*, *Marcus Vance*, *Priya Patel*) to test immediate recognition with pre-enrolled student portraits.
3. In the **Enroll Student** tab:
   - Fill in Student ID, Name, Department, and Email.
   - Use **"Auto-Capture 20 Face Samples"** with live webcam, or upload portrait photos.
   - Click **"Enroll Student & Train LBPH Recognizer"**.
4. In the **Attendance Logs & Reports** tab:
   - View attendance statistics, 7-day trend chart, and filtered records.
   - Click **"Download CSV"** or **"Print / PDF Report"**.

### Option B: Native OpenCV Window (CLI)
To run in terminal with OpenCV GUI window:
```bash
# 1. Face Recognition Attendance Scanner
.venv/bin/python recognize_cli.py

# 2. Enroll a New Student via Camera
.venv/bin/python register_cli.py
```

---

## 📂 Project Structure

```
chiu/
├── app.py                      # Flask Web Server & REST API endpoints
├── attendance_system.py        # Core Engine: DatabaseManager & FaceEngine (LBPH)
├── recognize_cli.py            # Standalone OpenCV Desktop Recognition GUI
├── register_cli.py             # Standalone OpenCV Desktop Student Registration GUI
├── seed_demo_data.py           # Demo dataset seeder with synthetic history
├── requirements.txt            # Python dependencies
├── run.sh                      # Shell launch script
├── models/
│   ├── haarcascade_frontalface_default.xml # Haar Cascade face detector
│   ├── trained_lbph.yml       # Serialized LBPH model weights
│   └── id_mapping.json        # Mapping between string student IDs and model labels
├── dataset/                    # Enrolled students' cropped facial sample images
│   ├── CS-2026-001/
│   ├── CS-2026-105/
│   └── IT-2026-042/
├── data/
│   └── attendance.db           # SQLite 3 Database
├── templates/
│   └── index.html              # Responsive glassmorphism web dashboard
└── static/
    ├── css/style.css           # Premium dark theme styling & animations
    ├── js/app.js               # WebRTC camera capture, audio chime & API integration
    └── images/                 # Avatars and UI assets
```

---

## 📊 Database Schema (SQLite)

### Table: `students`
| Column | Type | Description |
|---|---|---|
| `id` | INTEGER PRIMARY KEY | Internal autoincrement ID |
| `student_id` | TEXT UNIQUE | Institutional roll / registration number |
| `name` | TEXT | Student full name |
| `department` | TEXT | Department / Branch (e.g., Computer Science) |
| `email` | TEXT | Contact email address |
| `phone` | TEXT | Contact telephone |
| `sample_count` | INTEGER | Number of face training images |
| `registered_at` | TEXT | ISO registration timestamp |

### Table: `attendance`
| Column | Type | Description |
|---|---|---|
| `id` | INTEGER PRIMARY KEY | Autoincrement log ID |
| `student_id` | TEXT | Foreign key referencing `students.student_id` |
| `date` | TEXT | Date string (`YYYY-MM-DD`) |
| `time` | TEXT | Time string (`HH:MM:SS`) |
| `status` | TEXT | 'Present' or 'Late' |
| `confidence` | REAL | Facial match confidence percentage |

---

## 🔬 Computer Vision Details
- **Haar Feature-based Cascade Classifiers**: Uses Paul Viola and Michael Jones' boosted cascade technique for ultra-fast frontal face localization.
- **Histogram Equalization**: Normalizes image lighting variations to preserve robust facial contrast under differing illumination.
- **LBPH (Local Binary Pattern Histogram)**:
  - Radius: `1`, Neighbors: `8`, Grid: `8x8`.
  - Computes localized micro-texture descriptors of facial landmarks (eyes, nose, mouth corners).
  - Tolerant to illumination and expression changes.

---

## ☁️ Cloud Deployment (Render / Railway)

Because GitHub Pages only serves static HTML/CSS/JS files, the Flask + OpenCV backend should be deployed to a Python/Docker host such as **Render** or **Railway** (both provide HTTPS automatically, which is required for browser WebRTC camera access):

### Option 1: Deploy on Render (Blueprint / Docker)
1. Push this repository to GitHub.
2. In the [Render Dashboard](https://dashboard.render.com/), click **New + → Blueprint** (or **Web Service**), connect your GitHub repo, and Render will detect `render.yaml` and `Dockerfile`.
3. Click **Apply** / **Deploy** — once live, open your `https://*.onrender.com` URL.

### Option 2: Deploy on Railway
1. In the [Railway Dashboard](https://railway.app/), click **New Project → Deploy from GitHub repo**.
2. Select this repository — Railway automatically builds the `Dockerfile` (or uses `Procfile`) and exposes the service with HTTPS.

> **Note:** On free/ephemeral tiers (such as Render Free), new SQLite records or newly enrolled faces written to disk may reset when the container restarts unless you attach a persistent volume to `/app/data`, `/app/dataset`, and `/app/models`.
