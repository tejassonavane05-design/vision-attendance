/**
 * VisionAttendance | Advanced Face Recognition Attendance System
 * Client-side Controller & WebRTC Stream Manager
 */

// Application State
const state = {
    cameraStream: null,
    isStreaming: false,
    regCameraStream: null,
    isRegStreaming: false,
    isProcessingFrame: false,
    flipCamera: true,
    lastFrameTime: performance.now(),
    fps: 0,
    recognitionInterval: null,
    registeredSamples: [], // base64 strings for enrollment
    activeTab: 'scannerTab',
    students: [],
    recentRecognitions: new Set(),
    audioContext: null
};

// ================= AUDIO SYNTHESIZER =================
function getAudioContext() {
    if (!state.audioContext) {
        const AudioContext = window.AudioContext || window.webkitAudioContext;
        state.audioContext = new AudioContext();
    }
    if (state.audioContext.state === 'suspended') {
        state.audioContext.resume();
    }
    return state.audioContext;
}

function playSuccessChime() {
    try {
        const ctx = getAudioContext();
        const now = ctx.currentTime;
        
        // High melodious chime
        const osc = ctx.createOscillator();
        const gain = ctx.createGain();
        osc.type = 'sine';
        osc.frequency.setValueAtTime(587.33, now); // D5
        osc.frequency.exponentialRampToValueAtTime(880, now + 0.15); // A5

        gain.gain.setValueAtTime(0.18, now);
        gain.gain.exponentialRampToValueAtTime(0.001, now + 0.35);

        osc.connect(gain);
        gain.connect(ctx.destination);
        osc.start(now);
        osc.stop(now + 0.35);
    } catch (e) {
        console.warn('Audio feedback error:', e);
    }
}

function playCheckinChime() {
    try {
        const ctx = getAudioContext();
        const now = ctx.currentTime;
        
        // Double punch-in chime
        const osc1 = ctx.createOscillator();
        const gain1 = ctx.createGain();
        osc1.frequency.setValueAtTime(523.25, now); // C5
        gain1.gain.setValueAtTime(0.2, now);
        gain1.gain.exponentialRampToValueAtTime(0.01, now + 0.12);
        osc1.connect(gain1);
        gain1.connect(ctx.destination);
        osc1.start(now);
        osc1.stop(now + 0.12);

        const osc2 = ctx.createOscillator();
        const gain2 = ctx.createGain();
        osc2.frequency.setValueAtTime(783.99, now + 0.14); // G5
        gain2.gain.setValueAtTime(0.25, now + 0.14);
        gain2.gain.exponentialRampToValueAtTime(0.01, now + 0.4);
        osc2.connect(gain2);
        gain2.connect(ctx.destination);
        osc2.start(now + 0.14);
        osc2.stop(now + 0.4);
    } catch (e) {
        console.warn('Audio feedback error:', e);
    }
}

// ================= TOAST SYSTEM =================
function showToast(message, type = 'info', duration = 3500) {
    const container = document.getElementById('toastContainer');
    const toast = document.createElement('div');
    toast.className = `toast ${type}`;
    
    const icon = type === 'success' ? '✅' : type === 'error' ? '❌' : type === 'warning' ? '⚠️' : 'ℹ️';
    toast.innerHTML = `<span>${icon}</span> <div>${message}</div>`;
    
    container.appendChild(toast);
    setTimeout(() => {
        toast.style.opacity = '0';
        toast.style.transform = 'translateX(100%)';
        setTimeout(() => toast.remove(), 300);
    }, duration);
}

// ================= INITIALIZATION =================
document.addEventListener('DOMContentLoaded', () => {
    initClock();
    initTabs();
    initControls();
    loadStatistics();
    loadStudents();
    loadAttendanceLogs();

    // Set today as default date in reports filter
    const todayStr = new Date().toISOString().split('T')[0];
    const dateInput = document.getElementById('filterDate');
    if (dateInput) dateInput.value = todayStr;
});

function initClock() {
    const clockEl = document.getElementById('liveClock');
    function update() {
        const now = new Date();
        clockEl.textContent = now.toLocaleTimeString('en-US', {
            hour: '2-digit',
            minute: '2-digit',
            second: '2-digit',
            hour12: true
        });
    }
    update();
    setInterval(update, 1000);
}

function initTabs() {
    const tabButtons = document.querySelectorAll('.tab-btn');
    tabButtons.forEach(btn => {
        btn.addEventListener('click', () => {
            tabButtons.forEach(b => b.classList.remove('active'));
            document.querySelectorAll('.tab-pane').forEach(p => p.classList.remove('active'));

            btn.classList.add('active');
            const targetPaneId = btn.getAttribute('data-tab');
            const pane = document.getElementById(targetPaneId);
            if (pane) pane.classList.add('active');
            state.activeTab = targetPaneId;

            // Trigger specific refreshes
            if (targetPaneId === 'studentsTab') loadStudents();
            if (targetPaneId === 'reportsTab') {
                loadStatistics();
                loadAttendanceLogs();
            }
        });
    });
}

