from sqlalchemy.orm import Session
from backend.app.models.entities import ActivityLog
def log(db:Session,user_id:int|None,action:str,detail:str=''):
    db.add(ActivityLog(user_id=user_id,action=action,detail=detail[:2000])); db.commit()
