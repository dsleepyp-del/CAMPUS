import os
import re
import secrets
import sqlite3
from datetime import date, datetime, timedelta
from functools import wraps

from flask import (Flask, flash, g, redirect, render_template, request,
                   session, url_for)
from werkzeug.security import check_password_hash, generate_password_hash

APP_NAME = os.environ.get("APP_NAME", "CAMPUS")
DB_PATH = os.environ.get(
    "DB_PATH", os.path.join(os.path.dirname(os.path.abspath(__file__)), "studhub.db")
)
GROUPS = ["13р-25", "14р-25", "19р-25", "32р-25", "33р-25"]
CATEGORIES = {
    "books": ("Учебники", "📚"), "clothes": ("Одежда", "👕"),
    "tech": ("Техника", "🎧"), "other": ("Другое", "🎲"),
}
WEEKDAYS = ["пн", "вт", "ср", "чт", "пт", "сб", "вс"]

app = Flask(__name__)
app.secret_key = os.environ.get("SECRET_KEY") or secrets.token_hex(32)
app.config.update(SESSION_COOKIE_HTTPONLY=True, SESSION_COOKIE_SAMESITE="Lax",
                  SESSION_COOKIE_SECURE=os.environ.get("RAILWAY_ENVIRONMENT") is not None)


def get_db():
    if "db" not in g:
        os.makedirs(os.path.dirname(os.path.abspath(DB_PATH)), exist_ok=True)
        g.db = sqlite3.connect(DB_PATH, timeout=20)
        g.db.row_factory = sqlite3.Row
        g.db.execute("PRAGMA foreign_keys = ON")
        g.db.execute("PRAGMA busy_timeout = 20000")
    return g.db


@app.teardown_appcontext
def close_db(_exc):
    db = g.pop("db", None)
    if db is not None:
        db.close()


SCHEMA = """
CREATE TABLE IF NOT EXISTS users (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    nickname TEXT NOT NULL COLLATE NOCASE UNIQUE,
    password_hash TEXT NOT NULL,
    created TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS lessons (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    grp TEXT NOT NULL, subject TEXT NOT NULL, lesson_date TEXT NOT NULL,
    topic TEXT NOT NULL, homework TEXT NOT NULL DEFAULT '',
    author TEXT NOT NULL, created TEXT NOT NULL,
    user_id INTEGER REFERENCES users(id)
);
CREATE TABLE IF NOT EXISTS comments (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    lesson_id INTEGER NOT NULL REFERENCES lessons(id) ON DELETE CASCADE,
    kind TEXT NOT NULL, author TEXT NOT NULL, body TEXT NOT NULL,
    created TEXT NOT NULL, user_id INTEGER REFERENCES users(id)
);
CREATE TABLE IF NOT EXISTS items (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    title TEXT NOT NULL, description TEXT NOT NULL DEFAULT '',
    category TEXT NOT NULL, owner TEXT NOT NULL, place TEXT NOT NULL DEFAULT '',
    reserved_by TEXT, created TEXT NOT NULL,
    user_id INTEGER REFERENCES users(id),
    reserved_by_user_id INTEGER REFERENCES users(id)
);
"""


def now():
    return datetime.now().isoformat(timespec="seconds")


