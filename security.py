from pathlib import Path
import os

from cryptography.fernet import Fernet, InvalidToken

# Поддерживаем прежний вариант расположения ключа рядом с программой,
# чтобы не потерять доступ к уже зашифрованным данным.
APP_DIR = Path(__file__).resolve().parent
LEGACY_KEY_FILE = APP_DIR / "secret.key"
KEY_DIR = Path.home() / ".hr_agency"
KEY_FILE = KEY_DIR / "secret.key"


def _get_key_file():
    if LEGACY_KEY_FILE.exists():
        return LEGACY_KEY_FILE
    KEY_DIR.mkdir(parents=True, exist_ok=True)
    if not KEY_FILE.exists():
        KEY_FILE.write_bytes(Fernet.generate_key())
        try:
            os.chmod(KEY_FILE, 0o600)
        except OSError:
            pass
    return KEY_FILE


fernet = Fernet(_get_key_file().read_bytes())


def encrypt_data(value):
    if value is None or value == "":
        return value
    value = str(value)
    if value.startswith("enc:"):
        return value
    encrypted = fernet.encrypt(value.encode("utf-8")).decode("utf-8")
    return "enc:" + encrypted


def decrypt_data(value):
    if value is None or value == "":
        return value
    value = str(value)
    if not value.startswith("enc:"):
        return value
    try:
        return fernet.decrypt(value[4:].encode("utf-8")).decode("utf-8")
    except InvalidToken as error:
        raise ValueError(
            "Не удалось расшифровать данные. Проверьте, что используется исходный secret.key."
        ) from error
