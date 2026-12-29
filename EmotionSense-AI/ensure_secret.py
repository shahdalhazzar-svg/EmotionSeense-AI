from pathlib import Path
import secrets

ROOT = Path(__file__).resolve().parent
p = ROOT / '.env'
if p.exists():
    content = p.read_text(encoding='utf-8')
    placeholder = 'replace-with-a-random-secret-of-at-least-32-characters'
    if placeholder in content:
        p.write_text(content.replace(placeholder, secrets.token_urlsafe(48)), encoding='utf-8')
