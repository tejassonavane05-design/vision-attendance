import os
import io
import cv2
import csv
import json
import base64
import numpy as np
from datetime import datetime
from PIL import Image
from flask import Flask, render_template, request, jsonify, Response, send_file

from attendance_system import (
    DatabaseManager,
    FaceEngine,
    DATASET_DIR,
    MODELS_DIR,
    BASE_DIR
)

app = Flask(__name__)
app.config['MAX_CONTENT_LENGTH'] = 32 * 1024 * 1024  # 32MB max upload

# Initialize core system
db = DatabaseManager()
engine = FaceEngine()

def decode_base64_image(base64_str):
    """Decode data URI or raw base64 string to OpenCV BGR numpy array."""
    if ',' in base64_str:
        base64_str = base64_str.split(',', 1)[1]
    image_bytes = base64.b64decode(base64_str)
    pil_img = Image.open(io.BytesIO(image_bytes))
    # Convert RGBA to RGB if needed
    if pil_img.mode != 'RGB':
        pil_img = pil_img.convert('RGB')
    rgb_arr = np.array(pil_img)
    bgr_arr = cv2.cvtColor(rgb_arr, cv2.COLOR_RGB2BGR)
    return bgr_arr

@app.route('/')
def index():
    return render_template('index.html')

# ----------------- RECOGNITION APIS -----------------

@app.route('/api/recognize_frame', methods=['POST'])
def recognize_frame():
    """
    Accepts base64 frame from client webcam.
    Detects faces, recognizes students via LBPH, and optionally marks attendance.
    """
    data = request.get_json(silent=True) or {}
    image_b64 = data.get('image')
    auto_mark = data.get('auto_mark', True)
    threshold = float(data.get('threshold', 70.0))

    if not image_b64:
        return jsonify({'error': 'No image provided'}), 400

    try:
        frame_bgr = decode_base64_image(image_b64)
    except Exception as e:
        return jsonify({'error': f'Invalid image format: {str(e)}'}), 400

    # Run face detection and recognition
    detections = engine.recognize_frame(frame_bgr, db, distance_threshold=threshold)

    attendance_events = []
    if auto_mark:
        for det in detections:
            if det['recognized'] and det['student_id']:
                marked, msg, record = db.mark_attendance(
                    student_id=det['student_id'],
                    confidence=det['confidence']
                )
                det['marked'] = marked
                det['attendance_msg'] = msg
                det['record'] = record
                if marked:
                    attendance_events.append({
                        'student_id': det['student_id'],
                        'name': det['name'],
                        'time': record['time'],
                        'confidence': det['confidence']
                    })
            else:
                det['marked'] = False
                det['attendance_msg'] = 'Face not recognized'
                det['record'] = None

    return jsonify({
        'success': True,
        'detections': detections,
        'face_count': len(detections),
        'attendance_events': attendance_events
    })

@app.route('/api/test_sample_recognition', methods=['POST'])
def test_sample_recognition():
    """
    Test recognition against one of the pre-seeded demo student photos.
    Useful for demonstration without a physical camera.
    """
    data = request.get_json(silent=True) or {}
    student_id = data.get('student_id', 'CS-2026-001')
    threshold = float(data.get('threshold', 75.0))

    avatar_path = os.path.join(DATASET_DIR, student_id, 'avatar.jpg')
    if not os.path.exists(avatar_path):
        sample_path = os.path.join(DATASET_DIR, student_id, 'sample_00.jpg')
        if os.path.exists(sample_path):
            avatar_path = sample_path
        else:
            return jsonify({'error': f'No samples found for student {student_id}'}), 404

    frame = cv2.imread(avatar_path)
    detections = engine.recognize_frame(frame, db, distance_threshold=threshold)

    attendance_event = None
    # Find the primary recognized face
    rec_det = next((d for d in detections if d.get('recognized')), None)
    if rec_det:
        marked, msg, record = db.mark_attendance(rec_det['student_id'], confidence=rec_det['confidence'])
        rec_det['marked'] = marked
        rec_det['attendance_msg'] = msg
        rec_det['record'] = record
        attendance_event = {
            'student_id': rec_det['student_id'],
            'name': rec_det['name'],
            'record': record,
            'marked': marked,
            'message': msg
        }

    return jsonify({
        'success': True,
        'detections': detections,
        'attendance_event': attendance_event
    })

