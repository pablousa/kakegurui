import os
import sqlite3
from functools import wraps
from datetime import datetime

from flask import Flask, render_template, request, redirect, url_for, session, flash
from werkzeug.security import generate_password_hash, check_password_hash

app = Flask(__name__)
app.secret_key = os.environ.get("SECRET_KEY", "troque-essa-chave-em-producao")

DB_NAME = os.environ.get("DB_NAME", "rpg.db")


def db():
    conn = sqlite3.connect(DB_NAME)
    conn.row_factory = sqlite3.Row
    return conn


def now():
    return datetime.now().strftime("%d/%m/%Y %H:%M:%S")


def init_db():
    conn = db()
    cur = conn.cursor()

    cur.execute("""
        CREATE TABLE IF NOT EXISTS users (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            username TEXT UNIQUE NOT NULL,
            password_hash TEXT NOT NULL,
            role TEXT NOT NULL DEFAULT 'player',
            balance INTEGER NOT NULL DEFAULT 1000,
            online INTEGER NOT NULL DEFAULT 0,
            created_at TEXT NOT NULL
        )
    """)

    cur.execute("""
        CREATE TABLE IF NOT EXISTS transactions (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            user_id INTEGER NOT NULL,
            amount INTEGER NOT NULL,
            type TEXT NOT NULL,
            description TEXT NOT NULL,
            created_at TEXT NOT NULL,
            FOREIGN KEY(user_id) REFERENCES users(id)
        )
    """)

    cur.execute("""
        CREATE TABLE IF NOT EXISTS bets (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            creator_id INTEGER NOT NULL,
            opponent_id INTEGER NOT NULL,
            dealer_id INTEGER NOT NULL,
            amount INTEGER NOT NULL,
            status TEXT NOT NULL DEFAULT 'pending',
            winner_id INTEGER,
            created_at TEXT NOT NULL,
            resolved_at TEXT,
            FOREIGN KEY(creator_id) REFERENCES users(id),
            FOREIGN KEY(opponent_id) REFERENCES users(id),
            FOREIGN KEY(dealer_id) REFERENCES users(id),
            FOREIGN KEY(winner_id) REFERENCES users(id)
        )
    """)

    cur.execute("SELECT id FROM users WHERE username = ?", ("admin",))
    if not cur.fetchone():
        cur.execute(
            "INSERT INTO users (username, password_hash, role, balance, online, created_at) VALUES (?, ?, ?, ?, ?, ?)",
            ("admin", generate_password_hash("admin123"), "admin", 999999, 0, now())
        )

    cur.execute("SELECT id FROM users WHERE username = ?", ("crupie",))
    if not cur.fetchone():
        cur.execute(
            "INSERT INTO users (username, password_hash, role, balance, online, created_at) VALUES (?, ?, ?, ?, ?, ?)",
            ("crupie", generate_password_hash("crupie123"), "dealer", 1000, 0, now())
        )

    conn.commit()
    conn.close()


def current_user():
    if "user_id" not in session:
        return None
    conn = db()
    user = conn.execute("SELECT * FROM users WHERE id = ?", (session["user_id"],)).fetchone()
    conn.close()
    return user


def login_required(f):
    @wraps(f)
    def wrapper(*args, **kwargs):
        if "user_id" not in session:
            flash("Faça login primeiro.", "error")
            return redirect(url_for("login"))
        return f(*args, **kwargs)
    return wrapper


def role_required(*roles):
    def decorator(f):
        @wraps(f)
        def wrapper(*args, **kwargs):
            user = current_user()
            if not user or user["role"] not in roles:
                flash("Você não tem permissão para acessar essa página.", "error")
                return redirect(url_for("dashboard"))
            return f(*args, **kwargs)
        return wrapper
    return decorator


def add_transaction(conn, user_id, amount, ttype, description):
    conn.execute(
        "INSERT INTO transactions (user_id, amount, type, description, created_at) VALUES (?, ?, ?, ?, ?)",
        (user_id, amount, ttype, description, now())
    )


@app.context_processor
def inject_user():
    return {"me": current_user()}


@app.route("/")
def index():
    return redirect(url_for("dashboard") if "user_id" in session else url_for("login"))


@app.route("/register", methods=["GET", "POST"])
def register():
    if request.method == "POST":
        username = request.form.get("username", "").strip()
        password = request.form.get("password", "").strip()

        if len(username) < 3 or len(password) < 4:
            flash("Usuário precisa ter 3 caracteres e senha pelo menos 4.", "error")
            return redirect(url_for("register"))

        conn = db()
        try:
            conn.execute(
                "INSERT INTO users (username, password_hash, role, balance, online, created_at) VALUES (?, ?, ?, ?, ?, ?)",
                (username, generate_password_hash(password), "player", 1000, 0, now())
            )
            conn.commit()
            flash("Conta criada. Faça login.", "success")
            return redirect(url_for("login"))
        except sqlite3.IntegrityError:
            flash("Esse usuário já existe.", "error")
        finally:
            conn.close()

    return render_template("register.html")


