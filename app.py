from flask import Flask, render_template, request, redirect, session, url_for, flash, send_from_directory
import matplotlib.pyplot as plt
import sqlite3
import os
import pickle
import numpy as np
from werkzeug.utils import secure_filename

app = Flask(__name__)
app.secret_key = 'your_secret_key'

UPLOAD_FOLDER = 'uploads'
os.makedirs(UPLOAD_FOLDER, exist_ok=True)
app.config['UPLOAD_FOLDER'] = UPLOAD_FOLDER  # ✅ Add this line


# Load ML model
with open('model.pkl', 'rb') as f:
    model = pickle.load(f)

prediction_labels = {
    "0": "Negative",
    "1": "Neutral",
    "2": "Positive"
}

def init_db():
    conn = sqlite3.connect('doctor.db')
    c = conn.cursor()
    c.execute('''
        CREATE TABLE IF NOT EXISTS doctors (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            username TEXT UNIQUE,
            password TEXT
        )
    ''')
    c.execute('''
        CREATE TABLE IF NOT EXISTS patients (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            username TEXT UNIQUE,
            password TEXT
        )
    ''')
    c.execute('''
        CREATE TABLE IF NOT EXISTS patient_files (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
    patient_id INTEGER,
    doctor_name TEXT,
    appointment_date TEXT,
    appointment_time TEXT,
    filename TEXT,
    prediction TEXT,
    prescription TEXT,
    email TEXT,
    phone TEXT,
    status TEXT DEFAULT 'Pending',
    sent_to_doctor INTEGER DEFAULT 0,
    FOREIGN KEY(patient_id) REFERENCES patients(id)
        )
    ''')
    c.execute('''
        CREATE TABLE IF NOT EXISTS labs (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            username TEXT UNIQUE,
            password TEXT
        )
    ''')
    c.execute('''
        CREATE TABLE IF NOT EXISTS feedback (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            name TEXT,
            email TEXT,
            doctor_name TEXT,
            rating INTEGER,
            message TEXT
        )
    ''')

    
  # Add doctor_name column if not exists
    try:
        c.execute("ALTER TABLE feedback ADD COLUMN doctor_name TEXT")
    except sqlite3.OperationalError:
        pass
    conn.commit()
    conn.close()

init_db()
@app.route('/')
def home():
    return render_template('home.html')

@app.route('/submit_feedback', methods=['POST'])
def submit_feedback():
    name = request.form.get('name')
    email = request.form.get('email')
    rating = request.form.get('rating')
    message = request.form.get('message')

    if not name or not email or not rating or not message:
        flash("Please fill all feedback fields properly.")
        return redirect('/')

    conn = sqlite3.connect('doctor.db')
    cur = conn.cursor()
    cur.execute("INSERT INTO feedback (name, email, rating, message) VALUES (?, ?, ?, ?)", 
                (name, email, int(rating), message))
    conn.commit()
    conn.close()

    flash("Thank you for your feedback!")
    return redirect('/')
@app.route('/patient')
def patient_home():
    return redirect('/patient/login')

@app.route('/patient/register', methods=['GET', 'POST'])
def patient_register():
    if request.method == 'POST':
        username = request.form['username']
        password = request.form['password']
        conn = sqlite3.connect('doctor.db')
        cur = conn.cursor()
        try:
            cur.execute("INSERT INTO patients (username, password) VALUES (?, ?)", (username, password))
            conn.commit()
            flash("Registration successful! Please login.")
            return redirect('/patient/login')
        except sqlite3.IntegrityError:
            flash("Username already exists")
        finally:
            conn.close()
    return render_template('patient_register.html')

@app.route('/patient/login', methods=['GET', 'POST'])
def patient_login():
    if request.method == 'POST':
        username = request.form['username']
        password = request.form['password']
        conn = sqlite3.connect('doctor.db')
        cur = conn.cursor()
        cur.execute("SELECT * FROM patients WHERE username=? AND password=?", (username, password))
        patient = cur.fetchone()
        conn.close()
        if patient:
            session['patient'] = {'id': patient[0], 'username': patient[1]}
            return redirect('/patient/dashboard')
        else:
            flash("Invalid credentials")
    return render_template('patient_login.html')

