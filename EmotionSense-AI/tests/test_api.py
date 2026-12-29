import os
os.environ['DATABASE_URL']='sqlite:///./database/test_emotionsense.db'
os.environ['SECRET_KEY']='test-secret-key-long-enough-for-unit-tests-123456'
from fastapi.testclient import TestClient
from backend.app.main import app
from backend.app.database.session import Base,engine
from backend.app.database.migrations import init_db
Base.metadata.drop_all(bind=engine);init_db()
client=TestClient(app)
def register(email='person@example.com'):
 return client.post('/api/v1/auth/register',json={'name':'Test User','email':email,'password':'correct-horse-battery'})
def token(email='person@example.com'):
 register(email); r=client.post('/api/v1/auth/login',json={'email':email,'password':'correct-horse-battery'}); return r.json()['access_token']
def test_register_login_and_duplicate():
 r=register(); assert r.status_code==201; assert r.json()['role']=='analyst'; assert register().status_code==409
 r=client.post('/api/v1/auth/login',json={'email':'person@example.com','password':'correct-horse-battery'}); assert r.status_code==200 and r.json()['access_token']
def test_auth_and_role_protection():
 assert client.get('/api/v1/auth/me').status_code==401
 h={'Authorization':'Bearer '+token()}; assert client.get('/api/v1/auth/me',headers=h).status_code==200; assert client.get('/api/v1/admin/users',headers=h).status_code==403
def test_dashboard_history_and_export():
 h={'Authorization':'Bearer '+token()}; assert client.get('/api/v1/dashboard',headers=h).json()['total_analyses']==0
 assert client.get('/api/v1/history',headers=h).json()['total']==0
 assert client.get('/api/v1/reports/export?format=csv',headers=h).status_code==200
 assert client.get('/api/v1/reports/export?format=pdf',headers=h).headers['content-type'].startswith('application/pdf')
def test_user_isolation():
 h1={'Authorization':'Bearer '+token('a@example.com')};h2={'Authorization':'Bearer '+token('b@example.com')}
 assert client.get('/api/v1/history',headers=h1).json()['total']==0
 assert client.get('/api/v1/history',headers=h2).json()['total']==0
def test_settings_roundtrip():
 h={'Authorization':'Bearer '+token()}; r=client.put('/api/v1/settings',headers=h,json={'language':'ar','theme':'dark'}); assert r.json()=={'language':'ar','theme':'dark'}
def test_analysis_is_explicitly_unavailable_without_trained_checkpoint():
    h={'Authorization':'Bearer '+token()}
    r=client.post('/api/v1/analysis',headers=h,json={'text':'I feel happy today'})
    assert r.status_code==503
    assert 'fine-tuned local checkpoint' in r.json()['detail'] or 'XLM-R model is not ready' in r.json()['detail']

def admin_headers(email='admin@example.com'):
    h={'Authorization':'Bearer '+token(email)}
    from backend.app.database.session import SessionLocal
    from backend.app.models.entities import User
    db=SessionLocal()
    try:
        user=db.query(User).filter_by(email=email).first();user.role='admin';db.commit()
    finally:db.close()
    return h

def test_admin_user_and_dataset_management():
    h=admin_headers('admin-manage@example.com')
    created=client.post('/api/v1/admin/users',headers=h,json={'name':'Analyst One','email':'analyst-one@example.com','password':'secure-password-123','role':'analyst'})
    assert created.status_code==201 and created.json()['role']=='analyst'
    user_id=created.json()['id']
    changed=client.patch(f'/api/v1/admin/users/{user_id}',headers=h,json={'role':'admin','is_active':False})
    assert changed.status_code==200 and changed.json()['role']=='admin' and changed.json()['is_active'] is False
    csv=('text,label\n'+'\n'.join(f'Unique sample {i} {label},{label}' for label in ['Joy','Sadness','Anger','Fear','Surprise','Neutral'] for i in range(10))+'\n').encode('utf-8')
    upload=client.post('/api/v1/admin/datasets',headers=h,files={'file':('six.csv',csv,'text/csv')},data={'license':'Academic test fixture'})
    assert upload.status_code==201 and upload.json()['status']=='valid'
    dataset_id=upload.json()['id']
    assert client.get('/api/v1/admin/training',headers=h).status_code==200
    assert client.get('/api/v1/admin/models',headers=h).status_code==200
    assert client.delete(f'/api/v1/admin/datasets/{dataset_id}',headers=h).status_code==204
    assert client.delete(f'/api/v1/admin/users/{user_id}',headers=h).status_code==204

