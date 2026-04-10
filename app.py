from flask import Flask, render_template, request, redirect, session, flash
from werkzeug.security import generate_password_hash, check_password_hash
import sqlite3
import os
from functools import wraps
from datetime import datetime

app = Flask(__name__)
# Generate a random secret for development so it doesn't crash if unset
app.secret_key = os.environ.get('SECRET_KEY', os.urandom(24))

DB_PATH = '/tmp/houses.db' if os.environ.get('VERCEL') else 'houses.db'

def init_db():
    conn = sqlite3.connect(DB_PATH)
    c = conn.cursor()

    c.execute('''CREATE TABLE IF NOT EXISTS users (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        username TEXT UNIQUE NOT NULL,
        password TEXT NOT NULL
    )''')

    c.execute('''CREATE TABLE IF NOT EXISTS houses (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        name TEXT NOT NULL,
        price TEXT NOT NULL,
        image TEXT NOT NULL,
        type TEXT NOT NULL,
        description TEXT,
        bedrooms INTEGER,
        bathrooms INTEGER,
        sqft INTEGER,
        agent_name TEXT,
        date_listed TEXT,
        user_id INTEGER NOT NULL,
        FOREIGN KEY(user_id) REFERENCES users(id) ON DELETE CASCADE
    )''')

    conn.commit()
    conn.close()

init_db()

def login_required(f):
    @wraps(f)
    def decorated_function(*args, **kwargs):
        if 'user_id' not in session:
            flash('Please authenticate to continue.', 'error')
            return redirect('/login')
        return f(*args, **kwargs)
    return decorated_function

# --- PUBLIC ROUTES ---

@app.route('/')
def home():
    conn = sqlite3.connect(DB_PATH)
    c = conn.cursor()
    c.execute("SELECT * FROM houses LIMIT 4")
    houses = c.fetchall()
    
    # Get stats
    c.execute("SELECT COUNT(*) FROM houses")
    total_listings = c.fetchone()[0]
    conn.close()
    
    return render_template('index.html', houses=houses, total_listings=total_listings)

@app.route('/property/<int:house_id>')
def property_detail(house_id):
    conn = sqlite3.connect(DB_PATH)
    c = conn.cursor()
    c.execute("SELECT * FROM houses WHERE id=?", (house_id,))
    house = c.fetchone()
    
    c.execute("SELECT * FROM houses WHERE id!=? AND type=? LIMIT 3", (house_id, house[4] if house else ''))
    similar_houses = c.fetchall()
    conn.close()
    
    if not house:
        return render_template('404.html'), 404
        
    return render_template('detail.html', house=house, similar_houses=similar_houses)

@app.route('/search')
def search():
    query = request.args.get('q', '')
    type_filter = request.args.get('type', '')
    
    conn = sqlite3.connect(DB_PATH)
    c = conn.cursor()
    
    sql = "SELECT * FROM houses WHERE (name LIKE ? OR description LIKE ?)"
    params = [f"%{query}%", f"%{query}%"]
    
    if type_filter:
        sql += " AND type = ?"
        params.append(type_filter)
        
    c.execute(sql, tuple(params))
    houses = c.fetchall()
    conn.close()
    
    return render_template('search.html', houses=houses, query=query)

@app.route('/about')
def about():
    return render_template('about.html')

@app.route('/contact')
def contact():
    return render_template('contact.html')

# --- AUTH ROUTES ---

@app.route('/login', methods=['GET','POST'])
def login():
    if request.method == 'POST':
        username = request.form.get('username', '').strip()
        password = request.form.get('password', '')

        if not username or not password:
            flash('Credentials required.', 'error')
            return render_template('login.html')

        conn = sqlite3.connect(DB_PATH)
        c = conn.cursor()
        c.execute("SELECT * FROM users WHERE username=?", (username,))
        user = c.fetchone()
        conn.close()

        if user and check_password_hash(user[2], password):
            session['user_id'] = user[0]
            session['username'] = username
            return redirect('/profile')
        else:
            flash('Invalid credentials.', 'error')
    
    return render_template('login.html')