function initControls() {
    // Camera trigger buttons
    document.getElementById('startCameraBtn').addEventListener('click', startWebcam);
    document.getElementById('stopCameraBtn').addEventListener('click', stopWebcam);
    document.getElementById('flipCameraBtn').addEventListener('click', () => {
        state.flipCamera = !state.flipCamera;
        const video = document.getElementById('webcamVideo');
        video.style.transform = state.flipCamera ? 'scaleX(-1)' : 'scaleX(1)';
        showToast(state.flipCamera ? 'Mirrored view' : 'Standard view', 'info', 1500);
    });

    // Sensitivity range sync
    const range = document.getElementById('thresholdRange');
    const valSpan = document.getElementById('thresholdVal');
    const settingThreshold = document.getElementById('settingThreshold');

    range.addEventListener('input', (e) => {
        valSpan.textContent = e.target.value;
        if (settingThreshold) settingThreshold.value = e.target.value;
    });

    if (settingThreshold) {
        settingThreshold.addEventListener('change', (e) => {
            range.value = e.target.value;
            valSpan.textContent = e.target.value;
        });
    }

    // Quick demo button in header
    document.getElementById('quickTestAlexBtn').addEventListener('click', () => {
        testDemoStudent('CS-2026-001');
    });
}

// ================= WEBCAM & RECOGNITION LOOP =================
async function startWebcam() {
    try {
        const stream = await navigator.mediaDevices.getUserMedia({
            video: {
                width: { ideal: 640 },
                height: { ideal: 480 },
                facingMode: 'user'
            },
            audio: false
        });

        state.cameraStream = stream;
        const video = document.getElementById('webcamVideo');
        video.srcObject = stream;
        state.isStreaming = true;

        document.getElementById('cameraPlaceholder').style.display = 'none';
        document.getElementById('hudOverlay').classList.add('active');
        document.getElementById('cameraStatusIndicator').classList.add('streaming');
        document.getElementById('stopCameraBtn').disabled = false;
        document.getElementById('startCameraBtn').disabled = true;

        showToast('Camera feed connected. Scanning faces...', 'success');

        // Start recognition loop (~5 frames per second)
        state.recognitionInterval = setInterval(processWebcamFrame, 200);

    } catch (err) {
        console.error('Camera error:', err);
        showToast('Unable to access camera: ' + err.message + '. You can still use the 1-Click Simulation buttons!', 'error', 6000);
    }
}

function stopWebcam() {
    if (state.recognitionInterval) {
        clearInterval(state.recognitionInterval);
        state.recognitionInterval = null;
    }

    if (state.cameraStream) {
        state.cameraStream.getTracks().forEach(track => track.stop());
        state.cameraStream = null;
    }

    state.isStreaming = false;
    const video = document.getElementById('webcamVideo');
    video.srcObject = null;

    // Clear canvas
    const canvas = document.getElementById('detectionCanvas');
    const ctx = canvas.getContext('2d');
    ctx.clearRect(0, 0, canvas.width, canvas.height);

    document.getElementById('cameraPlaceholder').style.display = 'flex';
    document.getElementById('hudOverlay').classList.remove('active');
    document.getElementById('cameraStatusIndicator').classList.remove('streaming');
    document.getElementById('stopCameraBtn').disabled = true;
    document.getElementById('startCameraBtn').disabled = false;
    document.getElementById('fpsVal').textContent = '0';
    document.getElementById('facesDetectedCount').textContent = '0';
}

async function processWebcamFrame() {
    if (!state.isStreaming || state.isProcessingFrame) return;

    const video = document.getElementById('webcamVideo');
    if (video.readyState !== video.HAVE_ENOUGH_DATA) return;

    state.isProcessingFrame = true;

    // Calculate FPS
    const now = performance.now();
    const delta = (now - state.lastFrameTime) / 1000;
    state.lastFrameTime = now;
    state.fps = Math.round(1 / delta);
    document.getElementById('fpsVal').textContent = state.fps;

    // Capture frame on offscreen canvas
    const captureCanvas = document.createElement('canvas');
    captureCanvas.width = video.videoWidth || 640;
    captureCanvas.height = video.videoHeight || 480;
    const captureCtx = captureCanvas.getContext('2d');

    if (state.flipCamera) {
        captureCtx.translate(captureCanvas.width, 0);
        captureCtx.scale(-1, 1);
    }
    captureCtx.drawImage(video, 0, 0, captureCanvas.width, captureCanvas.height);

    const base64Image = captureCanvas.toDataURL('image/jpeg', 0.8);
    const autoMark = document.getElementById('autoMarkCheck').checked;
    const threshold = parseFloat(document.getElementById('thresholdRange').value || 70);

    try {
        const response = await fetch('/api/recognize_frame', {
            method: 'POST',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify({
                image: base64Image,
                auto_mark: autoMark,
                threshold: threshold
            })
        });

        const data = await response.json();
        if (data.success) {
            drawDetections(data.detections, captureCanvas.width, captureCanvas.height);
            handleDetectionsTelemetry(data.detections, data.attendance_events);
        }
    } catch (err) {
        console.warn('Recognition frame dispatch error:', err);
    } finally {
        state.isProcessingFrame = false;
    }
}

