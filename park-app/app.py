from __future__ import annotations

import hmac
import csv
import io
import os
import re
import secrets
import sqlite3
import hashlib
import uuid
from datetime import datetime, timezone, timedelta
from pathlib import Path

from flask import Flask, g, jsonify, redirect, render_template, request, send_file, session

BASE_DIR = Path(__file__).resolve().parent
DATA_DIR = BASE_DIR / "data"
DB_PATH = DATA_DIR / "park-app.sqlite"
DANGER_TYPES = {"equipment", "hornet", "suspicious", "other"}
PARK_SEEDS = (
    ("serigaya", "芹ヶ谷公園", "町田市", 35.54630, 139.45326, 16),
    ("hachioji", "八王子市周辺（旧データ）", "八王子市", 35.6558, 139.3239, 15),
)


def load_local_env() -> None:
    env_file = BASE_DIR / ".env.local"
    if not env_file.exists():
        return
    for line in env_file.read_text(encoding="utf-8-sig").splitlines():
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, value = line.split("=", 1)
        value = value.strip().strip('"').strip("'")
        os.environ.setdefault(key.strip(), value)


load_local_env()
DATA_DIR.mkdir(exist_ok=True)
secret_file = DATA_DIR / "flask-secret.key"
secret_key = os.environ.get("FLASK_SECRET_KEY")
if not secret_key:
    if secret_file.exists():
        secret_key = secret_file.read_text(encoding="ascii").strip()
    else:
        secret_key = secrets.token_hex(32)
        secret_file.write_text(secret_key, encoding="ascii")

app = Flask(__name__)
app.secret_key = secret_key
app.config.update(
    SESSION_COOKIE_HTTPONLY=True,
    SESSION_COOKIE_SAMESITE="Lax",
    SESSION_COOKIE_SECURE=os.environ.get("COOKIE_SECURE", "0") == "1",
    PERMANENT_SESSION_LIFETIME=timedelta(hours=8),
    MAX_CONTENT_LENGTH=32 * 1024,
)


def connect_db() -> sqlite3.Connection:
    connection = sqlite3.connect(DB_PATH, timeout=10)
    connection.row_factory = sqlite3.Row
    connection.execute("PRAGMA foreign_keys = ON")
    return connection


def get_db() -> sqlite3.Connection:
    if "db" not in g:
        g.db = connect_db()
    return g.db


def init_db() -> None:
    db = connect_db()
    try:
        db.executescript("""
            CREATE TABLE IF NOT EXISTS users (
                id TEXT PRIMARY KEY,
                email TEXT NOT NULL UNIQUE COLLATE NOCASE,
                password_hash TEXT NOT NULL,
                created_at TEXT NOT NULL
            );
            CREATE TABLE IF NOT EXISTS reports (
                id TEXT PRIMARY KEY,
                lat REAL NOT NULL,
                lng REAL NOT NULL,
                type TEXT NOT NULL,
                title TEXT NOT NULL,
                memo TEXT NOT NULL DEFAULT '',
                created_at TEXT NOT NULL,
                updated_at TEXT NOT NULL,
                status TEXT NOT NULL DEFAULT 'pending'
                    CHECK(status IN ('pending', 'published', 'rejected')),
                author_id TEXT NOT NULL
            );
            CREATE TABLE IF NOT EXISTS parks (
                id TEXT PRIMARY KEY,
                name TEXT NOT NULL,
                city TEXT NOT NULL,
                lat REAL NOT NULL,
                lng REAL NOT NULL,
                zoom INTEGER NOT NULL DEFAULT 16
            );
            CREATE TABLE IF NOT EXISTS notifications (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                report_id TEXT NOT NULL REFERENCES reports(id) ON DELETE CASCADE,
                author_id TEXT NOT NULL,
                message TEXT NOT NULL,
                created_at TEXT NOT NULL,
                read_at TEXT
            );
            CREATE TABLE IF NOT EXISTS feedback (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                report_id TEXT NOT NULL REFERENCES reports(id) ON DELETE CASCADE,
                author_id TEXT NOT NULL,
                message TEXT NOT NULL,
                created_at TEXT NOT NULL
            );
        """)
        report_columns = {row["name"] for row in db.execute("PRAGMA table_info(reports)")}
        for name, definition in (
            ("progress", "TEXT NOT NULL DEFAULT 'reported'"),
            ("priority", "TEXT NOT NULL DEFAULT 'medium'"),
            ("police_note", "TEXT NOT NULL DEFAULT ''"),
            ("park_id", "TEXT NOT NULL DEFAULT 'hachioji'"),
        ):
            if name not in report_columns:
                db.execute(f"ALTER TABLE reports ADD COLUMN {name} {definition}")
        db.execute("UPDATE reports SET priority = CASE type WHEN 'hornet' THEN 'high' WHEN 'suspicious' THEN 'high' WHEN 'other' THEN 'low' ELSE 'medium' END WHERE priority = 'medium'")
        db.executemany("INSERT OR IGNORE INTO parks (id, name, city, lat, lng, zoom) VALUES (?, ?, ?, ?, ?, ?)", PARK_SEEDS)
        db.commit()
    finally:
        db.close()


