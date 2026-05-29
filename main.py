import cv2
import os
import sqlite3
import numpy as np
import pandas as pd
from datetime import datetime
from collections import deque, Counter

# ---------------- DATABASE SETUP ----------------
def init_db():
    conn = sqlite3.connect("database.db")

    conn.execute("""
    CREATE TABLE IF NOT EXISTS students(
        name TEXT,
        class TEXT
    )
    """)

    conn.execute("""
    CREATE TABLE IF NOT EXISTS attendance(
        name TEXT,
        class TEXT,
        date TEXT,
        time TEXT
    )
    """)

    conn.execute("""
    CREATE TABLE IF NOT EXISTS users(
        username TEXT,
        password TEXT
    )
    """)

    conn.close()

init_db()


# ---------------- TRAIN MODEL ----------------
def train_model():
    path = "images"
    faces = []
    labels = []
    label_map = {}
    label_id = 0

    face_cascade = cv2.CascadeClassifier(
        cv2.data.haarcascades + 'haarcascade_frontalface_default.xml'
    )

    for file in os.listdir(path):
        img_path = os.path.join(path, file)

        # Skip non-image or system files
        if file.lower() == 'desktop.ini' or not file.lower().endswith(('.jpg', '.jpeg', '.png')):
            continue

        # Extract clean student name by removing extensions and splitting on uuid separator
        base_name = os.path.splitext(file)[0]
        if "." in base_name:
            base_name = base_name.split(".")[0]
        name = base_name.split("_")[0]

        img = cv2.imread(img_path)
        if img is None:
            continue

        gray = cv2.cvtColor(img, cv2.COLOR_BGR2GRAY)
        gray = cv2.equalizeHist(gray)

        detected_faces = face_cascade.detectMultiScale(gray, 1.2, 6)

        for (x, y, w, h) in detected_faces:

            # FILTER BAD FACES
            if w < 80 or h < 80:
                continue

            face = gray[y:y+h, x:x+w]
            face = cv2.resize(face, (200, 200))

            faces.append(face)
            labels.append(label_id)

        label_map[label_id] = name
        label_id += 1

    if len(faces) == 0:
        print("No faces found!")
        return None, None

    recognizer = cv2.face.LBPHFaceRecognizer_create(
        radius=2,
        neighbors=8,
        grid_x=8,
        grid_y=8
    )

    recognizer.train(faces, np.array(labels))

    return recognizer, label_map


# ---------------- MARK ATTENDANCE ----------------
def mark_attendance(name, class_name):
    conn = sqlite3.connect("database.db")
    cursor = conn.cursor()

    now = datetime.now()
    date = now.strftime("%Y-%m-%d")
    time = now.strftime("%H:%M:%S")

    cursor.execute(
        "SELECT * FROM attendance WHERE name=? AND date=?",
        (name, date)
    )
    data = cursor.fetchall()

    if len(data) == 0:
        cursor.execute(
            "INSERT INTO attendance VALUES (?,?,?,?)",
            (name, class_name, date, time)
        )
        conn.commit()

    conn.close()


# ---------------- START ATTENDANCE ----------------
def start_attendance(class_name):

    recognizer, label_map = train_model()

    if recognizer is None:
        print("Training failed!")
        return

    face_cascade = cv2.CascadeClassifier(
        cv2.data.haarcascades + 'haarcascade_frontalface_default.xml'
    )

    cap = cv2.VideoCapture(0)

    if not cap.isOpened():
        print("Error: Could not open webcam. Make sure your camera is connected and not in use by another app.")
        return

    print("Attendance Started... Press ENTER to stop")

    face_histories = []

    while True:
        ret, frame = cap.read()
        if not ret:
            break

        # Mirror (flip) the frame horizontally for a natural view
        frame = cv2.flip(frame, 1)

        gray = cv2.cvtColor(frame, cv2.COLOR_BGR2GRAY)

        # 🔥 Lighting Fix (BIG BOOST)
        gray = cv2.equalizeHist(gray)

        faces = face_cascade.detectMultiScale(
            gray,
            scaleFactor=1.2,
            minNeighbors=6,
            minSize=(100, 100)
        )

        # Increment tracked-out timers
        for history in face_histories:
            history["frames_since_seen"] += 1

        for (x, y, w, h) in faces:
            cx = x + w // 2
            cy = y + h // 2

            # Find matching tracked face (Euclidean distance threshold = 80px)
            match = None
            for history in face_histories:
                hx, hy = history["center"]
                dist = np.sqrt((cx - hx)**2 + (cy - hy)**2)
                if dist < 80:
                    match = history
                    break

            if match is None:
                match = {
                    "center": (cx, cy),
                    "names": deque(maxlen=15),
                    "frames_since_seen": 0
                }
                face_histories.append(match)
            else:
                match["center"] = (cx, cy)
                match["frames_since_seen"] = 0

            face = gray[y:y+h, x:x+w]

            try:
                face = cv2.resize(face, (200, 200))
                id_, conf = recognizer.predict(face)

                # Relaxed LBPH threshold (105) to accommodate single-image training variance.
                # Noise/oscillations will be filtered out by the temporal smoothing queue.
                if conf < 105:
                    predicted_name = label_map.get(id_, "Unknown")
                else:
                    predicted_name = "Unknown"

                match["names"].append(predicted_name)

                # Determine the smoothed name using majority voting
                valid_names = [n for n in match["names"] if n != "Unknown"]
                if valid_names:
                    most_common_name, count = Counter(valid_names).most_common(1)[0]
                    # Only select if it is at least 40% of the sample history
                    if count >= len(match["names"]) * 0.4:
                        display_name = most_common_name
                    else:
                        display_name = "Unknown"
                else:
                    display_name = "Unknown"

                if display_name != "Unknown":
                    text = f"{display_name} ({int(conf)})"
                    color = (0, 255, 0)
                    mark_attendance(display_name, class_name)
                else:
                    text = "Unknown"
                    color = (0, 0, 255)

                cv2.putText(frame, text, (x, y-10),
                            cv2.FONT_HERSHEY_SIMPLEX, 1, color, 2)

            except Exception as e:
                print("Error predicting face:", e)

            cv2.rectangle(frame, (x, y), (x+w, y+h), (255, 0, 0), 2)

        # Cleanup lost faces
        face_histories = [h for h in face_histories if h["frames_since_seen"] <= 5]

        cv2.imshow("Face Attendance System", frame)

        if cv2.waitKey(1) == 13:
            break

    cap.release()
    cv2.destroyAllWindows()


