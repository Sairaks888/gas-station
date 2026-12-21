from flask import Flask, render_template, redirect, url_for, request, flash, session
from werkzeug.security import generate_password_hash, check_password_hash
import sqlite3
from datetime import datetime
from functools import wraps

app = Flask(__name__)
app.secret_key = "super-secret-key-change-me"
DB = "database.db"


# ---------- БАЗА ДАННЫХ ----------
def get_db():
    conn = sqlite3.connect(DB)
    conn.row_factory = sqlite3.Row
    return conn


def init_db():
    conn = get_db()
    c = conn.cursor()

    c.execute("""CREATE TABLE IF NOT EXISTS users (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        username TEXT UNIQUE NOT NULL,
        password TEXT NOT NULL,
        role TEXT NOT NULL DEFAULT 'user',
        balance REAL NOT NULL DEFAULT 0
    )""")

    c.execute("""CREATE TABLE IF NOT EXISTS fuels (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        name TEXT NOT NULL,
        price REAL NOT NULL,
        description TEXT
    )""")

    c.execute("""CREATE TABLE IF NOT EXISTS products (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        name TEXT NOT NULL,
        price REAL NOT NULL,
        description TEXT,
        stock INTEGER NOT NULL DEFAULT 100
    )""")

    c.execute("""CREATE TABLE IF NOT EXISTS orders (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        user_id INTEGER NOT NULL,
        item_type TEXT NOT NULL,
        item_id INTEGER NOT NULL,
        item_name TEXT NOT NULL,
        quantity REAL NOT NULL,
        total REAL NOT NULL,
        created_at TEXT NOT NULL
    )""")

    c.execute("SELECT COUNT(*) FROM fuels")
    if c.fetchone()[0] == 0:
        c.executemany(
            "INSERT INTO fuels (name, price, description) VALUES (?,?,?)",
            [
                ("АИ-92", 52.50, "Бензин АИ-92 — экономичный вариант для городских автомобилей. Октановое число 92."),
                ("АИ-95", 56.00, "Бензин АИ-95 — оптимальный выбор для большинства современных авто. Октановое число 95."),
                ("АИ-98", 61.50, "Бензин АИ-98 — премиальное топливо для мощных двигателей. Октановое число 98."),
                ("ДТ", 58.00, "Дизельное топливо — для дизельных двигателей. Низкое содержание серы."),
            ],
        )

    c.execute("SELECT COUNT(*) FROM products")
    if c.fetchone()[0] == 0:
        c.executemany(
            "INSERT INTO products (name, price, description, stock) VALUES (?,?,?,?)",
            [
                ("Чипсы Lays", 120.0, "Картофельные чипсы со вкусом сметаны и зелени, 140 г.", 50),
                ("Газировка Coca-Cola", 95.0, "Классическая газировка, 0.5 л.", 80),
                ("Кофе", 110.0, "Горячий чёрный кофе, 300 мл.", 40),
                ("Моторное масло 5W-40", 890.0, "Синтетическое моторное масло, 1 л.", 15),
            ],
        )

    c.execute("SELECT COUNT(*) FROM users WHERE role='admin'")
    if c.fetchone()[0] == 0:
        c.execute(
            "INSERT INTO users (username, password, role, balance) VALUES (?,?,?,?)",
            ("admin", generate_password_hash("admin123"), "admin", 0),
        )

    conn.commit()
    conn.close()


# ---------- ДЕКОРАТОРЫ ----------
def login_required(f):
    @wraps(f)
    def wrapper(*args, **kwargs):
        if "user_id" not in session:
            flash("Пожалуйста, войдите в аккаунт.", "warning")
            return redirect(url_for("login"))
        return f(*args, **kwargs)
    return wrapper


def admin_required(f):
    @wraps(f)
    def wrapper(*args, **kwargs):
        if session.get("role") != "admin":
            flash("Доступ запрещён.", "danger")
            return redirect(url_for("index"))
        return f(*args, **kwargs)
    return wrapper


def current_user():
    if "user_id" in session:
        conn = get_db()
        user = conn.execute("SELECT * FROM users WHERE id=?", (session["user_id"],)).fetchone()
        conn.close()
        return user
    return None


# ---------- ГЛАВНАЯ ----------
@app.route("/")
def index():
    conn = get_db()
    fuels = conn.execute("SELECT * FROM fuels").fetchall()
    products = conn.execute("SELECT * FROM products").fetchall()
    conn.close()
    return render_template("index.html", fuels=fuels, products=products, user=current_user())


