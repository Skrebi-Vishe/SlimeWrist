# SPDX-License-Identifier: MIT
# Copyright (c) 2026 Skrebi (Skrebi-Vishe)
"""The author's release signature.

    python tools/sign_release.py keygen          — once: a secret key outside the repository,
                                                   the public one into slimewrist/assets
    python tools/sign_release.py sign ZIP        — writes ZIP.sig next to the archive
    python tools/sign_release.py check ZIP       — checks ZIP.sig against the public key

The secret key lives in «SlimeWrist-signing» next to the project folder (never in git), or
wherever the author keeps it: without it here, ``sign`` asks for the file.
Keep a copy of it somewhere safe: without it no new version can be installed by the
«Обновить» button of copies that already check signatures.
"""

import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

from slimewrist import ed25519  # noqa: E402

KEY_DIR = os.path.join(os.path.dirname(ROOT), "SlimeWrist-signing")
SECRET = os.path.join(KEY_DIR, "release_ed25519.key")
PUBLIC = os.path.join(ROOT, "slimewrist", "assets", "release_key.pub")


def keygen():
    if os.path.exists(SECRET):
        print(f"Ключ уже есть: {SECRET} — новый не создаю (иначе старые копии перестанут обновляться).")
        seed = bytes.fromhex(open(SECRET, encoding="ascii").read().strip())
    else:
        os.makedirs(KEY_DIR, exist_ok=True)
        seed = ed25519.new_seed()
        with open(SECRET, "w", encoding="ascii") as f:
            f.write(seed.hex() + "\n")
        print(f"Секретный ключ создан: {SECRET}")
        print("СДЕЛАЙТЕ КОПИЮ этого файла (флешка или облако) и никому его не давайте.")
    with open(PUBLIC, "w", encoding="ascii") as f:
        f.write(ed25519.public_key(seed).hex() + "\n")
    print(f"Открытый ключ записан в приложение: {PUBLIC}")


def _secret_path():
    """The secret key: next to the project, or wherever the author keeps it (asked once per run)."""
    if os.path.exists(SECRET):
        return SECRET
    print(f"Секретный ключ не найден в {KEY_DIR}.")
    print("Вставьте флешку или откройте место, где хранится копия, и перетащите сюда файл")
    print("release_ed25519.key (или впишите путь к нему), затем нажмите Enter:")
    path = input("> ").strip().strip('"')
    if not os.path.isfile(path):
        sys.exit("Файл ключа не найден — архив не подписан.")
    return path


def sign(path):
    seed = bytes.fromhex(open(_secret_path(), encoding="ascii").read().strip())
    if ed25519.public_key(seed) != bytes.fromhex(open(PUBLIC, encoding="ascii").read().strip()):
        sys.exit("Это не тот ключ: он не совпадает с открытым ключом в приложении.")
    sig = ed25519.sign(seed, ed25519.file_message(path))
    with open(path + ".sig", "w", encoding="ascii") as f:
        f.write(sig.hex() + "\n")
    print(f"Подпись: {path}.sig")
    check(path)


def check(path):
    pub = bytes.fromhex(open(PUBLIC, encoding="ascii").read().strip())
    sig = bytes.fromhex(open(path + ".sig", encoding="ascii").read().strip())
    ok = ed25519.verify(pub, ed25519.file_message(path), sig)
    print("Подпись верна." if ok else "ПОДПИСЬ НЕ СОВПАДАЕТ!")
    if not ok:
        sys.exit(1)


if __name__ == "__main__":
    cmd = sys.argv[1] if len(sys.argv) > 1 else ""
    if cmd == "keygen":
        keygen()
    elif cmd in ("sign", "check") and len(sys.argv) > 2:
        (sign if cmd == "sign" else check)(sys.argv[2])
    else:
        sys.exit(__doc__)
