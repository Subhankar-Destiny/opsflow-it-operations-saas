import os, sqlite3, secrets, socket, time
from datetime import datetime, timedelta, timezone
from functools import wraps
from flask import Flask, render_template, request, redirect, url_for, session, flash, jsonify, g
from werkzeug.security import generate_password_hash, check_password_hash

BASE_DIR = os.path.abspath(os.path.dirname(__file__))
DB_PATH = os.environ.get('DATABASE_PATH', os.path.join(BASE_DIR, 'opsflow.db'))
app = Flask(__name__)
app.secret_key = os.environ.get('SECRET_KEY', 'demo-secret-change-me')
app.config['JSON_SORT_KEYS'] = False

SCHEMA = '''
CREATE TABLE IF NOT EXISTS users(id INTEGER PRIMARY KEY, name TEXT, email TEXT UNIQUE, password TEXT, role TEXT, team TEXT);
CREATE TABLE IF NOT EXISTS assets(id INTEGER PRIMARY KEY, asset_tag TEXT UNIQUE, name TEXT, category TEXT, owner TEXT, status TEXT, risk TEXT, location TEXT, warranty_date TEXT, updated_at TEXT);
CREATE TABLE IF NOT EXISTS tickets(id INTEGER PRIMARY KEY, ticket_no TEXT UNIQUE, subject TEXT, requester TEXT, priority TEXT, status TEXT, assignee TEXT, sla_due TEXT, created_at TEXT, description TEXT);
CREATE TABLE IF NOT EXISTS changes(id INTEGER PRIMARY KEY, change_no TEXT UNIQUE, title TEXT, change_type TEXT, risk TEXT, status TEXT, owner TEXT, scheduled_for TEXT, impact TEXT, created_at TEXT);
CREATE TABLE IF NOT EXISTS monitors(id INTEGER PRIMARY KEY, name TEXT, target TEXT, port INTEGER, status TEXT, latency REAL, last_checked TEXT);
CREATE TABLE IF NOT EXISTS activities(id INTEGER PRIMARY KEY, actor TEXT, action TEXT, entity TEXT, created_at TEXT);
'''

def now_iso(): return datetime.now(timezone.utc).replace(microsecond=0).isoformat()
def get_db():
    if 'db' not in g:
        g.db = sqlite3.connect(DB_PATH)
        g.db.row_factory = sqlite3.Row
    return g.db

@app.teardown_appcontext
def close_db(_=None):
    db = g.pop('db', None)
    if db: db.close()

def log_action(actor, action, entity):
    db=get_db(); db.execute('INSERT INTO activities(actor,action,entity,created_at) VALUES(?,?,?,?)',(actor,action,entity,now_iso())); db.commit()

