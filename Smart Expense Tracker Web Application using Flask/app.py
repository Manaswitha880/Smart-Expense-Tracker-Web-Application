import matplotlib.pyplot as plt
import os
from flask import Flask, render_template, request, redirect, session
import sqlite3
from werkzeug.security import generate_password_hash, check_password_hash
from datetime import timedelta

app = Flask(__name__)
app.secret_key = "secret123"
app.permanent_session_lifetime = timedelta(days=30)  # ✅ stay logged in


# ---------- DATABASE INIT ----------
def init_db():
    conn = sqlite3.connect("database.db")
    cur = conn.cursor()

    cur.execute("""
    CREATE TABLE IF NOT EXISTS users (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        username TEXT,
        password TEXT
    )
    """)

    cur.execute("""
    CREATE TABLE IF NOT EXISTS expenses (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        user_id INTEGER,
        amount REAL,
        category TEXT,
        description TEXT,
        date TEXT
    )
    """)

    conn.commit()
    conn.close()


init_db()


# ---------- HOME ----------
@app.route('/')
def home():
    return redirect('/login')


# ---------- REGISTER ----------
@app.route('/register', methods=['GET', 'POST'])
def register():
    if request.method == 'POST':
        username = request.form['username']
        password = generate_password_hash(request.form['password'])

        conn = sqlite3.connect("database.db")
        cur = conn.cursor()
        cur.execute(
            "INSERT INTO users (username,password) VALUES (?,?)",
            (username, password)
        )
        conn.commit()
        conn.close()

        return redirect('/login')

    return render_template('register.html')


# ---------- LOGIN ----------
@app.route('/login', methods=['GET', 'POST'])
def login():
    if 'user_id' in session:
        return redirect('/dashboard')  # ✅ already logged in

    if request.method == 'POST':
        username = request.form['username']
        password = request.form['password']

        conn = sqlite3.connect("database.db")
        cur = conn.cursor()
        cur.execute("SELECT * FROM users WHERE username=?", (username,))
        user = cur.fetchone()
        conn.close()

        if user and check_password_hash(user[2], password):
            session['user_id'] = user[0]
            session.permanent = True  # ✅ remember login
            return redirect('/dashboard')
        else:
            return render_template('login.html', error="Invalid username or password")

    return render_template('login.html')