import re  # Add at the top of your file if not already imported

@app.route('/patient/dashboard', methods=['GET', 'POST'])
def patient_dashboard():
    if 'patient' not in session:
        return redirect('/patient/login')

    if request.method == 'POST':
        email = request.form.get('email')
        phone = request.form.get('phone')
        doctor_name = request.form.get('doctor_name')
        appointment_date = request.form.get('appointment_date')
        appointment_time = request.form.get('appointment_time')
        file = request.files.get('file')
        no_eeg = request.form.get('noEEG')  # checkbox

        # Validate mandatory fields
        if not (doctor_name and appointment_date and appointment_time and email and phone):
            flash("Please fill all required fields")
            return redirect(request.url)

        # Phone validation
        if not re.fullmatch(r'\d{10}', phone):
            flash("Enter a valid 10-digit phone number")
            return redirect(request.url)

        # EEG optional handling
        filename = None
        prediction = None
        eeg_bands = {"Delta":0,"Theta":0,"Alpha":0,"Beta":0}

        if file and file.filename != '':
            if not file.filename.endswith('.txt'):
                flash("Only .txt files are allowed")
                return redirect(request.url)

            filename = secure_filename(file.filename)
            patient_folder = os.path.join(app.config['UPLOAD_FOLDER'], str(session['patient']['id']))
            os.makedirs(patient_folder, exist_ok=True)
            filepath = os.path.join(patient_folder, filename)
            file.save(filepath)

            # EEG processing & prediction
            try:
                with open(filepath, 'r') as f:
                    data = f.read().strip()
                    flat_values = np.array([float(x) for x in data.split()])
                    delta = np.mean(flat_values[0:10])
                    theta = np.mean(flat_values[10:20])
                    alpha = np.mean(flat_values[20:30])
                    beta = np.mean(flat_values[30:40])
                    eeg_bands = {"Delta":round(delta,2),"Theta":round(theta,2),"Alpha":round(alpha,2),"Beta":round(beta,2)}
                    session['eeg_bands'] = eeg_bands

                    values_input = flat_values.reshape(1, -1)
                    prediction = str(model.predict(values_input)[0])  # Replace dummy random prediction

                    session['last_prediction'] = str(prediction)


            except Exception as e:
                print("EEG processing error:", e)
                prediction = "Invalid data format"
                session['eeg_bands'] = eeg_bands
                session['last_prediction'] = str(prediction)

        # Step 1: Mark old record
        conn = sqlite3.connect('doctor.db')
        cur = conn.cursor()
        cur.execute("UPDATE patient_files SET status='Old Record' WHERE patient_id=? AND status='New Record'", (session['patient']['id'],))
        conn.commit()

        # Step 2: Insert new record (EEG optional)
        cur.execute("""
            INSERT INTO patient_files 
            (patient_id, doctor_name, appointment_date, appointment_time, filename, prediction, email, phone, status)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, 'New Record')
        """, (session['patient']['id'], doctor_name, appointment_date, appointment_time, filename, prediction, email, phone))
        conn.commit()
        conn.close()

        flash("Appointment submitted successfully!")
        return redirect('/patient/dashboard')

    # GET: show files
    conn = sqlite3.connect('doctor.db')
    cur = conn.cursor()
    cur.execute("SELECT filename, prediction, status FROM patient_files WHERE patient_id=?", (session['patient']['id'],))
    files = cur.fetchall()
    conn.close()

    return render_template('patient_dashboard.html', files=files, username=session['patient']['username'])



