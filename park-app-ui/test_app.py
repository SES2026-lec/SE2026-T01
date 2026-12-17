import csv
import io
import re
import tempfile
import unittest
from pathlib import Path

from app import REPORT_FIELDS, USER_FIELDS, create_app, write_report


APP_DIR = Path(__file__).parent


class ParkAppTestCase(unittest.TestCase):
    def setUp(self):
        self.temp_dir = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp_dir.cleanup)
        self.temp_path = Path(self.temp_dir.name)
        self.data_file = self.temp_path / "data.csv"
        self.users_file = self.temp_path / "users.csv"
        self.upload_folder = self.temp_path / "uploads"
        self.app = create_app(
            {
                "TESTING": True,
                "SECRET_KEY": "test-secret",
                "DATA_FILE": self.data_file,
                "USERS_FILE": self.users_file,
                "UPLOAD_FOLDER": self.upload_folder,
            }
        )
        self.client = self.app.test_client()

    def login_client(self, client=None, email="parent@example.com"):
        client = client or self.client
        with client.session_transaction() as session:
            session["user_email"] = email
        return client

    def read_rows(self, path):
        with path.open(encoding="utf-8", newline="") as csv_file:
            return list(csv.DictReader(csv_file))

    def make_report(
        self,
        report_id,
        status,
        *,
        area="園内通路",
        description="確認用の投稿",
        lat="35.5476",
        lng="139.4488",
    ):
        return {
            "id": report_id,
            "user_email": "parent@example.com",
            "area": area,
            "lat": lat,
            "lng": lng,
            "description": description,
            "photo_filename": "",
            "status": status,
            "created_at": "2026-12-17T01:00:00+00:00",
        }

    def test_mobile_pages_have_viewport_and_capped_layouts(self):
        index_html = (APP_DIR / "templates" / "index.html").read_text(
            encoding="utf-8"
        )
        post_html = (APP_DIR / "templates" / "post.html").read_text(
            encoding="utf-8"
        )
        stylesheet = (APP_DIR / "static" / "style.css").read_text(encoding="utf-8")

        self.assertIn('name="viewport"', index_html)
        self.assertIn('name="viewport"', post_html)
        self.assertIn(".home-shell {\n  width: min(100%, 520px);", stylesheet)
        self.assertIn(".post-shell {\n  width: min(100%, 520px);", stylesheet)
        self.assertIn("@media (max-width: 360px)", stylesheet)

    def test_protected_routes_redirect_and_logout_clears_session(self):
        for path in ("/", "/post"):
            response = self.client.get(path)
            self.assertEqual(response.status_code, 302)
            self.assertTrue(response.headers["Location"].endswith("/login"))

        logged_in = self.login_client()
        self.assertEqual(logged_in.get("/").status_code, 200)
        response = logged_in.get("/logout")
        self.assertEqual(response.status_code, 302)
        self.assertTrue(response.headers["Location"].endswith("/login"))
        self.assertEqual(logged_in.get("/post").status_code, 302)

    def test_registration_login_errors_and_duplicate_email(self):
        response = self.client.post(
            "/register", data={"email": " ", "password": "password"}
        )
        self.assertEqual(response.status_code, 200)
        self.assertIn("入力してください", response.get_data(as_text=True))
        self.assertEqual(self.read_rows(self.users_file), [])

        response = self.client.post(
            "/register", data={"email": "Parent@example.com", "password": "secret"}
        )
        self.assertEqual(response.status_code, 302)
        users = self.read_rows(self.users_file)
        self.assertEqual(len(users), 1)
        self.assertEqual(users[0]["email"], "parent@example.com")
        self.assertNotEqual(users[0]["password_hash"], "secret")

        response = self.client.post(
            "/register", data={"email": "PARENT@example.com", "password": "secret"}
        )
        self.assertEqual(response.status_code, 200)
        self.assertIn("すでに登録", response.get_data(as_text=True))
        self.assertEqual(len(self.read_rows(self.users_file)), 1)

        response = self.client.post(
            "/login", data={"email": "parent@example.com", "password": "wrong"}
        )
        self.assertEqual(response.status_code, 200)
        self.assertIn("確認してください", response.get_data(as_text=True))

        response = self.client.post(
            "/login", data={"email": "", "password": ""}
        )
        self.assertEqual(response.status_code, 200)
        self.assertIn("確認してください", response.get_data(as_text=True))

        response = self.client.post(
            "/login", data={"email": "parent@example.com", "password": "secret"}
        )
        self.assertEqual(response.status_code, 302)
        self.assertTrue(response.headers["Location"].endswith("/"))

    def test_missing_and_empty_csv_are_initialized_or_display_examples(self):
        missing_data = self.temp_path / "nested" / "missing-data.csv"
        missing_users = self.temp_path / "nested" / "missing-users.csv"
        create_app(
            {
                "TESTING": True,
                "SECRET_KEY": "test-secret",
                "DATA_FILE": missing_data,
                "USERS_FILE": missing_users,
                "UPLOAD_FOLDER": self.temp_path / "nested" / "uploads",
            }
        )
        with missing_data.open(encoding="utf-8", newline="") as csv_file:
            self.assertEqual(next(csv.reader(csv_file)), REPORT_FIELDS)
        with missing_users.open(encoding="utf-8", newline="") as csv_file:
            self.assertEqual(next(csv.reader(csv_file)), USER_FIELDS)

        self.data_file.write_text("", encoding="utf-8")
        response = self.login_client().get("/")
        html = response.get_data(as_text=True)
        self.assertEqual(response.status_code, 200)
        self.assertIn("表示例です。", html)
        self.assertEqual(html.count('class="report-card"'), 3)

    def test_filters_apply_to_list_and_map_and_missing_coordinates_are_ignored(self):
        write_report(
            self.data_file,
            self.make_report("danger-1", "danger", description="段差に注意"),
        )
        write_report(
            self.data_file,
            self.make_report(
                "pending-1", "pending", description="枝の確認待ち", lat="", lng=""
            ),
        )
        write_report(
            self.data_file,
            self.make_report("resolved-1", "resolved", description="補修済み"),
        )
        client = self.login_client()

        all_html = client.get("/?filter=all").get_data(as_text=True)
        self.assertEqual(all_html.count('class="report-card"'), 3)
        self.assertEqual(len(re.findall(r'"lat"\s*:', all_html)), 2)
        self.assertIn("運営の確認待ち", all_html)
        self.assertIn("改善済み", all_html)

        danger_html = client.get("/?filter=danger").get_data(as_text=True)
        self.assertEqual(danger_html.count('class="report-card"'), 1)
        self.assertEqual(len(re.findall(r'"lat"\s*:', danger_html)), 1)
        self.assertIn("段差に注意", danger_html)
        self.assertNotIn("補修済み", danger_html)

        resolved_html = client.get("/?filter=resolved").get_data(as_text=True)
        self.assertEqual(resolved_html.count('class="report-card"'), 1)
        self.assertEqual(len(re.findall(r'"lat"\s*:', resolved_html)), 1)
        self.assertIn("補修済み", resolved_html)
        self.assertNotIn("段差に注意", resolved_html)

    def test_map_markers_use_anchored_svg_pins_and_keep_status_popups(self):
        template = (APP_DIR / "templates" / "index.html").read_text(
            encoding="utf-8"
        )
        self.assertIn("L.divIcon({", template)
        self.assertIn("L.marker([report.lat, report.lng]", template)
        self.assertIn('width="28" height="36"', template)
        self.assertIn("iconSize: [28, 36]", template)
        self.assertIn("iconAnchor: [14, 35]", template)
        self.assertIn("popupAnchor: [0, -35]", template)
        self.assertIn('stroke="#fff"', template)
        self.assertIn('fill="#fff"', template)
        self.assertIn('danger: "#d94b43"', template)
        self.assertIn('pending: "#e49a28"', template)
        self.assertIn('resolved: "#328358"', template)
        self.assertIn("marker.bindPopup(popup)", template)
        self.assertNotIn("L.circleMarker", template)

    def test_post_form_includes_photo_preview_area_and_map_inputs(self):
        html = self.login_client().get("/post").get_data(as_text=True)
        self.assertEqual(html.count("<option value="), 6)
        self.assertIn('name="photo"', html)
        self.assertIn('accept="image/*"', html)
        self.assertIn('id="photo-preview"', html)
        self.assertIn('id="remove-photo"', html)
        self.assertIn("URL.createObjectURL(file)", html)
        self.assertIn("URL.revokeObjectURL(previewUrl)", html)
        self.assertIn('photoInput.value = "";', html)
        self.assertIn('photoPrompt.textContent = "写真を選択";', html)
        self.assertIn(r"/\.(png|jpe?g|gif|webp)$/i.test(file.name)", html)
        self.assertIn("photoRemoveButton.hidden = !isSupportedImage;", html)
        self.assertIn("photoRemoveButton.hidden = true;", html)
        self.assertIn("photoRemoveButton.addEventListener(\"click\", clearPhoto)", html)

        box_start = html.index('<div id="photo-upload-box"')
        picker_start = html.index('<label class="photo-picker"', box_start)
        picker_label_end = html.index("</label>", picker_start)
        preview_position = html.index('id="photo-preview"')
        button_position = html.index('id="remove-photo"')
        box_end = html.index("</div>", box_start)
        self.assertLess(box_start, picker_start)
        self.assertGreater(preview_position, picker_label_end)
        self.assertGreater(button_position, preview_position)
        self.assertLess(button_position, box_end)
        button_start = html.rfind("<button", 0, button_position)
        button_end = html.index(">", button_position)
        button_tag = html[button_start:button_end]
        self.assertIn('type="button"', button_tag)
        self.assertIn("hidden", button_tag)

        stylesheet = (APP_DIR / "static" / "style.css").read_text(encoding="utf-8")
        self.assertIn(".photo-remove-button[hidden] {\n  display: none;", stylesheet)
        self.assertIn("min-height: 46px;", stylesheet)
        self.assertIn("width: min(100%, 320px);", stylesheet)
        self.assertIn("box-sizing: border-box;", stylesheet)
        self.assertIn("overflow: hidden;", stylesheet)
        self.assertIn("border: 1px dashed #b9cbbd;", stylesheet)
        self.assertIn(".photo-upload-box.has-preview .photo-help", stylesheet)
        preview_style = stylesheet.split(".photo-preview {", 1)[1].split("}", 1)[0]
        for declaration in (
            "max-width: 100%;",
            "max-height: 280px;",
            "width: auto;",
            "height: auto;",
            "object-fit: contain;",
            "display: block;",
            "margin: 0 auto;",
        ):
            self.assertIn(declaration, preview_style)
        for field in ("area", "lat", "lng", "description"):
            self.assertIn(f'name="{field}"', html)

    def test_post_validation_rejects_empty_description_invalid_area_and_coordinates(self):
        client = self.login_client()
        invalid_posts = [
            (
                {"area": "園内通路", "description": "   "},
                "危険な内容を入力",
            ),
            (
                {"area": "園外", "description": "危険です"},
                "園内エリアを選択",
            ),
            (
                {
                    "area": "園内通路",
                    "description": "危険です",
                    "lat": "91",
                    "lng": "139",
                },
                "位置を選択し直してください",
            ),
            (
                {
                    "area": "園内通路",
                    "description": "危険です",
                    "lat": "35.5",
                },
                "位置を選択し直してください",
            ),
        ]
        for form_data, error_message in invalid_posts:
            with self.subTest(form_data=form_data):
                response = client.post("/post", data=form_data)
                self.assertEqual(response.status_code, 200)
                self.assertIn(error_message, response.get_data(as_text=True))
                self.assertEqual(self.read_rows(self.data_file), [])

    def test_rejects_unsupported_uploads_without_saving(self):
        client = self.login_client()
        for filename in ("note.txt", "payload.exe", "no-extension"):
            with self.subTest(filename=filename):
                response = client.post(
                    "/post",
                    data={
                        "area": "その他",
                        "description": "添付形式の確認",
                        "photo": (io.BytesIO(b"not an image"), filename),
                    },
                    content_type="multipart/form-data",
                )
                self.assertEqual(response.status_code, 200)
                self.assertIn("形式のみ添付", response.get_data(as_text=True))
                self.assertEqual(self.read_rows(self.data_file), [])
                self.assertEqual(list(self.upload_folder.iterdir()), [])

    def test_accepts_allowed_image_extensions_and_uses_unique_safe_names(self):
        client = self.login_client()
        filenames = ("one.png", "two.jpg", "three.jpeg", "four.gif", "five.WEBP")
        for filename in filenames:
            with self.subTest(filename=filename):
                response = client.post(
                    "/post",
                    data={
                        "area": "その他",
                        "description": "画像を保存",
                        "photo": (io.BytesIO(b"image bytes"), f"../../{filename}"),
                    },
                    content_type="multipart/form-data",
                )
                self.assertEqual(response.status_code, 302)

        reports = self.read_rows(self.data_file)
        self.assertEqual(len(reports), len(filenames))
        saved_names = [report["photo_filename"] for report in reports]
        self.assertEqual(len(set(saved_names)), len(filenames))
        for saved_name in saved_names:
            self.assertNotIn("/", saved_name)
            self.assertTrue((self.upload_folder / saved_name).is_file())
        self.assertTrue(saved_names[-1].lower().endswith(".webp"))

    def test_japanese_report_is_saved_pending_and_rendered_after_redirect(self):
        client = self.login_client()
        description = "遊具の近くに危険な段差があります。"
        response = client.post(
            "/post",
            data={
                "area": "冒険遊び場",
                "description": description,
                "lat": "35.5476",
                "lng": "139.4488",
            },
        )
        self.assertEqual(response.status_code, 302)
        self.assertEqual(response.headers["Location"], "/")

        saved = self.read_rows(self.data_file)
        self.assertEqual(len(saved), 1)
        self.assertEqual(saved[0]["description"], description)
        self.assertEqual(saved[0]["status"], "pending")
        self.assertEqual(saved[0]["user_email"], "parent@example.com")

        home = client.get("/")
        html = home.get_data(as_text=True)
        self.assertEqual(home.status_code, 200)
        self.assertIn(description, html)
        self.assertIn("運営の確認待ち", html)

    def test_posted_description_is_html_escaped(self):
        client = self.login_client()
        description = '<script>alert("x")</script>'
        client.post(
            "/post",
            data={"area": "その他", "description": description},
        )
        html = client.get("/").get_data(as_text=True)
        self.assertIn("&lt;script&gt;alert(&#34;x&#34;)&lt;/script&gt;", html)
        self.assertNotIn(description, html)


if __name__ == "__main__":
    unittest.main()
