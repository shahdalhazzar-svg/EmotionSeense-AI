"""Promote an existing local EmotionSense account to administrator."""
import argparse
from sqlalchemy import func
from backend.app.database.session import SessionLocal
from backend.app.models.entities import User

def main():
    parser=argparse.ArgumentParser();parser.add_argument('email');args=parser.parse_args()
    db=SessionLocal()
    try:
        user=db.query(User).filter(func.lower(User.email)==args.email.lower()).first()
        if not user: raise SystemExit('No account with that email exists. Register it first.')
        user.role='admin';db.commit();print(f'{user.email} is now an administrator.')
    finally:db.close()
if __name__=='__main__':main()
