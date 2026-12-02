import base64, csv, hashlib, io, json, mimetypes, os, secrets, sqlite3, time, urllib.parse
from datetime import datetime, timedelta, timezone
from email.parser import BytesParser
from email.policy import default as email_default
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

DB_PATH = os.environ.get('SUPPORTHUB_DB', '/data/supporthub.db')
STATIC = os.path.join(os.path.dirname(__file__), 'static')
DEMO_PASSWORD = 'Demo123!'

def now():
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat()

def db():
    con = sqlite3.connect(DB_PATH, timeout=20)
    con.row_factory = sqlite3.Row
    con.execute('PRAGMA foreign_keys=ON')
    con.execute('PRAGMA journal_mode=WAL')
    con.execute('PRAGMA synchronous=NORMAL')
    return con

def hash_pw(password):
    return hashlib.sha256(('supporthub:' + password).encode()).hexdigest()

def init_db():
    os.makedirs(os.path.dirname(DB_PATH), exist_ok=True)
    con = db()
    con.executescript('''
    CREATE TABLE IF NOT EXISTS users(id INTEGER PRIMARY KEY,email TEXT UNIQUE NOT NULL,name TEXT NOT NULL,password TEXT NOT NULL,avatar TEXT,phone TEXT,created_at TEXT NOT NULL,last_seen TEXT);
    CREATE TABLE IF NOT EXISTS organizations(id INTEGER PRIMARY KEY,name TEXT NOT NULL,slug TEXT UNIQUE NOT NULL,plan TEXT,created_at TEXT NOT NULL);
    CREATE TABLE IF NOT EXISTS memberships(id INTEGER PRIMARY KEY,user_id INTEGER,org_id INTEGER,role TEXT,department TEXT,permissions TEXT,delegated_until TEXT,active INTEGER DEFAULT 1,UNIQUE(user_id,org_id));
    CREATE TABLE IF NOT EXISTS invitations(id INTEGER PRIMARY KEY,org_id INTEGER,email TEXT,role TEXT,status TEXT,token TEXT,created_at TEXT);
    CREATE TABLE IF NOT EXISTS sessions(token TEXT PRIMARY KEY,user_id INTEGER,org_id INTEGER,expires_at TEXT);
    CREATE TABLE IF NOT EXISTS tickets(id INTEGER PRIMARY KEY,org_id INTEGER,title TEXT,description TEXT,status TEXT,priority TEXT,assignee_id INTEGER,requester_id INTEGER,created_at TEXT,updated_at TEXT);
    CREATE TABLE IF NOT EXISTS ticket_comments(id INTEGER PRIMARY KEY,ticket_id INTEGER,user_id INTEGER,body TEXT,is_private INTEGER DEFAULT 0,created_at TEXT);
    CREATE TABLE IF NOT EXISTS attachments(id INTEGER PRIMARY KEY,ticket_id INTEGER,document_id INTEGER,name TEXT,mime TEXT,data BLOB,size INTEGER,created_at TEXT);
    CREATE TABLE IF NOT EXISTS projects(id INTEGER PRIMARY KEY,org_id INTEGER,name TEXT,description TEXT,status TEXT,owner_id INTEGER,created_at TEXT);
    CREATE TABLE IF NOT EXISTS tasks(id INTEGER PRIMARY KEY,project_id INTEGER,title TEXT,status TEXT,priority TEXT,assignee_id INTEGER,due_at TEXT,created_at TEXT);
    CREATE TABLE IF NOT EXISTS messages(id INTEGER PRIMARY KEY,org_id INTEGER,sender_id INTEGER,channel TEXT,body TEXT,created_at TEXT);
    CREATE TABLE IF NOT EXISTS documents(id INTEGER PRIMARY KEY,org_id INTEGER,uploader_id INTEGER,title TEXT,kind TEXT,mime TEXT,data BLOB,size INTEGER,visibility TEXT,created_at TEXT,updated_at TEXT);
    CREATE TABLE IF NOT EXISTS document_shares(id INTEGER PRIMARY KEY,document_id INTEGER,email TEXT,token TEXT,expires_at TEXT,created_at TEXT);
    CREATE TABLE IF NOT EXISTS accounts(id INTEGER PRIMARY KEY,org_id INTEGER,name TEXT,currency TEXT,balance REAL,created_at TEXT);
    CREATE TABLE IF NOT EXISTS transactions(id INTEGER PRIMARY KEY,account_id INTEGER,org_id INTEGER,kind TEXT,amount REAL,description TEXT,category TEXT,created_at TEXT);
    CREATE TABLE IF NOT EXISTS expenses(id INTEGER PRIMARY KEY,org_id INTEGER,user_id INTEGER,amount REAL,description TEXT,status TEXT,approver_id INTEGER,created_at TEXT);
    CREATE TABLE IF NOT EXISTS approvals(id INTEGER PRIMARY KEY,org_id INTEGER,entity_type TEXT,entity_id INTEGER,stage INTEGER,approver_id INTEGER,status TEXT,comment TEXT,created_at TEXT,updated_at TEXT);
    CREATE TABLE IF NOT EXISTS budgets(id INTEGER PRIMARY KEY,org_id INTEGER,name TEXT,limit_amount REAL,spent REAL,period TEXT);
    CREATE TABLE IF NOT EXISTS refunds(id INTEGER PRIMARY KEY,org_id INTEGER,expense_id INTEGER,amount REAL,reason TEXT,status TEXT,created_at TEXT);
    CREATE TABLE IF NOT EXISTS notifications(id INTEGER PRIMARY KEY,user_id INTEGER,type TEXT,title TEXT,body TEXT,read INTEGER DEFAULT 0,created_at TEXT);
    CREATE TABLE IF NOT EXISTS activity_logs(id INTEGER PRIMARY KEY,org_id INTEGER,user_id INTEGER,action TEXT,entity_type TEXT,entity_id INTEGER,created_at TEXT);
    CREATE TABLE IF NOT EXISTS api_keys(id INTEGER PRIMARY KEY,org_id INTEGER,name TEXT,key_hash TEXT,last_used TEXT,created_at TEXT);
    CREATE TABLE IF NOT EXISTS webhooks(id INTEGER PRIMARY KEY,org_id INTEGER,url TEXT,event TEXT,active INTEGER,created_at TEXT);
    CREATE TABLE IF NOT EXISTS scheduled_jobs(id INTEGER PRIMARY KEY,org_id INTEGER,name TEXT,frequency TEXT,last_run TEXT,next_run TEXT,active INTEGER);
    CREATE TABLE IF NOT EXISTS imports(id INTEGER PRIMARY KEY,org_id INTEGER,filename TEXT,rows_count INTEGER,status TEXT,created_at TEXT);
    CREATE TABLE IF NOT EXISTS exports(id INTEGER PRIMARY KEY,org_id INTEGER,kind TEXT,status TEXT,created_at TEXT);
    CREATE TABLE IF NOT EXISTS backups(id INTEGER PRIMARY KEY,org_id INTEGER,path TEXT,size INTEGER,created_at TEXT);
    CREATE INDEX IF NOT EXISTS idx_tickets_org_status ON tickets(org_id,status,updated_at);
    CREATE INDEX IF NOT EXISTS idx_tasks_project ON tasks(project_id,status);
    CREATE INDEX IF NOT EXISTS idx_tx_org_date ON transactions(org_id,created_at);
    CREATE INDEX IF NOT EXISTS idx_activity_org_date ON activity_logs(org_id,created_at);
    ''')
    document_columns={r['name'] for r in con.execute('PRAGMA table_info(documents)')}
    if 'filename' not in document_columns:
        con.execute('ALTER TABLE documents ADD COLUMN filename TEXT')
    seeded = con.execute('SELECT count(*) AS n FROM organizations').fetchone()['n']
    if not seeded:
        seed(con)
    con.close()