# ----------------- REGISTRATION APIS -----------------

@app.route('/api/register_student', methods=['POST'])
def register_student():
    """
    Registers a student and stores their captured face samples.
    Accepts JSON with:
      - student_id, name, department, email, phone
      - samples: list of base64 image strings
    """
    data = request.get_json(silent=True) or {}
    student_id = data.get('student_id', '').strip()
    name = data.get('name', '').strip()
    department = data.get('department', '').strip()
    email = data.get('email', '').strip()
    phone = data.get('phone', '').strip()
    samples_b64 = data.get('samples', [])

    if not student_id or not name or not department:
        return jsonify({'error': 'Student ID, Name, and Department are required'}), 400

    if not samples_b64 or len(samples_b64) == 0:
        return jsonify({'error': 'At least one face sample image is required'}), 400

    student_dir = os.path.join(DATASET_DIR, student_id)
    os.makedirs(student_dir, exist_ok=True)

    saved_count = 0
    avatar_saved = False

    for idx, b64_img in enumerate(samples_b64):
        try:
            bgr = decode_base64_image(b64_img)
            # Detect and crop face
            processed_face, bbox = engine.extract_face(bgr)

            if processed_face is not None:
                # Save sample
                sample_file = os.path.join(student_dir, f"sample_{saved_count:02d}.jpg")
                cv2.imwrite(sample_file, processed_face)

                if not avatar_saved and bbox is not None:
                    # Save color avatar crop
                    x, y, w, h = bbox
                    avatar_crop = bgr[y:y+h, x:x+w]
                    cv2.imwrite(os.path.join(student_dir, "avatar.jpg"), cv2.resize(avatar_crop, (200, 200)))
                    avatar_saved = True

                saved_count += 1
            else:
                # If detector failed on raw crop, try saving resized grayscale directly if already cropped
                gray = cv2.cvtColor(bgr, cv2.COLOR_BGR2GRAY)
                equalized = cv2.equalizeHist(cv2.resize(gray, (200, 200)))
                sample_file = os.path.join(student_dir, f"sample_{saved_count:02d}.jpg")
                cv2.imwrite(sample_file, equalized)
                if not avatar_saved:
                    cv2.imwrite(os.path.join(student_dir, "avatar.jpg"), cv2.resize(bgr, (200, 200)))
                    avatar_saved = True
                saved_count += 1
        except Exception as e:
            print(f"Error processing sample {idx}: {e}")

    if saved_count == 0:
        return jsonify({'error': 'No clear faces could be detected in the provided samples'}), 400

    # Save to database
    db.add_or_update_student(
        student_id=student_id,
        name=name,
        department=department,
        email=email,
        phone=phone,
        sample_count=saved_count
    )

    # Trigger model retraining
    train_ok, train_msg, student_count = engine.train_model()

    return jsonify({
        'success': True,
        'message': f"Student {name} registered with {saved_count} face samples.",
        'model_status': train_msg,
        'student_id': student_id
    })

# ----------------- STUDENT DIRECTORY APIS -----------------

@app.route('/api/students', methods=['GET'])
def get_students():
    students = db.get_all_students()
    for s in students:
        s['has_avatar'] = os.path.exists(os.path.join(DATASET_DIR, s['student_id'], 'avatar.jpg'))
    return jsonify({'students': students, 'count': len(students)})

@app.route('/api/students/<student_id>', methods=['DELETE'])
def delete_student(student_id):
    student = db.get_student(student_id)
    if not student:
        return jsonify({'error': 'Student not found'}), 404

    # Delete dataset folder
    student_dir = os.path.join(DATASET_DIR, student_id)
    if os.path.exists(student_dir):
        for f in os.listdir(student_dir):
            try:
                os.remove(os.path.join(student_dir, f))
            except Exception:
                pass
        try:
            os.rmdir(student_dir)
        except Exception:
            pass

    # Delete from DB
    db.delete_student(student_id)

    # Retrain model
    engine.train_model()

    return jsonify({'success': True, 'message': f"Student {student['name']} deleted successfully"})