@app.route('/patient/results')
def patient_results():
    if 'patient' not in session:
        return redirect('/patient/login')

    conn = sqlite3.connect('doctor.db')
    cur = conn.cursor()
    cur.execute("""
        SELECT filename, prediction, status 
        FROM patient_files 
        WHERE patient_id=? 
        ORDER BY id DESC LIMIT 1
    """, (session['patient']['id'],))
    file_data = cur.fetchone()
    conn.close()

    if file_data:
        filename, prediction, status = file_data

        # Prediction labels
        prediction_labels = {
            "0": "Negative",
            "1": "Neutral",
            "2": "Positive"
        }

        # Use session prediction if available
        prediction = session.get('last_prediction', prediction)
        label = prediction_labels.get(str(prediction), "Unknown")

        # Status message
        if status == 'Rejected':
            suggestion = "Your EEG file was rejected by the lab. Please upload a new file."
        elif status == 'Approved':
            suggestion = "Your EEG file was approved and sent to your doctor. Please consult your doctor."
        else:
            suggestion = "Your file is pending lab review."

        # EEG bands from session
        eeg_bands = session.get('eeg_bands', {"Delta": 0, "Theta": 0, "Alpha": 0, "Beta": 0})

        # Optional: Generate bar chart image for EEG bands
        import matplotlib
        matplotlib.use('Agg')
        import matplotlib.pyplot as plt
        import os

        patient_folder = os.path.join(app.config['UPLOAD_FOLDER'], str(session['patient']['id']))
        os.makedirs(patient_folder, exist_ok=True)
        graph_filename = "eeg_graph.png"
        graph_path = os.path.join(patient_folder, graph_filename)

        plt.figure(figsize=(6,4))
        bands = list(eeg_bands.keys())
        values = list(eeg_bands.values())
        plt.bar(bands, values, color=['#ff9999','#66b3ff','#99ff99','#ffcc99'])
        plt.title('EEG Frequency Bands')
        plt.ylabel('Mean Value')
        plt.savefig(graph_path)
        plt.close()

    else:
        filename = None
        label = "No data"
        suggestion = "No prediction data found. Please upload a new EEG file."
        eeg_bands = {"Delta": 0, "Theta": 0, "Alpha": 0, "Beta": 0}
        graph_filename = None

    return render_template(
        "patient_results.html",
        username=session['patient']['username'],
        label=label,
        suggestion=suggestion,
        eeg_bands=eeg_bands,
        filename=filename,
        graph_filename=graph_filename
    )

@app.route('/download/<int:patient_id>/<filename>')
def download_file(patient_id, filename):
    if 'patient' not in session:
        return redirect('/patient/login')
    patient_folder = os.path.join(UPLOAD_FOLDER, str(patient_id))
    return send_from_directory(patient_folder, filename, as_attachment=True)

@app.route('/patient/logout')
def patient_logout():
    session.pop('patient', None)
    return redirect('/')
@app.route('/patient/submit_feedback', methods=['POST'])
def patient_submit_feedback():
    if 'patient' not in session:
        return redirect('/patient/login')

    name = session['patient']['username']
    doctor_name = request.form.get('feedback_doctor')
    rating = request.form.get('feedback_rating')
    message = request.form.get('feedback')

    if not doctor_name or not rating or not message:
        flash("Please fill all fields properly.")
        return redirect('/patient/dashboard')

    doctor_name_db = doctor_name

    conn = sqlite3.connect('doctor.db')
    cur = conn.cursor()
    try:
        cur.execute(
            "INSERT INTO feedback (name, doctor_name, rating, message) VALUES (?, ?, ?, ?)",
            (name, doctor_name_db, int(rating), message)
        )
        conn.commit()
    except sqlite3.Error as e:
        print("SQLite error:", e)
        flash("Error saving feedback. Please try again.")
    finally:
        conn.close()

    flash("Thank you for your feedback!")
    return redirect('/patient/dashboard')

@app.route('/doctor')
def doctor_home():
    return redirect('/doctor/login')