def seed(con):
    import random
    random.seed(42042)
    stamp = now()
    first = ['Alex','Morgan','Jordan','Taylor','Riley','Sam','Casey','Jamie','Avery','Quinn','Drew','Cameron','Robin','Parker','Emery','Skyler','Finley','Reese','Rowan','Hayden']
    last = ['Bennett','Chen','Diaz','Ellis','Fischer','Grant','Hughes','Ibrahim','Jensen','Khan','Lopez','Miller','Nguyen','Owens','Patel','Quinn','Rossi','Singh','Turner','Vega']
    org_names = ['Northstar Health','Acme Operations','Brightline Retail','Cedar & Co','Delta Logistics','Evergreen Labs','Fjord Finance','Granite Energy','Harbor Media','Ion Systems','Juniper Foods','Keystone Legal','Lumen Education','Maple Manufacturing','Nimbus Travel','Oakridge Property','Pioneer Mobility','Quartz Security','Redwood Hospitality','Solstice Design','Terracotta Goods','Umbra Analytics','Vector Telecom','Willow Wellness','Yonder Commerce','Zephyr Aviation','Atlas Nonprofit','Beacon Studios','Cascade Research','Driftwood Supply','Elm Street Services','Foundry Cloud']
    con.execute('BEGIN')
    con.execute('INSERT INTO users(email,name,password,avatar,created_at,last_seen) VALUES(?,?,?,?,?,?)', ('admin@supporthub.test','SupportHub Admin',hash_pw(DEMO_PASSWORD),'SA',stamp,stamp))
    admin_id = con.execute('SELECT last_insert_rowid()').fetchone()[0]
    users = []
    for i in range(2400):
        name = first[i % len(first)] + ' ' + last[(i * 7) % len(last)]
        email = 'user%04d@example.test' % (i + 1)
        users.append((email,name,hash_pw(DEMO_PASSWORD),''.join(x[0] for x in name.split()),stamp,stamp))
    con.executemany('INSERT INTO users(email,name,password,avatar,created_at,last_seen) VALUES(?,?,?,?,?,?)', users)
    orgs = []
    for i,n in enumerate(org_names):
        orgs.append((n, n.lower().replace(' & ','-').replace(' ','-'), ['Scale','Growth','Enterprise'][i%3], stamp))
    con.executemany('INSERT INTO organizations(name,slug,plan,created_at) VALUES(?,?,?,?)', orgs)
    org_ids = [r[0] for r in con.execute('SELECT id FROM organizations ORDER BY id')]
    all_users = [r[0] for r in con.execute('SELECT id FROM users ORDER BY id')]
    memberships=[]
    roles=['member','agent','manager','finance','admin']
    depts=['Support','Operations','Finance','Product','Sales','People']
    for uid in all_users:
        for oid in random.sample(org_ids, 1 if uid % 5 else 2):
            role = 'admin' if uid == admin_id else roles[(uid+oid)%len(roles)]
            perms = 'tickets:write,projects:write,finance:read,documents:write' if role in ('admin','manager') else 'tickets:write,documents:read'
            memberships.append((uid,oid,role,depts[(uid+oid)%len(depts)],perms,None,1))
    con.executemany('INSERT OR IGNORE INTO memberships(user_id,org_id,role,department,permissions,delegated_until,active) VALUES(?,?,?,?,?,?,?)', memberships)
    # Admin has access everywhere.
    for oid in org_ids:
        con.execute('INSERT OR IGNORE INTO memberships(user_id,org_id,role,department,permissions,active) VALUES(?,?,?,?,?,1)', (admin_id,oid,'admin','Operations','*'))
    def uid_for(oid):
        return all_users[(oid*17)%len(all_users)]
    tickets=[]
    statuses=['open','in_progress','waiting','resolved','closed']
    priorities=['low','normal','high','urgent']
    subjects=['Unable to access billing portal','Integration sync delayed','Request for export','New team member onboarding','Incorrect notification settings','Mobile app feedback','Password reset assistance','Invoice clarification','Data import validation','SLA review needed','Permission change request','Quarterly account review']
    for i in range(7000):
        oid=org_ids[i%len(org_ids)]; requester=uid_for(oid); assignee=all_users[(i*13)%len(all_users)]
        dt=(datetime.now(timezone.utc)-timedelta(days=i%740,hours=i%24)).isoformat()
        tickets.append((oid,subjects[i%len(subjects)]+' #'+str(i+1),'Customer context and troubleshooting details for ticket '+str(i+1),statuses[i%len(statuses)],priorities[(i*3)%len(priorities)],assignee,requester,dt,dt))
    con.executemany('INSERT INTO tickets(org_id,title,description,status,priority,assignee_id,requester_id,created_at,updated_at) VALUES(?,?,?,?,?,?,?,?,?)',tickets)
    ticket_ids=[r[0] for r in con.execute('SELECT id FROM tickets')]
    comments=[]
    for i in range(0,len(ticket_ids),3):
        tid=ticket_ids[i]; oid=con.execute('SELECT org_id FROM tickets WHERE id=?',(tid,)).fetchone()[0]
        comments.append((tid,uid_for(oid),'We reviewed the case and added the next recommended action.',0,stamp))
        if i%9==0: comments.append((tid,uid_for(oid),'Internal handoff note: verify entitlement before closing.',1,stamp))
    con.executemany('INSERT INTO ticket_comments(ticket_id,user_id,body,is_private,created_at) VALUES(?,?,?,?,?)',comments)
    projects=[]; tasks=[]
    for i in range(1100):
        oid=org_ids[i%len(org_ids)]; owner=uid_for(oid); dt=(datetime.now(timezone.utc)-timedelta(days=i%520)).isoformat()
        projects.append((oid, ['Customer onboarding','Q4 service improvement','Website refresh','Compliance rollout','Internal enablement'][i%5]+' '+str(i+1),'Shared delivery plan with milestones, owners, and decisions.',['active','planning','completed'][i%3],owner,dt))
    con.executemany('INSERT INTO projects(org_id,name,description,status,owner_id,created_at) VALUES(?,?,?,?,?,?)',projects)
    project_ids=[r[0] for r in con.execute('SELECT id FROM projects')]
    for i,pid in enumerate(project_ids):
        for j in range(5):
            tasks.append((pid,['Define scope','Confirm stakeholders','Prepare rollout','Run validation','Publish update'][j],['todo','in_progress','done'][(i+j)%3],priorities[(i+j)%4],all_users[(i*5+j)%len(all_users)],(datetime.now(timezone.utc)+timedelta(days=(j*3-i%10))).isoformat(),stamp))
    con.executemany('INSERT INTO tasks(project_id,title,status,priority,assignee_id,due_at,created_at) VALUES(?,?,?,?,?,?,?)',tasks)
    docs=[]
    for i in range(1500):
        oid=org_ids[i%len(org_ids)]; data=('SupportHub shared document %d\n\nThis fictional document belongs to the organization workspace and is available to authorized members.\n'% (i+1)).encode()
        docs.append((oid,uid_for(oid),'Runbook '+str(i+1),'runbook','text/plain',data,len(data),'org',stamp,stamp))
    con.executemany('INSERT INTO documents(org_id,uploader_id,title,kind,mime,data,size,visibility,created_at,updated_at) VALUES(?,?,?,?,?,?,?,?,?,?)',docs)
    accounts=[]; tx=[]; budgets=[]; expenses=[]; approvals=[]
    for oid in org_ids:
        accounts.append((oid,'Operating account','EUR',random.randint(10000,250000),stamp))
        budgets.append((oid,'FY26 operating budget',random.randint(50000,500000),random.randint(10000,150000),'2026'))
    con.executemany('INSERT INTO accounts(org_id,name,currency,balance,created_at) VALUES(?,?,?,?,?)',accounts)
    account_ids=[r[0] for r in con.execute('SELECT id FROM accounts')]
    cats=['Software','Travel','Contractors','Facilities','Marketing','Hardware']
    for i in range(4200):
        aid=account_ids[i%len(account_ids)]; oid=org_ids[i%len(org_ids)]
        tx.append((aid,oid,'debit' if i%5 else 'credit',round(random.uniform(25,6500),2),['Vendor invoice','Subscription renewal','Customer refund','Team expense','Bank transfer'][i%5],cats[i%len(cats)],(datetime.now(timezone.utc)-timedelta(days=i%420)).isoformat()))
    con.executemany('INSERT INTO transactions(account_id,org_id,kind,amount,description,category,created_at) VALUES(?,?,?,?,?,?,?)',tx)
    for i in range(1600):
        oid=org_ids[i%len(org_ids)]; approver=uid_for(oid); st=['pending','approved','rejected','paid'][i%4]
        expenses.append((oid,uid_for(oid),round(random.uniform(18,3200),2),['Client lunch','Cloud services','Travel receipt','Office supplies'][i%4],st,approver,(datetime.now(timezone.utc)-timedelta(days=i%300)).isoformat()))
    con.executemany('INSERT INTO expenses(org_id,user_id,amount,description,status,approver_id,created_at) VALUES(?,?,?,?,?,?,?)',expenses)
    expids=[r[0] for r in con.execute('SELECT id FROM expenses')]
    for i,eid in enumerate(expids[:900]):
        oid=org_ids[i%len(org_ids)]; st=['pending','approved','rejected'][i%3]
        approvals.append((oid,'expense',eid,1,uid_for(oid),st,'Reviewed against budget.',stamp,stamp))
    con.executemany('INSERT INTO approvals(org_id,entity_type,entity_id,stage,approver_id,status,comment,created_at,updated_at) VALUES(?,?,?,?,?,?,?,?,?)',approvals)
    notifications=[(admin_id,'system','Welcome to SupportHub','Your demo workspace is ready.',0,stamp)]
    for i in range(400):
        uid=all_users[i%len(all_users)]; notifications.append((uid,'ticket','Ticket updated','A ticket in your queue needs attention.',i%4==0,stamp))
    con.executemany('INSERT INTO notifications(user_id,type,title,body,read,created_at) VALUES(?,?,?,?,?,?)',notifications)
    activity=[]
    for i in range(9000):
        oid=org_ids[i%len(org_ids)]; activity.append((oid,uid_for(oid),['ticket.created','ticket.updated','project.task.completed','document.shared','expense.submitted','member.joined'][i%6],['ticket','project','document','expense','membership'][i%5],(i%7000)+1,(datetime.now(timezone.utc)-timedelta(days=i%700)).isoformat()))
    con.executemany('INSERT INTO activity_logs(org_id,user_id,action,entity_type,entity_id,created_at) VALUES(?,?,?,?,?,?)',activity)
    con.execute('INSERT OR IGNORE INTO api_keys(org_id,name,key_hash,last_used,created_at) VALUES(?,?,?,?,?)',(org_ids[0],'Demo integration',hash_pw('sk_demo_supporthub'),'Never',stamp))
    for oid in org_ids:
        con.execute('INSERT INTO webhooks(org_id,url,event,active,created_at) VALUES(?,?,?,?,?)',(oid,'https://example.test/hooks/supporthub','ticket.updated',1,stamp))
        con.execute('INSERT INTO scheduled_jobs(org_id,name,frequency,last_run,next_run,active) VALUES(?,?,?,?,?,?)',(oid,'Nightly data export','daily',stamp,(datetime.now(timezone.utc)+timedelta(days=1)).isoformat(),1))
    con.commit()

