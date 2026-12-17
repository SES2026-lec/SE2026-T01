import csv
import os
from datetime import datetime, timedelta, timezone
from functools import wraps
from pathlib import Path
from typing import Callable, ParamSpec, TypeVar
from uuid import uuid4
from zoneinfo import ZoneInfo

from flask import (
    Flask,
    Response,
    flash,
    redirect,
    render_template,
    request,
    session,
    url_for,
)
from werkzeug.utils import secure_filename
from werkzeug.security import check_password_hash, generate_password_hash


USER_FIELDS = ["email", "password_hash", "created_at"]
REPORT_FIELDS = [
    "id",
    "user_email",
    "area",
    "lat",
    "lng",
    "description",
    "photo_filename",
    "status",
    "created_at",
]
P = ParamSpec("P")
STATUS_LABELS = {
    "danger": "危険箇所",
    "pending": "運営の確認待ち",
    "resolved": "改善済み",
}
PARK_AREAS = [
    "虹と水の広場",
    "冒険遊び場",
    "多目的広場",
    "園内通路",
    "その他",
]
ALLOWED_IMAGE_EXTENSIONS = {"png", "jpg", "jpeg", "gif", "webp"}
FILTER_STATUSES = {
    "all": None,
    "danger": "danger",
    "resolved": "resolved",
}
JAPAN_TIMEZONE = ZoneInfo("Asia/Tokyo")


def read_csv(path: str | Path) -> list[dict[str, str]]:
    with Path(path).open("r", encoding="utf-8", newline="") as csv_file:
        return list(csv.DictReader(csv_file))


def append_csv(
    path: str | Path, fieldnames: list[str], row: dict[str, str]
) -> None:
    with Path(path).open("a", encoding="utf-8", newline="") as csv_file:
        writer = csv.DictWriter(csv_file, fieldnames=fieldnames)
        writer.writerow(row)


def read_users(path: str | Path) -> list[dict[str, str]]:
    return read_csv(path)


def write_user(path: str | Path, user: dict[str, str]) -> None:
    append_csv(path, USER_FIELDS, user)


def read_reports(path: str | Path) -> list[dict[str, str]]:
    return read_csv(path)


def write_report(path: str | Path, report: dict[str, str]) -> None:
    append_csv(path, REPORT_FIELDS, report)


def ensure_csv(path: str | Path, fieldnames: list[str]) -> None:
    csv_path = Path(path)
    csv_path.parent.mkdir(parents=True, exist_ok=True)
    if not csv_path.exists() or csv_path.stat().st_size == 0:
        with csv_path.open("w", encoding="utf-8", newline="") as csv_file:
            csv.writer(csv_file).writerow(fieldnames)


def parse_created_at(value: str) -> datetime:
    try:
        parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError:
        return datetime.min.replace(tzinfo=timezone.utc)
    if parsed.tzinfo is None:
        parsed = parsed.replace(tzinfo=timezone.utc)
    return parsed


def format_created_at(value: str) -> str:
    if not value:
        return "日時不明"
    parsed = parse_created_at(value)
    if parsed.year == datetime.min.year:
        return value
    return parsed.astimezone(JAPAN_TIMEZONE).strftime("%Y/%m/%d %H:%M")


def sample_reports() -> list[dict[str, str]]:
    now = datetime.now(timezone.utc)
    examples = [
        (
            "sample-danger",
            "虹と水の広場",
            "広場の通路に段差があります。足元にご注意ください。",
            "danger",
            35.54775,
            139.44875,
            timedelta(hours=2),
        ),
        (
            "sample-pending",
            "冒険遊び場",
            "遊具の近くに枝が落ちています。",
            "pending",
            35.54735,
            139.44915,
            timedelta(days=1),
        ),
        (
            "sample-resolved",
            "多目的広場",
            "園路のぬかるみが補修されました。",
            "resolved",
            35.54795,
            139.44835,
            timedelta(days=3),
        ),
    ]
    return [
        {
            "id": report_id,
            "user_email": "",
            "area": area,
            "lat": str(lat),
            "lng": str(lng),
            "description": description,
            "photo_filename": "",
            "status": status,
            "created_at": (now - age).isoformat(),
        }
        for report_id, area, description, status, lat, lng, age in examples
    ]


