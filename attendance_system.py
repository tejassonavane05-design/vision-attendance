import os
import cv2
import json
import sqlite3
import numpy as np
from datetime import datetime
from PIL import Image

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
DATA_DIR = os.path.join(BASE_DIR, 'data')
DATASET_DIR = os.path.join(BASE_DIR, 'dataset')
MODELS_DIR = os.path.join(BASE_DIR, 'models')
DB_PATH = os.path.join(DATA_DIR, 'attendance.db')
MODEL_PATH = os.path.join(MODELS_DIR, 'trained_lbph.yml')
MAPPING_PATH = os.path.join(MODELS_DIR, 'id_mapping.json')
CASCADE_PATH = os.path.join(MODELS_DIR, 'haarcascade_frontalface_default.xml')


class DatabaseManager:
    """Manages SQLite database storage for students and attendance logs."""
    def __init__(self, db_path=DB_PATH):
        self.db_path = db_path
        os.makedirs(os.path.dirname(self.db_path), exist_ok=True)
        self.init_db()

    def get_connection(self):
        conn = sqlite3.connect(self.db_path)
        conn.row_factory = sqlite3.Row
        return conn

    def init_db(self):
        with self.get_connection() as conn:
            cursor = conn.cursor()
            # Students table
            cursor.execute('''
                CREATE TABLE IF NOT EXISTS students (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    student_id TEXT UNIQUE NOT NULL,
                    name TEXT NOT NULL,
                    department TEXT NOT NULL,
                    email TEXT,
                    phone TEXT,
                    sample_count INTEGER DEFAULT 0,
                    registered_at TEXT NOT NULL
                )
            ''')
            # Attendance logs table
            cursor.execute('''
                CREATE TABLE IF NOT EXISTS attendance (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    student_id TEXT NOT NULL,
                    date TEXT NOT NULL,
                    time TEXT NOT NULL,
                    status TEXT NOT NULL DEFAULT 'Present',
                    confidence REAL DEFAULT 0.0,
                    FOREIGN KEY (student_id) REFERENCES students(student_id) ON DELETE CASCADE
                )
            ''')
            # Index for fast search by student and date
            cursor.execute('CREATE INDEX IF NOT EXISTS idx_att_date ON attendance(date)')
            cursor.execute('CREATE INDEX IF NOT EXISTS idx_att_student ON attendance(student_id)')
            conn.commit()

    def add_or_update_student(self, student_id, name, department, email='', phone='', sample_count=0):
        student_id = student_id.strip()
        name = name.strip()
        department = department.strip()
        now = datetime.now().strftime('%Y-%m-%d %H:%M:%S')

        with self.get_connection() as conn:
            cursor = conn.cursor()
            cursor.execute('''
                INSERT INTO students (student_id, name, department, email, phone, sample_count, registered_at)
                VALUES (?, ?, ?, ?, ?, ?, ?)
                ON CONFLICT(student_id) DO UPDATE SET
                    name = excluded.name,
                    department = excluded.department,
                    email = excluded.email,
                    phone = excluded.phone,
                    sample_count = excluded.sample_count
            ''', (student_id, name, department, email, phone, sample_count, now))
            conn.commit()
            return True

    def get_all_students(self):
        with self.get_connection() as conn:
            cursor = conn.cursor()
            cursor.execute('SELECT * FROM students ORDER BY student_id ASC')
            return [dict(row) for row in cursor.fetchall()]

    def get_student(self, student_id):
        with self.get_connection() as conn:
            cursor = conn.cursor()
            cursor.execute('SELECT * FROM students WHERE student_id = ?', (student_id,))
            row = cursor.fetchone()
            return dict(row) if row else None

    def delete_student(self, student_id):
        with self.get_connection() as conn:
            cursor = conn.cursor()
            cursor.execute('DELETE FROM students WHERE student_id = ?', (student_id,))
            cursor.execute('DELETE FROM attendance WHERE student_id = ?', (student_id,))
            conn.commit()
            return True

    def mark_attendance(self, student_id, status='Present', confidence=0.0):
        """
        Record attendance for today.
        Returns: (marked_bool, message, record_dict)
        """
        today = datetime.now().strftime('%Y-%m-%d')
        now_time = datetime.now().strftime('%H:%M:%S')

        student = self.get_student(student_id)
        if not student:
            return False, f"Student '{student_id}' not found in database", None

        with self.get_connection() as conn:
            cursor = conn.cursor()
            # Check if student already checked in today
            cursor.execute('SELECT * FROM attendance WHERE student_id = ? AND date = ?', (student_id, today))
            existing = cursor.fetchone()

            if existing:
                record = dict(existing)
                record['name'] = student['name']
                record['department'] = student['department']
                return False, f"Attendance already marked today for {student['name']} at {record['time']}", record

            cursor.execute('''
                INSERT INTO attendance (student_id, date, time, status, confidence)
                VALUES (?, ?, ?, ?, ?)
            ''', (student_id, today, now_time, status, round(float(confidence), 1)))
            conn.commit()

            record = {
                'id': cursor.lastrowid,
                'student_id': student_id,
                'name': student['name'],
                'department': student['department'],
                'date': today,
                'time': now_time,
                'status': status,
                'confidence': round(float(confidence), 1)
            }
            return True, f"Attendance successfully marked for {student['name']}", record

    def get_attendance_logs(self, target_date=None, student_id=None, department=None, limit=100):
        with self.get_connection() as conn:
            cursor = conn.cursor()
            query = '''
                SELECT a.id, a.student_id, s.name, s.department, a.date, a.time, a.status, a.confidence
                FROM attendance a
                LEFT JOIN students s ON a.student_id = s.student_id
                WHERE 1=1
            '''
            params = []
            if target_date:
                query += ' AND a.date = ?'
                params.append(target_date)
            if student_id:
                query += ' AND a.student_id = ?'
                params.append(student_id)
            if department:
                query += ' AND s.department = ?'
                params.append(department)

            query += ' ORDER BY a.date DESC, a.time DESC LIMIT ?'
            params.append(limit)

            cursor.execute(query, params)
            return [dict(row) for row in cursor.fetchall()]

    def get_statistics(self):
        today = datetime.now().strftime('%Y-%m-%d')
        with self.get_connection() as conn:
            cursor = conn.cursor()
            
            cursor.execute('SELECT COUNT(*) as total FROM students')
            total_students = cursor.fetchone()['total']

            cursor.execute('SELECT COUNT(DISTINCT student_id) as today_count FROM attendance WHERE date = ?', (today,))
            today_present = cursor.fetchone()['today_count']

            rate = round((today_present / total_students * 100), 1) if total_students > 0 else 0.0

            # Last 7 days attendance trend
            cursor.execute('''
                SELECT date, COUNT(DISTINCT student_id) as count
                FROM attendance
                GROUP BY date
                ORDER BY date DESC
                LIMIT 7
            ''')
            trend_rows = cursor.fetchall()
            trend = [{'date': row['date'], 'count': row['count']} for row in reversed(trend_rows)]

            # Recent 5 activity logs
            cursor.execute('''
                SELECT a.student_id, s.name, a.date, a.time, a.confidence, a.status
                FROM attendance a
                LEFT JOIN students s ON a.student_id = s.student_id
                ORDER BY a.id DESC LIMIT 5
            ''')
            recent = [dict(row) for row in cursor.fetchall()]

            return {
                'total_students': total_students,
                'today_present': today_present,
                'today_absent': max(0, total_students - today_present),
                'attendance_rate': rate,
                'trend': trend,
                'recent': recent,
                'today': today
            }

    def clear_attendance(self, target_date=None):
        with self.get_connection() as conn:
            cursor = conn.cursor()
            if target_date:
                cursor.execute('DELETE FROM attendance WHERE date = ?', (target_date,))
            else:
                cursor.execute('DELETE FROM attendance')
            conn.commit()
            return True