@app.route('/doctor/register', methods=['GET', 'POST'])
def doctor_register():
    allowed_doctors = ["Vinod", "Aarthi"]

    conn = sqlite3.connect('doctor.db')
    cur = conn.cursor()
    cur.execute("SELECT username FROM doctors")
    registered_doctors = [row[0] for row in cur.fetchall()]
    conn.close()

    # Check if both doctors are registered
    if all(doc in registered_doctors for doc in allowed_doctors):
        flash("All doctors already registered! Please login.")
        return redirect('/doctor/login')

    if request.method == 'POST':
        username = request.form['username']
        password = request.form['password']

        if username not in allowed_doctors:
            flash("Only Dr. Vinod and Dr. Aarthi are allowed!")
            return redirect('/doctor/register')

        # Check if doctor already registered
        conn = sqlite3.connect('doctor.db')
        cur = conn.cursor()
        cur.execute("SELECT * FROM doctors WHERE username=?", (username,))
        existing = cur.fetchone()

        if existing:
            flash(f"Dr. {username} already registered! Please login.")
            conn.close()
            return redirect('/doctor/login')

        # Insert new doctor
        cur.execute("INSERT INTO doctors (username, password) VALUES (?, ?)", (username, password))
        conn.commit()
        conn.close()

        flash(f"Dr. {username} registered successfully! Please login.")
        return redirect('/doctor/login')

    return render_template('doctor_register.html')
@app.route('/doctor/login', methods=['GET', 'POST'])
def doctor_login():
    allowed_doctors = ["Vinod", "Aarthi"]

    if request.method == 'POST':
        username = request.form['username']
        password = request.form['password']

        # Allow only Dr. Vinod and Dr. Aarthi
        if username not in allowed_doctors:
            flash("Only Dr. Vinod and Dr. Aarthi can login!")
            return redirect('/doctor/login')

        conn = sqlite3.connect('doctor.db')
        cur = conn.cursor()
        cur.execute("SELECT * FROM doctors WHERE username=? AND password=?", (username, password))
        doctor = cur.fetchone()
        conn.close()
        if doctor:
            session['doctor'] = {'id': doctor[0], 'username': doctor[1]}
            return redirect('/doctor/dashboard')
        else:
            flash("Invalid credentials")
    return render_template('doctor_login.html')


@app.route('/doctor/dashboard')
def doctor_dashboard():
    if 'doctor' not in session:
        return redirect('/doctor/login')

    doctor_name = session['doctor']['username']

    if doctor_name == 'Vinod':
        return redirect('/doctor/dashboard/vinod')
    elif doctor_name == 'Aarthi':
        return redirect('/doctor/dashboard/aarthi')
    else:
        flash("Unauthorized doctor")
        return redirect('/doctor/login')

@app.route('/doctor/dashboard/vinod')
def vinod_dashboard():
    if 'doctor' not in session or session['doctor']['username'] != 'Vinod':
        return redirect('/doctor/login')

    conn = sqlite3.connect('doctor.db')
    cur = conn.cursor()

    # Fetch records from database for Dr. Vinod
    cur.execute(''' 
        SELECT pf.id, p.id as patient_id, p.username, pf.doctor_name, pf.appointment_date, pf.appointment_time, 
               pf.filename, pf.prediction, pf.email, pf.phone, pf.status, pf.sent_to_doctor
        FROM patients p
        LEFT JOIN patient_files pf ON p.id = pf.patient_id
        WHERE pf.doctor_name = 'Dr. Vinod'
        ORDER BY pf.id DESC
    ''')
    rows = cur.fetchall()

    # Fetch feedback for Dr. Vinod
    cur.execute("SELECT * FROM feedback WHERE doctor_name = ?", ('Dr. Vinod',))
    feedbacks = cur.fetchall()

    conn.close()

    patient_data = {}
    prediction_labels = {
        '0': 'Negative',
        '1': 'Neutral',
        '2': 'Positive'
    }

    # Classify records as new or old
    for (file_id, patient_id, username, doctor_name, appointment_date, appointment_time, filename, prediction, email, phone, status, sent_to_doctor) in rows:
        if username not in patient_data:
            patient_data[username] = {'new_records': [], 'old_records': []}

        file_info = {
            'id': file_id,
            'doctor': doctor_name,
            'date': appointment_date,
            'time': appointment_time,
            'filename': filename,
            'prediction': prediction_labels.get(str(prediction), "Unknown"),
            'email': email,
            'phone': phone,
            'patient_id': patient_id,
            'status': status
        }

        # Ensure that the first file is always treated as a new record
        if len(patient_data[username]['new_records']) == 0:
            patient_data[username]['new_records'].append(file_info)
        else:
            # If sent to doctor, classify as old record
            if sent_to_doctor == 1:
                patient_data[username]['old_records'].append(file_info)
            else:
                # If it's still not sent to doctor, mark as new record
                patient_data[username]['new_records'].append(file_info)

    return render_template('vinod_dashboard.html', patient_data=patient_data, feedbacks=feedbacks)