@app.route('/api/student_avatar/<student_id>', methods=['GET'])
def get_student_avatar(student_id):
    avatar_path = os.path.join(DATASET_DIR, student_id, 'avatar.jpg')
    if os.path.exists(avatar_path):
        return send_file(avatar_path, mimetype='image/jpeg')
    sample_path = os.path.join(DATASET_DIR, student_id, 'sample_00.jpg')
    if os.path.exists(sample_path):
        return send_file(sample_path, mimetype='image/jpeg')
    return send_file(os.path.join(BASE_DIR, 'static', 'images', 'default_avatar.png'), mimetype='image/png')

# ----------------- ATTENDANCE & STATS APIS -----------------

@app.route('/api/attendance', methods=['GET'])
def get_attendance():
    target_date = request.args.get('date', '').strip() or None
    student_id = request.args.get('student_id', '').strip() or None
    department = request.args.get('department', '').strip() or None
    limit = int(request.args.get('limit', 200))

    logs = db.get_attendance_logs(target_date=target_date, student_id=student_id, department=department, limit=limit)
    return jsonify({'logs': logs, 'count': len(logs)})

@app.route('/api/mark_manual', methods=['POST'])
def mark_manual():
    data = request.get_json(silent=True) or {}
    student_id = data.get('student_id', '').strip()
    status = data.get('status', 'Present').strip()

    if not student_id:
        return jsonify({'error': 'Student ID is required'}), 400

    marked, msg, record = db.mark_attendance(student_id, status=status, confidence=100.0)
    return jsonify({'success': marked, 'message': msg, 'record': record})

@app.route('/api/attendance/clear', methods=['POST'])
def clear_attendance():
    data = request.get_json(silent=True) or {}
    target_date = data.get('date', '').strip() or None
    db.clear_attendance(target_date)
    return jsonify({'success': True, 'message': 'Attendance records cleared'})

@app.route('/api/statistics', methods=['GET'])
def get_statistics():
    stats = db.get_statistics()
    stats['model_is_trained'] = engine.is_trained
    stats['trained_student_count'] = len(engine.id_to_student)
    return jsonify(stats)

@app.route('/api/train_model', methods=['POST'])
def trigger_train():
    ok, msg, count = engine.train_model()
    return jsonify({'success': ok, 'message': msg, 'student_count': count})

# ----------------- EXPORT APIS -----------------

@app.route('/api/export/csv', methods=['GET'])
def export_csv():
    target_date = request.args.get('date', '').strip() or None
    department = request.args.get('department', '').strip() or None

    logs = db.get_attendance_logs(target_date=target_date, department=department, limit=2000)

    output = io.StringIO()
    writer = csv.writer(output)
    writer.writerow(['Record ID', 'Student ID', 'Full Name', 'Department', 'Date', 'Check-in Time', 'Status', 'Match Confidence (%)'])

    for row in logs:
        writer.writerow([
            row.get('id', ''),
            row.get('student_id', ''),
            row.get('name', ''),
            row.get('department', ''),
            row.get('date', ''),
            row.get('time', ''),
            row.get('status', ''),
            f"{row.get('confidence', 0)}%"
        ])

    output.seek(0)
    filename = f"attendance_report_{target_date or 'all'}_{datetime.now().strftime('%Y%m%d_%H%M%S')}.csv"
    return Response(
        output.getvalue(),
        mimetype='text/csv',
        headers={"Content-Disposition": f"attachment;filename={filename}"}
    )

