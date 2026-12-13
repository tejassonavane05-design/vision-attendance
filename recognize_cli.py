#!/usr/bin/env python3
"""
Live Face Recognition Attendance Scanner (Native OpenCV)
Detects registered students in real-time, displays HUD overlays,
and records attendance logs directly into SQLite database.
"""

import cv2
import time
from attendance_system import DatabaseManager, FaceEngine

def run_recognition(threshold=70.0):
    print("=" * 60)
    print("🎥 Live Face Recognition Attendance Scanner")
    print("=" * 60)

    db = DatabaseManager()
    engine = FaceEngine()

    if not engine.is_trained:
        print("⚠️ Warning: No trained LBPH model found! Please register students first.")
        return

    print(f"[INFO] LBPH Model loaded with {len(engine.id_to_student)} students enrolled.")
    print("[INFO] Starting webcam capture (Press 'q' to quit)...")

    cap = cv2.VideoCapture(0)
    if not cap.isOpened():
        print("❌ Error: Could not access camera (index 0). Please check your camera connection or use Web App (python app.py).")
        return

    last_marked_times = {} # student_id -> timestamp

    while True:
        ret, frame = cap.read()
        if not ret:
            print("Failed to read frame.")
            break

        # Mirror view
        frame = cv2.flip(frame, 1)
        results = engine.recognize_frame(frame, db, distance_threshold=threshold)

        for det in results:
            x, y, w, h = det['bbox']
            is_rec = det['recognized']

            if is_rec:
                color = (0, 255, 0) # Green
                student_id = det['student_id']
                name = det['name']
                conf = det['confidence']
                label = f"{name} ({conf}%)"

                # Check cooldown (avoid spamming DB every single frame)
                now_ts = time.time()
                if student_id not in last_marked_times or (now_ts - last_marked_times[student_id]) > 5.0:
                    marked, msg, rec = db.mark_attendance(student_id, confidence=conf)
                    last_marked_times[student_id] = now_ts
                    if marked:
                        print(f"✅ ATTENDANCE MARKED: {name} ({student_id}) at {rec['time']}")
                    else:
                        print(f"ℹ️ {msg}")
            else:
                color = (0, 0, 255) # Red
                label = "Unknown Face"

            # Draw rectangle
            cv2.rectangle(frame, (x, y), (x+w, y+h), color, 2)
            cv2.rectangle(frame, (x, y-30), (x+w, y), color, cv2.FILLED)
            cv2.putText(frame, label, (x+6, y-8), cv2.FONT_HERSHEY_SIMPLEX, 0.6, (255, 255, 255), 2)

        # Overlay instructions
        cv2.putText(frame, f"Active Students: {len(engine.id_to_student)} | Press 'q' to exit", 
                    (15, 30), cv2.FONT_HERSHEY_SIMPLEX, 0.6, (0, 255, 255), 2)

        cv2.imshow("Face Recognition Attendance Scanner", frame)
        if cv2.waitKey(1) & 0xFF == ord('q'):
            break

    cap.release()
    cv2.destroyAllWindows()
    print("Scanner terminated cleanly.")

if __name__ == '__main__':
    run_recognition()