@app.teardown_appcontext
def close_db(_error=None) -> None:
    db = g.pop("db", None)
    if db is not None:
        db.close()


def utc_now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="milliseconds").replace("+00:00", "Z")


def report_json(row: sqlite3.Row) -> dict:
    return {
        "id": row["id"], "lat": row["lat"], "lng": row["lng"],
        "type": row["type"], "title": row["title"], "memo": row["memo"],
        "createdAt": row["created_at"], "updatedAt": row["updated_at"],
        "status": row["status"], "authorId": row["author_id"],
        "progress": row["progress"], "priority": row["priority"],
        "policeNote": row["police_note"],
        "parkId": row["park_id"],
    }


def admin_required() -> bool:
    return session.get("role") in ("municipal", "police")


@app.get("/")
def index():
    parks = get_db().execute("SELECT * FROM parks ORDER BY name").fetchall()
    return render_template("index.html", parks=[dict(row) for row in parks])


@app.get("/login")
def login_page():
    return render_template("login.html")


@app.post("/api/auth/register")
def register_user():
    body = request.get_json(silent=True) or {}
    email = body.get("email", "")
    password = body.get("password", "")
    if not isinstance(email, str) or not re.fullmatch(r"[^\s@]+@[^\s@]+\.[^\s@]+", email) or len(email) > 254:
        return jsonify(error="有効なメールアドレスを入力してください。"), 400
    email = email.strip().lower()
    if not isinstance(password, str) or len(password) < 12 or len(password) > 256:
        return jsonify(error="パスワードは12文字以上で入力してください。"), 400
    salt = os.urandom(16)
    password_hash = hashlib.scrypt(password.encode("utf-8"), salt=salt, n=16384, r=8, p=1).hex()
    user_id = str(uuid.uuid4())
    try:
        with get_db() as db:
            db.execute("INSERT INTO users (id, email, password_hash, created_at) VALUES (?, ?, ?, ?)",
                       (user_id, email, f"scrypt${salt.hex()}${password_hash}", utc_now()))
    except sqlite3.IntegrityError:
        return jsonify(error="このメールアドレスはすでに登録されています。"), 409
    session.clear()
    session.permanent = True
    session["user_id"] = user_id
    session["user_email"] = email
    return jsonify(ok=True, email=email), 201


