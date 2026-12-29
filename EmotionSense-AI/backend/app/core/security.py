import base64, hashlib, hmac, json, secrets, time
from datetime import datetime, timedelta, timezone
from fastapi import HTTPException, status

_ITERATIONS = 310_000
def hash_password(password: str) -> str:
    salt = secrets.token_bytes(16)
    digest = hashlib.pbkdf2_hmac('sha256', password.encode(), salt, _ITERATIONS)
    return f"pbkdf2_sha256${_ITERATIONS}${base64.urlsafe_b64encode(salt).decode()}${base64.urlsafe_b64encode(digest).decode()}"
def verify_password(password: str, encoded: str) -> bool:
    try:
        scheme, rounds, salt, digest = encoded.split('$')
        if scheme != 'pbkdf2_sha256': return False
        actual = hashlib.pbkdf2_hmac('sha256', password.encode(), base64.urlsafe_b64decode(salt), int(rounds))
        return hmac.compare_digest(base64.urlsafe_b64encode(actual).decode(), digest)
    except Exception: return False

def _b64(data: bytes) -> str: return base64.urlsafe_b64encode(data).rstrip(b'=').decode()
def create_access_token(subject: str, role: str, minutes: int = 720, secret: str = '') -> str:
    header = _b64(json.dumps({'alg':'HS256','typ':'JWT'}, separators=(',',':')).encode())
    payload = _b64(json.dumps({'sub':subject,'role':role,'exp':int(time.time()+minutes*60)}, separators=(',',':')).encode())
    body = f'{header}.{payload}'
    signature = _b64(hmac.new(secret.encode(), body.encode(), hashlib.sha256).digest())
    return f'{body}.{signature}'
def decode_access_token(token: str, secret: str) -> dict:
    try:
        header, payload, signature = token.split('.')
        body = f'{header}.{payload}'
        expected = _b64(hmac.new(secret.encode(), body.encode(), hashlib.sha256).digest())
        if not hmac.compare_digest(signature, expected): raise ValueError('signature')
        data = json.loads(base64.urlsafe_b64decode(payload + '=' * (-len(payload)%4)))
        if data.get('exp',0) < time.time(): raise ValueError('expired')
        return data
    except Exception:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail='Invalid or expired access token', headers={'WWW-Authenticate':'Bearer'})