# Aarthi dashboard route:
@app.route('/doctor/dashboard/aarthi')
def aarthi_dashboard():
    if 'doctor' not in session or session['doctor']['username'] != 'Aarthi':
        return redirect('/doctor/login')

    conn = sqlite3.connect('doctor.db')
    cur = conn.cursor()

    # Fetch records from database
    cur.execute(''' 
        SELECT pf.id, p.id as patient_id, p.username, pf.doctor_name, pf.appointment_date, pf.appointment_time, 
               pf.filename, pf.prediction, pf.email, pf.phone, pf.status, pf.sent_to_doctor
        FROM patients p
        LEFT JOIN patient_files pf ON p.id = pf.patient_id
        WHERE pf.doctor_name = 'Dr. Aarthi'
        ORDER BY pf.id DESC
    ''')
    rows = cur.fetchall()

    cur.execute("SELECT * FROM feedback WHERE doctor_name = ?", ('Dr. Aarthi',))
    feedbacks = cur.fetchall()

    conn.close()

    patient_data = {}
    prediction_labels = {
        '0': 'Negative',
        '1': 'Neutral',
        '2': 'Positive'
    }

    # Classify records as new or old
    for (file_id, patient_id, username, doctor_name, appointment_date, appointment_time, filename, prediction, email, phone, status, sent_to_doctor) in rows:
        if username not in patient_data:
            patient_data[username] = {'new_records': [], 'old_records': []}

        file_info = {
            'id': file_id,
            'doctor': doctor_name,
            'date': appointment_date,
            'time': appointment_time,
            'filename': filename,
            'prediction': prediction_labels.get(str(prediction), "Unknown"),
            'email': email,
            'phone': phone,
            'patient_id': patient_id,
            'status': status
        }

        # Ensure that first file is always treated as a new record
        if len(patient_data[username]['new_records']) == 0:
            patient_data[username]['new_records'].append(file_info)
        else:
            # If sent to doctor, classify as old record
            if sent_to_doctor == 1:
                patient_data[username]['old_records'].append(file_info)
            else:
                # If it's still not sent to doctor, mark as new record
                patient_data[username]['new_records'].append(file_info)

    return render_template('aarthi_dashboard.html', patient_data=patient_data, feedbacks=feedbacks)
@app.route('/doctor/download/<int:patient_id>/<path:filename>')
def doctor_download_file(patient_id, filename):
    if 'doctor' not in session:
        return redirect('/doctor/login')
    patient_folder = os.path.join(UPLOAD_FOLDER, str(patient_id))
    return send_from_directory(patient_folder, filename, as_attachment=True)


@app.route('/doctor/logout')
def doctor_logout():
    session.pop('doctor', None)
    return redirect('/')

# LAB ROUTES

@app.route('/lab')
def lab_home():
    return redirect('/lab/login')

@app.route('/lab/register', methods=['GET', 'POST'])
def lab_register():
    if request.method == 'POST':
        username = request.form['username']
        password = request.form['password']
        conn = sqlite3.connect('doctor.db')
        cur = conn.cursor()
        try:
            cur.execute("INSERT INTO labs (username, password) VALUES (?, ?)", (username, password))
            conn.commit()
            flash("Lab registration successful! Please login.")
            return redirect('/lab/login')
        except sqlite3.IntegrityError:
            flash("Username already exists")
        finally:
            conn.close()
    return render_template('lab_register.html')