@app.route("/login", methods=["GET", "POST"])
def login():
    if request.method == "POST":
        username = request.form.get("username", "").strip()
        password = request.form.get("password", "").strip()

        conn = db()
        user = conn.execute("SELECT * FROM users WHERE username = ?", (username,)).fetchone()

        if user and check_password_hash(user["password_hash"], password):
            session["user_id"] = user["id"]
            conn.execute("UPDATE users SET online = 1 WHERE id = ?", (user["id"],))
            conn.commit()
            conn.close()
            return redirect(url_for("dashboard"))

        conn.close()
        flash("Usuário ou senha inválidos.", "error")

    return render_template("login.html")


@app.route("/logout")
@login_required
def logout():
    conn = db()
    conn.execute("UPDATE users SET online = 0 WHERE id = ?", (session["user_id"],))
    conn.commit()
    conn.close()
    session.clear()
    return redirect(url_for("login"))


@app.route("/dashboard")
@login_required
def dashboard():
    conn = db()
    user = current_user()

    ranking = conn.execute("""
        SELECT username, role, balance
        FROM users
        ORDER BY balance DESC, username ASC
        LIMIT 20
    """).fetchall()

    my_bets = conn.execute("""
        SELECT b.*, 
               c.username AS creator_name,
               o.username AS opponent_name,
               d.username AS dealer_name,
               w.username AS winner_name
        FROM bets b
        JOIN users c ON c.id = b.creator_id
        JOIN users o ON o.id = b.opponent_id
        JOIN users d ON d.id = b.dealer_id
        LEFT JOIN users w ON w.id = b.winner_id
        WHERE b.creator_id = ? OR b.opponent_id = ? OR b.dealer_id = ?
        ORDER BY b.id DESC
        LIMIT 15
    """, (user["id"], user["id"], user["id"])).fetchall()

    conn.close()
    return render_template("dashboard.html", ranking=ranking, my_bets=my_bets)


@app.route("/ranking")
@login_required
def ranking():
    conn = db()
    users = conn.execute("""
        SELECT username, role, balance
        FROM users
        ORDER BY balance DESC, username ASC
    """).fetchall()
    conn.close()
    return render_template("ranking.html", users=users)


@app.route("/bet/new", methods=["GET", "POST"])
@login_required
def new_bet():
    user = current_user()
    conn = db()

    if request.method == "POST":
        opponent_id = int(request.form.get("opponent_id"))
        dealer_id = int(request.form.get("dealer_id"))
        amount = int(request.form.get("amount", 0))

        opponent = conn.execute("SELECT * FROM users WHERE id = ?", (opponent_id,)).fetchone()
        dealer = conn.execute("SELECT * FROM users WHERE id = ?", (dealer_id,)).fetchone()

        if amount <= 0:
            flash("O valor precisa ser maior que zero.", "error")
        elif opponent_id == user["id"]:
            flash("Você não pode apostar contra si mesmo.", "error")
        elif not opponent or opponent["role"] != "player":
            flash("Adversário inválido.", "error")
        elif not dealer or dealer["role"] not in ("dealer", "admin") or dealer["online"] != 1:
            flash("Escolha um crupiê online.", "error")
        elif user["balance"] < amount:
            flash("Você não tem fichas suficientes.", "error")
        elif opponent["balance"] < amount:
            flash("O adversário não tem fichas suficientes.", "error")
        else:
            conn.execute("""
                INSERT INTO bets (creator_id, opponent_id, dealer_id, amount, status, created_at)
                VALUES (?, ?, ?, ?, 'pending', ?)
            """, (user["id"], opponent_id, dealer_id, amount, now()))
            conn.commit()
            flash("Aposta enviada para aprovação do crupiê.", "success")
            conn.close()
            return redirect(url_for("dashboard"))

    players = conn.execute("""
        SELECT id, username, balance
        FROM users
        WHERE role = 'player' AND id != ?
        ORDER BY username ASC
    """, (user["id"],)).fetchall()

    dealers = conn.execute("""
        SELECT id, username
        FROM users
        WHERE role IN ('dealer', 'admin') AND online = 1
        ORDER BY username ASC
    """).fetchall()

    conn.close()
    return render_template("new_bet.html", players=players, dealers=dealers)


@app.route("/dealer")
@login_required
@role_required("dealer", "admin")
def dealer_panel():
    user = current_user()
    conn = db()

    bets = conn.execute("""
        SELECT b.*, 
               c.username AS creator_name,
               o.username AS opponent_name,
               d.username AS dealer_name
        FROM bets b
        JOIN users c ON c.id = b.creator_id
        JOIN users o ON o.id = b.opponent_id
        JOIN users d ON d.id = b.dealer_id
        WHERE b.dealer_id = ? AND b.status = 'pending'
        ORDER BY b.id DESC
    """, (user["id"],)).fetchall()

    conn.close()
    return render_template("dealer.html", bets=bets)


