from flask import Flask, render_template, request, redirect, session, Response
import os
import sqlite3
import uuid

# Import functions from main.py
from main import generate_frames, export_to_excel

app = Flask(__name__)
app.secret_key = "secret123"

# Folder for images
UPLOAD_FOLDER = "images"
if not os.path.exists(UPLOAD_FOLDER):
    os.makedirs(UPLOAD_FOLDER)

app.config['UPLOAD_FOLDER'] = UPLOAD_FOLDER


# ---------------- LOGIN ----------------
@app.route('/', methods=['GET', 'POST'])
def login():
    if request.method == 'POST':
        username = request.form['username']
        password = request.form['password']

        conn = sqlite3.connect("database.db")
        data = conn.execute(
            "SELECT * FROM users WHERE username=? AND password=?",
            (username, password)
        ).fetchone()
        conn.close()

        if data:
            session['user'] = username
            return redirect('/dashboard')

    return render_template("login.html")


# ---------------- DASHBOARD ----------------
@app.route('/dashboard')
def dashboard():
    if 'user' not in session:
        return redirect('/')

    conn = sqlite3.connect("database.db")
    total = conn.execute("SELECT COUNT(*) FROM attendance").fetchone()[0]
    conn.close()

    return render_template("dashboard.html", total=total)


# ---------------- ADD STUDENT ----------------
@app.route('/upload', methods=['POST'])
def upload():
    if 'user' not in session:
        return redirect('/')

    name = request.form['name']
    files = request.files.getlist('image')  # allows multiple files

    for file in files:
        if file and file.filename != "":
            filename = f"{name}_{uuid.uuid4().hex}.jpg"
            file.save(os.path.join(app.config['UPLOAD_FOLDER'], filename))

    return redirect('/dashboard')


# ---------------- START CAMERA PAGE ----------------
@app.route('/start')
def start():
    if 'user' not in session:
        return redirect('/')

    return render_template("camera.html")


# ---------------- VIDEO STREAM ----------------
@app.route('/video')
def video():
    if 'user' not in session:
        return redirect('/')

    return Response(
        generate_frames("CSE"),
        mimetype='multipart/x-mixed-replace; boundary=frame'
    )


# ---------------- VIEW ATTENDANCE ----------------
@app.route('/attendance')
def attendance():
    if 'user' not in session:
        return redirect('/')

    conn = sqlite3.connect("database.db")
    data = conn.execute("SELECT * FROM attendance").fetchall()
    conn.close()

    return render_template("attendance.html", data=data)


# ---------------- EXPORT ----------------
@app.route('/export')
def export():
    if 'user' not in session:
        return redirect('/')

    export_to_excel()
    return "Excel Exported Successfully!"


# ---------------- LOGOUT ----------------
@app.route('/logout')
def logout():
    session.clear()
    return redirect('/')


# ---------------- RUN APP ----------------
if __name__ == "__main__":
    app.run(debug=True)