def seed_demo(force=False):
    db=get_db(); db.executescript(SCHEMA)
    if force:
        for t in ['users','assets','tickets','changes','monitors','activities']: db.execute(f'DELETE FROM {t}')
    if db.execute('SELECT COUNT(*) FROM users').fetchone()[0]: db.commit(); return
    pw=generate_password_hash('Demo123!')
    users=[('Avery Admin','admin@demo.local',pw,'admin','Platform Operations'),('Jordan Agent','agent@demo.local',pw,'agent','Service Desk'),('Morgan Viewer','viewer@demo.local',pw,'viewer','Leadership')]
    db.executemany('INSERT INTO users(name,email,password,role,team) VALUES(?,?,?,?,?)',users)
    assets=[
      ('AST-1001','Finance-WS-17','Laptop','Mia Chen','active','medium','New York','2027-04-15',now_iso()),
      ('AST-1002','Core-SW-01','Network Switch','Infrastructure','active','high','Dallas DC','2028-01-20',now_iso()),
      ('AST-1003','HR-WS-09','Laptop','Noah Patel','maintenance','medium','Chicago','2026-10-01',now_iso()),
      ('AST-1004','APP-SRV-03','Server','Platform Team','active','critical','AWS us-east-1','2027-08-31',now_iso()),
      ('AST-1005','Sales-iPhone-12','Mobile','Sophia Lee','retiring','low','Remote','2026-09-14',now_iso())]
    db.executemany('INSERT INTO assets(asset_tag,name,category,owner,status,risk,location,warranty_date,updated_at) VALUES(?,?,?,?,?,?,?,?,?)',assets)
    base=datetime.now(timezone.utc)
    tickets=[
      ('INC-2401','VPN access fails after password reset','Mia Chen','high','in_progress','Jordan Agent',(base+timedelta(hours=2)).isoformat(),now_iso(),'User cannot authenticate after credential update.'),
      ('INC-2402','Finance shared drive unavailable','Finance Team','critical','open','Unassigned',(base+timedelta(minutes=45)).isoformat(),now_iso(),'Mapped drive disconnects for all finance users.'),
      ('REQ-2403','Install approved PDF editor','Noah Patel','low','waiting_customer','Jordan Agent',(base+timedelta(days=2)).isoformat(),now_iso(),'Software request pending manager confirmation.'),
      ('INC-2404','Laptop battery drains quickly','Sophia Lee','medium','resolved','Jordan Agent',(base-timedelta(hours=1)).isoformat(),now_iso(),'Battery health below threshold; replacement scheduled.')]
    db.executemany('INSERT INTO tickets(ticket_no,subject,requester,priority,status,assignee,sla_due,created_at,description) VALUES(?,?,?,?,?,?,?,?,?)',tickets)
    changes=[
      ('CHG-801','Upgrade firewall firmware','standard','medium','approved','Avery Admin',(base+timedelta(days=3)).isoformat(),'Brief internet interruption for Dallas office.',now_iso()),
      ('CHG-802','Migrate CRM database','normal','high','review','Jordan Agent',(base+timedelta(days=7)).isoformat(),'CRM unavailable for up to 20 minutes.',now_iso()),
      ('CHG-803','Emergency certificate renewal','emergency','critical','completed','Avery Admin',(base-timedelta(days=1)).isoformat(),'Prevents customer portal outage.',now_iso())]
    db.executemany('INSERT INTO changes(change_no,title,change_type,risk,status,owner,scheduled_for,impact,created_at) VALUES(?,?,?,?,?,?,?,?,?)',changes)
    mons=[('Public Website','example.com',443,'online',62.4,now_iso()),('GitHub HTTPS','github.com',443,'online',41.7,now_iso()),('Legacy VPN','10.0.0.8',443,'offline',None,now_iso())]
    db.executemany('INSERT INTO monitors(name,target,port,status,latency,last_checked) VALUES(?,?,?,?,?,?)',mons)
    db.executemany('INSERT INTO activities(actor,action,entity,created_at) VALUES(?,?,?,?)',[
      ('Avery Admin','approved change','CHG-801',now_iso()),('Jordan Agent','updated ticket','INC-2401',now_iso()),('System','health check failed','Legacy VPN',now_iso())])
    db.commit()

@app.before_request
def init(): seed_demo()

def login_required(fn):
    @wraps(fn)
    def wrapper(*a,**kw):
        if not session.get('user_id'): return redirect(url_for('login'))
        return fn(*a,**kw)
    return wrapper

def roles(*allowed):
    def deco(fn):
        @wraps(fn)
        def wrapper(*a,**kw):
            if session.get('role') not in allowed: flash('You do not have permission for that action.','error'); return redirect(url_for('dashboard'))
            return fn(*a,**kw)
        return wrapper
    return deco

@app.context_processor
def inject_user(): return {'current_user': {'name':session.get('name'),'role':session.get('role'),'team':session.get('team')}}

@app.route('/login',methods=['GET','POST'])
def login():
    if request.method=='POST':
        u=get_db().execute('SELECT * FROM users WHERE email=?',(request.form['email'].strip().lower(),)).fetchone()
        if u and check_password_hash(u['password'],request.form['password']):
            session.update(user_id=u['id'],name=u['name'],role=u['role'],team=u['team']); log_action(u['name'],'signed in','OpsFlow SaaS'); return redirect(url_for('dashboard'))
        flash('Invalid demo credentials.','error')
    return render_template('login.html')

@app.route('/logout')
def logout(): session.clear(); return redirect(url_for('login'))