def create_app(test_config: dict | None = None) -> Flask:
    app = Flask(__name__)
    app.config.from_mapping(
        # Set SECRET_KEY in the environment outside local development.
        SECRET_KEY=os.environ.get("SECRET_KEY")
        or "development-only-change-before-deployment",
        DATA_FILE=Path(__file__).with_name("data.csv"),
        USERS_FILE=Path(__file__).with_name("users.csv"),
        UPLOAD_FOLDER=Path(__file__).parent / "static" / "uploads",
    )
    if test_config:
        app.config.update(test_config)

    ensure_csv(app.config["DATA_FILE"], REPORT_FIELDS)
    ensure_csv(app.config["USERS_FILE"], USER_FIELDS)
    Path(app.config["UPLOAD_FOLDER"]).mkdir(parents=True, exist_ok=True)

    def login_required(
        view: Callable[P, str | Response],
    ) -> Callable[P, str | Response]:
        @wraps(view)
        def wrapped_view(*args: P.args, **kwargs: P.kwargs) -> str | Response:
            if "user_email" not in session:
                return redirect(url_for("login"))
            return view(*args, **kwargs)

        return wrapped_view

    @app.route("/login", methods=["GET", "POST"])
    def login():
        if request.method == "POST":
            email = request.form.get("email", "").strip().lower()
            password = request.form.get("password", "")
            users = read_users(app.config["USERS_FILE"])
            user = next((item for item in users if item["email"] == email), None)

            if not email or not password or user is None:
                flash("メールアドレスまたはパスワードを確認してください。", "error")
            elif not check_password_hash(user["password_hash"], password):
                flash("メールアドレスまたはパスワードを確認してください。", "error")
            else:
                session.clear()
                session["user_email"] = user["email"]
                return redirect(url_for("index"))

        return render_template("login.html", mode="login")

    @app.route("/register", methods=["GET", "POST"])
    def register():
        if request.method == "POST":
            email = request.form.get("email", "").strip().lower()
            password = request.form.get("password", "")
            users = read_users(app.config["USERS_FILE"])

            if not email or not password.strip():
                flash("メールアドレスとパスワードを入力してください。", "error")
            elif any(user["email"].lower() == email for user in users):
                flash("このメールアドレスはすでに登録されています。", "error")
            else:
                write_user(
                    app.config["USERS_FILE"],
                    {
                        "email": email,
                        "password_hash": generate_password_hash(password),
                        "created_at": datetime.now(timezone.utc).isoformat(),
                    },
                )
                flash("新規登録が完了しました。ログインしてください。", "success")
                return redirect(url_for("login"))

        return render_template("login.html", mode="register")

    @app.get("/logout")
    def logout():
        session.clear()
        return redirect(url_for("login"))

    @app.get("/")
    @login_required
    def index():
        reports = read_reports(app.config["DATA_FILE"])
        using_sample_data = not reports
        if using_sample_data:
            reports = sample_reports()

        display_reports = []
        for row in reports:
            report = {field: row.get(field) or "" for field in REPORT_FIELDS}
            report["status_label"] = STATUS_LABELS.get(
                report["status"], "ステータス不明"
            )
            report["display_time"] = format_created_at(report["created_at"])
            display_reports.append(report)

        display_reports.sort(
            key=lambda report: parse_created_at(report["created_at"]), reverse=True
        )
        attention_reports = [
            report
            for report in display_reports
            if report["status"] in ("danger", "pending")
        ]
        latest_attention = (
            attention_reports[0] if attention_reports else None
        )

        filter_key = request.args.get("filter", "all")
        if filter_key not in FILTER_STATUSES:
            filter_key = "all"
        selected_status = FILTER_STATUSES[filter_key]
        filtered_reports = [
            report
            for report in display_reports
            if selected_status is None or report["status"] == selected_status
        ]

        map_reports = []
        for report in filtered_reports:
            try:
                lat = float(report["lat"])
                lng = float(report["lng"])
            except ValueError:
                continue
            if not (-90 <= lat <= 90 and -180 <= lng <= 180):
                continue
            map_reports.append(
                {
                    "area": report["area"],
                    "description": report["description"],
                    "status": report["status"],
                    "status_label": report["status_label"],
                    "lat": lat,
                    "lng": lng,
                }
            )

        return render_template(
            "index.html",
            reports=filtered_reports,
            map_reports=map_reports,
            filter_key=filter_key,
            attention_count=len(attention_reports),
            latest_attention=latest_attention,
            using_sample_data=using_sample_data,
        )

    @app.route("/post", methods=["GET", "POST"])
    @login_required
    def post():
        selected_area = ""
        description = ""
        selected_lat = ""
        selected_lng = ""

        if request.method == "POST":
            selected_area = request.form.get("area", "").strip()
            description = request.form.get("description", "").strip()
            selected_lat = request.form.get("lat", "").strip()
            selected_lng = request.form.get("lng", "").strip()
            photo = request.files.get("photo")
            photo_filename = ""
            error = None

            if selected_area not in PARK_AREAS:
                error = "園内エリアを選択してください。"
            elif not description:
                error = "危険な内容を入力してください。"
            elif bool(selected_lat) != bool(selected_lng):
                error = "地図上で位置を選択し直してください。"

            lat = ""
            lng = ""
            if error is None and selected_lat and selected_lng:
                try:
                    latitude = float(selected_lat)
                    longitude = float(selected_lng)
                except ValueError:
                    error = "地図上で位置を選択し直してください。"
                else:
                    if not (-90 <= latitude <= 90 and -180 <= longitude <= 180):
                        error = "地図上で位置を選択し直してください。"
                    else:
                        lat = str(latitude)
                        lng = str(longitude)

            if error is None and photo and photo.filename:
                original_filename = photo.filename
                extension = (
                    original_filename.rsplit(".", 1)[-1].lower()
                    if "." in original_filename
                    else ""
                )
                if extension not in ALLOWED_IMAGE_EXTENSIONS:
                    error = "画像は png, jpg, jpeg, gif, webp 形式のみ添付できます。"
                else:
                    unique_id = uuid4().hex
                    safe_name = secure_filename(original_filename)
                    if Path(safe_name).suffix.lower() != f".{extension}":
                        safe_name = f"upload.{extension}"
                    photo_filename = f"{unique_id}_{safe_name}"

            if error:
                flash(error, "error")
            else:
                if photo and photo.filename:
                    upload_folder = Path(app.config["UPLOAD_FOLDER"])
                    upload_folder.mkdir(parents=True, exist_ok=True)
                    photo.save(upload_folder / photo_filename)

                write_report(
                    app.config["DATA_FILE"],
                    {
                        "id": uuid4().hex,
                        "user_email": session["user_email"],
                        "area": selected_area,
                        "lat": lat,
                        "lng": lng,
                        "description": description,
                        "photo_filename": photo_filename,
                        "status": "pending",
                        "created_at": datetime.now(timezone.utc).isoformat(),
                    },
                )
                return redirect(url_for("index"))

        return render_template(
            "post.html",
            areas=PARK_AREAS,
            selected_area=selected_area,
            description=description,
            selected_lat=selected_lat,
            selected_lng=selected_lng,
        )

    return app


app = create_app()


if __name__ == "__main__":
    app.run(debug=True)