def qrows(con, sql, args=()): return [dict(r) for r in con.execute(sql,args).fetchall()]
def qone(con, sql, args=()):
    r=con.execute(sql,args).fetchone(); return dict(r) if r else None

class Handler(BaseHTTPRequestHandler):
    server_version='SupportHub/1.0'
    def log_message(self, fmt, *args): pass
    def send_json(self, obj, status=200):
        data=json.dumps(obj, default=str).encode(); self.send_response(status); self.send_header('Content-Type','application/json'); self.send_header('Content-Length',str(len(data))); self.end_headers(); self.wfile.write(data)
    def body(self):
        n=int(self.headers.get('Content-Length','0')); raw=self.rfile.read(n) if n else b''
        content_type=self.headers.get('Content-Type','')
        if content_type.startswith('multipart/form-data'):
            envelope=(b'Content-Type: '+content_type.encode()+b'\r\nMIME-Version: 1.0\r\n\r\n'+raw)
            message=BytesParser(policy=email_default).parsebytes(envelope)
            fields={}
            for part in message.iter_parts():
                disposition=part.get('Content-Disposition','')
                name=part.get_param('name',header='content-disposition')
                if not name: continue
                payload=part.get_payload(decode=True) or b''
                filename=part.get_filename()
                if filename:
                    fields['_file']={'filename':os.path.basename(filename),'mime':part.get_content_type() or 'application/octet-stream','data':payload}
                else:
                    fields[name]=payload.decode(part.get_content_charset() or 'utf-8','replace')
            return fields
        if content_type.startswith('application/json'):
            try:return json.loads(raw or b'{}')
            except:return {}
        return dict(urllib.parse.parse_qsl(raw.decode()))
    def session(self, required=True):
        tok=self.headers.get('Authorization','').replace('Bearer ','') or urllib.parse.parse_qs(urllib.parse.urlparse(self.path).query).get('token',[''])[0]
        con=db(); s=qone(con,'SELECT s.*,u.email,u.name,u.avatar FROM sessions s JOIN users u ON u.id=s.user_id WHERE s.token=? AND s.expires_at>?',(tok,now()))
        if s:
            org_id=s['org_id'] or qone(con,'SELECT org_id FROM memberships WHERE user_id=? ORDER BY org_id LIMIT 1',(s['user_id'],))['org_id']
            s['org_id']=org_id
        con.close()
        if required and not s: self.send_json({'error':'Authentication required'},401); return None
        return s
    def org_ok(self, con, s, oid=None):
        oid=oid or s['org_id']; m=qone(con,'SELECT * FROM memberships WHERE user_id=? AND org_id=? AND active=1',(s['user_id'],oid))
        return m
    def log(self, con, s, action, entity, eid=None):
        con.execute('INSERT INTO activity_logs(org_id,user_id,action,entity_type,entity_id,created_at) VALUES(?,?,?,?,?,?)',(s['org_id'],s['user_id'],action,entity,eid,now()))
    def do_GET(self):
        path=urllib.parse.urlparse(self.path).path; parts=path.strip('/').split('/')
        if path.startswith('/api/'):
            if path=='/api/health': return self.send_json({'ok':True,'service':'supporthub','time':now()})
            s=self.session(path not in ('/api/auth/me',))
            if path=='/api/auth/me': s=self.session(False)
            if path=='/api/export/tickets.csv': return self.export_tickets(s)
            if not s: return
            con=db(); oid=s['org_id']
            if path=='/api/me': out={'user':{k:s[k] for k in ('user_id','email','name','avatar')},'organizations':qrows(con,'SELECT o.*,m.role,m.department,m.delegated_until FROM organizations o JOIN memberships m ON m.org_id=o.id WHERE m.user_id=? ORDER BY o.name',(s['user_id'],)),'current_org':qone(con,'SELECT * FROM organizations WHERE id=?',(oid,))}; self.send_json(out)
            elif path=='/api/dashboard':
                stats={
                    'open_tickets':qone(con,"SELECT count(*) n FROM tickets WHERE org_id=? AND status IN ('open','in_progress','waiting')",(oid,))['n'],
                    'active_projects':qone(con,"SELECT count(*) n FROM projects WHERE org_id=? AND status='active'",(oid,))['n'],
                    'pending_expenses':qone(con,"SELECT count(*) n FROM expenses WHERE org_id=? AND status='pending'",(oid,))['n'],
                    'month_spend':qone(con,"SELECT coalesce(sum(amount),0) n FROM transactions WHERE org_id=? AND kind='debit' AND created_at>?",(oid,(datetime.now(timezone.utc)-timedelta(days=30)).isoformat()))['n']}
                self.send_json({'stats':stats,'recent_tickets':qrows(con,'SELECT t.*,u.name assignee_name FROM tickets t LEFT JOIN users u ON u.id=t.assignee_id WHERE t.org_id=? ORDER BY t.updated_at DESC LIMIT 8',(oid,)),'activity':qrows(con,'SELECT a.*,u.name user_name FROM activity_logs a LEFT JOIN users u ON u.id=a.user_id WHERE a.org_id=? ORDER BY a.created_at DESC LIMIT 8',(oid,)),'chart':qrows(con,"SELECT substr(created_at,1,7) month,round(sum(amount),0) total FROM transactions WHERE org_id=? AND kind='debit' GROUP BY month ORDER BY month DESC LIMIT 6",(oid,))})
            elif path=='/api/tickets':
                params=urllib.parse.parse_qs(urllib.parse.urlparse(self.path).query); status=params.get('status',[''])[0]; search=params.get('q',[''])[0]; limit=min(int(params.get('limit',['50'])[0]),100); off=int(params.get('offset',['0'])[0]); where='t.org_id=?'; args=[oid]
                if status: where+=' AND t.status=?'; args.append(status)
                if search: where+=' AND (t.title LIKE ? OR t.description LIKE ?)'; args += ['%'+search+'%','%'+search+'%']
                total=qone(con,'SELECT count(*) n FROM tickets t WHERE '+where,args)['n']; rows=qrows(con,'SELECT t.*,u.name assignee_name,r.name requester_name FROM tickets t LEFT JOIN users u ON u.id=t.assignee_id LEFT JOIN users r ON r.id=t.requester_id WHERE '+where+' ORDER BY t.updated_at DESC LIMIT ? OFFSET ?',args+[limit,off]); self.send_json({'items':rows,'total':total})
            elif path.startswith('/api/tickets/') and parts[-1].isdigit():
                tid=int(parts[-1]); t=qone(con,'SELECT t.*,u.name assignee_name,r.name requester_name FROM tickets t LEFT JOIN users u ON u.id=t.assignee_id LEFT JOIN users r ON r.id=t.requester_id WHERE t.id=? AND t.org_id=?',(tid,oid)); self.send_json({'ticket':t,'comments':qrows(con,'SELECT c.*,u.name user_name FROM ticket_comments c JOIN users u ON u.id=c.user_id WHERE ticket_id=? ORDER BY c.created_at',(tid,))} if t else {'error':'Not found'},200 if t else 404)
            elif path=='/api/projects': self.send_json({'items':qrows(con,'SELECT p.*,u.name owner_name,(SELECT count(*) FROM tasks t WHERE t.project_id=p.id) task_count FROM projects p LEFT JOIN users u ON u.id=p.owner_id WHERE p.org_id=? ORDER BY p.created_at DESC LIMIT 100',(oid,))})
            elif path.startswith('/api/projects/') and parts[-1].isdigit():
                pid=int(parts[-1]); self.send_json({'project':qone(con,'SELECT * FROM projects WHERE id=? AND org_id=?',(pid,oid)),'tasks':qrows(con,'SELECT t.*,u.name assignee_name FROM tasks t LEFT JOIN users u ON u.id=t.assignee_id WHERE t.project_id=? ORDER BY t.due_at',(pid,))})
            elif path=='/api/documents': self.send_json({'items':qrows(con,'SELECT d.id,d.org_id,d.uploader_id,d.title,d.kind,d.mime,d.size,d.visibility,d.created_at,d.updated_at,u.name uploader_name FROM documents d LEFT JOIN users u ON u.id=d.uploader_id WHERE d.org_id=? ORDER BY d.updated_at DESC LIMIT 100',(oid,))})
            elif path=='/api/messages': self.send_json({'items':qrows(con,'SELECT m.*,u.name sender_name,u.avatar sender_avatar FROM messages m LEFT JOIN users u ON u.id=m.sender_id WHERE m.org_id=? ORDER BY m.created_at DESC LIMIT 100',(oid,))})
            elif path.startswith('/api/documents/') and parts[-1].isdigit():
                d=qone(con,'SELECT * FROM documents WHERE id=? AND org_id=?',(int(parts[-1]),oid)); is_text=bool(d and (d['mime'].startswith('text/') or d['mime'] in ('application/json','application/xml'))) ; self.send_json({'document':{k:v for k,v in d.items() if k!='data'} if d else None,'preview':base64.b64encode(d['data']).decode() if is_text and d['size']<=1000000 else None},200 if d else 404)
            elif path.startswith('/api/documents/') and parts[-1].endswith('download'):
                did=int(parts[-2]); d=qone(con,'SELECT * FROM documents WHERE id=? AND org_id=?',(did,oid));
                if not d:return self.send_json({'error':'Not found'},404)
                filename=os.path.basename(d.get('filename') or d['title'] or 'download'); self.send_response(200); self.send_header('Content-Type',d['mime']); self.send_header('Content-Disposition','attachment; filename="%s"'%filename.replace('"','')); self.send_header('Content-Length',str(len(d['data']))); self.end_headers(); self.wfile.write(d['data'])
            elif path=='/api/finance': self.send_json({'accounts':qrows(con,'SELECT * FROM accounts WHERE org_id=?',(oid,)),'expenses':qrows(con,'SELECT e.*,u.name user_name FROM expenses e LEFT JOIN users u ON u.id=e.user_id WHERE e.org_id=? ORDER BY e.created_at DESC LIMIT 100',(oid,)),'approvals':qrows(con,'SELECT a.*,e.description,e.amount FROM approvals a JOIN expenses e ON e.id=a.entity_id WHERE a.org_id=? ORDER BY a.updated_at DESC LIMIT 50',(oid,)),'budgets':qrows(con,'SELECT * FROM budgets WHERE org_id=?',(oid,))})
            elif path=='/api/notifications': self.send_json({'items':qrows(con,'SELECT * FROM notifications WHERE user_id=? ORDER BY created_at DESC LIMIT 30',(s['user_id'],))})
            elif path=='/api/search':
                q=urllib.parse.parse_qs(urllib.parse.urlparse(self.path).query).get('q',[''])[0]; like='%'+q+'%'; self.send_json({'tickets':qrows(con,'SELECT id,title,status,priority FROM tickets WHERE org_id=? AND title LIKE ? LIMIT 10',(oid,like)),'projects':qrows(con,'SELECT id,name,status FROM projects WHERE org_id=? AND name LIKE ? LIMIT 10',(oid,like)),'documents':qrows(con,'SELECT id,title,kind FROM documents WHERE org_id=? AND title LIKE ? LIMIT 10',(oid,like))})
            elif path=='/api/admin': self.send_json({'members':qrows(con,'SELECT u.id,u.name,u.email,m.role,m.department,m.delegated_until FROM memberships m JOIN users u ON u.id=m.user_id WHERE m.org_id=? ORDER BY u.name LIMIT 100',(oid,)),'webhooks':qrows(con,'SELECT * FROM webhooks WHERE org_id=?',(oid,)),'jobs':qrows(con,'SELECT * FROM scheduled_jobs WHERE org_id=?',(oid,)),'api_keys':qrows(con,'SELECT id,name,last_used,created_at FROM api_keys WHERE org_id=?',(oid,)),'counts':{'users':qone(con,'SELECT count(*) n FROM users')['n'],'tickets':qone(con,'SELECT count(*) n FROM tickets')['n'],'documents':qone(con,'SELECT count(*) n FROM documents')['n']}})
            else: self.send_json({'error':'Unknown endpoint'},404)
            con.close(); return
        self.serve_static(path)
    def export_tickets(self,s):
        con=db(); rows=con.execute('SELECT id,title,status,priority,created_at FROM tickets WHERE org_id=? ORDER BY id DESC LIMIT 5000',(s['org_id'],)).fetchall(); out=io.StringIO(); w=csv.writer(out); w.writerow(['id','title','status','priority','created_at']); w.writerows(rows); data=out.getvalue().encode(); self.send_response(200); self.send_header('Content-Type','text/csv'); self.send_header('Content-Disposition','attachment; filename="supporthub-tickets.csv"'); self.send_header('Content-Length',str(len(data))); self.end_headers(); self.wfile.write(data); con.close()
    def serve_static(self,path):
        if path in ('','/'): path='/index.html'
        full=os.path.join(STATIC,path.lstrip('/'))
        if not os.path.isfile(full): full=os.path.join(STATIC,'index.html')
        with open(full,'rb') as f:data=f.read()
        self.send_response(200); self.send_header('Content-Type',mimetypes.guess_type(full)[0] or 'text/plain'); self.send_header('Content-Length',str(len(data))); self.end_headers(); self.wfile.write(data)
    def do_POST(self):
        path=urllib.parse.urlparse(self.path).path; data=self.body()
        if path=='/api/auth/login':
            con=db(); u=qone(con,'SELECT * FROM users WHERE lower(email)=lower(?)',(data.get('email',''),))
            if not u or u['password']!=hash_pw(data.get('password','')): con.close(); return self.send_json({'error':'Invalid email or password'},401)
            org=qone(con,'SELECT org_id FROM memberships WHERE user_id=? ORDER BY org_id LIMIT 1',(u['id'],)); tok=secrets.token_urlsafe(32); con.execute('INSERT INTO sessions(token,user_id,org_id,expires_at) VALUES(?,?,?,?)',(tok,u['id'],org['org_id'],(datetime.now(timezone.utc)+timedelta(days=7)).isoformat())); con.commit(); con.close(); self.send_json({'token':tok,'user':{'id':u['id'],'name':u['name'],'email':u['email']}}); return
        if path=='/api/auth/register':
            con=db()
            try:
                con.execute('INSERT INTO users(email,name,password,avatar,created_at,last_seen) VALUES(?,?,?,?,?,?)',(data.get('email'),data.get('name','New member'),hash_pw(data.get('password','')),data.get('name','NM')[:2].upper(),now(),now())); uid=con.execute('SELECT last_insert_rowid()').fetchone()[0]; oid=con.execute('SELECT id FROM organizations ORDER BY id LIMIT 1').fetchone()[0]; con.execute('INSERT INTO memberships(user_id,org_id,role,department,permissions,active) VALUES(?,?,?,?,?,1)',(uid,oid,'member','Support','tickets:write,documents:read')); con.commit(); con.close(); return self.send_json({'ok':True,'message':'Account created. You can now sign in.'})
            except sqlite3.IntegrityError: con.close(); return self.send_json({'error':'Email already registered'},409)
        if path=='/api/auth/forgot': return self.send_json({'ok':True,'message':'If that address exists, a recovery link has been queued for the demo.'})
        s=self.session()
        if not s:return
        con=db(); oid=s['org_id']
        if path=='/api/auth/logout':
            tok=self.headers.get('Authorization','').replace('Bearer ',''); con.execute('DELETE FROM sessions WHERE token=?',(tok,)); con.commit(); self.send_json({'ok':True})
        elif path=='/api/auth/switch':
            m=self.org_ok(con,s,int(data.get('org_id')))
            if not m:return self.send_json({'error':'Not a member of that organization'},403)
            tok=self.headers.get('Authorization','').replace('Bearer ',''); con.execute('UPDATE sessions SET org_id=? WHERE token=?',(m['org_id'],tok)); con.commit(); self.send_json({'ok':True})
        elif path=='/api/tickets':
            cur=con.execute('INSERT INTO tickets(org_id,title,description,status,priority,assignee_id,requester_id,created_at,updated_at) VALUES(?,?,?,?,?,?,?,?,?)',(oid,data.get('title','Untitled ticket'),data.get('description',''),data.get('status','open'),data.get('priority','normal'),data.get('assignee_id') or s['user_id'],s['user_id'],now(),now())); tid=cur.lastrowid; self.log(con,s,'ticket.created','ticket',tid); con.commit(); self.send_json({'id':tid},201)
        elif path.startswith('/api/tickets/') and path.endswith('/comments'):
            tid=int(path.split('/')[3]); con.execute('INSERT INTO ticket_comments(ticket_id,user_id,body,is_private,created_at) VALUES(?,?,?,?,?)',(tid,s['user_id'],data.get('body',''),1 if data.get('is_private') else 0,now())); con.execute('UPDATE tickets SET updated_at=? WHERE id=? AND org_id=?',(now(),tid,oid)); self.log(con,s,'ticket.commented','ticket',tid); con.commit(); self.send_json({'ok':True})
        elif path.startswith('/api/tickets/'):
            tid=int(path.split('/')[3]); fields=[]; args=[]
            for k in ('status','priority','assignee_id'):
                if k in data:fields.append(k+'=?');args.append(data[k])
            if fields: args += [now(),tid,oid]; con.execute('UPDATE tickets SET '+','.join(fields)+',updated_at=? WHERE id=? AND org_id=?',args); self.log(con,s,'ticket.updated','ticket',tid); con.commit()
            self.send_json({'ok':True})
        elif path=='/api/projects':
            cur=con.execute('INSERT INTO projects(org_id,name,description,status,owner_id,created_at) VALUES(?,?,?,?,?,?)',(oid,data.get('name','New project'),data.get('description',''),data.get('status','planning'),s['user_id'],now())); pid=cur.lastrowid; self.log(con,s,'project.created','project',pid); con.commit(); self.send_json({'id':pid},201)
        elif path=='/api/messages':
            body=data.get('body','').strip()
            if not body: con.close(); return self.send_json({'error':'Message cannot be empty'},400)
            cur=con.execute('INSERT INTO messages(org_id,sender_id,channel,body,created_at) VALUES(?,?,?,?,?)',(oid,s['user_id'],data.get('channel','general'),body,now())); self.log(con,s,'message.sent','message',cur.lastrowid); con.commit(); self.send_json({'id':cur.lastrowid},201)
        elif path.startswith('/api/projects/') and path.endswith('/tasks'):
            pid=int(path.split('/')[3]); cur=con.execute('INSERT INTO tasks(project_id,title,status,priority,assignee_id,due_at,created_at) VALUES(?,?,?,?,?,?,?)',(pid,data.get('title','New task'),'todo',data.get('priority','normal'),data.get('assignee_id') or s['user_id'],data.get('due_at'),now())); con.commit(); self.send_json({'id':cur.lastrowid},201)
        elif path=='/api/documents':
            uploaded=data.get('_file'); raw=data.get('content','')
            if uploaded:
                blob=uploaded['data']; filename=uploaded['filename']; mime=uploaded['mime'] or mimetypes.guess_type(filename)[0] or 'application/octet-stream'; title=data.get('title') or filename
            else:
                blob=base64.b64decode(raw) if data.get('encoding')=='base64' else raw.encode(); filename=None; mime=data.get('mime','text/plain'); title=data.get('title','Untitled document')
            if not blob: con.close(); return self.send_json({'error':'Choose a file or enter document contents'},400)
            cur=con.execute('INSERT INTO documents(org_id,uploader_id,title,filename,kind,mime,data,size,visibility,created_at,updated_at) VALUES(?,?,?,?,?,?,?,?,?,?,?)',(oid,s['user_id'],title,filename,data.get('kind','document'),mime,blob,len(blob),data.get('visibility','org'),now(),now())); did=cur.lastrowid; self.log(con,s,'document.uploaded','document',did); con.commit(); self.send_json({'id':did},201)
        elif path.startswith('/api/documents/') and path.endswith('/share'):
            did=int(path.split('/')[3]); token=secrets.token_urlsafe(16); con.execute('INSERT INTO document_shares(document_id,email,token,expires_at,created_at) VALUES(?,?,?,?,?)',(did,data.get('email','guest@example.test'),token,(datetime.now(timezone.utc)+timedelta(days=7)).isoformat(),now())); con.commit(); self.send_json({'url':'/shared/'+token,'token':token})
        elif path=='/api/finance/expenses':
            cur=con.execute('INSERT INTO expenses(org_id,user_id,amount,description,status,approver_id,created_at) VALUES(?,?,?,?,?,?,?)',(oid,s['user_id'],float(data.get('amount',0)),data.get('description',''), 'pending',data.get('approver_id') or s['user_id'],now())); eid=cur.lastrowid; con.execute('INSERT INTO approvals(org_id,entity_type,entity_id,stage,approver_id,status,comment,created_at,updated_at) VALUES(?,?,?,?,?,?,?,?,?)',(oid,'expense',eid,1,data.get('approver_id') or s['user_id'],'pending','',now(),now())); con.commit(); self.send_json({'id':eid},201)
        elif path.startswith('/api/finance/approvals/'):
            aid=int(path.split('/')[-1]); st=data.get('status','approved'); con.execute('UPDATE approvals SET status=?,comment=?,updated_at=? WHERE id=? AND org_id=?',(st,data.get('comment',''),now(),aid,oid)); exp=qone(con,'SELECT entity_id FROM approvals WHERE id=?',(aid,));
            if exp: con.execute('UPDATE expenses SET status=? WHERE id=? AND org_id=?',(st,exp['entity_id'],oid))
            con.commit(); self.send_json({'ok':True})
        elif path=='/api/notifications/read': con.execute('UPDATE notifications SET read=1 WHERE user_id=?',(s['user_id'],)); con.commit(); self.send_json({'ok':True})
        elif path=='/api/admin/invite':
            con.execute('INSERT INTO invitations(org_id,email,role,status,token,created_at) VALUES(?,?,?,?,?,?)',(oid,data.get('email'),data.get('role','member'),'pending',secrets.token_urlsafe(12),now())); con.commit(); self.send_json({'ok':True})
        elif path=='/api/admin/backup':
            os.makedirs('/data/backups',exist_ok=True); target='/data/backups/supporthub-'+datetime.now().strftime('%Y%m%d-%H%M%S')+'.db'; con.commit(); dest=sqlite3.connect(target); con.backup(dest); dest.close(); size=os.path.getsize(target); con.execute('INSERT INTO backups(org_id,path,size,created_at) VALUES(?,?,?,?)',(oid,target,size,now())); con.commit(); self.send_json({'ok':True,'path':target,'size':size})
        else:self.send_json({'error':'Unknown endpoint'},404)
        con.close()

if __name__=='__main__':
    init_db()
    port=int(os.environ.get('PORT','8080')); print('SupportHub listening on',port,flush=True)
    ThreadingHTTPServer(('0.0.0.0',port),Handler).serve_forever()
