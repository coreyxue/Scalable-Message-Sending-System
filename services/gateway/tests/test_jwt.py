"""
Pure unit tests for shared JWT logic — no external dependencies.
"""
import pytest
from jose import JWTError

from shared.jwt import sign_token, verify_token


def test_roundtrip():
    token = sign_token("user-123")
    assert verify_token(token) == "user-123"


def test_bad_token_raises():
    with pytest.raises(JWTError):
        verify_token("not.a.token")


def test_tampered_token_raises():
    token = sign_token("user-123")
    tampered = token[:-4] + "XXXX"
    with pytest.raises(JWTError):
        verify_token(tampered)


def test_token_is_three_part_jwt():
    token = sign_token("abc")
    assert token.count(".") == 2
