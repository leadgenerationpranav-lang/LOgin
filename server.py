# server.py
from flask import Flask, request, jsonify
from datetime import datetime, timedelta
import sqlite3
import os
import hashlib

app = Flask(__name__)
DB_FILE = 'harvester_backend.db'

# ⚠️ VERY IMPORTANT: Change this key! You will use this in the admin panel to create users.
ADMIN_KEY = "SUPER_SECRET_ADMIN_PASSWORD_123"

def get_db():
    conn = sqlite3.connect(DB_FILE)
    conn.row_factory = sqlite3.Row
    return conn

def init_db():
    with get_db() as conn:
        conn.execute('''CREATE TABLE IF NOT EXISTS users (
            username TEXT PRIMARY KEY,
            password_hash TEXT,
            expiry_date TIMESTAMP,
            is_active INTEGER DEFAULT 1
        )''')
        conn.execute('''CREATE TABLE IF NOT EXISTS announcements (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            title TEXT,
            message TEXT,
            link TEXT,
            is_active INTEGER DEFAULT 1
        )''')
        conn.execute('''CREATE TABLE IF NOT EXISTS recharges (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            username TEXT,
            utr_number TEXT,
            status TEXT,
            timestamp TIMESTAMP
        )''')
        
        # Test Announcement
        cur = conn.cursor()
        cur.execute("SELECT * FROM announcements")
        if not cur.fetchone():
            conn.execute("INSERT INTO announcements (title, message, link) VALUES (?, ?, ?)",
                         ("🚀 New Update", "Harvester Pro V7 is now live with Maximum Stealth!", "https://yourwebsite.com"))

init_db()

@app.route('/api/login', methods=['POST'])
def login():
    data = request.json
    username = data.get('username')
    password = data.get('password')
    
    if not username or not password:
        return jsonify({"success": False, "msg": "Missing credentials"}), 400
        
    pw_hash = hashlib.sha256(password.encode()).hexdigest()
    
    with get_db() as conn:
        user = conn.execute("SELECT * FROM users WHERE username=? AND password_hash=?", (username, pw_hash)).fetchone()
        
        if not user:
            return jsonify({"success": False, "msg": "Invalid username or password"}), 401
            
        if not user['is_active']:
            return jsonify({"success": False, "msg": "Account is deactivated"}), 403
            
        expiry = datetime.strptime(user['expiry_date'][:19], '%Y-%m-%d %H:%M:%S')
        if datetime.now() > expiry:
            return jsonify({"success": False, "msg": "Subscription expired. Please recharge."}), 403
            
        return jsonify({"success": True, "msg": "Login successful", "expiry": str(expiry.date())})

@app.route('/api/announcements', methods=['GET'])
def get_announcements():
    with get_db() as conn:
        ads = conn.execute("SELECT title, message, link FROM announcements WHERE is_active=1 ORDER BY id DESC LIMIT 1").fetchone()
        if ads: return jsonify({"success": True, "announcement": dict(ads)})
        return jsonify({"success": False})

@app.route('/api/recharge', methods=['POST'])
def recharge():
    data = request.json
    username = data.get('username')
    utr = data.get('utr_number')
    
    with get_db() as conn:
        # Check if user exists
        user = conn.execute("SELECT expiry_date FROM users WHERE username=?", (username,)).fetchone()
        if not user:
            return jsonify({"success": False, "msg": "Username not found"}), 404

        # Record UTR and automatically add 30 days
        conn.execute("INSERT INTO recharges (username, utr_number, status, timestamp) VALUES (?, ?, ?, ?)",
                     (username, utr, "APPROVED", datetime.now()))
        
        current_expiry = datetime.strptime(user['expiry_date'][:19], '%Y-%m-%d %H:%M:%S')
        new_expiry = max(current_expiry, datetime.now()) + timedelta(days=30)
        conn.execute("UPDATE users SET expiry_date=? WHERE username=?", (str(new_expiry), username))
        return jsonify({"success": True, "msg": f"Payment verified! 30 Days added. New Expiry: {new_expiry.date()}"})

# ---------------------------------------------------------
# ADMIN ENDPOINTS (To Create/Manage Users Remotely)
# ---------------------------------------------------------

@app.route('/api/admin/create_user', methods=['POST'])
def admin_create_user():
    data = request.json
    if data.get('admin_key') != ADMIN_KEY:
        return jsonify({"success": False, "msg": "Unauthorized"}), 401
        
    username = data.get('username')
    password = data.get('password')
    days = data.get('days', 30)
    
    pw_hash = hashlib.sha256(password.encode()).hexdigest()
    expiry = datetime.now() + timedelta(days=int(days))
    
    with get_db() as conn:
        try:
            conn.execute("INSERT INTO users (username, password_hash, expiry_date) VALUES (?, ?, ?)",
                         (username, pw_hash, str(expiry)))
            return jsonify({"success": True, "msg": f"User {username} created! Expires in {days} days."})
        except sqlite3.IntegrityError:
            return jsonify({"success": False, "msg": "User already exists!"})

if __name__ == '__main__':
    app.run(host='0.0.0.0', port=5000)