function drawDetections(detections, sourceWidth, sourceHeight) {
    const canvas = document.getElementById('detectionCanvas');
    const container = document.getElementById('videoContainer');
    const ctx = canvas.getContext('2d');

    canvas.width = container.clientWidth;
    canvas.height = container.clientHeight;
    ctx.clearRect(0, 0, canvas.width, canvas.height);

    document.getElementById('facesDetectedCount').textContent = detections.length;

    const scaleX = canvas.width / sourceWidth;
    const scaleY = canvas.height / sourceHeight;

    detections.forEach(det => {
        let [x, y, w, h] = det.bbox;

        // If video was flipped on screen, adjust bounding box X
        if (state.flipCamera) {
            x = sourceWidth - (x + w);
        }

        const boxX = x * scaleX;
        const boxY = y * scaleY;
        const boxW = w * scaleX;
        const boxH = h * scaleY;

        const isRec = det.recognized;
        const boxColor = isRec ? '#10b981' : '#f43f5e';
        const labelText = isRec ? `${det.name} (${det.confidence}%)` : 'Unknown Face';

        // Draw bounding box
        ctx.strokeStyle = boxColor;
        ctx.lineWidth = 2.5;
        ctx.shadowColor = boxColor;
        ctx.shadowBlur = 10;
        ctx.strokeRect(boxX, boxY, boxW, boxH);

        // Draw stylish corners
        const cornerLen = 14;
        ctx.lineWidth = 4;
        ctx.beginPath();
        // Top-left
        ctx.moveTo(boxX, boxY + cornerLen); ctx.lineTo(boxX, boxY); ctx.lineTo(boxX + cornerLen, boxY);
        // Top-right
        ctx.moveTo(boxX + boxW - cornerLen, boxY); ctx.lineTo(boxX + boxW, boxY); ctx.lineTo(boxX + boxW, boxY + cornerLen);
        // Bottom-left
        ctx.moveTo(boxX, boxY + boxH - cornerLen); ctx.lineTo(boxX, boxY + boxH); ctx.lineTo(boxX + cornerLen, boxY + boxH);
        // Bottom-right
        ctx.moveTo(boxX + boxW - cornerLen, boxY + boxH); ctx.lineTo(boxX + boxW, boxY + boxH); ctx.lineTo(boxX + boxW, boxY + boxH - cornerLen);
        ctx.stroke();

        // Label banner
        ctx.shadowBlur = 0;
        ctx.font = '600 13px Outfit, sans-serif';
        const textWidth = ctx.measureText(labelText).width;
        ctx.fillStyle = isRec ? 'rgba(16, 185, 129, 0.88)' : 'rgba(244, 63, 94, 0.88)';
        ctx.fillRect(boxX, Math.max(0, boxY - 26), textWidth + 16, 24);

        ctx.fillStyle = '#ffffff';
        ctx.fillText(labelText, boxX + 8, Math.max(16, boxY - 9));
    });
}