def seed(db):
    today = date.today()
    def d(days_ago):
        return (today - timedelta(days=days_ago)).isoformat()
    lessons = [
        ("13р-25", "Базы данных", d(1), "JOIN и подзапросы: разобрали INNER и LEFT JOIN",
         "Решить задачи 5-9 из практикума, принести схему своей БД", "Амира"),
        ("13р-25", "Математический анализ", d(2), "Пределы функций, правило Лопиталя",
         "Конспект + 6 примеров на пределы", "Тимур"),
        ("14р-25", "Английский язык", d(4), "Презентация проекта: формат и критерии",
         "Подготовить слайды (макс. 7), тема на выбор", "Диёра"),
        ("19р-25", "Микроэкономика", d(1), "Эластичность спроса по цене",
         "Задачи 1-4 со стр. 87", "Жасур"),
        ("19р-25", "Статистика", d(3), "Выборка и среднее: считали в Excel",
         "Повторить формулы, контрольная в пятницу", "Малика"),
        ("32р-25", "Теория государства и права", d(2), "Формы правления, сравнение республик",
         "Прочитать §12, подготовить 3 вопроса к семинару", "Санжар"),
        ("14р-25", "История", d(3), "Реформы XIX века: разбор по источникам",
         "Прочитать главу 7, подготовить краткий пересказ", "Лола"),
        ("33р-25", "Маркетинг", d(1), "Сегментирование рынка и целевая аудитория",
         "Описать ЦА своего проекта на полстраницы", "Рустам"),
        ("32р-25", "Информатика", d(2), "Основы работы с таблицами и формулами",
         "Задания 1-5 в рабочей тетради", "Нодира"),
    ]
    for row in lessons:
        db.execute("INSERT INTO lessons (grp,subject,lesson_date,topic,homework,author,created) VALUES (?,?,?,?,?,?,?)",
                   (*row, now()))
    comments = [
        (1, "question", "Ильяс", "А схему БД нужно именно на бумаге или в файле?"),
        (1, "answer", "Амира", "В файле, преподаватель сказал скинуть в общий чат до среды."),
        (2, "question", "Камола", "Лопиталь будет на контрольной?"),
        (4, "answer", "Жасур", "Да, на следующей паре будет мини-тест по эластичности."),
    ]
    for row in comments:
        db.execute("INSERT INTO comments (lesson_id,kind,author,body,created) VALUES (?,?,?,?,?)",
                   (*row, now()))
    items = [
        ("Учебник по высшей математике", "Хорошее состояние, есть карандашные пометки", "books", "Тимур", "Библиотека, 2 этаж", None),
        ("Худи, размер M", "Серое, носил один сезон", "clothes", "Диёра", "У входа в главный корпус", None),
        ("Наушники проводные", "Рабочие, нужен только новый амбушюр", "tech", "Жасур", "Столовая, после 3 пары", "Малика"),
        ("Настольная игра «Мафия»", "Полный комплект карт", "other", "Амира", "Аудитория 214", None),
        ("Калькулятор Casio fx-991", "Для статистики и матанализа", "tech", "Санжар", "Деканат", None),
    ]
    for row in items:
        db.execute("INSERT INTO items (title,description,category,owner,place,reserved_by,created) VALUES (?,?,?,?,?,?,?)",
                   (*row, now()))


def init_db():
    os.makedirs(os.path.dirname(os.path.abspath(DB_PATH)), exist_ok=True)
    db = sqlite3.connect(DB_PATH)
    db.execute("PRAGMA foreign_keys = ON")
    db.executescript(SCHEMA)
    # Безопасная миграция старой демо-базы без потери существующих записей.
    for table, column, definition in [
        ("lessons", "user_id", "INTEGER REFERENCES users(id)"),
        ("comments", "user_id", "INTEGER REFERENCES users(id)"),
        ("items", "user_id", "INTEGER REFERENCES users(id)"),
        ("items", "reserved_by_user_id", "INTEGER REFERENCES users(id)"),
    ]:
        columns = [r[1] for r in db.execute(f"PRAGMA table_info({table})")]
        if column not in columns:
            db.execute(f"ALTER TABLE {table} ADD COLUMN {column} {definition}")
    if db.execute("SELECT COUNT(*) FROM lessons").fetchone()[0] == 0:
        seed(db)
    db.commit()
    db.close()


init_db()


def current_user():
    if "user" not in g:
        uid = session.get("user_id")
        g.user = get_db().execute("SELECT id,nickname FROM users WHERE id=?", (uid,)).fetchone() if uid else None
    return g.user


@app.before_request
def load_user_and_check_csrf():
    current_user()
    if request.method == "POST":
        token = request.form.get("_csrf", "")
        expected = session.get("_csrf", "")
        if not token or not expected or not secrets.compare_digest(token, expected):
            flash("Форма устарела. Обновите страницу и попробуйте снова.", "error")
            return redirect(request.referrer or url_for("index"))


@app.context_processor
def inject_globals():
    if "_csrf" not in session:
        session["_csrf"] = secrets.token_urlsafe(32)
    return {"app_name": APP_NAME, "groups": GROUPS, "categories": CATEGORIES,
            "current_user": current_user(), "csrf_token": session["_csrf"]}


