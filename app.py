from flask import Flask, render_template, request, redirect, url_for, session, flash, jsonify
from werkzeug.security import generate_password_hash, check_password_hash
from werkzeug.utils import secure_filename
from database import get_db, init_db
from ml_model import predict_fraud, calculate_fraud_score, train_model
import os
import random
import string
from datetime import datetime
import uuid

app = Flask(__name__)
app.secret_key = 'insurance_fraud_detection_secret_2024'

UPLOAD_FOLDER = 'static/uploads'
ALLOWED_EXTENSIONS = {'pdf', 'png', 'jpg', 'jpeg'}
app.config['UPLOAD_FOLDER'] = UPLOAD_FOLDER
app.config['MAX_CONTENT_LENGTH'] = 16 * 1024 * 1024  # 16MB

FRAUD_THRESHOLD = 40
ADMIN_USERNAME = 'admin'
ADMIN_PASSWORD = 'admin123'

os.makedirs(UPLOAD_FOLDER, exist_ok=True)


def allowed_file(filename):
    return '.' in filename and filename.rsplit('.', 1)[1].lower() in ALLOWED_EXTENSIONS


def generate_otp():
    return ''.join(random.choices(string.digits, k=6))


def generate_claim_id():
    return f"CLM-{datetime.now().strftime('%Y%m%d')}-{str(uuid.uuid4())[:8].upper()}"


def requires_relative_verification(claim_type):
    return claim_type in ['Surgery', 'Death']


# ==================== HOME ====================

@app.route('/')
def index():
    return render_template('index.html')


# ==================== USER AUTH ====================

@app.route('/register', methods=['GET', 'POST'])
def register():
    if request.method == 'POST':
        full_name = request.form['full_name'].strip()
        email = request.form['email'].strip().lower()
        phone = request.form['phone'].strip()
        password = request.form['password']
        confirm_password = request.form['confirm_password']
        dob = request.form['date_of_birth']
        address = request.form['address'].strip()
        relative_name = request.form['relative_name'].strip()
        relative_phone = request.form['relative_phone'].strip()

        if not all([full_name, email, phone, password, dob, address, relative_name, relative_phone]):
            flash('All fields are required!', 'danger')
            return render_template('register.html')

        if password != confirm_password:
            flash('Passwords do not match!', 'danger')
            return render_template('register.html')

        if len(password) < 6:
            flash('Password must be at least 6 characters!', 'danger')
            return render_template('register.html')

        policy_number = f"POL-{datetime.now().strftime('%Y')}-{str(uuid.uuid4())[:6].upper()}"

        conn = get_db()
        try:
            conn.execute('''
                INSERT INTO users 
                (full_name, email, phone, password, policy_number, date_of_birth, 
                 address, relative_name, relative_phone)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
            ''', (full_name, email, phone, generate_password_hash(password),
                  policy_number, dob, address, relative_name, relative_phone))
            conn.commit()
            flash(f'Registration successful! Your Policy Number: {policy_number}', 'success')
            return redirect(url_for('login'))
        except Exception as e:
            if 'UNIQUE constraint failed: users.email' in str(e):
                flash('Email already registered!', 'danger')
            else:
                flash('Registration failed. Please try again.', 'danger')
        finally:
            conn.close()

    return render_template('register.html')


@app.route('/login', methods=['GET', 'POST'])
def login():
    if request.method == 'POST':
        email = request.form['email'].strip().lower()
        password = request.form['password']

        conn = get_db()
        user = conn.execute(
            'SELECT * FROM users WHERE email = ?', (email,)
        ).fetchone()
        conn.close()

        if user and check_password_hash(user['password'], password):
            session['user_id'] = user['id']
            session['user_name'] = user['full_name']
            session['user_email'] = user['email']
            session['policy_number'] = user['policy_number']
            flash(f'Welcome back, {user["full_name"]}!', 'success')
            return redirect(url_for('dashboard'))
        else:
            flash('Invalid email or password!', 'danger')

    return render_template('login.html')


@app.route('/logout')
def logout():
    session.clear()
    flash('Logged out successfully!', 'info')
    return redirect(url_for('index'))


# ==================== USER DASHBOARD ====================

