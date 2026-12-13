#!/usr/bin/env python3
"""
Register Student via Native OpenCV Webcam GUI
Captures 25 face sample crops and trains the LBPH model.
"""

import os
import cv2
import sys
from attendance_system import DatabaseManager, FaceEngine, DATASET_DIR

def run_registration():
    print("=" * 60)
    print("🎓 Student Face Registration Studio (Native OpenCV)")
    print("=" * 60)

    student_id = input("Enter Student ID / Roll No (e.g. CS-2026-088): ").strip()
    if not student_id:
        print("❌ Student ID cannot be empty.")
        return

    name = input("Enter Student Full Name: ").strip()
    if not name:
        print("❌ Student Name cannot be empty.")
        return

    department = input("Enter Department (e.g. Computer Science): ").strip()
    if not department:
        department = "Computer Science"

    email = input("Enter Email (optional): ").strip()
    phone = input("Enter Phone (optional): ").strip()

    db = DatabaseManager()
    engine = FaceEngine()

    student_dir = os.path.join(DATASET_DIR, student_id)
    os.makedirs(student_dir, exist_ok=True)

    print("\n[INFO] Initializing webcam...")
    cap = cv2.VideoCapture(0)
    if not cap.isOpened():
        print("❌ Error: Could not open camera (index 0). If you are on a headless/remote machine, please use the Web App (python app.py) instead.")
        return

    print("📸 Look at the camera. Capturing 25 face samples. Press 'q' to abort.")
    sample_count = 0
    target_samples = 25

    while sample_count < target_samples:
        ret, frame = cap.read()
        if not ret:
            print("Failed to grab frame.")
            break

        # Flip horizontally for natural mirror look
        frame = cv2.flip(frame, 1)
        gray = cv2.cvtColor(frame, cv2.COLOR_BGR2GRAY)
        faces = engine.detect_faces(gray)

        display_frame = frame.copy()

        for (x, y, w, h) in faces:
            # Draw green bounding rectangle
            cv2.rectangle(display_frame, (x, y), (x+w, y+h), (0, 255, 0), 2)

            face_roi = gray[y:y+h, x:x+w]
            processed_face = engine.preprocess_face(face_roi)

            # Save sample
            sample_file = os.path.join(student_dir, f"sample_{sample_count:02d}.jpg")
            cv2.imwrite(sample_file, processed_face)

            if sample_count == 0:
                # Save color avatar
                cv2.imwrite(os.path.join(student_dir, "avatar.jpg"), cv2.resize(frame[y:y+h, x:x+w], (200, 200)))

            sample_count += 1
            break # one face per frame

        # Status text overlay
        cv2.putText(display_frame, f"Capturing: {sample_count}/{target_samples}", (20, 40),
                    cv2.FONT_HERSHEY_SIMPLEX, 0.8, (0, 255, 255), 2)
        cv2.putText(display_frame, "Press 'q' to cancel", (20, 80),
                    cv2.FONT_HERSHEY_SIMPLEX, 0.6, (200, 200, 200), 1)

        cv2.imshow("Enroll Student - OpenCV", display_frame)
        if cv2.waitKey(100) & 0xFF == ord('q'):
            print("Registration cancelled by user.")
            break

    cap.release()
    cv2.destroyAllWindows()

    if sample_count >= 10:
        db.add_or_update_student(student_id, name, department, email, phone, sample_count)
        print(f"\n✅ Registered {name} in SQLite database.")
        print("🧠 Retraining LBPH Face Recognizer model...")
        ok, msg, cnt = engine.train_model()
        print(f"Status: {msg}")
        print("🎉 Enrollment complete!")
    else:
        print(f"⚠️ Only {sample_count} samples collected. Registration aborted.")

if __name__ == '__main__':
    run_registration()