@app.template_filter("ru_date")
def ru_date(value):
    try:
        dt = datetime.fromisoformat(value)
    except (TypeError, ValueError):
        return value
    return f"{dt.day:02d}.{dt.month:02d}, {WEEKDAYS[dt.weekday()]}"


def clean(field, limit):
    return (request.form.get(field) or "").strip()[:limit]


def login_required(view):
    @wraps(view)
    def wrapped(*args, **kwargs):
        if not current_user():
            flash("Чтобы продолжить, войдите или создайте аккаунт.", "error")
            return redirect(url_for("login", next=request.path))
        return view(*args, **kwargs)
    return wrapped


@app.route("/register", methods=["GET", "POST"])
def register():
    if current_user():
        return redirect(url_for("index"))
    if request.method == "POST":
        nickname = clean("nickname", 24)
        password = request.form.get("password", "")
        confirm = request.form.get("confirm_password", "")
        if not re.fullmatch(r"[A-Za-zА-Яа-яЁё0-9_]{3,24}", nickname):
            flash("Ник: 3–24 символа, только буквы, цифры и _.", "error")
        elif len(password) < 8:
            flash("Пароль должен содержать минимум 8 символов.", "error")
        elif password != confirm:
            flash("Пароли не совпадают.", "error")
        else:
            nickname = nickname.casefold()
            try:
                cur = get_db().execute(
                    "INSERT INTO users (nickname,password_hash,created) VALUES (?,?,?)",
                    (nickname, generate_password_hash(password), now()))
                get_db().commit()
                session.clear()
                session["user_id"] = cur.lastrowid
                session["_csrf"] = secrets.token_urlsafe(32)
                flash("Аккаунт создан. Добро пожаловать!", "ok")
                return redirect(url_for("index"))
            except sqlite3.IntegrityError:
                flash("Этот ник уже занят. Придумайте другой.", "error")
    return render_template("register.html")


@app.route("/login", methods=["GET", "POST"])
def login():
    if current_user():
        return redirect(url_for("index"))
    if request.method == "POST":
        nickname = clean("nickname", 24).casefold()
        password = request.form.get("password", "")
        user = get_db().execute("SELECT * FROM users WHERE nickname=? COLLATE NOCASE", (nickname,)).fetchone()
        if not user or not check_password_hash(user["password_hash"], password):
            flash("Неверный ник или пароль.", "error")
        else:
            session.clear()
            session["user_id"] = user["id"]
            session["_csrf"] = secrets.token_urlsafe(32)
            flash("Вы вошли в аккаунт.", "ok")
            target = request.args.get("next", "")
            return redirect(target if target.startswith("/") and not target.startswith("//") else url_for("index"))
    return render_template("login.html")


@app.post("/logout")
@login_required
def logout():
    session.clear()
    flash("Вы вышли из аккаунта.", "ok")
    return redirect(url_for("index"))


@app.route("/")
def index():
    db = get_db()
    lesson = db.execute("SELECT * FROM lessons ORDER BY lesson_date DESC,id DESC LIMIT 1").fetchone()
    comments = db.execute("SELECT * FROM comments WHERE lesson_id=? ORDER BY id", (lesson["id"],)).fetchall() if lesson else []
    items = db.execute("SELECT * FROM items ORDER BY id DESC LIMIT 3").fetchall()
    stats = {"lessons": db.execute("SELECT COUNT(*) FROM lessons").fetchone()[0],
             "items": db.execute("SELECT COUNT(*) FROM items").fetchone()[0]}
    return render_template("index.html", lesson=lesson, comments=comments, items=items, stats=stats)


@app.route("/missed")
def missed():
    group = request.args.get("group", GROUPS[0])
    if group not in GROUPS: group = GROUPS[0]
    db = get_db()
    lessons = db.execute("SELECT * FROM lessons WHERE grp=? ORDER BY lesson_date DESC,id DESC", (group,)).fetchall()
    comments = {}
    for row in db.execute("SELECT c.* FROM comments c JOIN lessons l ON l.id=c.lesson_id WHERE l.grp=? ORDER BY c.id", (group,)):
        comments.setdefault(row["lesson_id"], []).append(row)
    return render_template("missed.html", group=group, lessons=lessons, comments=comments, today=date.today().isoformat())


