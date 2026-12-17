from unittest.mock import patch, Mock

import pytest
import requests

from notify import notify

TO = ["parent1@example.com"]


def make_response(status):
    res = Mock()
    res.status_code = status
    return res


# ---- 送信の設定と送る中身 ----

@patch("notify.requests.post")
def test_success_sends_expected_request(mock_post):
    mock_post.return_value = make_response(200)
    assert notify("approved", "中央公園", "テスト", TO) is True
    kwargs = mock_post.call_args.kwargs
    assert kwargs["json"] == {"type": "approved", "park": "中央公園",
                              "message": "テスト", "emails": TO}
    # 大事な設定が外れていないこと
    assert kwargs["timeout"] == 3
    assert kwargs["allow_redirects"] is False


# ---- 応答のステータスコード ----

@pytest.mark.parametrize("status", [200, 201, 202, 204])
@patch("notify.requests.post")
def test_2xx_is_success(mock_post, status):
    mock_post.return_value = make_response(status)
    assert notify("approved", "中央公園", "テスト", TO) is True


@pytest.mark.parametrize("status", [301, 302, 307, 400, 401, 403, 404, 500, 503])
@patch("notify.requests.post")
def test_non_2xx_is_failure(mock_post, status):
    mock_post.return_value = make_response(status)
    assert notify("approved", "中央公園", "テスト", TO) is False


# ---- 通信のエラー ----

@pytest.mark.parametrize("error", [
    requests.Timeout("timeout"),
    requests.ConnectionError("down"),
    requests.RequestException("other"),
])
@patch("notify.requests.post")
def test_request_errors_are_failure(mock_post, error):
    mock_post.side_effect = error
    assert notify("new_danger", "東公園", "テスト", TO) is False


# ---- 入力のチェック（送らないこと） ----

@pytest.mark.parametrize("args", [
    ("test", "中央公園", "テスト", TO),             # 不明な種類
    ("approved", 123, "テスト", TO),               # park が文字列でない
    ("approved", "中央公園", None, TO),            # message が文字列でない
    ("approved", "中央公園", "テスト", "a@example.com"),  # emails がリストでない
    ("approved", "中央公園", "テスト", None),
])
@patch("notify.requests.post")
def test_invalid_input_is_not_sent(mock_post, args):
    assert notify(*args) is False
    mock_post.assert_not_called()


@pytest.mark.parametrize("emails", [
    [],
    [""],
    ["not-an-email"],
    ["a@example.com\n"],
    ["a@example.com\nBcc: x@example.com"],
    ["a @example.com"],
    [None, 123],
])
@patch("notify.requests.post")
def test_no_valid_email_is_not_sent(mock_post, emails):
    assert notify("approved", "中央公園", "テスト", emails) is False
    mock_post.assert_not_called()


# ---- 宛先の整理（不正な宛先の除外と重複の除去） ----

@pytest.mark.parametrize("emails, expected", [
    (["ok@example.com", "bad", 123], ["ok@example.com"]),
    (["a@example.com", "", "b@example.com", None], ["a@example.com", "b@example.com"]),
    (["a@example.com", "b@example.com", "a@example.com"], ["a@example.com", "b@example.com"]),
    (["a@example.com", "bad", "a@example.com"], ["a@example.com"]),
    (("a@example.com", "b@example.com"), ["a@example.com", "b@example.com"]),  # tupleも可
])
@patch("notify.requests.post")
def test_emails_are_cleaned(mock_post, emails, expected):
    mock_post.return_value = make_response(200)
    assert notify("approved", "中央公園", "テスト", emails) is True
    assert mock_post.call_args.kwargs["json"]["emails"] == expected



@patch("notify.requests.post")
def test_url_is_read_from_env_at_call_time(mock_post, monkeypatch):
    mock_post.return_value = make_response(200)
    monkeypatch.setenv("NODE_RED_URL", "http://example.test:1880/notify")
    assert notify("approved", "中央公園", "テスト", TO) is True
    assert mock_post.call_args.args[0] == "http://example.test:1880/notify"