function handleDetectionsTelemetry(detections, attendanceEvents) {
    const telemetryCard = document.getElementById('telemetryCard');
    const recBadge = document.getElementById('recBadge');
    const matchAvatar = document.getElementById('matchAvatar');
    const matchCheck = document.getElementById('matchCheckIcon');
    const matchName = document.getElementById('matchStudentName');
    const matchId = document.getElementById('matchStudentId');
    const matchDept = document.getElementById('matchStudentDept');
    const matchConfPercent = document.getElementById('matchConfPercent');
    const matchConfBar = document.getElementById('matchConfBar');
    const attStatusBox = document.getElementById('attendanceStatusBox');
    const attStatusMsg = document.getElementById('attStatusMsg');
    const attStatusIcon = document.getElementById('attStatusIcon');

    if (!detections || detections.length === 0) {
        recBadge.textContent = 'Searching...';
        recBadge.className = 'badge';
        matchName.textContent = 'Scanning Camera Feed...';
        matchId.textContent = 'ID: --';
        matchDept.textContent = 'Dept: --';
        matchConfPercent.textContent = '0%';
        matchConfBar.style.width = '0%';
        matchCheck.classList.remove('active');
        attStatusBox.className = 'attendance-status-box';
        attStatusIcon.textContent = 'ℹ️';
        attStatusMsg.textContent = 'Position your face within the camera frame.';
        return;
    }

    const det = detections[0]; // Focus primary face
    if (det.recognized) {
        recBadge.textContent = 'Match Verified';
        recBadge.className = 'badge badge-present';
        matchName.textContent = det.name;
        matchId.textContent = `ID: ${det.student_id}`;
        matchDept.textContent = `Dept: ${det.department}`;
        matchConfPercent.textContent = `${det.confidence}%`;
        matchConfBar.style.width = `${det.confidence}%`;
        matchAvatar.src = `/api/student_avatar/${det.student_id}?t=${Date.now()}`;
        matchCheck.classList.add('active');

        if (det.marked) {
            playCheckinChime();
            attStatusBox.className = 'attendance-status-box success';
            attStatusIcon.textContent = '🎉';
            attStatusMsg.textContent = `Attendance recorded at ${det.record.time}!`;
            addActivityFeedItem(det.name, det.student_id, det.record.time, det.confidence);
            loadStatistics();
        } else {
            attStatusBox.className = 'attendance-status-box warning';
            attStatusIcon.textContent = '⏱️';
            attStatusMsg.textContent = det.attendance_msg || 'Already marked today.';
        }
    } else {
        recBadge.textContent = 'Unrecognized Face';
        recBadge.className = 'badge badge-late';
        matchName.textContent = 'Unknown Student';
        matchId.textContent = 'ID: Unregistered';
        matchDept.textContent = 'Dept: N/A';
        matchConfPercent.textContent = '0%';
        matchConfBar.style.width = '10%';
        matchAvatar.src = '/static/images/default_avatar.png';
        matchCheck.classList.remove('active');
        attStatusBox.className = 'attendance-status-box';
        attStatusIcon.textContent = '⚠️';
        attStatusMsg.textContent = 'Face not enrolled. Register under "Enroll Student".';
    }
}

function addActivityFeedItem(name, studentId, time, confidence) {
    const list = document.getElementById('activityFeedList');
    // Remove empty state message if present
    const empty = list.querySelector('.empty-state-small');
    if (empty) empty.remove();

    const item = document.createElement('div');
    item.className = 'feed-item';
    item.innerHTML = `
        <div class="feed-left">
            <span class="feed-name">${name}</span>
            <span class="feed-meta">${studentId} • Match ${confidence}%</span>
        </div>
        <span class="feed-time">${time}</span>
    `;

    list.insertBefore(item, list.firstChild);

    // Update count in header
    const currentLogs = list.querySelectorAll('.feed-item').length;
    document.getElementById('sessionLogCount').textContent = `${currentLogs} Today`;
}

// ================= SIMULATE DEMO TEST =================
async function testDemoStudent(studentId) {
    playSuccessChime();
    showToast(`Simulating face scan for student ${studentId}...`, 'info');

    try {
        const threshold = parseFloat(document.getElementById('thresholdRange').value || 75);
        const res = await fetch('/api/test_sample_recognition', {
            method: 'POST',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify({
                student_id: studentId,
                threshold: threshold
            })
        });

        const data = await res.json();
        if (data.success && data.detections) {
            handleDetectionsTelemetry(data.detections, data.attendance_event ? [data.attendance_event] : []);
            
            if (data.attendance_event && data.attendance_event.marked) {
                showToast(`✅ ${data.attendance_event.name} marked present!`, 'success');
                loadAttendanceLogs();
                loadStatistics();
            } else if (data.attendance_event) {
                showToast(`ℹ️ ${data.attendance_event.message}`, 'warning');
            }
        }
    } catch (err) {
        showToast('Error testing demo face: ' + err.message, 'error');
    }
}

// ================= ENROLLMENT & SAMPLE CAPTURE =================
function switchCaptureMode(mode) {
    const webcamBtn = document.getElementById('modeWebcamBtn');
    const uploadBtn = document.getElementById('modeUploadBtn');
    const webcamBox = document.getElementById('captureModeWebcam');
    const uploadBox = document.getElementById('captureModeUpload');

    if (mode === 'webcam') {
        webcamBtn.classList.add('active');
        uploadBtn.classList.remove('active');
        webcamBox.style.display = 'block';
        uploadBox.style.display = 'none';
    } else {
        uploadBtn.classList.add('active');
        webcamBtn.classList.remove('active');
        uploadBox.style.display = 'block';
        webcamBox.style.display = 'none';
        stopRegCamera();
    }
}