@app.route('/lab/login', methods=['GET', 'POST'])
def lab_login():
    if request.method == 'POST':
        username = request.form['username']
        password = request.form['password']
        conn = sqlite3.connect('doctor.db')
        cur = conn.cursor()
        cur.execute("SELECT * FROM labs WHERE username=? AND password=?", (username, password))
        lab = cur.fetchone()
        conn.close()
        if lab:
            session['lab'] = username
            return redirect('/lab/dashboard')
        else:
            flash("Invalid credentials")
    return render_template('lab_login.html')

@app.route('/lab/dashboard')
def lab_dashboard():
    if 'lab' not in session:
        return redirect('/lab/login')

    conn = sqlite3.connect('doctor.db')
    cur = conn.cursor()
    cur.execute('''
       SELECT 
           pf.id,
           p.id AS patient_id,
           p.username,
           pf.filename,
           pf.prediction,
           pf.status,
           pf.sent_to_doctor,
           pf.doctor_name,
           pf.appointment_date,
           pf.appointment_time,
           pf.email,
           pf.phone
       FROM patients p
       JOIN patient_files pf ON p.id = pf.patient_id
       ORDER BY pf.id DESC
   ''')
    rows = cur.fetchall()
    conn.close()

    patient_data = {}

    # ✅ Prediction labels mapping
    prediction_labels = {
        "0": "Negative",
        "1": "Neutral",
        "2": "Positive"
    }

    for (
        file_id,
        patient_id,
        username,
        filename,
        prediction,
        status,
        sent_to_doctor,
        doctor_name,
        appointment_date,
        appointment_time,
        email,
        phone
    ) in rows:

        if username not in patient_data:
            patient_data[username] = {
                'new_record': None,
                'old_records': []
            }

        # Map prediction number to label
        pred_label = prediction_labels.get(str(prediction), "Unknown")

        file_info = {
            'id': file_id,
            'patient_id': patient_id,
            'filename': filename,
            'prediction': pred_label,  # mapped prediction
            'status': status,
            'sent_to_doctor': sent_to_doctor,
            'doctor_name': doctor_name,
            'appointment_date': appointment_date,
            'appointment_time': appointment_time,
            'email': email,
            'phone': phone
        }

        if patient_data[username]['new_record'] is None:
            patient_data[username]['new_record'] = file_info
        else:
            patient_data[username]['old_records'].append(file_info)

    return render_template('lab_dashboard.html', patient_data=patient_data)


@app.route('/lab/download/<filename>/<int:patient_id>')
def lab_download_file(filename, patient_id):
    if 'lab' not in session:
        return redirect('/lab/login')
    patient_folder = os.path.join(UPLOAD_FOLDER, str(patient_id))
    return send_from_directory(patient_folder, filename, as_attachment=True)

@app.route('/lab/approve/<int:file_id>')
def lab_approve_file(file_id):
    if 'lab' not in session:
        return redirect('/lab/login')
    conn = sqlite3.connect('doctor.db')
    cur = conn.cursor()
    cur.execute("""
        UPDATE patient_files 
        SET status = ? 
        WHERE id = ?
    """, ('Approved', file_id))
    conn.commit()
    conn.close()
    return redirect('/lab/dashboard')

@app.route('/lab/reject/<int:file_id>')
def lab_reject_file(file_id):
    if 'lab' not in session:
        return redirect('/lab/login')
    conn = sqlite3.connect('doctor.db')
    cur = conn.cursor()
    cur.execute("""
        UPDATE patient_files 
        SET status = ?, sent_to_doctor = 0
        WHERE id = ?
    """, ('Rejected', file_id))
    conn.commit()
    conn.close()
    return redirect('/lab/dashboard')