@app.post("/api/auth/login")
def user_login():
    body = request.get_json(silent=True) or {}
    email = body.get("email", "")
    password = body.get("password", "")
    if not isinstance(email, str) or not isinstance(password, str):
        return jsonify(error="メールアドレスまたはパスワードを確認してください。"), 401
    row = get_db().execute("SELECT id, email, password_hash FROM users WHERE email = ? COLLATE NOCASE", (email.strip(),)).fetchone()
    valid = False
    if row:
        try:
            algorithm, salt_hex, stored_hex = row["password_hash"].split("$", 2)
            candidate = hashlib.scrypt(password.encode("utf-8"), salt=bytes.fromhex(salt_hex), n=16384, r=8, p=1).hex()
            valid = algorithm == "scrypt" and hmac.compare_digest(candidate, stored_hex)
        except (ValueError, TypeError):
            valid = False
    if not valid:
        return jsonify(error="メールアドレスまたはパスワードを確認してください。"), 401
    session.clear()
    session.permanent = True
    session["user_id"] = row["id"]
    session["user_email"] = row["email"]
    return jsonify(ok=True, email=row["email"])


@app.get("/api/auth/session")
def user_session():
    if not session.get("user_id"):
        return jsonify(authenticated=False)
    return jsonify(authenticated=True, email=session.get("user_email"), userId=session.get("user_id"))


@app.delete("/api/auth/session")
def user_logout():
    session.pop("user_id", None)
    session.pop("user_email", None)
    return jsonify(ok=True)


@app.get("/admin/database")
def database_page():
    if session.get("role") != "municipal":
        return redirect("/")
    parks = get_db().execute("SELECT * FROM parks ORDER BY name").fetchall()
    return render_template("database.html", parks=[dict(row) for row in parks])


@app.get("/api/parks")
def list_parks():
    rows = get_db().execute("SELECT id, name, city, lat, lng, zoom FROM parks ORDER BY name").fetchall()
    return jsonify(parks=[dict(row) for row in rows])


@app.post("/api/admin/parks")
def create_park():
    if session.get("role") != "municipal":
        return jsonify(error="市役所・運営アカウントが必要です。"), 401
    body = request.get_json(silent=True) or {}
    name, city, lat, lng = body.get("name"), body.get("city"), body.get("lat"), body.get("lng")
    if (not isinstance(name, str) or not name.strip() or len(name) > 80
            or not isinstance(city, str) or not city.strip() or len(city) > 80
            or isinstance(lat, bool) or not isinstance(lat, (int, float)) or not -90 <= lat <= 90
            or isinstance(lng, bool) or not isinstance(lng, (int, float)) or not -180 <= lng <= 180):
        return jsonify(error="公園名・市区町村・地図の中心座標を確認してください。"), 400
    park_id = f"park-{uuid.uuid4().hex[:10]}"
    with get_db() as db:
        db.execute("INSERT INTO parks (id, name, city, lat, lng, zoom) VALUES (?, ?, ?, ?, ?, 16)",
                   (park_id, name.strip(), city.strip(), lat, lng))
    return jsonify(park={"id": park_id, "name": name.strip(), "city": city.strip(), "lat": lat, "lng": lng, "zoom": 16}), 201


@app.get("/api/admin/database/summary")
def database_summary():
    if session.get("role") != "municipal":
        return jsonify(error="市役所・運営アカウントが必要です。"), 401
    db = get_db()
    park_id = request.args.get("parkId", "serigaya")
    reports = {row["status"]: row["count"] for row in db.execute("SELECT status, COUNT(*) AS count FROM reports WHERE park_id = ? GROUP BY status", (park_id,))}
    size = DB_PATH.stat().st_size if DB_PATH.exists() else 0
    return jsonify(reports=reports,
                   feedback=db.execute("SELECT COUNT(*) FROM feedback f JOIN reports r ON r.id=f.report_id WHERE r.park_id = ?", (park_id,)).fetchone()[0],
                   notifications=db.execute("SELECT COUNT(*) FROM notifications n JOIN reports r ON r.id=n.report_id WHERE r.park_id = ?", (park_id,)).fetchone()[0],
                   databaseBytes=size)