async function startRegCamera() {
    try {
        const stream = await navigator.mediaDevices.getUserMedia({
            video: { width: 640, height: 480, facingMode: 'user' },
            audio: false
        });

        state.regCameraStream = stream;
        const video = document.getElementById('regWebcamVideo');
        video.srcObject = stream;
        state.isRegStreaming = true;

        document.getElementById('regStartCamBtn').disabled = true;
        document.getElementById('regBurstCaptureBtn').disabled = false;
        showToast('Registration camera ready. Click "Auto-Capture" to begin.', 'info');
    } catch (err) {
        showToast('Camera error: ' + err.message, 'error');
    }
}

function stopRegCamera() {
    if (state.regCameraStream) {
        state.regCameraStream.getTracks().forEach(t => t.stop());
        state.regCameraStream = null;
    }
    state.isRegStreaming = false;
    const video = document.getElementById('regWebcamVideo');
    if (video) video.srcObject = null;
    const btn = document.getElementById('regStartCamBtn');
    if (btn) btn.disabled = false;
    const burstBtn = document.getElementById('regBurstCaptureBtn');
    if (burstBtn) burstBtn.disabled = true;
}

async function startBurstCapture() {
    const video = document.getElementById('regWebcamVideo');
    if (!state.isRegStreaming || video.readyState !== video.HAVE_ENOUGH_DATA) {
        showToast('Camera is not ready yet.', 'warning');
        return;
    }

    const burstBtn = document.getElementById('regBurstCaptureBtn');
    burstBtn.disabled = true;
    const progWrap = document.getElementById('regProgressWrap');
    const progBar = document.getElementById('regProgressBar');
    const progCount = document.getElementById('regProgressCount');
    const instruction = document.getElementById('regInstruction');
    progWrap.style.display = 'block';

    const prompts = [
        "Look straight at the camera",
        "Slight smile",
        "Tilt head slightly left",
        "Tilt head slightly right",
        "Look slightly up"
    ];

    const totalSamples = 20;
    const offCanvas = document.createElement('canvas');
    offCanvas.width = 400;
    offCanvas.height = 400;
    const offCtx = offCanvas.getContext('2d');

    for (let i = 0; i < totalSamples; i++) {
        const promptIndex = Math.min(prompts.length - 1, Math.floor((i / totalSamples) * prompts.length));
        instruction.textContent = prompts[promptIndex];

        // Draw cropped center of video
        offCtx.drawImage(video, 120, 40, 400, 400, 0, 0, 400, 400);
        const b64 = offCanvas.toDataURL('image/jpeg', 0.85);
        state.registeredSamples.push(b64);

        addSampleThumbnail(b64);
        playSuccessChime();

        // Update progress
        const pct = Math.round(((i + 1) / totalSamples) * 100);
        progBar.style.width = `${pct}%`;
        progCount.textContent = `${i + 1} / ${totalSamples}`;

        await new Promise(r => setTimeout(r, 120)); // Delay between frames
    }

    instruction.textContent = "Capture complete! Ready to submit.";
    burstBtn.disabled = false;
    updateEnrollButtonState();
    showToast(`Successfully captured ${totalSamples} face samples!`, 'success');
}

function handleFileSelect(event) {
    const files = event.target.files;
    if (!files || files.length === 0) return;

    Array.from(files).forEach(file => {
        const reader = new FileReader();
        reader.onload = (e) => {
            const b64 = e.target.result;
            state.registeredSamples.push(b64);
            addSampleThumbnail(b64);
            updateEnrollButtonState();
        };
        reader.readAsDataURL(file);
    });

    showToast(`Added ${files.length} photo sample(s)`, 'success');
}

function addSampleThumbnail(b64) {
    const strip = document.getElementById('samplesStrip');
    const empty = strip.querySelector('.empty-strip-msg');
    if (empty) empty.remove();

    const img = document.createElement('img');
    img.className = 'sample-thumb';
    img.src = b64;
    strip.appendChild(img);

    document.getElementById('sampleCountDisplay').textContent = state.registeredSamples.length;
}

function clearSamples() {
    state.registeredSamples = [];
    const strip = document.getElementById('samplesStrip');
    strip.innerHTML = '<div class="empty-strip-msg">No samples captured yet. Use the camera or upload above.</div>';
    document.getElementById('sampleCountDisplay').textContent = '0';
    updateEnrollButtonState();
}

function updateEnrollButtonState() {
    const btn = document.getElementById('submitEnrollBtn');
    btn.disabled = state.registeredSamples.length === 0;
}