@app.route('/register', methods=['GET','POST'])
def register():
    if request.method == 'POST':
        username = request.form.get('username', '').strip()
        password = request.form.get('password', '')
        confirm_password = request.form.get('confirm_password', '')

        if password != confirm_password:
            flash('Security blocks do not match.', 'error')
            return render_template('register.html')
        if len(password) < 6:
            flash('Security block must be at least 6 characters.', 'error')
            return render_template('register.html')

        conn = sqlite3.connect(DB_PATH)
        c = conn.cursor()
        try:
            c.execute("INSERT INTO users (username, password) VALUES (?,?)",
                      (username, generate_password_hash(password)))
            conn.commit()
            flash('Identity established. Please authenticate.', 'success')
            return redirect('/login')
        except sqlite3.IntegrityError:
            flash('Identity already exists.', 'error')
        finally:
            conn.close()
    
    return render_template('register.html')

@app.route('/logout')
def logout():
    session.clear()
    return redirect('/')

# --- PORTFOLIO ROUTES ---

@app.route('/profile')
@login_required
def profile():
    conn = sqlite3.connect(DB_PATH)
    c = conn.cursor()
    c.execute("SELECT * FROM houses WHERE user_id=?", (session['user_id'],))
    houses = c.fetchall()
    conn.close()
    
    return render_template('profile.html', houses=houses)

@app.route('/add', methods=['POST'])
@login_required
def add_house():
    name = request.form.get('name', '').strip()
    price = request.form.get('price', '').strip()
    image = request.form.get('image', '').strip()
    type_ = request.form.get('type', '').strip()
    description = request.form.get('description', '').strip()
    bedrooms = request.form.get('bedrooms', 0)
    bathrooms = request.form.get('bathrooms', 0)
    sqft = request.form.get('sqft', 0)
    
    date_listed = datetime.now().strftime("%Y-%m-%d")

    conn = sqlite3.connect(DB_PATH)
    c = conn.cursor()
    c.execute("""INSERT INTO houses 
                 (name, price, image, type, description, bedrooms, bathrooms, sqft, agent_name, date_listed, user_id) 
                 VALUES (?,?,?,?,?,?,?,?,?,?,?)""",
              (name, price, image, type_, description, bedrooms, bathrooms, sqft, session['username'], date_listed, session['user_id']))
    conn.commit()
    conn.close()

    flash('Masterpiece added successfully.', 'success')
    return redirect('/profile')

@app.route('/edit/<int:house_id>', methods=['GET','POST'])
@login_required
def edit_house(house_id):
    conn = sqlite3.connect(DB_PATH)
    c = conn.cursor()
    c.execute("SELECT * FROM houses WHERE id=?", (house_id,))
    house = c.fetchone()
    
    if not house or house[11] != session['user_id']: # Note index shift because of new columns
        flash('Unauthorized.', 'error')
        conn.close()
        return redirect('/profile')
    
    if request.method == 'POST':
        name = request.form.get('name', '').strip()
        price = request.form.get('price', '').strip()
        image = request.form.get('image', '').strip()
        type_ = request.form.get('type', '').strip()
        description = request.form.get('description', '').strip()
        bedrooms = request.form.get('bedrooms', 0)
        bathrooms = request.form.get('bathrooms', 0)
        sqft = request.form.get('sqft', 0)

        c.execute("""UPDATE houses SET 
                     name=?, price=?, image=?, type=?, description=?, bedrooms=?, bathrooms=?, sqft=? 
                     WHERE id=?""",
                  (name, price, image, type_, description, bedrooms, bathrooms, sqft, house_id))
        conn.commit()
        conn.close()
        
        flash('Modification committed.', 'success')
        return redirect('/profile')
    
    conn.close()
    return render_template('edit.html', house=house)

@app.route('/delete/<int:house_id>')
@login_required
def delete_house(house_id):
    conn = sqlite3.connect(DB_PATH)
    c = conn.cursor()
    c.execute("DELETE FROM houses WHERE id=? AND user_id=?", (house_id, session['user_id']))
    conn.commit()
    conn.close()
    
    flash('Eradication complete.', 'success')
    return redirect('/profile')

@app.errorhandler(404)
def page_not_found(e):
    return render_template('404.html'), 404

if __name__ == '__main__':
    host = "0.0.0.0"
    port = int(os.environ.get("PORT", 5001))
    app.run(host=host, port=port, debug=True)