@app.route("/dealer/bet/<int:bet_id>/resolve", methods=["POST"])
@login_required
@role_required("dealer", "admin")
def resolve_bet(bet_id):
    user = current_user()
    winner_id = int(request.form.get("winner_id"))

    conn = db()
    bet = conn.execute("SELECT * FROM bets WHERE id = ?", (bet_id,)).fetchone()

    if not bet:
        flash("Aposta não encontrada.", "error")
        conn.close()
        return redirect(url_for("dealer_panel"))

    if bet["dealer_id"] != user["id"] and user["role"] != "admin":
        flash("Essa aposta não pertence a você.", "error")
        conn.close()
        return redirect(url_for("dealer_panel"))

    if bet["status"] != "pending":
        flash("Essa aposta já foi resolvida.", "error")
        conn.close()
        return redirect(url_for("dealer_panel"))

    if winner_id not in (bet["creator_id"], bet["opponent_id"]):
        flash("Vencedor inválido.", "error")
        conn.close()
        return redirect(url_for("dealer_panel"))

    loser_id = bet["opponent_id"] if winner_id == bet["creator_id"] else bet["creator_id"]
    amount = bet["amount"]

    winner = conn.execute("SELECT * FROM users WHERE id = ?", (winner_id,)).fetchone()
    loser = conn.execute("SELECT * FROM users WHERE id = ?", (loser_id,)).fetchone()

    if loser["balance"] < amount:
        conn.execute("UPDATE bets SET status = 'cancelled', resolved_at = ? WHERE id = ?", (now(), bet_id))
        conn.commit()
        flash("Aposta cancelada: o perdedor não tem fichas suficientes no momento da aprovação.", "error")
        conn.close()
        return redirect(url_for("dealer_panel"))

    conn.execute("UPDATE users SET balance = balance + ? WHERE id = ?", (amount, winner_id))
    conn.execute("UPDATE users SET balance = balance - ? WHERE id = ?", (amount, loser_id))
    conn.execute("""
        UPDATE bets
        SET status = 'approved', winner_id = ?, resolved_at = ?
        WHERE id = ?
    """, (winner_id, now(), bet_id))

    add_transaction(conn, winner_id, amount, "bet_win", f"Vitória em aposta #{bet_id} contra {loser['username']}")
    add_transaction(conn, loser_id, -amount, "bet_loss", f"Derrota em aposta #{bet_id} contra {winner['username']}")

    conn.commit()
    conn.close()

    flash("Aposta aprovada e fichas transferidas.", "success")
    return redirect(url_for("dealer_panel"))


@app.route("/dealer/bet/<int:bet_id>/cancel", methods=["POST"])
@login_required
@role_required("dealer", "admin")
def cancel_bet(bet_id):
    user = current_user()
    conn = db()
    bet = conn.execute("SELECT * FROM bets WHERE id = ?", (bet_id,)).fetchone()

    if bet and (bet["dealer_id"] == user["id"] or user["role"] == "admin") and bet["status"] == "pending":
        conn.execute("UPDATE bets SET status = 'cancelled', resolved_at = ? WHERE id = ?", (now(), bet_id))
        conn.commit()
        flash("Aposta cancelada.", "success")
    else:
        flash("Não foi possível cancelar essa aposta.", "error")

    conn.close()
    return redirect(url_for("dealer_panel"))


@app.route("/admin", methods=["GET", "POST"])
@login_required
@role_required("admin")
def admin():
    conn = db()

    if request.method == "POST":
        user_id = int(request.form.get("user_id"))
        amount = int(request.form.get("amount", 0))
        action = request.form.get("action")
        description = request.form.get("description", "").strip() or "Alteração manual do admin"

        target = conn.execute("SELECT * FROM users WHERE id = ?", (user_id,)).fetchone()

        if not target:
            flash("Usuário não encontrado.", "error")
        elif amount <= 0:
            flash("Valor inválido.", "error")
        else:
            signed_amount = amount if action == "add" else -amount
            if target["balance"] + signed_amount < 0:
                flash("Essa remoção deixaria saldo negativo.", "error")
            else:
                conn.execute("UPDATE users SET balance = balance + ? WHERE id = ?", (signed_amount, user_id))
                add_transaction(conn, user_id, signed_amount, "admin", description)
                conn.commit()
                flash("Saldo atualizado.", "success")

    users = conn.execute("SELECT id, username, role, balance, online FROM users ORDER BY username ASC").fetchall()
    transactions = conn.execute("""
        SELECT t.*, u.username
        FROM transactions t
        JOIN users u ON u.id = t.user_id
        ORDER BY t.id DESC
        LIMIT 30
    """).fetchall()
    conn.close()
    return render_template("admin.html", users=users, transactions=transactions)


@app.route("/admin/role", methods=["POST"])
@login_required
@role_required("admin")
def update_role():
    user_id = int(request.form.get("user_id"))
    role = request.form.get("role")

    if role not in ("player", "dealer", "admin"):
        flash("Cargo inválido.", "error")
        return redirect(url_for("admin"))

    conn = db()
    conn.execute("UPDATE users SET role = ? WHERE id = ?", (role, user_id))
    conn.commit()
    conn.close()
    flash("Cargo atualizado.", "success")
    return redirect(url_for("admin"))


if __name__ == "__main__":
    init_db()
    app.run(debug=True)
else:
    init_db()