@app.route('/dashboard')
def dashboard():
    if 'user_id' not in session:
        flash('Please login first!', 'warning')
        return redirect(url_for('login'))

    conn = get_db()
    user = conn.execute('SELECT * FROM users WHERE id = ?', (session['user_id'],)).fetchone()
    claims = conn.execute(
        'SELECT * FROM claims WHERE user_id = ? ORDER BY submitted_at DESC',
        (session['user_id'],)
    ).fetchall()
    conn.close()

    stats = {
        'total': len(claims),
        'pending': sum(1 for c in claims if c['status'] == 'Pending'),
        'approved': sum(1 for c in claims if c['status'] == 'Approved'),
        'rejected': sum(1 for c in claims if c['status'] == 'Rejected'),
    }

    return render_template('dashboard.html', user=user, claims=claims, stats=stats)


# ==================== CLAIM SUBMISSION ====================

@app.route('/submit_claim', methods=['GET', 'POST'])
def submit_claim():
    if 'user_id' not in session:
        flash('Please login first!', 'warning')
        return redirect(url_for('login'))

    conn = get_db()
    doctors = conn.execute('SELECT * FROM doctors WHERE is_active = 1').fetchall()
    hospitals = conn.execute('SELECT * FROM hospitals WHERE is_empanelled = 1').fetchall()
    conn.close()

    if request.method == 'POST':
        claim_type = request.form['claim_type']
        claim_amount = float(request.form['claim_amount'])
        diagnosis = request.form['diagnosis'].strip()
        doctor_id = request.form['doctor_id']
        hospital_id = request.form['hospital_id']
        treatment_date = request.form['treatment_date']
        description = request.form.get('description', '').strip()

        if not all([claim_type, claim_amount, diagnosis, doctor_id, hospital_id, treatment_date]):
            flash('All required fields must be filled!', 'danger')
            return render_template('submit_claim.html', doctors=doctors, hospitals=hospitals)

        if claim_amount <= 0:
            flash('Claim amount must be greater than 0!', 'danger')
            return render_template('submit_claim.html', doctors=doctors, hospitals=hospitals)

        # Handle document upload
        document_path = None
        if 'document' in request.files:
            file = request.files['document']
            if file and file.filename != '' and allowed_file(file.filename):
                filename = secure_filename(f"{datetime.now().strftime('%Y%m%d%H%M%S')}_{file.filename}")
                file.save(os.path.join(app.config['UPLOAD_FOLDER'], filename))
                document_path = filename

        claim_id = generate_claim_id()

        conn = get_db()
        conn.execute('''
            INSERT INTO claims 
            (claim_id, user_id, claim_type, claim_amount, diagnosis, doctor_id,
             hospital_id, treatment_date, description, document_path)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        ''', (claim_id, session['user_id'], claim_type, claim_amount,
              diagnosis, doctor_id, hospital_id, treatment_date,
              description, document_path))
        conn.commit()
        conn.close()

        # Generate OTP
        otp = generate_otp()
        conn = get_db()
        conn.execute('''
            INSERT INTO otps (user_id, claim_id, otp_code)
            VALUES (?, ?, ?)
        ''', (session['user_id'], claim_id, otp))
        conn.commit()
        conn.close()

        # Store in session for demo
        session['pending_claim_id'] = claim_id
        session['demo_otp'] = otp

        flash(f'Claim submitted! OTP for verification: {otp} (Demo Mode)', 'info')
        return redirect(url_for('verify_otp', claim_id=claim_id))

    return render_template('submit_claim.html', doctors=doctors, hospitals=hospitals)


# ==================== OTP VERIFICATION ====================

@app.route('/verify_otp/<claim_id>', methods=['GET', 'POST'])
def verify_otp(claim_id):
    if 'user_id' not in session:
        return redirect(url_for('login'))

    conn = get_db()
    claim = conn.execute('SELECT * FROM claims WHERE claim_id = ?', (claim_id,)).fetchone()
    otp_record = conn.execute(
        'SELECT * FROM otps WHERE claim_id = ? AND is_used = 0 ORDER BY id DESC LIMIT 1',
        (claim_id,)
    ).fetchone()
    conn.close()

    if not claim:
        flash('Claim not found!', 'danger')
        return redirect(url_for('dashboard'))

    if request.method == 'POST':
        entered_otp = request.form['otp'].strip()

        if otp_record and entered_otp == otp_record['otp_code']:
            conn = get_db()
            conn.execute('UPDATE otps SET is_used = 1 WHERE id = ?', (otp_record['id'],))
            conn.execute(
                'UPDATE claims SET otp_verified = 1, updated_at = ? WHERE claim_id = ?',
                (datetime.now().isoformat(), claim_id)
            )
            conn.commit()
            conn.close()

            # Now verify doctor and hospital automatically
            return redirect(url_for('verify_credentials', claim_id=claim_id))
        else:
            flash('Invalid OTP! Please try again.', 'danger')

    demo_otp = session.get('demo_otp', '')
    return render_template('verify_otp.html', claim_id=claim_id, demo_otp=demo_otp)