def test_workspace_pages_are_served():
    for path in ['/','/pages/dashboard.html','/pages/analysis.html','/pages/bulk-analysis.html','/pages/analytics.html','/pages/analysis_history.html','/pages/reports.html','/pages/profile.html','/pages/settings.html','/pages/users_management.html','/pages/datasets_management.html','/pages/model_center.html','/pages/activity_logs.html','/docs']:
        assert client.get(path).status_code==200, path

def test_batch_upload_column_selection_without_fake_predictions():
    h={'Authorization':'Bearer '+token('batch@example.com')}
    csv='caption,ignored\n"Arabic post",x\n"English post",y\n'.encode('utf-8')
    r=client.post('/api/v1/analysis/upload',headers=h,files={'file':('posts.csv',csv,'text/csv')},data={'text_column':'caption'})
    assert r.status_code==200
    payload=r.json()
    assert payload['total']==2
    assert payload['results'][0]['text']=='Arabic post'
    assert all(not item['success'] for item in payload['results'])  # no trained model: explicit failures, never simulated scores

def test_profile_and_password_update():
    h={'Authorization':'Bearer '+token('profile@example.com')}
    changed=client.patch('/api/v1/profile',headers=h,json={'name':'Updated Name'})
    assert changed.status_code==200 and changed.json()['name']=='Updated Name'
    password=client.post('/api/v1/profile/password',headers=h,json={'current_password':'correct-horse-battery','new_password':'another-secure-password','confirm_password':'another-secure-password'})
    assert password.status_code==200
    login=client.post('/api/v1/auth/login',json={'email':'profile@example.com','password':'another-secure-password'})
    assert login.status_code==200

def test_pdf_export_is_real_pdf():
    h={'Authorization':'Bearer '+token('pdf@example.com')}
    r=client.get('/api/v1/reports/export?format=pdf',headers=h)
    assert r.status_code==200
    assert r.content.startswith(b'%PDF')

def test_manual_role_tampering_rejected():
    # Strict schemas reject injected role/privilege fields (422); registration never auto-grants admin.
    base={'name':'Tamper User','email':'tamper@example.com','password':'correct-horse-battery'}
    assert client.post('/api/v1/auth/register',json={**base,'role':'admin'}).status_code==422
    assert client.post('/api/v1/auth/register',json={**base,'is_active':True}).status_code==422
    assert client.post('/api/v1/auth/login',json={'email':base['email'],'password':base['password'],'role':'admin'}).status_code==422
    created=register(base['email']); assert created.status_code==201 and created.json()['role']=='analyst'
    h={'Authorization':'Bearer '+token(base['email'])}
    tampered=[
        ('PATCH','/api/v1/profile',{'name':'Tamper User','role':'admin'}),
        ('PUT','/api/v1/settings',{'language':'en','theme':'light','role':'admin'}),
        ('POST','/api/v1/analysis',{'text':'happy','role':'admin'}),
        ('POST','/api/v1/analysis/batch',{'texts':['happy'],'user_id':1}),
    ]
    for method,path,body in tampered:
        assert client.request(method,path,headers=h,json=body).status_code==422, (method,path)
    assert client.get('/api/v1/auth/me',headers=h).json()['role']=='analyst'
    assert client.get('/api/v1/admin/users',headers=h).status_code==403

