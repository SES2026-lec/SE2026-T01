from unittest.mock import patch, Mock

import requests

from notify import notify


def make_response(status):
    res = Mock()
    res.status_code = status
    return res


@patch("notify.requests.post")
def test_success_returns_true(mock_post):
    mock_post.return_value = make_response(200)
    assert notify("approved", "中央公園", "テスト", [1, 2]) is True
    sent = mock_post.call_args.kwargs["json"]
    assert sent == {"type": "approved", "park": "中央公園",
                    "message": "テスト", "user_ids": [1, 2]}


@patch("notify.requests.post")
def test_redirect_is_failure(mock_post):
    mock_post.return_value = make_response(302)
    assert notify("approved", "中央公園", "テスト") is False


@patch("notify.requests.post")
def test_server_error_is_failure(mock_post):
    mock_post.return_value = make_response(500)
    assert notify("improved", "中央公園", "テスト") is False


@patch("notify.requests.post")
def test_timeout_is_failure(mock_post):
    mock_post.side_effect = requests.Timeout("timeout")
    assert notify("new_danger", "東公園", "テスト") is False


@patch("notify.requests.post")
def test_connection_error_is_failure(mock_post):
    mock_post.side_effect = requests.ConnectionError("down")
    assert notify("rejected", "東公園", "テスト") is False


@patch("notify.requests.post")
def test_unknown_type_is_not_sent(mock_post):
    assert notify("test", "中央公園", "テスト") is False
    mock_post.assert_not_called()


@patch("notify.requests.post")
def test_invalid_values_are_not_sent(mock_post):
    assert notify("approved", 123, "テスト") is False
    assert notify("approved", "中央公園", None) is False
    assert notify("approved", "中央公園", "テスト", ["1"]) is False
    assert notify("approved", "中央公園", "テスト", {1, 2}) is False
    mock_post.assert_not_called()