@app.route('/resend_otp/<claim_id>')
def resend_otp(claim_id):
    if 'user_id' not in session:
        return redirect(url_for('login'))

    otp = generate_otp()
    conn = get_db()
    conn.execute(
        'UPDATE otps SET is_used = 1 WHERE claim_id = ?', (claim_id,)
    )
    conn.execute(
        'INSERT INTO otps (user_id, claim_id, otp_code) VALUES (?, ?, ?)',
        (session['user_id'], claim_id, otp)
    )
    conn.commit()
    conn.close()

    session['demo_otp'] = otp
    flash(f'New OTP sent! OTP: {otp} (Demo Mode)', 'info')
    return redirect(url_for('verify_otp', claim_id=claim_id))


# ==================== CREDENTIAL VERIFICATION ====================

@app.route('/verify_credentials/<claim_id>')
def verify_credentials(claim_id):
    if 'user_id' not in session:
        return redirect(url_for('login'))

    conn = get_db()
    claim = conn.execute('SELECT * FROM claims WHERE claim_id = ?', (claim_id,)).fetchone()

    if not claim:
        flash('Claim not found!', 'danger')
        conn.close()
        return redirect(url_for('dashboard'))

    # Verify Doctor
    doctor = conn.execute(
        'SELECT * FROM doctors WHERE doctor_id = ? AND is_active = 1', (claim['doctor_id'],)
    ).fetchone()
    doctor_verified = 1 if doctor else 0

    # Verify Hospital
    hospital = conn.execute(
        'SELECT * FROM hospitals WHERE hospital_id = ? AND is_empanelled = 1', (claim['hospital_id'],)
    ).fetchone()
    hospital_verified = 1 if hospital else 0

    # Verify doctor is affiliated with the selected hospital
    if doctor and hospital:
        if doctor['hospital_id'] != hospital['hospital_id']:
            doctor_verified = 0
            flash('Warning: Doctor is not affiliated with the selected hospital!', 'warning')

    conn.execute('''
        UPDATE claims SET 
        doctor_verified = ?, hospital_verified = ?, updated_at = ?
        WHERE claim_id = ?
    ''', (doctor_verified, hospital_verified, datetime.now().isoformat(), claim_id))
    conn.commit()
    conn.close()

    if doctor_verified:
        flash('Doctor credentials verified successfully!', 'success')
    else:
        flash('Doctor verification failed!', 'danger')

    if hospital_verified:
        flash('Hospital registration verified successfully!', 'success')
    else:
        flash('Hospital verification failed!', 'danger')

    # Check if relative verification needed
    if requires_relative_verification(claim['claim_type']):
        return redirect(url_for('verify_relative', claim_id=claim_id))
    else:
        return redirect(url_for('finalize_claim', claim_id=claim_id))


# ==================== RELATIVE VERIFICATION ====================

