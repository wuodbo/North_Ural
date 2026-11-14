import re
import secrets
import string

import bcrypt
import pyotp

import config

BCRYPT_ROUNDS = 12
ISSUER = config.APP_NAME


def hash_password(password: str, rounds: int = None) -> str:
    return bcrypt.hashpw(password.encode(), bcrypt.gensalt(rounds or BCRYPT_ROUNDS)).decode()


def verify_password(password: str, hashed: str) -> bool:
    try:
        return bcrypt.checkpw(password.encode(), hashed.encode())
    except ValueError:
        return False


def password_errors(password: str) -> list:
    errs = []
    if len(password) < config.MIN_PASSWORD_LEN:
        errs.append("pwd_len")
    if not re.search(r"[A-Za-zА-Яа-я]", password):
        errs.append("pwd_letter")
    if not re.search(r"\d", password):
        errs.append("pwd_digit")
    return errs


def random_password(length: int = 12) -> str:
    alphabet = string.ascii_letters + string.digits
    while True:
        p = "".join(secrets.choice(alphabet) for _ in range(length))
        if not password_errors(p):
            return p



def new_totp_secret() -> str:
    return pyotp.random_base32()


def totp_uri(login: str, secret: str) -> str:
    return pyotp.TOTP(secret).provisioning_uri(name=login, issuer_name=ISSUER)


def verify_totp(secret: str, code: str) -> bool:
    code = (code or "").strip().replace(" ", "")
    return code.isdigit() and len(code) == 6 and pyotp.TOTP(secret).verify(code, valid_window=1)


# резервные коды
def new_backup_codes(n: int = 10) -> list:
    alphabet = "ABCDEFGHJKLMNPQRSTUVWXYZ23456789"
    return ["".join(secrets.choice(alphabet) for _ in range(4)) + "-" + "".join(secrets.choice(alphabet) for _ in range(4))
            for _ in range(n)]


def normalize_code(code: str) -> str:
    return (code or "").strip().upper().replace(" ", "")
