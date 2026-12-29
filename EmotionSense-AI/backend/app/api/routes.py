import csv, io, json, secrets
from pathlib import Path
from datetime import date, datetime, timedelta, timezone
from fastapi import APIRouter, Depends, HTTPException, UploadFile, File, Query, Form, BackgroundTasks
from fastapi.responses import Response, FileResponse, PlainTextResponse
from PIL import Image, UnidentifiedImageError
from sqlalchemy.orm import Session
from sqlalchemy import func, desc, cast, String, or_
from backend.app.database.session import get_db
from backend.app.models.entities import User, Analysis, BatchJob, Dataset, ModelVersion, TrainingRecord, ActivityLog, UserSetting
from backend.app.schemas.api import RegisterIn, LoginIn, TokenOut, UserOut, AnalyzeIn, BatchIn, ProfileUpdate, SettingsIn, UserAdminUpdate, PasswordChange, ModelRegister, AdminUserCreate, TrainingIn
from backend.app.core.config import settings, ROOT
from backend.app.core.security import hash_password,verify_password,create_access_token
from backend.app.auth.dependencies import current_user,admin_user
from backend.app.services.logging import log
from backend.app.reports.export import csv_bytes,pdf_bytes
from ai_engine.inference.predictor import predictor,ModelUnavailable
router=APIRouter()

AVATAR_DIR=(ROOT/'uploads'/'avatars').resolve()
AVATAR_MAX_BYTES=2*1024*1024
AVATAR_ALLOWED_TYPES={'image/png':'PNG','image/jpeg':'JPEG','image/webp':'WEBP'}
EMOTIONS=['Joy','Sadness','Anger','Fear','Surprise','Neutral']

def _user_out(user:User)->UserOut:
    out=UserOut.model_validate(user)
    if user.avatar_path:
        out.has_avatar=True
        out.avatar_url='/api/v1/profile/avatar'
    return out

def _user_admin_out(user:User)->dict:
    return {'id':user.id,'name':user.name,'email':user.email,'username':user.username,
            'phone_number':user.phone_number,'role':user.role,'is_active':user.is_active,
            'has_avatar':bool(user.avatar_path),'created_at':user.created_at}

def _dataset_out(dataset:Dataset)->dict:
    return {'id':dataset.id,'name':dataset.name,'path':dataset.path,'source':dataset.source,
            'language':dataset.language,'rows':dataset.rows,'status':dataset.status,
            'license':dataset.license,'diagnostics':dataset.diagnostics,'created_at':dataset.created_at}

def _check_username(db:Session,username:str|None,current_id:int|None=None):
    if not username: return None
    normalized=username.strip().lower()
    query=db.query(User).filter(func.lower(User.username)==normalized)
    if current_id is not None: query=query.filter(User.id!=current_id)
    if query.first(): raise HTTPException(409,'Username is already taken')
    return normalized

def _remove_avatar_file(rel_path:str|None):
    if not rel_path: return
    path=(ROOT/rel_path).resolve()
    # Only ever delete our own generated avatar files inside AVATAR_DIR.
    if path.parent==AVATAR_DIR and path.is_file(): path.unlink()

def _validate_avatar_bytes(raw:bytes,declared_type:str)->bytes:
    expected=AVATAR_ALLOWED_TYPES.get((declared_type or '').split(';')[0].strip().lower())
    if expected is None: raise HTTPException(415,'Only PNG, JPEG, and WebP images are supported')
    if not raw: raise HTTPException(422,'Uploaded image is empty')
    if len(raw)>AVATAR_MAX_BYTES: raise HTTPException(413,'Profile picture exceeds the 2 MB limit')
    try:
        with Image.open(io.BytesIO(raw)) as probe: probe.verify()
        with Image.open(io.BytesIO(raw)) as img:
            if img.format!=expected: raise HTTPException(422,'Image content does not match the declared file type')
            if img.width>4096 or img.height>4096: raise HTTPException(422,'Image dimensions must not exceed 4096x4096')
            img.load()
            # Re-encode to strip EXIF/metadata and any hidden trailing payload.
            out=io.BytesIO()
            img.convert('RGBA' if expected in ('PNG','WEBP') else 'RGB').save(out,format='PNG',optimize=True)
            if out.tell()>AVATAR_MAX_BYTES: raise HTTPException(413,'Processed image exceeds the 2 MB limit')
            return out.getvalue()
    except HTTPException: raise
    except (UnidentifiedImageError, OSError, ValueError, Image.DecompressionBombError):
        raise HTTPException(422,'Uploaded file is not a valid PNG, JPEG, or WebP image')

