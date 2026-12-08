from pathlib import Path
import secrets
import os

HOME = Path.home() / '.lyricfloat'
PORT = 18765

def bridge_token():
    HOME.mkdir(mode=0o700, parents=True, exist_ok=True)
    p = HOME / 'bridge.key'
    try:
        fd = os.open(p, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600)
    except FileExistsError:
        pass
    else:
        with os.fdopen(fd, 'w') as f:
            f.write(secrets.token_hex(32))
    token = p.read_text().strip()
    if len(token) != 64 or any(c not in '0123456789abcdef' for c in token):
        raise RuntimeError('Invalid bridge.key; remove it and reinstall the extension.')
    return token
