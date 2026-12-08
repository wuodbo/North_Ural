import os

from cryptography.fernet import Fernet, InvalidToken

import config


def _fernet() -> Fernet:
    if not config.KEY_FILE.exists():
        config.KEY_FILE.write_bytes(Fernet.generate_key())
        try:
            os.chmod(config.KEY_FILE, 0o600)
        except OSError:
            pass
    return Fernet(config.KEY_FILE.read_bytes())


def encrypt(text: str) -> str:
    return _fernet().encrypt(text.encode()).decode()


def decrypt(token: str) -> str:
    try:
        return _fernet().decrypt(token.encode()).decode()
    except InvalidToken:
        raise ValueError("Не удалось расшифровать секрет (изменился secret.key?)")