# ---------- РЕГИСТРАЦИЯ / ВХОД ----------
@app.route("/register", methods=["GET", "POST"])
def register():
    if request.method == "POST":
        username = request.form["username"].strip()
        password = request.form["password"].strip()
        if not username or not password:
            flash("Заполните все поля.", "danger")
            return redirect(url_for("register"))

        conn = get_db()
        try:
            conn.execute(
                "INSERT INTO users (username, password, role, balance) VALUES (?,?,?,?)",
                (username, generate_password_hash(password), "user", 1000.0),
            )
            conn.commit()
            flash("Регистрация успешна! Вы получили 1000 ₽ на баланс (бонус).", "success")
        except sqlite3.IntegrityError:
            flash("Пользователь с таким именем уже существует.", "danger")
        conn.close()
        return redirect(url_for("login"))
    return render_template("register.html", user=current_user())


@app.route("/login", methods=["GET", "POST"])
def login():
    if request.method == "POST":
        username = request.form["username"].strip()
        password = request.form["password"].strip()

        conn = get_db()
        user = conn.execute("SELECT * FROM users WHERE username=?", (username,)).fetchone()
        conn.close()

        if user and check_password_hash(user["password"], password):
            session["user_id"] = user["id"]
            session["role"] = user["role"]
            flash(f"Добро пожаловать, {user['username']}!", "success")
            return redirect(url_for("index"))
        flash("Неверный логин или пароль.", "danger")
    return render_template("login.html", user=current_user())


@app.route("/logout")
def logout():
    session.clear()
    flash("Вы вышли из системы.", "info")
    return redirect(url_for("index"))


# ---------- ЗАПРАВКА ----------
@app.route("/fuel_pay/<int:fuel_id>", methods=["GET", "POST"])
def fuel_pay(fuel_id):
    if "user_id" not in session:
        flash("Чтобы заправиться, зарегистрируйтесь или войдите.", "warning")
        return redirect(url_for("register"))

    conn = get_db()
    fuel = conn.execute("SELECT * FROM fuels WHERE id=?", (fuel_id,)).fetchone()
    if not fuel:
        conn.close()
        flash("Топливо не найдено.", "danger")
        return redirect(url_for("index"))

    user = conn.execute("SELECT * FROM users WHERE id=?", (session["user_id"],)).fetchone()

    if request.method == "POST":
        try:
            liters = float(request.form["liters"])
        except ValueError:
            flash("Введите корректное число литров.", "danger")
            conn.close()
            return redirect(url_for("fuel_pay", fuel_id=fuel_id))

        if liters <= 0:
            flash("Количество литров должно быть больше нуля.", "danger")
            conn.close()
            return redirect(url_for("fuel_pay", fuel_id=fuel_id))

        total = round(liters * fuel["price"], 2)
        if user["balance"] < total:
            flash("Недостаточно средств на балансе.", "danger")
            conn.close()
            return redirect(url_for("fuel_pay", fuel_id=fuel_id))

        conn.execute("UPDATE users SET balance = balance - ? WHERE id=?", (total, user["id"]))
        conn.execute(
            "INSERT INTO orders (user_id, item_type, item_id, item_name, quantity, total, created_at) VALUES (?,?,?,?,?,?,?)",
            (user["id"], "fuel", fuel["id"], fuel["name"], liters, total, datetime.now().strftime("%Y-%m-%d %H:%M:%S")),
        )
        conn.commit()
        conn.close()
        flash(f"Заправка выполнена: {liters} л {fuel['name']} за {total} ₽.", "success")
        return redirect(url_for("index"))

    conn.close()
    return render_template("fuel_pay.html", fuel=fuel, user=user)


# ---------- МАГАЗИН ----------
@app.route("/shop")
def shop():
    conn = get_db()
    products = conn.execute("SELECT * FROM products").fetchall()
    conn.close()
    return render_template("shop.html", products=products, user=current_user())


@app.route("/buy_product/<int:product_id>", methods=["POST"])
def buy_product(product_id):
    if "user_id" not in session:
        flash("Чтобы купить товар, зарегистрируйтесь или войдите.", "warning")
        return redirect(url_for("register"))

    conn = get_db()
    product = conn.execute("SELECT * FROM products WHERE id=?", (product_id,)).fetchone()
    user = conn.execute("SELECT * FROM users WHERE id=?", (session["user_id"],)).fetchone()

    if not product:
        conn.close()
        flash("Товар не найден.", "danger")
        return redirect(url_for("shop"))

    qty = int(request.form.get("quantity", 1))
    if qty <= 0:
        flash("Некорректное количество.", "danger")
        conn.close()
        return redirect(url_for("shop"))

    if product["stock"] < qty:
        flash("Недостаточно товара на складе.", "danger")
        conn.close()
        return redirect(url_for("shop"))

    total = round(product["price"] * qty, 2)
    if user["balance"] < total:
        flash("Недостаточно средств на балансе.", "danger")
        conn.close()
        return redirect(url_for("shop"))

    conn.execute("UPDATE users SET balance = balance - ? WHERE id=?", (total, user["id"]))
    conn.execute("UPDATE products SET stock = stock - ? WHERE id=?", (qty, product["id"]))
    conn.execute(
        "INSERT INTO orders (user_id, item_type, item_id, item_name, quantity, total, created_at) VALUES (?,?,?,?,?,?,?)",
        (user["id"], "product", product["id"], product["name"], qty, total, datetime.now().strftime("%Y-%m-%d %H:%M:%S")),
    )
    conn.commit()
    conn.close()
    flash(f"Куплено: {product['name']} x{qty} за {total} ₽.", "success")
    return redirect(url_for("shop"))


