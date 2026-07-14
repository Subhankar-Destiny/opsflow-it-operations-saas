import os, tempfile
fd, path = tempfile.mkstemp(); os.close(fd)
os.environ['DATABASE_PATH']=path
from app import app

def test_health():
    c=app.test_client(); r=c.get('/health'); assert r.status_code==200 and r.json['status']=='ok'

def test_login_and_dashboard():
    c=app.test_client(); r=c.post('/login',data={'email':'admin@demo.local','password':'Demo123!'},follow_redirects=True); assert r.status_code==200 and b'Operations overview' in r.data