@app.route('/verify_relative/<claim_id>', methods=['GET', 'POST'])
def verify_relative(claim_id):
    if 'user_id' not in session:
        return redirect(url_for('login'))

    conn = get_db()
    claim = conn.execute('SELECT * FROM claims WHERE claim_id = ?', (claim_id,)).fetchone()
    user = conn.execute('SELECT * FROM users WHERE id = ?', (session['user_id'],)).fetchone()
    conn.close()

    if not claim:
        flash('Claim not found!', 'danger')
        return redirect(url_for('dashboard'))

    # Generate relative OTP on GET
    if request.method == 'GET':
        rel_otp = generate_otp()
        conn = get_db()
        conn.execute(
            'UPDATE relative_otps SET is_used = 1 WHERE claim_id = ?', (claim_id,)
        )
        conn.execute(
            'INSERT INTO relative_otps (user_id, claim_id, otp_code) VALUES (?, ?, ?)',
            (session['user_id'], claim_id, rel_otp)
        )
        conn.commit()
        conn.close()
        session['relative_demo_otp'] = rel_otp
        flash(f'Relative OTP sent to {user["relative_name"]} ({user["relative_phone"]}). OTP: {rel_otp} (Demo)', 'info')

    if request.method == 'POST':
        entered_otp = request.form['otp'].strip()

        conn = get_db()
        otp_record = conn.execute(
            'SELECT * FROM relative_otps WHERE claim_id = ? AND is_used = 0 ORDER BY id DESC LIMIT 1',
            (claim_id,)
        ).fetchone()

        if otp_record and entered_otp == otp_record['otp_code']:
            conn.execute('UPDATE relative_otps SET is_used = 1 WHERE id = ?', (otp_record['id'],))
            conn.execute(
                'UPDATE claims SET relative_verified = 1, updated_at = ? WHERE claim_id = ?',
                (datetime.now().isoformat(), claim_id)
            )
            conn.commit()
            conn.close()
            flash('Relative verification successful!', 'success')
            return redirect(url_for('finalize_claim', claim_id=claim_id))
        else:
            conn.close()
            flash('Invalid OTP! Please try again.', 'danger')

    rel_otp = session.get('relative_demo_otp', '')
    return render_template('verify_relative.html',
                           claim_id=claim_id, user=user, claim=claim, demo_otp=rel_otp)


# ==================== FINALIZE CLAIM ====================

@app.route('/finalize_claim/<claim_id>')
def finalize_claim(claim_id):
    if 'user_id' not in session:
        return redirect(url_for('login'))

    conn = get_db()
    claim = conn.execute('SELECT * FROM claims WHERE claim_id = ?', (claim_id,)).fetchone()
    conn.close()

    if not claim:
        flash('Claim not found!', 'danger')
        return redirect(url_for('dashboard'))

    needs_relative = requires_relative_verification(claim['claim_type'])

    # Calculate fraud score
    fraud_score = calculate_fraud_score(
        otp_verified=claim['otp_verified'],
        doctor_verified=claim['doctor_verified'],
        hospital_verified=claim['hospital_verified'],
        relative_verified=claim['relative_verified'],
        claim_amount=claim['claim_amount'],
        claim_type=claim['claim_type'],
        requires_relative=needs_relative
    )

    # ML prediction
    ml_prob = predict_fraud(
        fraud_score=fraud_score,
        otp_verified=claim['otp_verified'],
        doctor_verified=claim['doctor_verified'],
        hospital_verified=claim['hospital_verified'],
        relative_verified=claim['relative_verified'],
        claim_amount=claim['claim_amount'],
        claim_type=claim['claim_type']
    )

    is_fraud = 1 if fraud_score >= FRAUD_THRESHOLD else 0

    conn = get_db()
    conn.execute('''
        UPDATE claims SET 
        fraud_score = ?, ml_fraud_probability = ?, is_fraud = ?,
        status = ?, updated_at = ?
        WHERE claim_id = ?
    ''', (fraud_score, ml_prob, is_fraud,
          'Under Review', datetime.now().isoformat(), claim_id))
    conn.commit()
    conn.close()

    flash('Claim verification complete! Submitted for admin review.', 'success')
    return redirect(url_for('claim_status', claim_id=claim_id))


# ==================== CLAIM STATUS ====================

@app.route('/claim_status/<claim_id>')
def claim_status(claim_id):
    if 'user_id' not in session:
        return redirect(url_for('login'))

    conn = get_db()
    claim = conn.execute('SELECT * FROM claims WHERE claim_id = ?', (claim_id,)).fetchone()
    doctor = None
    hospital = None

    if claim:
        doctor = conn.execute(
            'SELECT * FROM doctors WHERE doctor_id = ?', (claim['doctor_id'],)
        ).fetchone()
        hospital = conn.execute(
            'SELECT * FROM hospitals WHERE hospital_id = ?', (claim['hospital_id'],)
        ).fetchone()

    conn.close()

    if not claim:
        flash('Claim not found!', 'danger')
        return redirect(url_for('dashboard'))

    return render_template('claim_status.html',
                           claim=claim, doctor=doctor, hospital=hospital,
                           threshold=FRAUD_THRESHOLD)


# ==================== ADMIN ROUTES ====================

@app.route('/admin/login', methods=['GET', 'POST'])
def admin_login():
    if request.method == 'POST':
        username = request.form['username']
        password = request.form['password']

        if username == ADMIN_USERNAME and password == ADMIN_PASSWORD:
            session['admin_logged_in'] = True
            session['admin_name'] = 'Administrator'
            flash('Admin login successful!', 'success')
            return redirect(url_for('admin_dashboard'))
        else:
            flash('Invalid admin credentials!', 'danger')

    return render_template('admin_login.html')


