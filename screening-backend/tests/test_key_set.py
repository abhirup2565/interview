"""The cache of Recruitment's public keys (RemoteKeySet): when it fetches, and what it does when
Recruitment can't be reached."""

import asyncio

from cryptography.hazmat.primitives.asymmetric import rsa

from app.core import security
from tests.tokens import jwks_for, recruitment_token


class FakeJwks:
    """Recruitment's JWKS endpoint: counts fetches, can change key or go down."""

    def __init__(self, key, kid):
        self.document = jwks_for(key, kid)
        self.calls = 0
        self.down = False

    def __call__(self):
        self.calls += 1
        if self.down:
            raise OSError("connection refused")
        return self.document


class Clock:
    def __init__(self):
        self.now = 1000.0

    def __call__(self):
        return self.now


def make(key, kid):
    jwks, clock = FakeJwks(key, kid), Clock()
    key_set = security.RemoteKeySet("test://jwks", max_age=300, min_refresh_interval=30, fetch=jwks, clock=clock)
    return key_set, jwks, clock


def check(key_set, token):
    previous = security._key_set
    security.set_key_set(key_set)
    try:
        return asyncio.run(security.decode_access_token(token))
    finally:
        security.set_key_set(previous)


def test_keys_are_fetched_once_and_then_cached():
    key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    key_set, jwks, clock = make(key, "k1")
    for _ in range(3):
        assert check(key_set, recruitment_token(key=key, kid="k1"))["sub"] == "EMP002"
    assert jwks.calls == 1

    clock.now += 301  # older than max_age: fetched again on the next token
    assert check(key_set, recruitment_token(key=key, kid="k1")) is not None
    assert jwks.calls == 2


def test_unknown_kids_fetch_again_but_at_most_every_30_seconds():
    key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    key_set, jwks, clock = make(key, "k1")
    check(key_set, recruitment_token(key=key, kid="k1"))

    clock.now += 31
    for _ in range(20):  # made-up kids: one fetch, not twenty
        assert check(key_set, recruitment_token(key=key, kid="made-up")) is None
    assert jwks.calls == 2


def test_a_new_recruitment_key_is_picked_up_from_its_kid():
    old, new = (rsa.generate_private_key(public_exponent=65537, key_size=2048) for _ in range(2))
    key_set, jwks, clock = make(old, "old")
    check(key_set, recruitment_token(key=old, kid="old"))

    jwks.document = {"keys": jwks_for(old, "old")["keys"] + jwks_for(new, "new")["keys"]}  # Recruitment rotates
    clock.now += 31
    assert check(key_set, recruitment_token(key=new, kid="new"))["sub"] == "EMP002"
    assert check(key_set, recruitment_token(key=old, kid="old")) is not None  # old tokens still valid


def test_the_cached_keys_stay_in_use_while_recruitment_is_down():
    key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    key_set, jwks, clock = make(key, "k1")
    check(key_set, recruitment_token(key=key, kid="k1"))

    jwks.down = True
    clock.now += 301
    assert check(key_set, recruitment_token(key=key, kid="k1")) is not None
    assert jwks.calls == 2


def test_no_keys_at_all_means_no_entry():
    key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    key_set, jwks, _ = make(key, "k1")
    jwks.down = True
    assert check(key_set, recruitment_token(key=key, kid="k1")) is None