@app.route('/api/export/html', methods=['GET'])
def export_html():
    target_date = request.args.get('date', '').strip() or None
    department = request.args.get('department', '').strip() or None

    logs = db.get_attendance_logs(target_date=target_date, department=department, limit=2000)
    stats = db.get_statistics()

    html = f"""<!DOCTYPE html>
<html>
<head>
    <meta charset="utf-8">
    <title>Official Attendance Report</title>
    <style>
        body {{ font-family: 'Segoe UI', Tahoma, Geneva, Verdana, sans-serif; margin: 40px; color: #1e293b; background: #fff; }}
        .header {{ display: flex; justify-content: space-between; align-items: center; border-bottom: 2px solid #0284c7; padding-bottom: 16px; margin-bottom: 24px; }}
        h1 {{ margin: 0; font-size: 24px; color: #0f172a; }}
        .meta {{ font-size: 14px; color: #64748b; line-height: 1.5; }}
        .summary {{ display: flex; gap: 20px; margin-bottom: 24px; }}
        .card {{ background: #f8fafc; border: 1px solid #e2e8f0; border-radius: 8px; padding: 14px 20px; min-width: 140px; }}
        .card .num {{ font-size: 22px; font-weight: bold; color: #0284c7; }}
        .card .lbl {{ font-size: 12px; color: #64748b; text-transform: uppercase; }}
        table {{ width: 100%; border-collapse: collapse; margin-top: 10px; font-size: 14px; }}
        th {{ background: #f1f5f9; text-align: left; padding: 10px 12px; font-weight: 600; color: #334155; border-bottom: 2px solid #cbd5e1; }}
        td {{ padding: 10px 12px; border-bottom: 1px solid #e2e8f0; }}
        tr:nth-child(even) {{ background: #f8fafc; }}
        .badge {{ padding: 4px 8px; border-radius: 4px; font-size: 12px; font-weight: 600; }}
        .badge-present {{ background: #dcfce7; color: #15803d; }}
        .badge-late {{ background: #fef9c3; color: #a16207; }}
        @media print {{
            body {{ margin: 15mm; }}
            .no-print {{ display: none; }}
        }}
    </style>
</head>
<body>
    <div class="header">
        <div>
            <h1>Face Recognition Attendance Report</h1>
            <div class="meta">Department of Computer Science & Information Technology</div>
        </div>
        <div class="meta" style="text-align: right;">
            <div><strong>Generated:</strong> {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}</div>
            <div><strong>Filter Date:</strong> {target_date or 'All Dates'}</div>
        </div>
    </div>

    <div class="summary">
        <div class="card">
            <div class="num">{len(logs)}</div>
            <div class="lbl">Total Records</div>
        </div>
        <div class="card">
            <div class="num">{stats['total_students']}</div>
            <div class="lbl">Total Enrolled</div>
        </div>
        <div class="card">
            <div class="num">{stats['today_present']}</div>
            <div class="lbl">Present Today</div>
        </div>
        <div class="card">
            <div class="num">{stats['attendance_rate']}%</div>
            <div class="lbl">Today's Rate</div>
        </div>
    </div>

    <div class="no-print" style="margin-bottom: 16px;">
        <button onclick="window.print()" style="padding: 8px 16px; background: #0284c7; color: #fff; border: none; border-radius: 6px; cursor: pointer; font-weight: bold;">🖨️ Print / Save as PDF</button>
    </div>

    <table>
        <thead>
            <tr>
                <th>#</th>
                <th>Student ID</th>
                <th>Full Name</th>
                <th>Department</th>
                <th>Date</th>
                <th>Check-in Time</th>
                <th>Confidence</th>
                <th>Status</th>
            </tr>
        </thead>
        <tbody>
    """

    for idx, r in enumerate(logs, start=1):
        status_cls = 'badge-present' if r.get('status') == 'Present' else 'badge-late'
        html += f"""
            <tr>
                <td>{idx}</td>
                <td><strong>{r.get('student_id', '')}</strong></td>
                <td>{r.get('name', '')}</td>
                <td>{r.get('department', '')}</td>
                <td>{r.get('date', '')}</td>
                <td>{r.get('time', '')}</td>
                <td>{r.get('confidence', 0)}%</td>
                <td><span class="badge {status_cls}">{r.get('status', 'Present')}</span></td>
            </tr>
        """

    if not logs:
        html += """<tr><td colspan="8" style="text-align: center; color: #94a3b8; padding: 30px;">No attendance records found.</td></tr>"""

    html += """
        </tbody>
    </table>
</body>
</html>
    """
    return html

if __name__ == '__main__':
    port = int(os.environ.get('PORT', 5000))
    print(f"🚀 Face Recognition Attendance System running at http://localhost:{port}")
    app.run(host='0.0.0.0', port=port, debug=False)