def test_cross_user_access_attempts_are_isolated():
    from backend.app.database.session import SessionLocal
    from backend.app.models.entities import User, Analysis
    ha={'Authorization':'Bearer '+token('owner@example.com')}
    hb={'Authorization':'Bearer '+token('other@example.com')}
    assert client.put('/api/v1/settings',headers=ha,json={'language':'ar','theme':'dark'}).status_code==200
    marker='PRIVATE_OWNER_TEXT_9f3c'
    db=SessionLocal()
    try:
        owner=db.query(User).filter_by(email='owner@example.com').first()
        other=db.query(User).filter_by(email='other@example.com').first()
        db.add(Analysis(user_id=owner.id,text=marker,language='en',emotion='Joy',confidence=0.9,probabilities={'Joy':0.9}))
        db.commit()
        owner_id,other_id=owner.id,other.id
    finally: db.close()
    assert marker in client.get('/api/v1/history',headers=ha).json()['items'][0]['text']
    assert client.get('/api/v1/history',headers=hb).json()['total']==0
    assert client.get('/api/v1/dashboard',headers=hb).json()['total_analyses']==0
    assert client.get('/api/v1/analytics',headers=hb).json()['total']==0
    assert client.get('/api/v1/reports/summary',headers=hb).json()['total']==0
    assert marker.encode() not in client.get('/api/v1/reports/export?format=csv',headers=hb).content
    assert client.get('/api/v1/settings',headers=hb).json()=={'language':'en','theme':'light'}
    assert client.get('/api/v1/profile/avatar',headers=hb).status_code==404
    # Cross-user ID tampering is ignored on reads and rejected on writes.
    assert client.get(f'/api/v1/history?user_id={owner_id}',headers=hb).json()['total']==0
    assert client.get('/api/v1/dashboard',headers=hb).json()['total_analyses']==0
    assert client.put('/api/v1/settings',headers=hb,json={'language':'en','theme':'light','user_id':owner_id}).status_code==422
    assert client.patch(f'/api/v1/admin/users/{owner_id}',headers=hb,json={'role':'admin'}).status_code==403

def test_admin_only_endpoints_forbid_analysts_and_require_auth():
    h={'Authorization':'Bearer '+token('guard-analyst@example.com')}
    admin_routes=[
        ('GET','/api/v1/admin/overview',{}),
        ('GET','/api/v1/admin/users',{}),
        ('POST','/api/v1/admin/users',{'json':{'name':'New Person','email':'new@example.com','password':'secure-password-123'}}),
        ('DELETE','/api/v1/admin/users/1',{}),
        ('PATCH','/api/v1/admin/users/1',{'json':{'role':'admin'}}),
        ('GET','/api/v1/admin/datasets',{}),
        ('POST','/api/v1/admin/datasets',{'files':{'file':('a.csv',b'text,label\n','text/csv')}}),
        ('DELETE','/api/v1/admin/datasets/1',{}),
        ('POST','/api/v1/admin/training',{'json':{'dataset_id':1}}),
        ('GET','/api/v1/admin/training',{}),
        ('GET','/api/v1/admin/training/1/log',{}),
        ('GET','/api/v1/admin/models',{}),
        ('POST','/api/v1/admin/models',{'json':{'name':'Model','version':'1','checkpoint':'active'}}),
        ('POST','/api/v1/admin/models/1/activate',{}),
        ('GET','/api/v1/admin/activity/actions',{}),
        ('GET','/api/v1/admin/activity',{}),
    ]
    for method,path,kwargs in admin_routes:
        assert client.request(method,path,headers=h,**kwargs).status_code==403,(method,path)
        assert client.request(method,path,**kwargs).status_code==401,(method,path)
    ha=admin_headers('selfguard@example.com')
    for path in ['/api/v1/admin/overview','/api/v1/admin/users','/api/v1/admin/models','/api/v1/admin/activity']:
        assert client.get(path,headers=ha).status_code==200,path
    me=client.get('/api/v1/auth/me',headers=ha).json()['id']
    assert client.patch(f'/api/v1/admin/users/{me}',headers=ha,json={'role':'analyst'}).status_code==400
    assert client.patch(f'/api/v1/admin/users/{me}',headers=ha,json={'is_active':False}).status_code==400
    assert client.delete(f'/api/v1/admin/users/{me}',headers=ha).status_code==400