async function handleRegistrationSubmit(event) {
    event.preventDefault();
    if (state.registeredSamples.length === 0) {
        showToast('Please capture or upload at least one facial sample.', 'warning');
        return;
    }

    const submitBtn = document.getElementById('submitEnrollBtn');
    submitBtn.disabled = true;
    submitBtn.innerHTML = '<span>⏳ Enrolling & Training LBPH Model...</span>';

    const payload = {
        student_id: document.getElementById('regStudentId').value.trim(),
        name: document.getElementById('regName').value.trim(),
        department: document.getElementById('regDept').value.trim(),
        email: document.getElementById('regEmail').value.trim(),
        phone: document.getElementById('regPhone').value.trim(),
        samples: state.registeredSamples
    };

    try {
        const res = await fetch('/api/register_student', {
            method: 'POST',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify(payload)
        });

        const data = await res.json();
        if (data.success) {
            playCheckinChime();
            showToast(`🎉 ${data.message}`, 'success', 5000);
            
            // Reset form
            document.getElementById('registrationForm').reset();
            clearSamples();
            stopRegCamera();

            // Refresh app data
            loadStudents();
            loadStatistics();

            // Switch to student directory tab
            setTimeout(() => {
                const studentsTabBtn = document.getElementById('tab-students');
                if (studentsTabBtn) studentsTabBtn.click();
            }, 1200);

        } else {
            showToast(data.error || 'Registration failed', 'error');
        }
    } catch (err) {
        showToast('Network error: ' + err.message, 'error');
    } finally {
        submitBtn.disabled = false;
        submitBtn.innerHTML = '<span>✨ Enroll Student & Train LBPH Recognizer</span>';
    }
}

// ================= STUDENT DIRECTORY =================
async function loadStudents() {
    try {
        const res = await fetch('/api/students');
        const data = await res.json();
        state.students = data.students || [];

        // Update header badges
        document.getElementById('headerStudentCount').textContent = state.students.length;
        document.getElementById('kpiTotalStudents').textContent = state.students.length;

        renderStudentsList(state.students);
    } catch (err) {
        console.warn('Failed to load students:', err);
    }
}

function renderStudentsList(students) {
    const grid = document.getElementById('studentsGrid');
    grid.innerHTML = '';

    if (!students || students.length === 0) {
        grid.innerHTML = `
            <div class="empty-state" style="grid-column: 1 / -1; text-align: center; padding: 40px; color: var(--text-muted);">
                <div style="font-size: 38px; margin-bottom: 8px;">👥</div>
                <h3>No Students Enrolled Yet</h3>
                <p>Register new students via the "Enroll Student" tab or restore demo data in Settings.</p>
            </div>
        `;
        return;
    }

    students.forEach(s => {
        const card = document.createElement('div');
        card.className = 'student-card';
        card.innerHTML = `
            <div class="student-card-top">
                <img class="card-avatar" src="/api/student_avatar/${s.student_id}?t=${Date.now()}" alt="${s.name}" onerror="this.src='/static/images/default_avatar.png'">
                <div class="card-info">
                    <h4>${s.name}</h4>
                    <span class="card-id-badge">${s.student_id}</span>
                </div>
            </div>
            <div class="card-meta-list">
                <div class="card-meta-row">
                    <span>Department:</span>
                    <strong>${s.department}</strong>
                </div>
                <div class="card-meta-row">
                    <span>Face Samples:</span>
                    <strong>${s.sample_count} images</strong>
                </div>
                <div class="card-meta-row">
                    <span>Email:</span>
                    <span>${s.email || 'N/A'}</span>
                </div>
            </div>
            <div class="card-actions">
                <button class="btn btn-sm btn-secondary" onclick="markManualForId('${s.student_id}')" title="Mark Attendance Today">
                    ✓ Check In
                </button>
                <button class="btn btn-sm btn-danger" onclick="deleteStudent('${s.student_id}', '${s.name}')" title="Delete Student">
                    🗑️ Delete
                </button>
            </div>
        `;
        grid.appendChild(card);
    });
}

function filterStudents() {
    const search = document.getElementById('studentSearchInput').value.toLowerCase();
    const dept = document.getElementById('directoryDeptFilter').value;

    const filtered = state.students.filter(s => {
        const matchesSearch = s.name.toLowerCase().includes(search) || 
                              s.student_id.toLowerCase().includes(search) ||
                              s.department.toLowerCase().includes(search);
        const matchesDept = !dept || s.department === dept;
        return matchesSearch && matchesDept;
    });

    renderStudentsList(filtered);
}

async function deleteStudent(studentId, name) {
    if (!confirm(`Are you sure you want to delete ${name} (${studentId}) and their face dataset?`)) {
        return;
    }

    try {
        const res = await fetch(`/api/students/${studentId}`, { method: 'DELETE' });
        const data = await res.json();
        if (data.success) {
            showToast(data.message, 'success');
            loadStudents();
            loadStatistics();
        } else {
            showToast(data.error || 'Failed to delete student', 'error');
        }
    } catch (err) {
        showToast('Delete error: ' + err.message, 'error');
    }
}

