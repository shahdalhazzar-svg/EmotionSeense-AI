from fastapi import Depends, HTTPException
from fastapi.security import HTTPBearer, HTTPAuthorizationCredentials
from sqlalchemy.orm import Session
from backend.app.database.session import get_db
from backend.app.models.entities import User
from backend.app.core.config import settings
from backend.app.core.security import decode_access_token
bearer=HTTPBearer(auto_error=False)
ALLOWED_ROLES=frozenset({'admin','analyst'})
def current_user(credentials:HTTPAuthorizationCredentials|None=Depends(bearer), db:Session=Depends(get_db)):
    if not credentials: raise HTTPException(401,'Authentication required')
    data=decode_access_token(credentials.credentials,settings.secret_key)
    try: user_id=int(data.get('sub',''))
    except (TypeError,ValueError): raise HTTPException(401,'Invalid access token')
    user=db.get(User,user_id)
    if not user or not user.is_active or user.role not in ALLOWED_ROLES: raise HTTPException(401,'Account is unavailable')
    return user
def admin_user(user:User=Depends(current_user)):
    if user.role!='admin': raise HTTPException(403,'Administrator privileges required')
    return user