# ---------- DASHBOARD ----------
@app.route('/dashboard')
def dashboard():
    if 'user_id' not in session:
        return redirect('/login')

    conn = sqlite3.connect("database.db")
    cur = conn.cursor()

    month = request.args.get('month')

    # ---------- FETCH EXPENSES ----------
    if month:
        cur.execute("""
            SELECT * FROM expenses
            WHERE user_id=? AND strftime('%Y-%m', date)=?
            ORDER BY date DESC
        """, (session['user_id'], month))
    else:
        cur.execute("""
            SELECT * FROM expenses
            WHERE user_id=?
            ORDER BY date DESC
        """, (session['user_id'],))

    expenses = cur.fetchall()

    # ---------- TOTAL ----------
    total = sum(exp[2] for exp in expenses)

    # ---------- CATEGORY DATA ----------
    category_data = {}
    for exp in expenses:
        category_data[exp[3]] = category_data.get(exp[3], 0) + exp[2]

    # ---------- MONTHLY DATA ----------
    monthly_data = {}
    for exp in expenses:
        try:
            month_key = exp[5][:7]  # YYYY-MM
            monthly_data[month_key] = monthly_data.get(month_key, 0) + exp[2]
        except:
            pass

    # ---------- BAR CHART ----------
    bar_chart_exists = False
    if monthly_data:
        plt.figure(figsize=(5, 3))
        plt.bar(monthly_data.keys(), monthly_data.values())
        plt.title("Monthly Spending")
        plt.xticks(rotation=45)

        os.makedirs("static", exist_ok=True)
        plt.savefig(os.path.join("static", "bar_chart.png"), bbox_inches='tight')
        plt.close()
        bar_chart_exists = True

    # ---------- PIE CHART ----------
    chart_exists = False
    if category_data:
        plt.figure(figsize=(4, 4))
        plt.pie(
            category_data.values(),
            labels=category_data.keys(),
            autopct='%1.1f%%'
        )
        plt.title("Expense by Category")

        os.makedirs("static", exist_ok=True)
        plt.savefig(os.path.join("static", "chart.png"), bbox_inches='tight')
        plt.close()
        chart_exists = True

    # ---------- AI ADVICE ----------
    advice = "👍 Your spending looks balanced."
    warning = None
    prediction = None

    if total == 0:
        advice = "💡 Start adding expenses to see insights."

    elif category_data:
        highest_category = max(category_data, key=category_data.get)
        highest_amount = category_data[highest_category]
        percent = (highest_amount / total) * 100

        if percent > 50:
            advice = f"⚠️ Too much spending on {highest_category}."
        elif percent > 30:
            advice = f"🔍 {highest_category} is your top expense."
        else:
            advice = "✅ Spending distribution is healthy."

    # ---------- BUDGET WARNING ----------
    BUDGET_LIMIT = 5000
    if total > BUDGET_LIMIT:
        warning = f"🚨 Budget exceeded! You spent ₹{total}"

    # ---------- PREDICTION ----------
    if monthly_data:
        avg_monthly = sum(monthly_data.values()) / len(monthly_data)
        prediction = f"📊 Next month estimated spending: ₹{avg_monthly:.0f}"

    conn.close()

    return render_template(
        'dashboard.html',
        expenses=expenses,
        total=total,
        advice=advice,
        warning=warning,
        prediction=prediction,
        chart_exists=chart_exists,
        bar_chart_exists=bar_chart_exists
    )


# ---------- ADD EXPENSE ----------
@app.route('/add', methods=['GET', 'POST'])
def add_expense():
    if 'user_id' not in session:
        return redirect('/login')

    if request.method == 'POST':
        amount = request.form['amount']
        category = request.form['category']
        description = request.form['description']
        date = request.form['date']

        conn = sqlite3.connect("database.db")
        cur = conn.cursor()
        cur.execute("""
            INSERT INTO expenses
            (user_id, amount, category, description, date)
            VALUES (?, ?, ?, ?, ?)
        """, (session['user_id'], amount, category, description, date))
        conn.commit()
        conn.close()

        return redirect('/dashboard')

    return render_template('add_expense.html')


# ---------- DELETE ----------
@app.route('/delete/<int:expense_id>')
def delete_expense(expense_id):
    if 'user_id' not in session:
        return redirect('/login')

    conn = sqlite3.connect("database.db")
    cur = conn.cursor()
    cur.execute(
        "DELETE FROM expenses WHERE id=? AND user_id=?",
        (expense_id, session['user_id'])
    )
    conn.commit()
    conn.close()

    return redirect('/dashboard')


# ---------- EDIT ----------
@app.route('/edit/<int:expense_id>', methods=['GET', 'POST'])
def edit_expense(expense_id):
    if 'user_id' not in session:
        return redirect('/login')

    conn = sqlite3.connect("database.db")
    cur = conn.cursor()

    if request.method == 'POST':
        amount = request.form['amount']
        category = request.form['category']
        description = request.form['description']

        cur.execute("""
            UPDATE expenses
            SET amount=?, category=?, description=?
            WHERE id=? AND user_id=?
        """, (amount, category, description, expense_id, session['user_id']))

        conn.commit()
        conn.close()
        return redirect('/dashboard')

    cur.execute("""
        SELECT * FROM expenses
        WHERE id=? AND user_id=?
    """, (expense_id, session['user_id']))

    expense = cur.fetchone()
    conn.close()

    return render_template('edit_expense.html', expense=expense)


# ---------- LOGOUT ----------
@app.route('/logout')
def logout():
    session.clear()
    return redirect('/login')


# ---------- RUN ----------
if __name__ == '__main__':
    app.run(debug=True)