// ================= ATTENDANCE & STATS =================
async function loadStatistics() {
    try {
        const res = await fetch('/api/statistics');
        const stats = await res.json();

        document.getElementById('kpiTotalStudents').textContent = stats.total_students || 0;
        document.getElementById('kpiPresentToday').textContent = stats.today_present || 0;
        document.getElementById('kpiAbsentToday').textContent = stats.today_absent || 0;
        document.getElementById('kpiAttendanceRate').textContent = `${stats.attendance_rate || 0}%`;

        // Render trend chart
        renderTrendChart(stats.trend || []);
    } catch (err) {
        console.warn('Failed to load stats:', err);
    }
}

function renderTrendChart(trendData) {
    const svg = document.getElementById('trendSvg');
    if (!svg) return;
    svg.innerHTML = '';

    const width = 800;
    const height = 180;
    const padding = { top: 20, right: 30, bottom: 30, left: 40 };

    if (!trendData || trendData.length === 0) {
        const text = document.createElementNS('http://www.w3.org/2000/svg', 'text');
        text.setAttribute('x', width / 2);
        text.setAttribute('y', height / 2);
        text.setAttribute('text-anchor', 'middle');
        text.setAttribute('fill', '#64748b');
        text.textContent = 'No historical attendance data yet';
        svg.appendChild(text);
        return;
    }

    const maxCount = Math.max(5, ...trendData.map(d => d.count));
    const plotW = width - padding.left - padding.right;
    const plotH = height - padding.top - padding.bottom;

    // Draw grid horizontal lines
    for (let i = 0; i <= 4; i++) {
        const y = padding.top + (plotH / 4) * i;
        const val = Math.round(maxCount - (maxCount / 4) * i);
        
        const line = document.createElementNS('http://www.w3.org/2000/svg', 'line');
        line.setAttribute('x1', padding.left);
        line.setAttribute('y1', y);
        line.setAttribute('x2', width - padding.right);
        line.setAttribute('y2', y);
        line.setAttribute('stroke', 'rgba(255, 255, 255, 0.06)');
        line.setAttribute('stroke-dasharray', '4 4');
        svg.appendChild(line);

        const lbl = document.createElementNS('http://www.w3.org/2000/svg', 'text');
        lbl.setAttribute('x', padding.left - 8);
        lbl.setAttribute('y', y + 4);
        lbl.setAttribute('text-anchor', 'end');
        lbl.setAttribute('fill', '#64748b');
        lbl.setAttribute('font-size', '11');
        lbl.textContent = val;
        svg.appendChild(lbl);
    }

    // Coordinates calculation
    const points = trendData.map((d, idx) => {
        const x = padding.left + (idx / Math.max(1, trendData.length - 1)) * plotW;
        const y = padding.top + plotH - (d.count / maxCount) * plotH;
        return { x, y, date: d.date, count: d.count };
    });

    // Area fill gradient
    const defs = document.createElementNS('http://www.w3.org/2000/svg', 'defs');
    defs.innerHTML = `
        <linearGradient id="chartGrad" x1="0" y1="0" x2="0" y2="1">
            <stop offset="0%" stop-color="#6366f1" stop-opacity="0.45"/>
            <stop offset="100%" stop-color="#6366f1" stop-opacity="0.0"/>
        </linearGradient>
    `;
    svg.appendChild(defs);

    let areaPathD = `M ${points[0].x} ${padding.top + plotH}`;
    let linePathD = `M ${points[0].x} ${points[0].y}`;

    points.forEach(p => {
        areaPathD += ` L ${p.x} ${p.y}`;
        linePathD += ` L ${p.x} ${p.y}`;
    });
    areaPathD += ` L ${points[points.length - 1].x} ${padding.top + plotH} Z`;

    const area = document.createElementNS('http://www.w3.org/2000/svg', 'path');
    area.setAttribute('d', areaPathD);
    area.setAttribute('fill', 'url(#chartGrad)');
    svg.appendChild(area);

    const line = document.createElementNS('http://www.w3.org/2000/svg', 'path');
    line.setAttribute('d', linePathD);
    line.setAttribute('fill', 'none');
    line.setAttribute('stroke', '#6366f1');
    line.setAttribute('stroke-width', '3');
    svg.appendChild(line);

    // Draw point circles & dates
    points.forEach(p => {
        const circle = document.createElementNS('http://www.w3.org/2000/svg', 'circle');
        circle.setAttribute('cx', p.x);
        circle.setAttribute('cy', p.y);
        circle.setAttribute('r', '5');
        circle.setAttribute('fill', '#06b6d4');
        circle.setAttribute('stroke', '#111827');
        circle.setAttribute('stroke-width', '2');
        svg.appendChild(circle);

        const dateLbl = document.createElementNS('http://www.w3.org/2000/svg', 'text');
        dateLbl.setAttribute('x', p.x);
        dateLbl.setAttribute('y', height - 8);
        dateLbl.setAttribute('text-anchor', 'middle');
        dateLbl.setAttribute('fill', '#94a3b8');
        dateLbl.setAttribute('font-size', '11');
        dateLbl.textContent = p.date.substring(5); // MM-DD
        svg.appendChild(dateLbl);
    });
}