@app.route('/lab/send_to_doctor/<int:file_id>')
def lab_send_to_doctor(file_id):
    if 'lab' not in session:
        return redirect('/lab/login')
    conn = sqlite3.connect('doctor.db')
    cur = conn.cursor()
    cur.execute("SELECT doctor_name FROM patient_files WHERE id = ?", (file_id,))
    row = cur.fetchone()
    if not row:
        conn.close()
        flash("File not found!")
        return redirect('/lab/dashboard')

    doctor_name = row[0]
    if not doctor_name or doctor_name.strip() == '':
        conn.close()
        flash("Doctor name not selected. Please select doctor before sending!")
        return redirect('/lab/dashboard')

    cur.execute("""
        UPDATE patient_files 
        SET status = 'Approved', sent_to_doctor = 1, doctor_name = ? 
        WHERE id = ?
    """, (doctor_name, file_id))
    conn.commit()
    conn.close()

    flash(f"File sent to Dr. {doctor_name} successfully!")
    return redirect('/lab/dashboard')

@app.route('/lab/add_patient', methods=['GET', 'POST'])
def lab_add_patient():
    if 'lab' not in session:
        return redirect('/lab/login')
    
    if request.method == 'POST':
        username = request.form['username']
        email = request.form['email']
        phone = request.form['phone']
        doctor_name = request.form['doctor_name']
        appointment_date = request.form['appointment_date']   # changed from 'date'
        appointment_time = request.form['appointment_time']   # changed from 'time'
        eeg_file = request.files['file']                      # changed from 'eeg_file'

        conn = sqlite3.connect('doctor.db')
        cur = conn.cursor()

        # Check if patient exists
        cur.execute("SELECT id FROM patients WHERE username=?", (username,))
        existing_patient = cur.fetchone()
        if existing_patient:
            patient_id = existing_patient[0]
        else:
            cur.execute("INSERT INTO patients (username, password) VALUES (?, ?)", (username, "default"))
            patient_id = cur.lastrowid

        # Create patient folder if not exist
        patient_folder = os.path.join(UPLOAD_FOLDER, str(patient_id))
        os.makedirs(patient_folder, exist_ok=True)

        # Save EEG file
        filename = secure_filename(eeg_file.filename)
        filepath = os.path.join(patient_folder, filename)
        eeg_file.save(filepath)

        # EEG processing and graph generation
        try:
            with open(filepath, 'r') as f:
                data = f.read().strip()
                flat_values = np.array([float(x) for x in data.split()])

                delta = np.mean(flat_values[0:10])
                theta = np.mean(flat_values[10:20])
                alpha = np.mean(flat_values[20:30])
                beta = np.mean(flat_values[30:40])

                eeg_bands = {
                    "Delta": round(delta, 2),
                    "Theta": round(theta, 2),
                    "Alpha": round(alpha, 2),
                    "Beta": round(beta, 2)
                }

                import matplotlib
                matplotlib.use('Agg')
                import matplotlib.pyplot as plt

                plt.figure(figsize=(6,4))
                bands = list(eeg_bands.keys())
                values = list(eeg_bands.values())
                plt.bar(bands, values, color=['#ff9999','#66b3ff','#99ff99','#ffcc99'])
                plt.title('EEG Frequency Bands')
                plt.ylabel('Mean Value')

                graph_filename = "eeg_graph.png"
                graph_path = os.path.join(patient_folder, graph_filename)
                plt.savefig(graph_path)
                plt.close()

                values_input = flat_values.reshape(1, -1)
                prediction = str(np.random.randint(0, 3))  # Dummy prediction, replace with your model

        except Exception as e:
            print("EEG processing error:", e)
            prediction = "Invalid data format"

        # Insert data into DB
        cur.execute("""
            INSERT INTO patient_files 
            (patient_id, doctor_name, appointment_date, appointment_time, filename, prediction, email, phone, status, sent_to_doctor) 
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, 'Approved', 1)
        """, (patient_id, doctor_name, appointment_date, appointment_time, filename, prediction, email, phone))

        conn.commit()
        conn.close()

        flash(f"Patient added & file sent to Dr. {doctor_name} successfully!")
        return redirect('/lab/dashboard')
    
    return render_template('lab_add_patient.html')



@app.route('/lab/logout')
def lab_logout():
    session.pop('lab', None)
    return redirect('/')

if __name__ == '__main__':
    app.run(debug=True)