class FaceEngine:
    """Manages Haar Cascade face detection, face preprocessing, and LBPH model recognition."""
    def __init__(self, cascade_path=CASCADE_PATH, model_path=MODEL_PATH, mapping_path=MAPPING_PATH):
        self.cascade_path = cascade_path
        self.model_path = model_path
        self.mapping_path = mapping_path

        # Load cascade classifier
        if not os.path.exists(self.cascade_path):
            raise FileNotFoundError(f"Cascade classifier not found at {self.cascade_path}")
        self.face_cascade = cv2.CascadeClassifier(self.cascade_path)

        # Initialize recognizer
        self.recognizer = cv2.face.LBPHFaceRecognizer_create(radius=1, neighbors=8, grid_x=8, grid_y=8)
        self.is_trained = False
        self.id_to_student = {}  # numeric_id (int) -> student_id (str)
        self.student_to_id = {}  # student_id (str) -> numeric_id (int)

        self.load_model()

    def load_model(self):
        """Loads trained LBPH model and ID mappings if available."""
        if os.path.exists(self.mapping_path):
            try:
                with open(self.mapping_path, 'r') as f:
                    data = json.load(f)
                    self.id_to_student = {int(k): v for k, v in data.get('id_to_student', {}).items()}
                    self.student_to_id = data.get('student_to_id', {})
            except Exception as e:
                print(f"[FaceEngine] Error loading mapping: {e}")

        if os.path.exists(self.model_path) and self.id_to_student:
            try:
                self.recognizer.read(self.model_path)
                self.is_trained = True
                print(f"[FaceEngine] Loaded model with {len(self.id_to_student)} registered students.")
            except Exception as e:
                print(f"[FaceEngine] Error reading model file: {e}")
                self.is_trained = False
        else:
            self.is_trained = False

    def detect_faces(self, gray_image, min_size=(60, 60), scale_factor=1.15, min_neighbors=5):
        """Detect faces in a grayscale image using Haar Cascade."""
        faces = self.face_cascade.detectMultiScale(
            gray_image,
            scaleFactor=scale_factor,
            minNeighbors=min_neighbors,
            minSize=min_size,
            flags=cv2.CASCADE_SCALE_IMAGE
        )
        if len(faces) > 0:
            faces = sorted(faces, key=lambda b: b[2] * b[3], reverse=True)
        return faces

    def preprocess_face(self, face_crop, target_size=(200, 200)):
        """Standardize face crop: grayscale, resize, and histogram equalization."""
        if len(face_crop.shape) == 3:
            face_gray = cv2.cvtColor(face_crop, cv2.COLOR_BGR2GRAY)
        else:
            face_gray = face_crop

        resized = cv2.resize(face_gray, target_size, interpolation=cv2.INTER_AREA)
        equalized = cv2.equalizeHist(resized)
        return equalized

    def extract_face(self, image_np):
        """Extract first detected face crop from an image, normalized to 200x200."""
        if len(image_np.shape) == 3:
            gray = cv2.cvtColor(image_np, cv2.COLOR_BGR2GRAY)
        else:
            gray = image_np

        faces = self.detect_faces(gray)
        if len(faces) == 0:
            return None, None

        # Take largest face
        faces = sorted(faces, key=lambda b: b[2] * b[3], reverse=True)
        x, y, w, h = faces[0]
        face_roi = gray[y:y+h, x:x+w]
        processed = self.preprocess_face(face_roi)
        return processed, (int(x), int(y), int(w), int(h))

    def train_model(self, dataset_dir=DATASET_DIR):
        """
        Scans dataset directory, trains LBPH recognizer, and persists model & label mappings.
        Returns: (success_bool, message, count_trained)
        """
        if not os.path.exists(dataset_dir):
            return False, "Dataset directory does not exist", 0

        faces = []
        labels = []
        student_dirs = [d for d in os.listdir(dataset_dir) if os.path.isdir(os.path.join(dataset_dir, d))]

        if not student_dirs:
            return False, "No student sample folders found in dataset", 0

        student_to_id = {}
        id_to_student = {}
        curr_id = 1

        for s_dir in sorted(student_dirs):
            student_id = s_dir
            student_to_id[student_id] = curr_id
            id_to_student[curr_id] = student_id
            
            s_path = os.path.join(dataset_dir, s_dir)
            sample_files = [f for f in os.listdir(s_path) if f.lower().endswith(('.jpg', '.jpeg', '.png'))]

            for s_file in sample_files:
                file_path = os.path.join(s_path, s_file)
                try:
                    img = Image.open(file_path).convert('L')
                    img_np = np.array(img, 'uint8')
                    # Standardize size
                    if img_np.shape != (200, 200):
                        img_np = cv2.resize(img_np, (200, 200))
                    img_np = cv2.equalizeHist(img_np)

                    faces.append(img_np)
                    labels.append(curr_id)
                except Exception as err:
                    print(f"Skipping bad sample {file_path}: {err}")

            curr_id += 1

        if len(faces) == 0:
            return False, "No valid face sample images found to train", 0

        # Create new recognizer instance and train
        new_recognizer = cv2.face.LBPHFaceRecognizer_create(radius=1, neighbors=8, grid_x=8, grid_y=8)
        new_recognizer.train(faces, np.array(labels))

        os.makedirs(MODELS_DIR, exist_ok=True)
        new_recognizer.save(self.model_path)

        # Save mapping
        with open(self.mapping_path, 'w') as f:
            json.dump({
                'id_to_student': {str(k): v for k, v in id_to_student.items()},
                'student_to_id': student_to_id,
                'trained_at': datetime.now().isoformat(),
                'total_faces': len(faces),
                'total_students': len(student_to_id)
            }, f, indent=2)

        self.recognizer = new_recognizer
        self.id_to_student = id_to_student
        self.student_to_id = student_to_id
        self.is_trained = True

        msg = f"Model successfully trained with {len(faces)} face samples across {len(student_to_id)} students."
        print(f"[FaceEngine] {msg}")
        return True, msg, len(student_to_id)

    def recognize_frame(self, frame_bgr, db: DatabaseManager, distance_threshold=70.0):
        """
        Detects faces in frame_bgr, recognizes them using LBPH.
        Returns list of detection dictionaries:
        [{
            'bbox': [x, y, w, h],
            'recognized': True/False,
            'student_id': str or None,
            'name': str,
            'department': str,
            'confidence': float (0-100%),
            'distance': float
        }]
        """
        if len(frame_bgr.shape) == 3:
            gray = cv2.cvtColor(frame_bgr, cv2.COLOR_BGR2GRAY)
        else:
            gray = frame_bgr

        faces = self.detect_faces(gray)
        results = []

        for (x, y, w, h) in faces:
            face_roi = gray[y:y+h, x:x+w]
            processed = self.preprocess_face(face_roi)

            rec_data = {
                'bbox': [int(x), int(y), int(w), int(h)],
                'recognized': False,
                'student_id': None,
                'name': 'Unknown Face',
                'department': '',
                'confidence': 0.0,
                'distance': 999.0
            }

            if self.is_trained and len(self.id_to_student) > 0:
                try:
                    num_id, distance = self.recognizer.predict(processed)
                    rec_data['distance'] = round(float(distance), 2)

                    # In LBPH: 0 is exact match, 70-80 is typically threshold
                    if distance < distance_threshold and num_id in self.id_to_student:
                        student_id = self.id_to_student[num_id]
                        student = db.get_student(student_id)
                        if student:
                            rec_data['recognized'] = True
                            rec_data['student_id'] = student_id
                            rec_data['name'] = student['name']
                            rec_data['department'] = student['department']
                            # Confidence percentage: map distance [0..100] -> [100%..0%]
                            conf_pct = max(0.0, min(100.0, 100.0 - (distance * 100.0 / 100.0)))
                            rec_data['confidence'] = round(conf_pct, 1)
                except Exception as e:
                    print(f"[FaceEngine] Predict error: {e}")

            results.append(rec_data)

        return results