@app.get("/api/admin/database/records")
def database_records():
    if session.get("role") != "municipal":
        return jsonify(error="市役所・運営アカウントが必要です。"), 401
    table = request.args.get("table", "reports")
    query = request.args.get("q", "").strip()[:100]
    status = request.args.get("status", "")
    park_id = request.args.get("parkId", "serigaya")
    try:
        page = max(1, int(request.args.get("page", "1")))
    except ValueError:
        page = 1
    limit = 50
    offset = (page - 1) * limit
    db = get_db()
    if table == "reports":
        where, args = ["park_id = ?"], [park_id]
        if query:
            where.append("(title LIKE ? OR memo LIKE ? OR author_id LIKE ?)")
            args.extend([f"%{query}%"] * 3)
        if status in ("pending", "published", "rejected"):
            where.append("status = ?")
            args.append(status)
        clause = (" WHERE " + " AND ".join(where)) if where else ""
        total = db.execute("SELECT COUNT(*) FROM reports" + clause, args).fetchone()[0]
        rows = db.execute("SELECT * FROM reports" + clause + " ORDER BY created_at DESC LIMIT ? OFFSET ?", [*args, limit, offset]).fetchall()
        records = [report_json(row) for row in rows]
    elif table == "feedback":
        clause, args = (" WHERE r.park_id = ? AND (f.message LIKE ? OR r.title LIKE ?)", [park_id, f"%{query}%", f"%{query}%"]) if query else (" WHERE r.park_id = ?", [park_id])
        total = db.execute("SELECT COUNT(*) FROM feedback f JOIN reports r ON r.id=f.report_id" + clause, args).fetchone()[0]
        rows = db.execute("SELECT f.id, f.report_id AS reportId, r.title, f.message, f.author_id AS authorId, f.created_at AS createdAt FROM feedback f JOIN reports r ON r.id=f.report_id" + clause + " ORDER BY f.id DESC LIMIT ? OFFSET ?", [*args, limit, offset]).fetchall()
        records = [dict(row) for row in rows]
    elif table == "notifications":
        clause, args = (" WHERE report_id IN (SELECT id FROM reports WHERE park_id = ?) AND (message LIKE ? OR author_id LIKE ?)", [park_id, f"%{query}%", f"%{query}%"]) if query else (" WHERE report_id IN (SELECT id FROM reports WHERE park_id = ?)", [park_id])
        total = db.execute("SELECT COUNT(*) FROM notifications" + clause, args).fetchone()[0]
        rows = db.execute("SELECT id, report_id AS reportId, author_id AS authorId, message, created_at AS createdAt, read_at AS readAt FROM notifications" + clause + " ORDER BY id DESC LIMIT ? OFFSET ?", [*args, limit, offset]).fetchall()
        records = [dict(row) for row in rows]
    else:
        return jsonify(error="テーブル名が不正です。"), 400
    return jsonify(records=records, total=total, page=page, pages=max(1, (total + limit - 1) // limit))


@app.delete("/api/admin/database/<table>/<record_id>")
def database_delete(table: str, record_id: str):
    if session.get("role") != "municipal":
        return jsonify(error="市役所・運営アカウントが必要です。"), 401
    if table not in ("reports", "feedback", "notifications"):
        return jsonify(error="テーブル名が不正です。"), 400
    with get_db() as db:
        cursor = db.execute(f"DELETE FROM {table} WHERE id = ?", (record_id,))
        if cursor.rowcount == 0:
            return jsonify(error="データが見つかりません。"), 404
    return jsonify(ok=True)


@app.get("/api/admin/database/export.csv")
def database_export():
    if session.get("role") != "municipal":
        return jsonify(error="市役所・運営アカウントが必要です。"), 401
    output = io.StringIO(newline="")
    writer = csv.writer(output)
    park_id = request.args.get("parkId", "serigaya")
    writer.writerow(["id", "park_id", "latitude", "longitude", "type", "title", "memo", "status", "progress", "priority", "created_at", "updated_at", "author_id"])
    for row in get_db().execute("SELECT * FROM reports WHERE park_id = ? ORDER BY created_at DESC", (park_id,)):
        writer.writerow([row["id"], row["park_id"], row["lat"], row["lng"], row["type"], row["title"], row["memo"], row["status"], row["progress"], row["priority"], row["created_at"], row["updated_at"], row["author_id"]])
    return send_file(io.BytesIO(("\ufeff" + output.getvalue()).encode("utf-8")), mimetype="text/csv", as_attachment=True, download_name="park-reports.csv")


@app.get("/api/admin/database/backup")
def database_backup():
    if session.get("role") != "municipal":
        return jsonify(error="市役所・運営アカウントが必要です。"), 401
    temp_path = DATA_DIR / f"backup-{uuid.uuid4().hex}.sqlite"
    source = connect_db()
    destination = sqlite3.connect(temp_path)
    try:
        source.backup(destination)
    finally:
        destination.close()
        source.close()
    try:
        backup_bytes = temp_path.read_bytes()
    finally:
        temp_path.unlink(missing_ok=True)
    return send_file(io.BytesIO(backup_bytes), mimetype="application/vnd.sqlite3", as_attachment=True,
                     download_name=f"park-app-backup-{datetime.now().strftime('%Y%m%d-%H%M%S')}.sqlite")


@app.get("/api/reports")
def reports():
    park_id = request.args.get("parkId", "serigaya")
    if not get_db().execute("SELECT 1 FROM parks WHERE id = ?", (park_id,)).fetchone():
        return jsonify(error="公園が見つかりません。"), 404
    if admin_required():
        if session.get("role") == "police":
            rows = get_db().execute("SELECT * FROM reports WHERE park_id = ? AND type = 'suspicious' ORDER BY created_at DESC", (park_id,)).fetchall()
            return jsonify(reports=[report_json(row) for row in rows], role="police")
        rows = get_db().execute(
            "SELECT * FROM reports WHERE park_id = ? ORDER BY CASE status WHEN 'pending' THEN 0 ELSE 1 END, created_at DESC", (park_id,)
        ).fetchall()
    else:
        rows = get_db().execute(
            "SELECT * FROM reports WHERE park_id = ? AND status = 'published' ORDER BY created_at DESC", (park_id,)
        ).fetchall()
    return jsonify(reports=[report_json(row) for row in rows], role="municipal" if admin_required() else "public")


@app.post("/api/reports")
def create_report():
    body = request.get_json(silent=True) or {}
    lat, lng = body.get("lat"), body.get("lng")
    danger_type, title = body.get("type"), body.get("title")
    memo, author_id = body.get("memo", ""), body.get("authorId", "")
    park_id = body.get("parkId", "serigaya")
    if (isinstance(lat, bool) or not isinstance(lat, (int, float)) or not -90 <= lat <= 90
            or isinstance(lng, bool) or not isinstance(lng, (int, float)) or not -180 <= lng <= 180
            or danger_type not in DANGER_TYPES or not isinstance(title, str) or not title.strip()
            or len(title) > 60 or not isinstance(memo, str) or len(memo) > 400
            or not isinstance(author_id, str) or not re.fullmatch(r"[\w-]{20,80}", author_id)):
        return jsonify(error="入力内容を確認してください。"), 400
    if not isinstance(park_id, str) or not get_db().execute("SELECT 1 FROM parks WHERE id = ?", (park_id,)).fetchone():
        return jsonify(error="投稿先の公園を選んでください。"), 400

    now = utc_now()
    report_id = str(uuid.uuid4())
    if session.get("user_id"):
        author_id = session["user_id"]
    priority = {"hornet": "high", "suspicious": "high", "equipment": "medium", "other": "low"}[danger_type]
    with get_db() as db:
        db.execute(
            """INSERT INTO reports (id, lat, lng, type, title, memo, created_at, updated_at, status, author_id, priority, park_id)
               VALUES (?, ?, ?, ?, ?, ?, ?, ?, 'pending', ?, ?, ?)""",
            (report_id, lat, lng, danger_type, title.strip(), memo.strip(), now, now, author_id, priority, park_id),
        )
    return jsonify(report={
        "id": report_id, "lat": lat, "lng": lng, "type": danger_type,
        "title": title.strip(), "memo": memo.strip(), "createdAt": now,
        "updatedAt": now, "status": "pending", "authorId": author_id,
        "progress": "reported", "priority": priority,
        "parkId": park_id,
    }), 201


@app.patch("/api/reports/<report_id>")
def moderate_report(report_id: str):
    if not admin_required():
        return jsonify(error="管理者ログインが必要です。"), 401
    body = request.get_json(silent=True) or {}
    role = session.get("role")
    title, memo, status = body.get("title"), body.get("memo"), body.get("status")
    progress, priority = body.get("progress"), body.get("priority")
    if (not isinstance(title, str) or not title.strip() or len(title) > 60
            or not isinstance(memo, str) or len(memo) > 400
            or status not in ("published", "rejected")
            or progress not in ("reported", "planned", "in_progress", "resolved")
            or priority not in ("low", "medium", "high")):
        return jsonify(error="タイトル、メモ、公開状態を確認してください。"), 400

    db = get_db()
    row = db.execute("SELECT author_id, type, status, progress FROM reports WHERE id = ?", (report_id,)).fetchone()
    if row is None:
        return jsonify(error="投稿が見つかりません。"), 404
    if role == "police":
        return jsonify(error="警察アカウントは見回り結果のみ記録できます。"), 403
    now = utc_now()
    clean_title = title.strip()
    progress_labels = {"reported": "確認中", "planned": "改善予定", "in_progress": "対応中", "resolved": "改善済み"}
    changed = status != row["status"] or progress != row["progress"]
    message = (f"投稿「{clean_title}」は改善済みとして更新されました。" if progress == "resolved"
               else f"投稿「{clean_title}」の状況が「{progress_labels[progress]}」に更新されました。")
    if status == "rejected":
        message = f"投稿「{clean_title}」は確認の結果、公開されませんでした。内容を見直して再投稿できます。"
    with db:
        db.execute(
            "UPDATE reports SET title = ?, memo = ?, status = ?, progress = ?, priority = ?, updated_at = ? WHERE id = ?",
            (clean_title, memo.strip(), status, progress, priority, now, report_id),
        )
        if changed or status == "rejected":
            db.execute(
                "INSERT INTO notifications (report_id, author_id, message, created_at) VALUES (?, ?, ?, ?)",
                (report_id, row["author_id"], message, now),
            )
    return jsonify(ok=True)


@app.post("/api/admin/login")
def admin_login():
    body = request.get_json(silent=True) or {}
    role = body.get("role", "municipal")
    if role not in ("municipal", "police"):
        return jsonify(error="ログイン区分を選択してください。"), 400
    key = "POLICE_PASSWORD" if role == "police" else "ADMIN_PASSWORD"
    expected = os.environ.get(key, "")
    if len(expected) < 12:
        return jsonify(error=f".env.localに12文字以上の{key}を設定してください。"), 503
    supplied = body.get("password", "")
    if not isinstance(supplied, str) or not hmac.compare_digest(supplied, expected):
        return jsonify(error="パスワードが違います。"), 401
    session.clear()
    session.permanent = True
    session["role"] = role
    return jsonify(ok=True)


@app.delete("/api/admin/login")
def admin_logout():
    session.clear()
    return jsonify(ok=True)


@app.get("/api/notifications")
def notifications():
    author_id = request.args.get("authorId", "")
    if not re.fullmatch(r"[\w-]{20,80}", author_id):
        return jsonify(error="利用者IDが不正です。"), 400
    park_id = request.args.get("parkId", "")
    if park_id:
        rows = get_db().execute(
            "SELECT n.id, n.report_id, n.message, n.created_at, n.read_at FROM notifications n JOIN reports r ON r.id=n.report_id WHERE n.author_id = ? AND r.park_id = ? ORDER BY n.id DESC",
            (author_id, park_id),
        ).fetchall()
    else:
        rows = get_db().execute(
            "SELECT id, report_id, message, created_at, read_at FROM notifications WHERE author_id = ? ORDER BY id DESC",
            (author_id,),
        ).fetchall()
    return jsonify(notifications=[{
        "id": row["id"], "reportId": row["report_id"], "message": row["message"],
        "createdAt": row["created_at"], "readAt": row["read_at"],
    } for row in rows])


@app.patch("/api/notifications")
def mark_notifications_read():
    body = request.get_json(silent=True) or {}
    author_id = body.get("authorId", "")
    park_id = body.get("parkId")
    if not isinstance(author_id, str) or not re.fullmatch(r"[\w-]{20,80}", author_id):
        return jsonify(error="利用者IDが不正です。"), 400
    with get_db() as db:
        if isinstance(park_id, str):
            db.execute("UPDATE notifications SET read_at = ? WHERE author_id = ? AND read_at IS NULL AND report_id IN (SELECT id FROM reports WHERE park_id = ?)", (utc_now(), author_id, park_id))
        else:
            db.execute("UPDATE notifications SET read_at = ? WHERE author_id = ? AND read_at IS NULL", (utc_now(), author_id))
    return jsonify(ok=True)


@app.post("/api/reports/<report_id>/police-note")
def police_note(report_id: str):
    if session.get("role") != "police":
        return jsonify(error="警察アカウントでログインしてください。"), 401
    body = request.get_json(silent=True) or {}
    note = body.get("note", "")
    if not isinstance(note, str) or len(note.strip()) > 300:
        return jsonify(error="見回り結果は300文字以内で入力してください。"), 400
    db = get_db()
    report = db.execute("SELECT type, author_id, title FROM reports WHERE id = ?", (report_id,)).fetchone()
    if not report or report["type"] != "suspicious":
        return jsonify(error="不審者情報が見つかりません。"), 404
    now = utc_now()
    with db:
        db.execute("UPDATE reports SET police_note = ?, updated_at = ? WHERE id = ?", (note.strip(), now, report_id))
        if note.strip():
            db.execute("INSERT INTO notifications (report_id, author_id, message, created_at) VALUES (?, ?, ?, ?)",
                       (report_id, report["author_id"], f"不審者情報「{report['title']}」に見回り結果が追加されました。", now))
    return jsonify(ok=True)


@app.route("/api/feedback", methods=["GET", "POST"])
def feedback():
    db = get_db()
    if request.method == "GET":
        if session.get("role") != "municipal":
            return jsonify(error="市役所アカウントが必要です。"), 401
        park_id = request.args.get("parkId", "serigaya")
        rows = db.execute("SELECT f.id, f.report_id AS reportId, r.title, f.message, f.created_at AS createdAt FROM feedback f JOIN reports r ON r.id = f.report_id WHERE r.park_id = ? ORDER BY f.id DESC LIMIT 100", (park_id,)).fetchall()
        return jsonify(feedback=[dict(row) for row in rows])
    body = request.get_json(silent=True) or {}
    report_id, author_id, message = body.get("reportId"), body.get("authorId"), body.get("message")
    if (not isinstance(report_id, str) or not isinstance(author_id, str)
            or not re.fullmatch(r"[\w-]{20,80}", author_id)
            or not isinstance(message, str) or not message.strip() or len(message) > 300):
        return jsonify(error="フィードバックは300文字以内で入力してください。"), 400
    report = db.execute("SELECT status FROM reports WHERE id = ?", (report_id,)).fetchone()
    if not report or report["status"] != "published":
        return jsonify(error="公開中の投稿にだけ送信できます。"), 404
    with db:
        db.execute("INSERT INTO feedback (report_id, author_id, message, created_at) VALUES (?, ?, ?, ?)",
                   (report_id, author_id, message.strip(), utc_now()))
    return jsonify(ok=True), 201


@app.errorhandler(413)
def request_too_large(_error):
    return jsonify(error="送信データが大きすぎます。"), 413


init_db()

if __name__ == "__main__":
    app.run(host="127.0.0.1", port=int(os.environ.get("PORT", "5000")), debug=False)