def _report_query(db:Session,user_id:int,start:date|None,end:date|None):
    """Filter by calendar date on the stored UTC timestamp (works with naive & tz-aware rows)."""
    query=db.query(Analysis).filter(Analysis.user_id==user_id)
    stored_day=func.substr(cast(Analysis.created_at,String),1,10)
    if start: query=query.filter(stored_day>=start.isoformat())
    if end: query=query.filter(stored_day<=end.isoformat())
    return query

def _report_summary(rows:list[Analysis],start:date|None,end:date|None)->dict:
    counts={e:0 for e in EMOTIONS}
    langs={}
    for a in rows:
        counts[a.emotion]=counts.get(a.emotion,0)+1
        langs[a.language]=langs.get(a.language,0)+1
    return {
        'total':len(rows),
        'average_confidence':sum(a.confidence for a in rows)/len(rows) if rows else 0,
        'emotion_distribution':counts,
        'language_distribution':langs,
        'from':start.isoformat() if start else None,
        'to':end.isoformat() if end else None,
    }
@router.post('/auth/register',response_model=UserOut,status_code=201)
def register(data:RegisterIn,db:Session=Depends(get_db)):
    email=data.email.lower()
    if db.query(User).filter(func.lower(User.email)==email).first(): raise HTTPException(409,'Email already registered')
    username=_check_username(db,data.username)
    user=User(name=data.name.strip(),email=email,username=username,
              phone_number=data.phone_number.strip() if data.phone_number else None,
              password_hash=hash_password(data.password),role='analyst')
    db.add(user); db.commit(); db.refresh(user); log(db,user.id,'register'); return _user_out(user)
@router.post('/auth/login',response_model=TokenOut)
def login(data:LoginIn,db:Session=Depends(get_db)):
    user=db.query(User).filter(func.lower(User.email)==data.email.lower()).first()
    if not user or not verify_password(data.password,user.password_hash) or not user.is_active: raise HTTPException(401,'Incorrect email or password')
    token=create_access_token(str(user.id),user.role,settings.access_token_minutes,settings.secret_key); log(db,user.id,'login')
    return {'access_token':token,'user':_user_out(user)}
@router.get('/auth/me',response_model=UserOut)
def me(user:User=Depends(current_user)): return _user_out(user)
@router.get('/profile',response_model=UserOut)
def get_profile(user:User=Depends(current_user)): return _user_out(user)
@router.post('/profile/password')
def change_password(data:PasswordChange,db:Session=Depends(get_db),user:User=Depends(current_user)):
    if data.new_password!=data.confirm_password: raise HTTPException(400,'New password and confirmation do not match')
    if data.new_password==data.current_password: raise HTTPException(400,'New password must be different from your current password')
    if not verify_password(data.current_password,user.password_hash): raise HTTPException(400,'Current password is incorrect')
    user.password_hash=hash_password(data.new_password); db.commit(); log(db,user.id,'password_changed')
    return {'message':'Password updated. Active sessions remain valid until their token expires.'}
@router.patch('/profile',response_model=UserOut)
def update_profile(data:ProfileUpdate,db:Session=Depends(get_db),user:User=Depends(current_user)):
    fields=data.model_dump(exclude_unset=True)
    if 'username' in fields: fields['username']=_check_username(db,fields['username'],user.id)
    if 'phone_number' in fields: fields['phone_number']=fields['phone_number'].strip() if fields['phone_number'] else None
    if 'name' in fields: fields['name']=fields['name'].strip()
    for key,value in fields.items(): setattr(user,key,value)
    db.commit(); db.refresh(user); log(db,user.id,'profile_updated'); return _user_out(user)