@app.route('/')
@login_required
def dashboard():
    db=get_db(); now=now_iso()
    stats={
      'assets':db.execute('SELECT COUNT(*) FROM assets').fetchone()[0],
      'open_tickets':db.execute("SELECT COUNT(*) FROM tickets WHERE status!='resolved'").fetchone()[0],
      'sla_risk':db.execute("SELECT COUNT(*) FROM tickets WHERE status!='resolved' AND sla_due < ?",(now,)).fetchone()[0],
      'changes':db.execute("SELECT COUNT(*) FROM changes WHERE status IN ('review','approved')").fetchone()[0],
      'online':db.execute("SELECT COUNT(*) FROM monitors WHERE status='online'").fetchone()[0],
      'offline':db.execute("SELECT COUNT(*) FROM monitors WHERE status='offline'").fetchone()[0]
    }
    activities=db.execute('SELECT * FROM activities ORDER BY id DESC LIMIT 8').fetchall()
    ticket_rows=db.execute('SELECT * FROM tickets ORDER BY id DESC LIMIT 5').fetchall()
    risk_counts={r['risk']:r['c'] for r in db.execute('SELECT risk,COUNT(*) c FROM assets GROUP BY risk')}
    status_counts={r['status']:r['c'] for r in db.execute('SELECT status,COUNT(*) c FROM tickets GROUP BY status')}
    return render_template('dashboard.html',stats=stats,activities=activities,tickets=ticket_rows,risk_counts=risk_counts,status_counts=status_counts)

@app.route('/assets',methods=['GET','POST'])
@login_required
def assets():
    db=get_db()
    if request.method=='POST':
        if session['role']=='viewer': flash('Viewer access is read-only.','error')
        else:
            tag='AST-'+str(secrets.randbelow(9000)+1000)
            db.execute('INSERT INTO assets(asset_tag,name,category,owner,status,risk,location,warranty_date,updated_at) VALUES(?,?,?,?,?,?,?,?,?)',(tag,request.form['name'],request.form['category'],request.form['owner'],'active',request.form['risk'],request.form['location'],request.form['warranty_date'],now_iso())); db.commit(); log_action(session['name'],'created asset',tag); flash('Asset created.','success')
        return redirect(url_for('assets'))
    q=request.args.get('q',''); rows=db.execute("SELECT * FROM assets WHERE name LIKE ? OR asset_tag LIKE ? OR owner LIKE ? ORDER BY id DESC",tuple([f'%{q}%']*3)).fetchall()
    return render_template('assets.html',rows=rows,q=q)

@app.route('/tickets',methods=['GET','POST'])
@login_required
def tickets():
    db=get_db()
    if request.method=='POST':
        no='INC-'+str(secrets.randbelow(7000)+3000)
        due=(datetime.now(timezone.utc)+timedelta(hours={'critical':1,'high':4,'medium':12,'low':48}[request.form['priority']])).isoformat()
        db.execute('INSERT INTO tickets(ticket_no,subject,requester,priority,status,assignee,sla_due,created_at,description) VALUES(?,?,?,?,?,?,?,?,?)',(no,request.form['subject'],request.form['requester'],request.form['priority'],'open','Unassigned',due,now_iso(),request.form['description'])); db.commit(); log_action(session['name'],'created ticket',no); flash('Ticket created.','success'); return redirect(url_for('tickets'))
    status=request.args.get('status',''); sql='SELECT * FROM tickets'; args=[]
    if status: sql+=' WHERE status=?'; args=[status]
    sql+=' ORDER BY id DESC'; rows=db.execute(sql,args).fetchall()
    return render_template('tickets.html',rows=rows,status=status)

@app.post('/tickets/<int:ticket_id>/update')
@login_required
@roles('admin','agent')
def ticket_update(ticket_id):
    db=get_db(); db.execute('UPDATE tickets SET status=?,assignee=? WHERE id=?',(request.form['status'],request.form['assignee'],ticket_id)); db.commit(); t=db.execute('SELECT ticket_no FROM tickets WHERE id=?',(ticket_id,)).fetchone(); log_action(session['name'],'updated ticket',t['ticket_no']); flash('Ticket updated.','success'); return redirect(url_for('tickets'))