# ---------- ПРОФИЛЬ ----------
@app.route("/profile")
@login_required
def profile():
    conn = get_db()
    user = conn.execute("SELECT * FROM users WHERE id=?", (session["user_id"],)).fetchone()
    orders = conn.execute(
        "SELECT * FROM orders WHERE user_id=? ORDER BY id DESC", (session["user_id"],)
    ).fetchall()
    conn.close()
    return render_template("profile.html", user=user, orders=orders)


# ---------- АДМИН ----------
@app.route("/admin")
@admin_required
def admin():
    conn = get_db()
    users = conn.execute("SELECT id, username, role, balance FROM users").fetchall()
    fuels = conn.execute("SELECT * FROM fuels").fetchall()
    products = conn.execute("SELECT * FROM products").fetchall()
    orders = conn.execute(
        "SELECT o.*, u.username FROM orders o JOIN users u ON o.user_id=u.id ORDER BY o.id DESC LIMIT 50"
    ).fetchall()
    conn.close()
    return render_template("admin.html", users=users, fuels=fuels, products=products, orders=orders, user=current_user())


@app.route("/admin/update_price/<int:fuel_id>", methods=["POST"])
@admin_required
def update_price(fuel_id):
    try:
        price = float(request.form["price"])
        if price <= 0:
            raise ValueError
    except ValueError:
        flash("Некорректная цена.", "danger")
        return redirect(url_for("admin"))

    conn = get_db()
    conn.execute("UPDATE fuels SET price=? WHERE id=?", (price, fuel_id))
    conn.commit()
    conn.close()
    flash("Цена обновлена.", "success")
    return redirect(url_for("admin"))


@app.route("/admin/add_product", methods=["POST"])
@admin_required
def add_product():
    name = request.form["name"].strip()
    description = request.form.get("description", "").strip()
    try:
        price = float(request.form["price"])
        stock = int(request.form["stock"])
        if price <= 0 or stock < 0:
            raise ValueError
    except ValueError:
        flash("Некорректные данные товара.", "danger")
        return redirect(url_for("admin"))

    if not name:
        flash("Введите название товара.", "danger")
        return redirect(url_for("admin"))

    conn = get_db()
    conn.execute(
        "INSERT INTO products (name, price, description, stock) VALUES (?,?,?,?)",
        (name, price, description, stock),
    )
    conn.commit()
    conn.close()
    flash("Товар добавлен.", "success")
    return redirect(url_for("admin"))


@app.route("/admin/delete_product/<int:product_id>", methods=["POST"])
@admin_required
def delete_product(product_id):
    conn = get_db()
    conn.execute("DELETE FROM products WHERE id=?", (product_id,))
    conn.commit()
    conn.close()
    flash("Товар удалён.", "info")
    return redirect(url_for("admin"))


@app.route("/admin/add_balance", methods=["POST"])
@admin_required
def add_balance():
    try:
        user_id = int(request.form["user_id"])
        amount = float(request.form["amount"])
        if amount == 0:
            raise ValueError
    except (ValueError, KeyError):
        flash("Некорректные данные для пополнения.", "danger")
        return redirect(url_for("admin"))

    conn = get_db()
    user = conn.execute("SELECT * FROM users WHERE id=?", (user_id,)).fetchone()
    if not user:
        conn.close()
        flash("Пользователь не найден.", "danger")
        return redirect(url_for("admin"))

    new_balance = round(user["balance"] + amount, 2)
    if new_balance < 0:
        conn.close()
        flash("Баланс не может стать отрицательным.", "danger")
        return redirect(url_for("admin"))

    conn.execute("UPDATE users SET balance=? WHERE id=?", (new_balance, user_id))
    conn.commit()
    conn.close()

    if amount > 0:
        flash(f"Пользователю {user['username']} начислено {amount:.2f} ₽.", "success")
    else:
        flash(f"У пользователя {user['username']} списано {abs(amount):.2f} ₽.", "info")
    return redirect(url_for("admin"))


# ---------- ЗАПУСК ----------
if __name__ == "__main__":
    init_db()
    app.run(debug=True)