import os
import cv2
import glob
import numpy as np
from datetime import datetime, timedelta
from attendance_system import DatabaseManager, FaceEngine, DATASET_DIR

BRAIN_DIR = "/home/black/.gemini/antigravity-ide/brain/038701c7-b1eb-425a-b8df-e2403b812f9f"

DEMO_STUDENTS = [
    {
        "student_id": "CS-2026-001",
        "name": "Alex Chen",
        "department": "Computer Science",
        "email": "alex.chen@university.edu",
        "phone": "+1 (555) 234-5678",
        "image_pattern": "student_alex_chen_*.jpg"
    },
    {
        "student_id": "IT-2026-042",
        "name": "Marcus Vance",
        "department": "Information Technology",
        "email": "m.vance@university.edu",
        "phone": "+1 (555) 345-6789",
        "image_pattern": "student_marcus_vance_*.jpg"
    },
    {
        "student_id": "CS-2026-105",
        "name": "Priya Patel",
        "department": "Computer Science",
        "email": "priya.patel@university.edu",
        "phone": "+1 (555) 456-7890",
        "image_pattern": "student_priya_patel_*.jpg"
    }
]

def augment_sample(face_roi, count=20):
    """Generate slight variations of face ROI for robust LBPH training."""
    augmented = []
    h, w = face_roi.shape[:2]
    
    for i in range(count):
        # Slight rotation
        angle = np.random.uniform(-6, 6)
        scale = np.random.uniform(0.95, 1.05)
        M = cv2.getRotationMatrix2D((w / 2, h / 2), angle, scale)
        rotated = cv2.warpAffine(face_roi, M, (w, h), borderMode=cv2.BORDER_REPLICATE)
        
        # Slight brightness / contrast adjustment
        alpha = np.random.uniform(0.9, 1.1)
        beta = np.random.uniform(-10, 10)
        adjusted = cv2.convertScaleAbs(rotated, alpha=alpha, beta=beta)
        
        # Standardize size & equalization
        gray = cv2.cvtColor(adjusted, cv2.COLOR_BGR2GRAY) if len(adjusted.shape) == 3 else adjusted
        resized = cv2.resize(gray, (200, 200))
        equalized = cv2.equalizeHist(resized)
        augmented.append(equalized)
        
    return augmented

def seed():
    print("🌱 Seeding demo data for Face Recognition Attendance System...")
    db = DatabaseManager()
    engine = FaceEngine()
    
    # 1. Process and register demo students
    for item in DEMO_STUDENTS:
        pattern = os.path.join(BRAIN_DIR, item["image_pattern"])
        matches = glob.glob(pattern)
        if not matches:
            print(f"⚠️ Warning: Could not find image matching {pattern}")
            continue
            
        img_path = matches[0]
        img = cv2.imread(img_path)
        if img is None:
            print(f"⚠️ Could not read {img_path}")
            continue
            
        # Extract face
        gray = cv2.cvtColor(img, cv2.COLOR_BGR2GRAY)
        faces = engine.detect_faces(gray)
        if len(faces) == 0:
            print(f"⚠️ No face detected in {img_path}")
            continue
            
        # Pick largest face
        faces = sorted(faces, key=lambda b: b[2] * b[3], reverse=True)
        x, y, w, h = faces[0]
        face_roi = img[y:y+h, x:x+w]
        
        # Save samples
        student_dir = os.path.join(DATASET_DIR, item["student_id"])
        os.makedirs(student_dir, exist_ok=True)
        
        # Save original cropped face as avatar
        cv2.imwrite(os.path.join(student_dir, "avatar.jpg"), cv2.resize(face_roi, (200, 200)))
        
        # Augment and save 25 samples
        augmented_faces = augment_sample(face_roi, count=25)
        for idx, sample in enumerate(augmented_faces):
            cv2.imwrite(os.path.join(student_dir, f"sample_{idx:02d}.jpg"), sample)
            
        # Register in DB
        db.add_or_update_student(
            student_id=item["student_id"],
            name=item["name"],
            department=item["department"],
            email=item["email"],
            phone=item["phone"],
            sample_count=len(augmented_faces)
        )
        print(f"✅ Registered student: {item['name']} ({item['student_id']}) with {len(augmented_faces)} samples.")

    # 2. Train LBPH model
    print("\n🧠 Training LBPH Face Recognition Model...")
    success, msg, count = engine.train_model()
    print(f"Status: {msg}")
    
    # 3. Add realistic historical attendance
    print("\n📅 Adding past attendance records for charts & reports...")
    today = datetime.now()
    past_dates = [
        (today - timedelta(days=3)).strftime('%Y-%m-%d'),
        (today - timedelta(days=2)).strftime('%Y-%m-%d'),
        (today - timedelta(days=1)).strftime('%Y-%m-%d'),
    ]
    
    # Historical logs
    with db.get_connection() as conn:
        cursor = conn.cursor()
        for d in past_dates:
            # Alex Chen present
            cursor.execute(
                "INSERT INTO attendance (student_id, date, time, status, confidence) VALUES (?, ?, ?, ?, ?)",
                ("CS-2026-001", d, "09:02:14", "Present", 92.4)
            )
            # Marcus Vance present
            cursor.execute(
                "INSERT INTO attendance (student_id, date, time, status, confidence) VALUES (?, ?, ?, ?, ?)",
                ("IT-2026-042", d, "09:05:32", "Present", 88.6)
            )
            # Priya Patel present on 2 of 3 days
            if d != past_dates[1]:
                cursor.execute(
                    "INSERT INTO attendance (student_id, date, time, status, confidence) VALUES (?, ?, ?, ?, ?)",
                    ("CS-2026-105", d, "08:58:45", "Present", 95.1)
                )
        conn.commit()
        
    print("✨ Seeding completed successfully!")

if __name__ == "__main__":
    seed()