@app.route('/changes',methods=['GET','POST'])
@login_required
def changes():
    db=get_db()
    if request.method=='POST':
        if session['role']=='viewer': flash('Viewer access is read-only.','error')
        else:
            no='CHG-'+str(secrets.randbelow(800)+100)
            db.execute('INSERT INTO changes(change_no,title,change_type,risk,status,owner,scheduled_for,impact,created_at) VALUES(?,?,?,?,?,?,?,?,?)',(no,request.form['title'],request.form['change_type'],request.form['risk'],'review',session['name'],request.form['scheduled_for'],request.form['impact'],now_iso())); db.commit(); log_action(session['name'],'submitted change',no); flash('Change request submitted.','success')
        return redirect(url_for('changes'))
    return render_template('changes.html',rows=db.execute('SELECT * FROM changes ORDER BY id DESC').fetchall())

@app.post('/changes/<int:change_id>/approve')
@login_required
@roles('admin')
def approve_change(change_id):
    db=get_db(); db.execute("UPDATE changes SET status='approved' WHERE id=?",(change_id,)); db.commit(); c=db.execute('SELECT change_no FROM changes WHERE id=?',(change_id,)).fetchone(); log_action(session['name'],'approved change',c['change_no']); return redirect(url_for('changes'))

@app.route('/monitors',methods=['GET','POST'])
@login_required
def monitors():
    db=get_db()
    if request.method=='POST':
        db.execute('INSERT INTO monitors(name,target,port,status,latency,last_checked) VALUES(?,?,?,?,?,?)',(request.form['name'],request.form['target'],int(request.form['port']),'pending',None,None)); db.commit(); flash('Monitor created.','success'); return redirect(url_for('monitors'))
    return render_template('monitors.html',rows=db.execute('SELECT * FROM monitors ORDER BY id DESC').fetchall())

@app.post('/monitors/<int:monitor_id>/check')
@login_required
def check_monitor(monitor_id):
    db=get_db(); m=db.execute('SELECT * FROM monitors WHERE id=?',(monitor_id,)).fetchone(); start=time.perf_counter(); status='offline'; latency=None
    try:
        with socket.create_connection((m['target'],m['port']),timeout=3): status='online'; latency=round((time.perf_counter()-start)*1000,1)
    except OSError: pass
    db.execute('UPDATE monitors SET status=?,latency=?,last_checked=? WHERE id=?',(status,latency,now_iso(),monitor_id)); db.commit(); log_action(session['name'],'ran monitor check',m['name']); return redirect(url_for('monitors'))

@app.route('/reports')
@login_required
def reports():
    db=get_db(); data={
      'asset_by_status':[dict(r) for r in db.execute('SELECT status,COUNT(*) count FROM assets GROUP BY status')],
      'ticket_by_priority':[dict(r) for r in db.execute('SELECT priority,COUNT(*) count FROM tickets GROUP BY priority')],
      'change_by_risk':[dict(r) for r in db.execute('SELECT risk,COUNT(*) count FROM changes GROUP BY risk')],
      'monitor_summary':[dict(r) for r in db.execute('SELECT status,COUNT(*) count FROM monitors GROUP BY status')]
    }
    return render_template('reports.html',data=data)

@app.route('/api/summary')
@login_required
def api_summary():
    db=get_db(); return jsonify({
      'assets':[dict(r) for r in db.execute('SELECT * FROM assets ORDER BY id DESC')],
      'tickets':[dict(r) for r in db.execute('SELECT * FROM tickets ORDER BY id DESC')],
      'changes':[dict(r) for r in db.execute('SELECT * FROM changes ORDER BY id DESC')],
      'monitors':[dict(r) for r in db.execute('SELECT * FROM monitors ORDER BY id DESC')]
    })

@app.post('/reset-demo')
@login_required
@roles('admin')
def reset_demo(): seed_demo(True); session.clear(); flash('Demo data reset. Sign in again.','success'); return redirect(url_for('login'))

@app.route('/health')
def health(): return jsonify(status='ok',service='opsflow-saas')

if __name__=='__main__': app.run(host='0.0.0.0',port=int(os.environ.get('PORT',5003)),debug=False)
