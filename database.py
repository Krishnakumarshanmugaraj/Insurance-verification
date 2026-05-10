import sqlite3
import os
from datetime import datetime

DB_PATH = 'insurance.db'

def get_db():
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    return conn

def init_db():
    conn = get_db()
    cursor = conn.cursor()

    # Users table
    cursor.execute('''
        CREATE TABLE IF NOT EXISTS users (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            full_name TEXT NOT NULL,
            email TEXT UNIQUE NOT NULL,
            phone TEXT NOT NULL,
            password TEXT NOT NULL,
            policy_number TEXT UNIQUE NOT NULL,
            date_of_birth TEXT NOT NULL,
            address TEXT NOT NULL,
            relative_name TEXT NOT NULL,
            relative_phone TEXT NOT NULL,
            created_at TEXT DEFAULT CURRENT_TIMESTAMP
        )
    ''')

    # Doctors table
    cursor.execute('''
        CREATE TABLE IF NOT EXISTS doctors (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            doctor_id TEXT UNIQUE NOT NULL,
            name TEXT NOT NULL,
            specialization TEXT NOT NULL,
            license_number TEXT UNIQUE NOT NULL,
            hospital_id TEXT NOT NULL,
            phone TEXT NOT NULL,
            is_active INTEGER DEFAULT 1
        )
    ''')

    # Hospitals table
    cursor.execute('''
        CREATE TABLE IF NOT EXISTS hospitals (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            hospital_id TEXT UNIQUE NOT NULL,
            name TEXT NOT NULL,
            registration_number TEXT UNIQUE NOT NULL,
            address TEXT NOT NULL,
            city TEXT NOT NULL,
            phone TEXT NOT NULL,
            is_empanelled INTEGER DEFAULT 1
        )
    ''')

    # Claims table
    cursor.execute('''
        CREATE TABLE IF NOT EXISTS claims (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            claim_id TEXT UNIQUE NOT NULL,
            user_id INTEGER NOT NULL,
            claim_type TEXT NOT NULL,
            claim_amount REAL NOT NULL,
            diagnosis TEXT NOT NULL,
            doctor_id TEXT NOT NULL,
            hospital_id TEXT NOT NULL,
            treatment_date TEXT NOT NULL,
            description TEXT,
            document_path TEXT,
            otp_verified INTEGER DEFAULT 0,
            doctor_verified INTEGER DEFAULT 0,
            hospital_verified INTEGER DEFAULT 0,
            relative_verified INTEGER DEFAULT 0,
            fraud_score REAL DEFAULT 0.0,
            ml_fraud_probability REAL DEFAULT 0.0,
            is_fraud INTEGER DEFAULT 0,
            status TEXT DEFAULT 'Pending',
            admin_remarks TEXT,
            submitted_at TEXT DEFAULT CURRENT_TIMESTAMP,
            updated_at TEXT DEFAULT CURRENT_TIMESTAMP,
            FOREIGN KEY (user_id) REFERENCES users(id)
        )
    ''')

    # OTP table
    cursor.execute('''
        CREATE TABLE IF NOT EXISTS otps (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            user_id INTEGER NOT NULL,
            claim_id TEXT NOT NULL,
            otp_code TEXT NOT NULL,
            is_used INTEGER DEFAULT 0,
            created_at TEXT DEFAULT CURRENT_TIMESTAMP
        )
    ''')

    # Relative OTP table
    cursor.execute('''
        CREATE TABLE IF NOT EXISTS relative_otps (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            user_id INTEGER NOT NULL,
            claim_id TEXT NOT NULL,
            otp_code TEXT NOT NULL,
            is_used INTEGER DEFAULT 0,
            created_at TEXT DEFAULT CURRENT_TIMESTAMP
        )
    ''')

    # Insert predefined doctors
    doctors = [
        ('DOC001', 'Dr. Rajesh Kumar', 'Cardiologist', 'LIC-2001-CAR', 'HOSP001', '9876543210'),
        ('DOC002', 'Dr. Priya Sharma', 'Orthopedic Surgeon', 'LIC-2002-ORT', 'HOSP001', '9876543211'),
        ('DOC003', 'Dr. Anil Mehta', 'General Physician', 'LIC-2003-GEN', 'HOSP002', '9876543212'),
        ('DOC004', 'Dr. Sunita Patel', 'Neurologist', 'LIC-2004-NEU', 'HOSP002', '9876543213'),
        ('DOC005', 'Dr. Vikram Singh', 'Oncologist', 'LIC-2005-ONC', 'HOSP003', '9876543214'),
        ('DOC006', 'Dr. Kavita Nair', 'Gynecologist', 'LIC-2006-GYN', 'HOSP003', '9876543215'),
        ('DOC007', 'Dr. Ramesh Gupta', 'Dermatologist', 'LIC-2007-DER', 'HOSP004', '9876543216'),
        ('DOC008', 'Dr. Anjali Verma', 'Pediatrician', 'LIC-2008-PED', 'HOSP004', '9876543217'),
        ('DOC009', 'Dr. Suresh Iyer', 'Pulmonologist', 'LIC-2009-PUL', 'HOSP005', '9876543218'),
        ('DOC010', 'Dr. Meena Joshi', 'Endocrinologist', 'LIC-2010-END', 'HOSP005', '9876543219'),
    ]

    cursor.executemany('''
        INSERT OR IGNORE INTO doctors 
        (doctor_id, name, specialization, license_number, hospital_id, phone)
        VALUES (?, ?, ?, ?, ?, ?)
    ''', doctors)

    # Insert predefined hospitals
    hospitals = [
        ('HOSP001', 'Apollo Hospitals', 'REG-APO-2001', '21 Greams Lane, Chennai', 'Chennai', '04428293333', 1),
        ('HOSP002', 'AIIMS Delhi', 'REG-AII-2002', 'Ansari Nagar, New Delhi', 'New Delhi', '01126588500', 1),
        ('HOSP003', 'Fortis Healthcare', 'REG-FOR-2003', 'Sector 44, Gurugram', 'Gurugram', '01244962200', 1),
        ('HOSP004', 'Manipal Hospitals', 'REG-MAN-2004', '98 HAL Old Airport Road, Bangalore', 'Bangalore', '08022502222', 1),
        ('HOSP005', 'Medanta Hospital', 'REG-MED-2005', 'CH Baktawar Singh Road, Gurugram', 'Gurugram', '01242141414', 1),
        ('HOSP006', 'Max Super Specialty', 'REG-MAX-2006', '1 Press Enclave Road, New Delhi', 'New Delhi', '01126515050', 1),
        ('HOSP007', 'Kokilaben Hospital', 'REG-KOK-2007', 'Rao Saheb Achutrao Patwardhan Marg, Mumbai', 'Mumbai', '02230999999', 1),
        ('HOSP008', 'Narayana Health', 'REG-NAR-2008', '258/A Bommasandra, Bangalore', 'Bangalore', '08071222222', 1),
    ]

    cursor.executemany('''
        INSERT OR IGNORE INTO hospitals 
        (hospital_id, name, registration_number, address, city, phone, is_empanelled)
        VALUES (?, ?, ?, ?, ?, ?, ?)
    ''', hospitals)

    conn.commit()
    conn.close()
    print("Database initialized successfully!")


def insert_sample_users():
    """Insert sample users for demo"""
    conn = get_db()
    cursor = conn.cursor()

    from werkzeug.security import generate_password_hash

    users = [
        ('Amit Sharma', 'amit@gmail.com', '9898989898', generate_password_hash('password123'),
         'POL-2024-001', '1990-05-15', '123 MG Road, Mumbai', 'Rohit Sharma', '9797979797'),
        ('Priya Patel', 'priya@gmail.com', '9797979797', generate_password_hash('password123'),
         'POL-2024-002', '1985-08-22', '456 Park Street, Delhi', 'Neha Patel', '9696969696'),
    ]

    cursor.executemany('''
        INSERT OR IGNORE INTO users
        (full_name, email, phone, password, policy_number, date_of_birth, address, relative_name, relative_phone)
        VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
    ''', users)

    conn.commit()
    conn.close()


if __name__ == '__main__':
    init_db()
    insert_sample_users()
    print("Sample data inserted!")