@app.post("/missed/add")
@login_required
def add_lesson():
    user = current_user()
    group, subject, topic = clean("grp", 20), clean("subject", 80), clean("topic", 200)
    homework, lesson_date = clean("homework", 300), clean("lesson_date", 10)
    try: date.fromisoformat(lesson_date)
    except ValueError: lesson_date = date.today().isoformat()
    if group not in GROUPS or not (subject and topic):
        flash("Заполните предмет и тему пары.", "error")
        return redirect(url_for("missed", group=group if group in GROUPS else GROUPS[0]))
    db = get_db()
    db.execute("INSERT INTO lessons (grp,subject,lesson_date,topic,homework,author,created,user_id) VALUES (?,?,?,?,?,?,?,?)",
               (group, subject, lesson_date, topic, homework, user["nickname"], now(), user["id"]))
    db.commit()
    flash("Пара добавлена. Спасибо, что помогаешь группе!", "ok")
    return redirect(url_for("missed", group=group))


@app.post("/missed/<int:lesson_id>/comment")
@login_required
def add_comment(lesson_id):
    db, user = get_db(), current_user()
    lesson = db.execute("SELECT grp FROM lessons WHERE id=?", (lesson_id,)).fetchone()
    if lesson is None: return redirect(url_for("missed"))
    body = clean("body", 500)
    kind = "answer" if request.form.get("kind") == "answer" else "question"
    if not body:
        flash("Напишите текст сообщения.", "error")
    else:
        db.execute("INSERT INTO comments (lesson_id,kind,author,body,created,user_id) VALUES (?,?,?,?,?,?)",
                   (lesson_id, kind, user["nickname"], body, now(), user["id"]))
        db.commit()
    return redirect(url_for("missed", group=lesson["grp"]) + f"#lesson-{lesson_id}")


@app.route("/swap")
def swap():
    cat = request.args.get("cat", "all")
    db = get_db()
    if cat in CATEGORIES:
        items = db.execute("SELECT * FROM items WHERE category=? ORDER BY id DESC", (cat,)).fetchall()
    else:
        cat = "all"
        items = db.execute("SELECT * FROM items ORDER BY id DESC").fetchall()
    return render_template("swap.html", items=items, cat=cat)


@app.post("/swap/add")
@login_required
def add_item():
    user = current_user()
    title, description = clean("title", 100), clean("description", 300)
    category, place = clean("category", 20), clean("place", 100)
    if category not in CATEGORIES or not title:
        flash("Укажите название вещи и категорию.", "error")
        return redirect(url_for("swap"))
    db = get_db()
    db.execute("INSERT INTO items (title,description,category,owner,place,created,user_id) VALUES (?,?,?,?,?,?,?)",
               (title, description, category, user["nickname"], place, now(), user["id"]))
    db.commit()
    flash("Вещь добавлена в ленту.", "ok")
    return redirect(url_for("swap"))


@app.post("/swap/<int:item_id>/reserve")
@login_required
def reserve_item(item_id):
    user = current_user()
    db = get_db()
    cur = db.execute("UPDATE items SET reserved_by=?,reserved_by_user_id=? WHERE id=? AND reserved_by_user_id IS NULL AND (user_id IS NULL OR user_id<>?)",
                     (user["nickname"], user["id"], item_id, user["id"]))
    db.commit()
    if cur.rowcount:
        flash("Вещь забронирована.", "ok")
    else:
        flash("Не удалось забронировать: вещь уже занята, не найдена или принадлежит вам.", "error")
    return redirect(url_for("swap"))


@app.post("/swap/<int:item_id>/release")
@login_required
def release_item(item_id):
    user = current_user()
    db = get_db()
    cur = db.execute("UPDATE items SET reserved_by=NULL,reserved_by_user_id=NULL WHERE id=? AND reserved_by_user_id=?",
                     (item_id, user["id"]))
    db.commit()
    if cur.rowcount:
        flash("Бронь снята.", "ok")
    else:
        flash("Снять свою бронь может только тот, кто её поставил.", "error")
    return redirect(url_for("swap"))


@app.route("/soon")
def soon():
    return render_template("soon.html")


@app.route("/health")
def health():
    try:
        get_db().execute("SELECT 1")
        return {"status": "ok"}, 200
    except sqlite3.Error:
        return {"status": "database_error"}, 500


if __name__ == "__main__":
    app.run(debug=False, port=int(os.environ.get("PORT", 5000)))