@router.post('/profile/avatar',response_model=UserOut)
async def upload_avatar(file:UploadFile=File(...),db:Session=Depends(get_db),user:User=Depends(current_user)):
    raw=await file.read(AVATAR_MAX_BYTES+1)
    cleaned=_validate_avatar_bytes(raw,file.content_type)
    AVATAR_DIR.mkdir(parents=True,exist_ok=True)
    filename=f'user_{user.id}_{secrets.token_hex(8)}.png'
    path=AVATAR_DIR/filename
    path.write_bytes(cleaned)
    old_path=user.avatar_path
    user.avatar_path=f'uploads/avatars/{filename}'
    db.commit(); db.refresh(user); _remove_avatar_file(old_path)
    log(db,user.id,'avatar_uploaded',filename)
    return _user_out(user)
@router.get('/profile/avatar')
def get_avatar(user:User=Depends(current_user)):
    if not user.avatar_path: raise HTTPException(404,'No profile picture uploaded')
    path=(ROOT/user.avatar_path).resolve()
    if path.parent!=AVATAR_DIR or not path.is_file(): raise HTTPException(404,'Profile picture not found')
    return FileResponse(path,media_type='image/png',headers={'Cache-Control':'private, no-store','X-Content-Type-Options':'nosniff'})
@router.delete('/profile/avatar',response_model=UserOut)
def delete_avatar(db:Session=Depends(get_db),user:User=Depends(current_user)):
    old_path=user.avatar_path; user.avatar_path=None
    db.commit(); db.refresh(user); _remove_avatar_file(old_path)
    log(db,user.id,'avatar_deleted')
    return _user_out(user)
@router.post('/analysis')
def analyze(data:AnalyzeIn,db:Session=Depends(get_db),user:User=Depends(current_user)):
    try: result=predictor.predict(data.text)
    except ValueError as e: raise HTTPException(422,str(e))
    except ModelUnavailable as e: raise HTTPException(503,str(e))
    row=Analysis(user_id=user.id,text=data.text,language=result['language'],emotion=result['emotion'],confidence=result['confidence'],probabilities=result['probabilities'],model_version=result['model_version']); db.add(row); db.commit(); db.refresh(row); log(db,user.id,'analysis',f'analysis_id={row.id}')
    return {'id':row.id,**result,'created_at':row.created_at}
@router.post('/analysis/batch')
def batch(data:BatchIn,db:Session=Depends(get_db),user:User=Depends(current_user)):
    job=BatchJob(user_id=user.id,filename='api-batch',total=len(data.texts)); db.add(job); db.commit(); db.refresh(job); results=[]
    for text in data.texts:
        try:
            result=predictor.predict(text); row=Analysis(user_id=user.id,text=text,language=result['language'],emotion=result['emotion'],confidence=result['confidence'],probabilities=result['probabilities'],model_version=result['model_version'],batch_id=job.id); db.add(row); results.append({'success':True,'text':text,**result})
        except (ValueError,ModelUnavailable) as e: results.append({'success':False,'text':text,'error':str(e)})
    job.succeeded=sum(x['success'] for x in results); db.commit(); log(db,user.id,'batch_analysis',f'batch_id={job.id}')
    return {'batch_id':job.id,'total':len(results),'succeeded':job.succeeded,'results':results}
@router.post('/analysis/upload')
async def upload_batch(file:UploadFile=File(...),text_column:str|None=Form(default=None),db:Session=Depends(get_db),user:User=Depends(current_user)):
    if not file.filename or file.filename.rsplit('.',1)[-1].lower() not in ('csv','txt'): raise HTTPException(415,'Only CSV and TXT files are supported')
    raw=await file.read(settings.max_upload_mb*1024*1024+1)
    if len(raw)>settings.max_upload_mb*1024*1024: raise HTTPException(413,'File exceeds upload size limit')
    try: content=raw.decode('utf-8-sig')
    except UnicodeDecodeError: raise HTTPException(422,'File must be UTF-8 encoded')
    if file.filename.lower().endswith('.txt'): texts=[x.strip() for x in content.splitlines() if x.strip()]
    else:
        try: rows=list(csv.DictReader(io.StringIO(content)))
        except csv.Error: raise HTTPException(422,'Invalid CSV file')
        if not rows: raise HTTPException(422,'CSV contains no data rows')
        keys=rows[0].keys(); col=next((k for k in keys if k.lower().strip()==text_column.lower().strip()),None) if text_column else next((k for k in keys if k.lower().strip() in ('text','content','sentence','comment','post','review','النص','المحتوى')),None)
        if col is None: raise HTTPException(422,'CSV must contain a text/content column')
        texts=[str(r.get(col,'')).strip() for r in rows if str(r.get(col,'')).strip()]
    if not texts: raise HTTPException(422,'No non-empty texts found')
    if len(texts)>500: raise HTTPException(413,'Maximum 500 rows per batch')
    result=batch(BatchIn(texts=texts),db,user)
    job=db.get(BatchJob,result['batch_id'])
    if job: job.filename=file.filename; db.commit()
    return result
