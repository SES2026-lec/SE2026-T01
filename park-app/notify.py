import os
import re

import requests

# Node-REDの受け口の初期値。環境変数 NODE_RED_URL（.env.local など）で変えられる
DEFAULT_NODE_RED_URL = "http://localhost:1880/notify"

VALID_TYPES = {"approved", "rejected", "improved", "new_danger"}

# 簡易的なメールアドレスの形のチェック。
# 厳密な検証は登録時（ユーザー登録画面）で行う前提で、ここでは
# 空白・改行を含むもの（メールヘッダーへの宛先の紛れ込み）を確実にはじくことが目的。
EMAIL_PATTERN = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")


def notify(type_, park, message, emails):
    """Node-RED経由で、登録されたメールアドレスに通知を送る。

    - 形式の正しくない宛先は除外し、残りの有効な宛先には送る
      （1件の不正なアドレスのせいで、ほかの人に通知が届かなくならないようにするため）
    - 同じアドレスが複数あっても、送るのは1回だけ
    - 有効な宛先に送れたらTrue、送れなかった（または送る相手がいない）ときはFalse
    """
    # 1. 入力のチェック（JSONにできない値や、おかしな宛先を送らない）
    if type_ not in VALID_TYPES:
        print(f"[notify] 不明な種類です: {type_}")
        return False
    if not isinstance(park, str) or not isinstance(message, str):
        print("[notify] park と message は文字列にしてください")
        return False
    if not isinstance(emails, (list, tuple)):
        print("[notify] emails はリストにしてください")
        return False
    valid = [e for e in emails if isinstance(e, str) and EMAIL_PATTERN.fullmatch(e)]
    if len(valid) != len(emails):
        print(f"[notify] 形式の正しくないメールアドレスを{len(emails) - len(valid)}件除外しました")
    valid = list(dict.fromkeys(valid))  # 重複を除く（順番はそのまま）
    if not valid:
        print("[notify] 送り先のメールアドレスがありません")
        return False

    data = {
        "type": type_,
        "park": park,
        "message": message,
        "emails": valid,
    }

    # 2. 送信（3秒でタイムアウト、リダイレクトは追わない）
    try:
        # 送るたびに環境変数を読む（app.py が .env.local を読み込んだ後でも反映されるように）
        url = os.environ.get("NODE_RED_URL", DEFAULT_NODE_RED_URL)
        res = requests.post(url, json=data, timeout=3, allow_redirects=False)
    except (requests.RequestException, TypeError, ValueError) as e:
        # 通知に失敗しても、アプリ本体の処理は止めない
        print(f"[notify] 送信に失敗しました: {e}")
        return False

    # 3. 2xx だけを成功とする
    if 200 <= res.status_code < 300:
        return True
    print(f"[notify] Node-REDがエラーを返しました: {res.status_code}")
    return False