import os
import requests

# Node-REDの受け口。環境に合わせて環境変数で変えられる
NODE_RED_URL = os.environ.get("NODE_RED_URL", "http://localhost:1880/notify")

VALID_TYPES = {"approved", "rejected", "improved", "new_danger"}


def notify(type_, park, message, user_ids=None):
    """Node-REDに通知を送る。成功したらTrue、失敗したらFalseを返す。"""
    # 1. 入力のチェック（JSONにできない値を送らない）
    if type_ not in VALID_TYPES:
        print(f"[notify] 不明な種類です: {type_}")
        return False
    if not isinstance(park, str) or not isinstance(message, str):
        print("[notify] park と message は文字列にしてください")
        return False
    if user_ids is None:
        user_ids = []
    if not isinstance(user_ids, (list, tuple)) or not all(
        isinstance(i, int) and not isinstance(i, bool) for i in user_ids
    ):
        print("[notify] user_ids は整数のリストにしてください")
        return False

    data = {
        "type": type_,
        "park": park,
        "message": message,
        "user_ids": list(user_ids),
    }

    # 2. 送信（3秒でタイムアウト、リダイレクトは追わない）
    try:
        res = requests.post(
            NODE_RED_URL, json=data, timeout=3, allow_redirects=False
        )
    except (requests.RequestException, TypeError, ValueError) as e:
        # 通知に失敗しても、アプリ本体の処理は止めない
        print(f"[notify] 送信に失敗しました: {e}")
        return False

    # 3. 2xx だけを成功とする
    if 200 <= res.status_code < 300:
        return True
    print(f"[notify] Node-REDがエラーを返しました: {res.status_code}")
    return False