async function loadAttendanceLogs() {
    const date = document.getElementById('filterDate').value;
    const dept = document.getElementById('filterDept').value;

    const params = new URLSearchParams();
    if (date) params.append('date', date);
    if (dept) params.append('department', dept);

    try {
        const res = await fetch(`/api/attendance?${params.toString()}`);
        const data = await res.json();
        renderAttendanceTable(data.logs || []);
    } catch (err) {
        console.warn('Failed to load attendance logs:', err);
    }
}

function renderAttendanceTable(logs) {
    const tbody = document.getElementById('attendanceTableBody');
    tbody.innerHTML = '';

    if (!logs || logs.length === 0) {
        tbody.innerHTML = `<tr><td colspan="8" style="text-align: center; color: var(--text-muted); padding: 30px;">No attendance records found matching filters.</td></tr>`;
        return;
    }

    logs.forEach((r, idx) => {
        const tr = document.createElement('tr');
        const badgeCls = r.status === 'Present' ? 'badge-present' : 'badge-late';
        tr.innerHTML = `
            <td>${idx + 1}</td>
            <td><strong>${r.student_id}</strong></td>
            <td>${r.name || 'Unknown'}</td>
            <td>${r.department || 'N/A'}</td>
            <td>${r.date}</td>
            <td>${r.time}</td>
            <td>${r.confidence ? `${r.confidence}%` : 'Manual'}</td>
            <td><span class="badge ${badgeCls}">${r.status}</span></td>
        `;
        tbody.appendChild(tr);
    });
}

function resetLogFilters() {
    document.getElementById('filterDate').value = '';
    document.getElementById('filterDept').value = '';
    loadAttendanceLogs();
}

function exportReport(format) {
    const date = document.getElementById('filterDate').value;
    const dept = document.getElementById('filterDept').value;
    const params = new URLSearchParams();
    if (date) params.append('date', date);
    if (dept) params.append('department', dept);

    if (format === 'csv') {
        window.location.href = `/api/export/csv?${params.toString()}`;
    } else {
        window.open(`/api/export/html?${params.toString()}`, '_blank');
    }
}

async function confirmClearAttendance() {
    const date = document.getElementById('filterDate').value;
    const msg = date ? `Clear all records for date ${date}?` : "Clear ALL attendance records?";
    if (!confirm(msg)) return;

    try {
        const res = await fetch('/api/attendance/clear', {
            method: 'POST',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify({ date: date })
        });
        const data = await res.json();
        if (data.success) {
            showToast('Attendance records cleared', 'info');
            loadAttendanceLogs();
            loadStatistics();
        }
    } catch (err) {
        showToast('Error: ' + err.message, 'error');
    }
}

// ================= MANUAL MARKING & SETTINGS =================
async function markManualAttendance() {
    const studentId = document.getElementById('manualStudentId').value.trim();
    if (!studentId) {
        showToast('Please enter a Student ID', 'warning');
        return;
    }
    await markManualForId(studentId);
    document.getElementById('manualStudentId').value = '';
}

async function markManualForId(studentId) {
    try {
        const res = await fetch('/api/mark_manual', {
            method: 'POST',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify({ student_id: studentId, status: 'Present' })
        });
        const data = await res.json();
        if (data.success) {
            playCheckinChime();
            showToast(data.message, 'success');
            loadAttendanceLogs();
            loadStatistics();
        } else {
            showToast(data.message || 'Already marked', 'warning');
        }
    } catch (err) {
        showToast('Error: ' + err.message, 'error');
    }
}

async function triggerRetrain() {
    const btn = document.getElementById('retrainModelBtn');
    btn.disabled = true;
    btn.textContent = '⏳ Training in progress...';

    try {
        const res = await fetch('/api/train_model', { method: 'POST' });
        const data = await res.json();
        if (data.success) {
            playSuccessChime();
            showToast(`🧠 ${data.message}`, 'success', 5000);
            loadStatistics();
        } else {
            showToast(data.message, 'error');
        }
    } catch (err) {
        showToast('Retrain error: ' + err.message, 'error');
    } finally {
        btn.disabled = false;
        btn.textContent = '🧠 Retrain Model Now';
    }
}

async function reseedDemoData() {
    if (!confirm('This will reload sample students and synthetic data. Continue?')) return;
    try {
        showToast('Reloading demo dataset...', 'info');
        const res = await fetch('/api/train_model', { method: 'POST' });
        showToast('Demo dataset refreshed!', 'success');
        loadStudents();
        loadStatistics();
        loadAttendanceLogs();
    } catch (e) {
        showToast('Error refreshing demo data', 'error');
    }
}