# ---------------- EXPORT TO EXCEL ----------------
def export_to_excel():
    conn = sqlite3.connect("database.db")
    df = pd.read_sql_query("SELECT * FROM attendance", conn)
    conn.close()

    df.to_excel("attendance.xlsx", index=False)
    print("Excel Exported Successfully!")


# ---------------- GENERATE FRAMES ----------------
def generate_frames(class_name):
    recognizer, label_map = train_model()

    face_cascade = cv2.CascadeClassifier(
        cv2.data.haarcascades + 'haarcascade_frontalface_default.xml'
    )

    cap = cv2.VideoCapture(0)

    if not cap.isOpened():
        print("Error: Could not open webcam for video streaming. Make sure it is connected and not in use.")
        return

    face_histories = []

    while True:
        success, frame = cap.read()
        if not success:
            break

        # Mirror (flip) the frame horizontally for a natural view
        frame = cv2.flip(frame, 1)

        gray = cv2.cvtColor(frame, cv2.COLOR_BGR2GRAY)
        gray = cv2.equalizeHist(gray)

        faces = face_cascade.detectMultiScale(gray, 1.2, 6, minSize=(100,100))

        # Increment tracked-out timers
        for history in face_histories:
            history["frames_since_seen"] += 1

        for (x, y, w, h) in faces:
            cx = x + w // 2
            cy = y + h // 2

            # Find matching tracked face (Euclidean distance threshold = 80px)
            match = None
            for history in face_histories:
                hx, hy = history["center"]
                dist = np.sqrt((cx - hx)**2 + (cy - hy)**2)
                if dist < 80:
                    match = history
                    break

            if match is None:
                match = {
                    "center": (cx, cy),
                    "names": deque(maxlen=15),
                    "frames_since_seen": 0
                }
                face_histories.append(match)
            else:
                match["center"] = (cx, cy)
                match["frames_since_seen"] = 0

            face = gray[y:y+h, x:x+w]

            try:
                face = cv2.resize(face, (200, 200))
                id_, conf = recognizer.predict(face)

                # Relaxed LBPH threshold (105) to accommodate single-image training variance.
                # Noise/oscillations will be filtered out by the temporal smoothing queue.
                if conf < 105:
                    predicted_name = label_map.get(id_, "Unknown")
                else:
                    predicted_name = "Unknown"

                match["names"].append(predicted_name)

                # Determine the smoothed name using majority voting
                valid_names = [n for n in match["names"] if n != "Unknown"]
                if valid_names:
                    most_common_name, count = Counter(valid_names).most_common(1)[0]
                    # Only select if it is at least 40% of the sample history
                    if count >= len(match["names"]) * 0.4:
                        display_name = most_common_name
                    else:
                        display_name = "Unknown"
                else:
                    display_name = "Unknown"

                if display_name != "Unknown":
                    text = f"{display_name} ({int(conf)})"
                    color = (0, 255, 0)
                    mark_attendance(display_name, class_name)
                else:
                    text = "Unknown"
                    color = (0, 0, 255)

                cv2.putText(frame, text, (x, y-10),
                            cv2.FONT_HERSHEY_SIMPLEX, 1, color, 2)

            except:
                pass

            cv2.rectangle(frame, (x, y), (x+w, y+h), (255, 0, 0), 2)

        # Cleanup lost faces
        face_histories = [h for h in face_histories if h["frames_since_seen"] <= 5]

        _, buffer = cv2.imencode('.jpg', frame)
        frame = buffer.tobytes()

        yield (b'--frame\r\n'
               b'Content-Type: image/jpeg\r\n\r\n' + frame + b'\r\n')