@router.get('/history')
def history(page:int=Query(1,ge=1),limit:int=Query(20,ge=1,le=100),emotion:str|None=None,q:str|None=None,sort:str=Query('newest',pattern='^(newest|oldest|confidence)$'),db:Session=Depends(get_db),user:User=Depends(current_user)):
    query=db.query(Analysis).filter(Analysis.user_id==user.id)
    if emotion: query=query.filter(Analysis.emotion==emotion)
    if q: query=query.filter(Analysis.text.contains(q))
    total=query.count(); order=desc(Analysis.confidence) if sort=='confidence' else (Analysis.created_at.asc() if sort=='oldest' else desc(Analysis.created_at)); rows=query.order_by(order).offset((page-1)*limit).limit(limit).all()
    return {'items':[{'id':a.id,'text':a.text,'emotion':a.emotion,'confidence':a.confidence,'language':a.language,'created_at':a.created_at,'probabilities':a.probabilities} for a in rows],'total':total,'page':page,'pages':(total+limit-1)//limit}
@router.get('/analytics')
def analytics(days:int=Query(30,ge=1,le=3650),db:Session=Depends(get_db),user:User=Depends(current_user)):
    since=datetime.now(timezone.utc)-timedelta(days=days); rows=db.query(Analysis).filter(Analysis.user_id==user.id,Analysis.created_at>=since).all()
    counts={e:0 for e in ['Joy','Sadness','Anger','Fear','Surprise','Neutral']}
    langs={}
    for a in rows: counts[a.emotion]=counts.get(a.emotion,0)+1; langs[a.language]=langs.get(a.language,0)+1
    trend={}
    for row in rows:
        key=row.created_at.date().isoformat() if row.created_at else 'unknown'
        trend[key]=trend.get(key,0)+1
    return {'total':len(rows),'average_confidence':sum(a.confidence for a in rows)/len(rows) if rows else 0,'emotion_distribution':counts,'language_distribution':langs,'daily_trend':dict(sorted(trend.items())),'most_frequent_emotion':max(counts,key=counts.get) if rows else None,'period_days':days}
@router.get('/dashboard')
def dashboard(db:Session=Depends(get_db),user:User=Depends(current_user)):
    total=db.query(Analysis).filter_by(user_id=user.id).count(); recent=db.query(Analysis).filter_by(user_id=user.id).order_by(desc(Analysis.created_at)).limit(5).all(); agg=db.query(func.avg(Analysis.confidence)).filter_by(user_id=user.id).scalar()
    counts=dict(db.query(Analysis.emotion,func.count(Analysis.id)).filter_by(user_id=user.id).group_by(Analysis.emotion).all())
    return {'total_analyses':total,'total_posts':total,'average_confidence':float(agg or 0),'emotion_distribution':counts,'recent_analyses':[{'id':a.id,'text':a.text[:120],'emotion':a.emotion,'confidence':a.confidence,'created_at':a.created_at} for a in recent]}
@router.get('/reports/summary')
def report_summary(start:date|None=None,end:date|None=None,db:Session=Depends(get_db),user:User=Depends(current_user)):
    if start and end and start>end: raise HTTPException(422,'Start date must not be after end date')
    rows=_report_query(db,user.id,start,end).all()
    return _report_summary(rows,start,end)
@router.get('/reports/export')
def export_report(format:str='csv',start:date|None=None,end:date|None=None,db:Session=Depends(get_db),user:User=Depends(current_user)):
    if start and end and start>end: raise HTTPException(422,'Start date must not be after end date')
    rows=_report_query(db,user.id,start,end).order_by(Analysis.created_at.desc()).all()
    summary=_report_summary(rows,start,end)
    if format=='csv':return Response(csv_bytes(rows),media_type='text/csv; charset=utf-8',headers={'Content-Disposition':'attachment; filename="emotionsense-report.csv"'})
    if format=='pdf':return Response(pdf_bytes(rows,summary),media_type='application/pdf',headers={'Content-Disposition':'attachment; filename="emotionsense-report.pdf"'})
    raise HTTPException(422,'format must be csv or pdf')
@router.get('/settings')
def get_settings(db:Session=Depends(get_db),user:User=Depends(current_user)):
    s=db.query(UserSetting).filter_by(user_id=user.id).first(); return {'language':s.language if s else 'en','theme':s.theme if s else 'light'}
@router.put('/settings')
def put_settings(data:SettingsIn,db:Session=Depends(get_db),user:User=Depends(current_user)):
    s=db.query(UserSetting).filter_by(user_id=user.id).first()
    if not s:s=UserSetting(user_id=user.id);db.add(s)
    s.language=data.language;s.theme=data.theme;db.commit();return {'language':s.language,'theme':s.theme}
@router.get('/admin/overview')
def admin_overview(db:Session=Depends(get_db),admin:User=Depends(admin_user)):
    """Real workspace-wide counters for the administrator dashboard panel."""
    week_ago=datetime.now(timezone.utc)-timedelta(days=7)
    jobs=db.query(TrainingRecord.status,func.count(TrainingRecord.id)).group_by(TrainingRecord.status).all()
    return {
        'users_total':db.query(func.count(User.id)).scalar() or 0,
        'users_active':db.query(func.count(User.id)).filter(User.is_active.is_(True)).scalar() or 0,
        'users_admins':db.query(func.count(User.id)).filter(User.role=='admin').scalar() or 0,
        'datasets_total':db.query(func.count(Dataset.id)).scalar() or 0,
        'datasets_valid':db.query(func.count(Dataset.id)).filter(Dataset.status=='valid').scalar() or 0,
        'datasets_needs_review':db.query(func.count(Dataset.id)).filter(Dataset.status!='valid').scalar() or 0,
        'training_total':db.query(func.count(TrainingRecord.id)).scalar() or 0,
        'training_by_status':dict(jobs),
        'activity_total':db.query(func.count(ActivityLog.id)).scalar() or 0,
        'activity_last_7_days':db.query(func.count(ActivityLog.id)).filter(ActivityLog.created_at>=week_ago).scalar() or 0,
        'recent_activity':[{'id':x.id,'user_id':x.user_id,'action':x.action,'detail':x.detail,'created_at':x.created_at}
                           for x in db.query(ActivityLog).order_by(desc(ActivityLog.created_at)).limit(5).all()],
    }

@router.get('/admin/users')
def users(db:Session=Depends(get_db),admin:User=Depends(admin_user)):
    return [_user_admin_out(u) for u in db.query(User).order_by(User.id).all()]
@router.post('/admin/users',status_code=201)
def create_admin_user(data:AdminUserCreate,db:Session=Depends(get_db),admin:User=Depends(admin_user)):
    email=data.email.lower()
    if db.query(User).filter(func.lower(User.email)==email).first(): raise HTTPException(409,'Email already registered')
    username=_check_username(db,data.username)
    user=User(name=data.name.strip(),email=email,username=username,
              phone_number=data.phone_number.strip() if data.phone_number else None,
              password_hash=hash_password(data.password),role=data.role)
    db.add(user);db.commit();db.refresh(user);log(db,admin.id,'user_created',f'user_id={user.id}');return _user_admin_out(user)

@router.delete('/admin/users/{user_id}',status_code=204)
def delete_admin_user(user_id:int,db:Session=Depends(get_db),admin:User=Depends(admin_user)):
    user=db.get(User,user_id)
    if not user: raise HTTPException(404,'User not found')
    if user.id==admin.id: raise HTTPException(400,'You cannot delete your own account')
    db.delete(user);db.commit();log(db,admin.id,'user_deleted',f'user_id={user_id}')
    return Response(status_code=204)

@router.patch('/admin/users/{user_id}')
def edit_user(user_id:int,data:UserAdminUpdate,db:Session=Depends(get_db),admin:User=Depends(admin_user)):
    u=db.get(User,user_id)
    if not u:raise HTTPException(404,'User not found')
    if u.id==admin.id and data.is_active is False:raise HTTPException(400,'You cannot deactivate your own account')
    if u.id==admin.id and data.role not in (None,'admin'):raise HTTPException(400,'You cannot remove your own administrator role')
    fields=data.model_dump(exclude_unset=True)
    if 'name' in fields: fields['name']=fields['name'].strip()
    if 'username' in fields: fields['username']=_check_username(db,fields['username'],u.id)
    if 'phone_number' in fields: fields['phone_number']=fields['phone_number'].strip() if fields['phone_number'] else None
    for k,v in fields.items():setattr(u,k,v)
    db.commit();db.refresh(u);log(db,admin.id,'user_updated',f'user_id={u.id}');return _user_admin_out(u)
@router.get('/admin/datasets')
def datasets(db:Session=Depends(get_db),admin:User=Depends(admin_user)):
    return [_dataset_out(d) for d in db.query(Dataset).order_by(desc(Dataset.created_at)).all()]
@router.post('/admin/datasets',status_code=201)
async def add_dataset(file:UploadFile=File(...),license:str|None=Form(default=None),source:str|None=Form(default=None),
                      db:Session=Depends(get_db),admin:User=Depends(admin_user)):
    # Never trust client-supplied paths: keep only a sanitized display basename,
    # and always write to a generated filename inside ROOT/datasets.
    display_name=Path(file.filename or '').name.strip()[:255]
    if not display_name.lower().endswith('.csv'):raise HTTPException(415,'Dataset must be CSV')
    raw=await file.read(50*1024*1024+1)
    if len(raw)>50*1024*1024:raise HTTPException(413,'Dataset exceeds 50 MB')
    try:
        text=raw.decode('utf-8-sig')
        previous=csv.field_size_limit(); csv.field_size_limit(1024*1024)
        try: rows=list(csv.DictReader(io.StringIO(text)))
        finally: csv.field_size_limit(previous)
    except (UnicodeDecodeError, csv.Error):raise HTTPException(422,'Invalid UTF-8 CSV')
    if len(rows)>100000:raise HTTPException(413,'Dataset exceeds 100,000 rows')
    if not rows or not {'text','label'}.issubset({k.lower().strip() for k in rows[0]}):raise HTTPException(422,'Dataset requires text and label columns')
    cols={k.lower().strip():k for k in rows[0]}
    labels=[str(r.get(cols['label'],'')).strip().title() for r in rows if str(r.get(cols['text'],'')).strip()]
    allowed={'Joy','Sadness','Anger','Fear','Surprise','Neutral'}
    unknown=sorted(set(labels)-allowed)
    text_labels={}
    for row in rows:
        text_value=str(row.get(cols['text'],'')).strip(); label_value=str(row.get(cols['label'],'')).strip().title()
        if text_value and label_value in allowed: text_labels.setdefault(text_value,set()).add(label_value)
    conflicting={text for text,values in text_labels.items() if len(values)>1}
    from collections import Counter
    label_counts=Counter(label for text,values in text_labels.items() if text not in conflicting for label in values)
    missing=sorted(allowed-set(label_counts))
    too_small={label:label_counts.get(label,0) for label in sorted(allowed) if label_counts.get(label,0)<10}
    split_issues={}
    if 'split' in cols:
        train_counts=Counter(str(r.get(cols['label'],'')).strip().title() for r in rows if str(r.get(cols['split'],'')).strip().lower()=='train' and str(r.get(cols['text'],'')).strip())
        split_issues={label:train_counts.get(label,0) for label in sorted(allowed) if train_counts.get(label,0)<10}
    validation_status='valid' if not unknown and not missing and not too_small and not conflicting and not split_issues else 'needs_review'
    from ai_engine.preprocessing.text import detect_language
    languages={detect_language(str(r.get(cols['text'],''))) for r in rows if str(r.get(cols['text'],'')).strip()}
    dataset_language=next(iter(languages)) if len(languages)==1 else 'mixed'
    dest=(ROOT/'datasets').resolve();dest.mkdir(parents=True,exist_ok=True)
    path=dest/f'dataset_{datetime.now().strftime("%Y%m%d%H%M%S%f")}_{secrets.token_hex(4)}.csv'
    path.write_bytes(raw)
    diagnostics={'label_counts':dict(label_counts),'missing_labels':missing,'unknown_labels':unknown,
                 'too_small_classes':too_small,'training_split_issues':split_issues,
                 'conflicting_texts':len(conflicting),'validated':validation_status=='valid'}
    d=Dataset(name=display_name,path=str(path.relative_to(ROOT)),language=dataset_language,
              rows=len(rows),license=(license or '').strip()[:255] or None,
              source=(source or '').strip()[:255] or display_name,
              diagnostics=diagnostics,status=validation_status)
    db.add(d);db.commit();db.refresh(d);log(db,admin.id,'dataset_uploaded',str(d.id))
    return {**_dataset_out(d),**diagnostics}
@router.delete('/admin/datasets/{dataset_id}',status_code=204)
def delete_dataset(dataset_id:int,db:Session=Depends(get_db),admin:User=Depends(admin_user)):
    dataset=db.get(Dataset,dataset_id)
    if not dataset: raise HTTPException(404,'Dataset not found')
    path=(ROOT/dataset.path).resolve()
    if path.parent!=(ROOT/'datasets').resolve(): raise HTTPException(400,'Dataset path is outside the project dataset folder')
    if path.is_file(): path.unlink()
    db.delete(dataset);db.commit();log(db,admin.id,'dataset_deleted',f'dataset_id={dataset_id}')
    return Response(status_code=204)

@router.post('/admin/training',status_code=202)
def start_training(data:TrainingIn,background:BackgroundTasks,db:Session=Depends(get_db),admin:User=Depends(admin_user)):
    dataset=db.get(Dataset,data.dataset_id)
    if not dataset: raise HTTPException(404,'Dataset not found')
    if dataset.status != 'valid': raise HTTPException(422,'Dataset must contain all six canonical labels and no unknown labels before training.')
    path=(ROOT/dataset.path).resolve()
    if path.parent!=(ROOT/'datasets').resolve() or not path.is_file(): raise HTTPException(422,'Dataset file is missing or outside the project dataset folder')
    record=TrainingRecord(dataset_id=dataset.id,status='queued',config={'epochs':data.epochs,'batch_size':data.batch_size,'dataset':dataset.name})
    db.add(record);db.commit();db.refresh(record)
    from backend.app.services.training import execute_training
    background.add_task(execute_training,record.id,dataset.path,data.epochs,data.batch_size)
    log(db,admin.id,'training_started',f'training_id={record.id}')
    return {'id':record.id,'status':record.status,'message':'Training job queued. It runs locally in the background.'}

@router.get('/admin/training')
def training_records(limit:int=Query(50,ge=1,le=200),db:Session=Depends(get_db),admin:User=Depends(admin_user)):
    items=db.query(TrainingRecord).order_by(desc(TrainingRecord.started_at)).limit(limit).all()
    return [{'id':x.id,'dataset_id':x.dataset_id,'model_version_id':x.model_version_id,'status':x.status,'config':x.config,'metrics':x.metrics,'started_at':x.started_at,'finished_at':x.finished_at} for x in items]

@router.get('/admin/training/{job_id}/log')
def training_log(job_id:int,db:Session=Depends(get_db),admin:User=Depends(admin_user)):
    record=db.get(TrainingRecord,job_id)
    if not record: raise HTTPException(404,'Training job not found')
    log_dir=(ROOT/'training_output').resolve(); path=(log_dir/f'training_{job_id}.log').resolve()
    if path.parent!=log_dir or not path.is_file(): raise HTTPException(404,'Training log not found')
    content=path.read_bytes()[-65536:].decode('utf-8','replace')
    return PlainTextResponse(content,headers={'Cache-Control':'private, no-store','X-Content-Type-Options':'nosniff'})
@router.get('/admin/models')
def models(db:Session=Depends(get_db),admin:User=Depends(admin_user)):
    versions=db.query(ModelVersion).order_by(ModelVersion.id).all()
    active=next((m for m in versions if m.is_active),None)
    checkpoint_dir=(ROOT/'ai_engine'/'models'/active.checkpoint).resolve() if active else Path(settings.model_path)
    return {'runtime_model_version':predictor.version,'model_loaded':predictor._model is not None,
            'checkpoint_available':(checkpoint_dir/'config.json').is_file(),'checkpoint':settings.model_name,
            'active_version':active.version if active else None,
            'versions':[{'id':m.id,'name':m.name,'version':m.version,'checkpoint':m.checkpoint,'active':m.is_active,'metrics':m.metrics} for m in versions]}
@router.post('/admin/models',status_code=201)
def register_model(data:ModelRegister,db:Session=Depends(get_db),admin:User=Depends(admin_user)):
    from pathlib import Path
    root=(ROOT/'ai_engine'/'models').resolve()
    checkpoint=(root/data.checkpoint).resolve()
    if root not in checkpoint.parents or not (checkpoint/'config.json').is_file(): raise HTTPException(422,'Checkpoint must be a local model directory under ai_engine/models containing config.json')
    try:
        config=json.loads((checkpoint/'config.json').read_text(encoding='utf8'))
        if int(config.get('num_labels',-1))!=6: raise ValueError('Checkpoint must have exactly six output labels')
        if json.loads((checkpoint/'label_order.json').read_text(encoding='utf8')) != ['Joy','Sadness','Anger','Fear','Surprise','Neutral']: raise ValueError('Checkpoint label_order.json must match the six canonical project labels in order')
    except Exception as exc: raise HTTPException(422,f'Invalid model checkpoint: {exc}')
    m=ModelVersion(name=data.name,version=data.version,checkpoint=str(checkpoint.relative_to(root)),is_active=False);db.add(m);db.commit();db.refresh(m);log(db,admin.id,'model_registered',str(m.id));return {'id':m.id,'version':m.version,'checkpoint':m.checkpoint}
@router.post('/admin/models/{model_id}/activate')
def activate_model(model_id:int,db:Session=Depends(get_db),admin:User=Depends(admin_user)):
    from pathlib import Path
    m=db.get(ModelVersion,model_id)
    if not m: raise HTTPException(404,'Model version not found')
    root=(ROOT/'ai_engine'/'models').resolve(); path=(root/m.checkpoint).resolve()
    if root not in path.parents or not (path/'config.json').is_file(): raise HTTPException(422,'Model checkpoint path is missing or invalid')
    try:
        cfg=json.loads((path/'config.json').read_text(encoding='utf8'))
        if int(cfg.get('num_labels',-1))!=6: raise ValueError('Expected six output classes')
        if json.loads((path/'label_order.json').read_text(encoding='utf8')) != ['Joy','Sadness','Anger','Fear','Surprise','Neutral']: raise ValueError('Checkpoint label_order.json must match the six canonical project labels in order')
    except Exception as exc: raise HTTPException(422,f'Invalid checkpoint: {exc}')
    for item in db.query(ModelVersion).all(): item.is_active=(item.id==m.id)
    settings.model_path=str(path); predictor.reset(); db.commit(); log(db,admin.id,'model_activated',str(m.id));return {'active_model_id':m.id,'checkpoint':str(path),'loaded':False}
@router.get('/admin/activity/actions')
def activity_actions(db:Session=Depends(get_db),admin:User=Depends(admin_user)):
    return sorted({row[0] for row in db.query(ActivityLog.action).distinct().all() if row[0]})
@router.get('/admin/activity')
def activity(limit:int=Query(100,ge=1,le=500),q:str|None=None,action:str|None=None,
             user_id:int|None=None,db:Session=Depends(get_db),admin:User=Depends(admin_user)):
    query=db.query(ActivityLog)
    if action: query=query.filter(ActivityLog.action==action)
    if user_id is not None: query=query.filter(ActivityLog.user_id==user_id)
    if q and q.strip():
        needle=q.strip(); pattern=f'%{needle}%'
        conditions=[ActivityLog.action.like(pattern),ActivityLog.detail.like(pattern)]
        if needle.isdigit(): conditions.append(cast(ActivityLog.user_id,String)==needle)
        query=query.filter(or_(*conditions))
    return [{'id':x.id,'user_id':x.user_id,'action':x.action,'detail':x.detail,'created_at':x.created_at}
            for x in query.order_by(desc(ActivityLog.created_at)).limit(limit).all()]
@router.get('/health')
def health():return {'status':'ok','service':'EmotionSense AI API'}
