import hashlib
import hmac
import secrets
import store


def find_public(user_id):
    return store.get_user_by_id(user_id)


def create_account(name, email, password):
    salt = secrets.token_bytes(16)
    password_hash = hashlib.scrypt(
        password.encode(),
        salt=salt,
        n=16384,
        r=8,
        p=1,
        dklen=32,
    )
    return store.create_user(name, email, password_hash.hex(), salt.hex())


def verify_credentials(email, password):
    user = store.get_user_by_email(email)
    if user is None:
        return None

    salt = bytes.fromhex(user["salt"])
    expected = bytes.fromhex(user["passwordHash"])
    actual = hashlib.scrypt(
        password.encode(),
        salt=salt,
        n=16384,
        r=8,
        p=1,
        dklen=32,
    )

    if not hmac.compare_digest(actual, expected):
        return None

    return {key: user[key] for key in ("id", "name", "email")}


def seed_demo_accounts():
    demo_accounts = (
        ("Alice", "alice@class.test", "Classroom!2026"),
        ("Bob", "bob@class.test", "Classroom!2026"),
    )
    for name, email, password in demo_accounts:
        if store.get_user_by_email(email) is None:
            create_account(name, email, password)


seed_demo_accounts()