@app.route('/admin/logout')
def admin_logout():
    session.pop('admin_logged_in', None)
    flash('Admin logged out!', 'info')
    return redirect(url_for('admin_login'))


@app.route('/admin/dashboard')
def admin_dashboard():
    if not session.get('admin_logged_in'):
        flash('Admin access required!', 'warning')
        return redirect(url_for('admin_login'))

    conn = get_db()
    claims = conn.execute('''
        SELECT c.*, u.full_name, u.email, u.policy_number,
               d.name as doctor_name, h.name as hospital_name
        FROM claims c
        JOIN users u ON c.user_id = u.id
        LEFT JOIN doctors d ON c.doctor_id = d.doctor_id
        LEFT JOIN hospitals h ON c.hospital_id = h.hospital_id
        ORDER BY c.submitted_at DESC
    ''').fetchall()

    total_users = conn.execute('SELECT COUNT(*) as cnt FROM users').fetchone()['cnt']
    conn.close()

    stats = {
        'total_claims': len(claims),
        'pending': sum(1 for c in claims if c['status'] == 'Pending'),
        'under_review': sum(1 for c in claims if c['status'] == 'Under Review'),
        'approved': sum(1 for c in claims if c['status'] == 'Approved'),
        'rejected': sum(1 for c in claims if c['status'] == 'Rejected'),
        'fraud_detected': sum(1 for c in claims if c['is_fraud'] == 1),
        'total_users': total_users,
    }

    return render_template('admin_dashboard.html', claims=claims, stats=stats)


@app.route('/admin/claim/<claim_id>', methods=['GET', 'POST'])
def admin_claim_detail(claim_id):
    if not session.get('admin_logged_in'):
        return redirect(url_for('admin_login'))

    conn = get_db()
    claim = conn.execute('''
        SELECT c.*, u.full_name, u.email, u.phone, u.policy_number,
               u.relative_name, u.relative_phone,
               d.name as doctor_name, d.specialization, d.license_number,
               h.name as hospital_name, h.registration_number, h.city
        FROM claims c
        JOIN users u ON c.user_id = u.id
        LEFT JOIN doctors d ON c.doctor_id = d.doctor_id
        LEFT JOIN hospitals h ON c.hospital_id = h.hospital_id
        WHERE c.claim_id = ?
    ''', (claim_id,)).fetchone()
    conn.close()

    if not claim:
        flash('Claim not found!', 'danger')
        return redirect(url_for('admin_dashboard'))

    if request.method == 'POST':
        action = request.form['action']
        remarks = request.form.get('remarks', '')

        if action in ['Approved', 'Rejected']:
            conn = get_db()
            conn.execute('''
                UPDATE claims SET status = ?, admin_remarks = ?, updated_at = ?
                WHERE claim_id = ?
            ''', (action, remarks, datetime.now().isoformat(), claim_id))
            conn.commit()
            conn.close()
            flash(f'Claim {action} successfully!', 'success')
            return redirect(url_for('admin_dashboard'))

    return render_template('admin_claim_detail.html', claim=claim, threshold=FRAUD_THRESHOLD)


# ==================== API ENDPOINTS ====================

@app.route('/api/get_hospitals_for_doctor/<doctor_id>')
def get_hospitals_for_doctor(doctor_id):
    conn = get_db()
    doctor = conn.execute(
        'SELECT * FROM doctors WHERE doctor_id = ?', (doctor_id,)
    ).fetchone()
    conn.close()

    if doctor:
        return jsonify({'hospital_id': doctor['hospital_id']})
    return jsonify({'hospital_id': None})


@app.route('/api/doctors')
def api_doctors():
    conn = get_db()
    doctors = conn.execute('SELECT * FROM doctors WHERE is_active = 1').fetchall()
    conn.close()
    return jsonify([dict(d) for d in doctors])


@app.route('/api/hospitals')
def api_hospitals():
    conn = get_db()
    hospitals = conn.execute('SELECT * FROM hospitals WHERE is_empanelled = 1').fetchall()
    conn.close()
    return jsonify([dict(h) for h in hospitals])


# ==================== MAIN ====================

if __name__ == '__main__':
    init_db()
    train_model()
    app.run(debug=True, port=5000)