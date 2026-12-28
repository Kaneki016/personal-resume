"""Cloud HTTP/security regressions with isolated records and a fake auth provider."""
import json
import os
import sqlite3
import sys
import tempfile
import unittest
from concurrent.futures import ThreadPoolExecutor
from contextlib import contextmanager
from pathlib import Path
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from backend import cloud

class TestDatabase:
    def __init__(self, conn): self.conn = conn
    def execute(self, query, args=()):
        if query.startswith(('SELECT pg_advisory', 'SET TRANSACTION')):
            return self.conn.execute('SELECT 1')
        return self.conn.execute(query, args)
    def commit(self): self.conn.commit()

class CloudTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.path = Path(self.temp.name) / 'fixture.sqlite3'
        with sqlite3.connect(self.path) as conn:
            conn.executescript((ROOT / 'backend/schema.sql').read_text())
            conn.execute('CREATE TABLE login_attempts(bucket TEXT, attempted_at INTEGER)')
            conn.execute("INSERT INTO projects(title,category,summary,published) VALUES('Published','Client work','Example',1)")
        conn.close()
        @contextmanager
        def db():
            conn = sqlite3.connect(self.path)
            conn.row_factory = sqlite3.Row
            try:
                with conn: yield TestDatabase(conn)
            finally: conn.close()
        self.env = patch.dict(os.environ, {'APP_ORIGIN':'https://portfolio.example', 'OWNER_EMAIL':'owner@example.com', 'OWNER_USER_ID':'owner-id', 'SUPABASE_URL':'https://example.supabase.co', 'SUPABASE_SERVICE_ROLE_KEY':'fake-server-key'}, clear=True)
        self.env.start()
        self.cloud_db = patch.object(cloud, 'db', db); self.cloud_db.start()
        self.local_db = patch.object(cloud.local, 'db', db); self.local_db.start()
        self.auth = patch.object(cloud, 'supabase', side_effect=self.provider); self.mock_auth = self.auth.start()
        self.client = cloud.app.test_client()
        self.origin = 'https://portfolio.example'
    def tearDown(self):
        self.auth.stop(); self.local_db.stop(); self.cloud_db.stop(); self.env.stop(); self.temp.cleanup()
    def provider(self, path, method='GET', data=None, **kwargs):
        if path.startswith('/auth/v1/token'):
            if data['password'] != 'Example-owner-password-2026': raise cloud.SupabaseError(400)
            return {'user':{'id':'owner-id'}, 'access_token':'fake-token'}
        if path.startswith('/storage/v1/object/sign/'):
            return {'signedURL':'/object/sign/portfolio-images/example.png?token=fake'}
        return {'ok':True}
    def get(self, path): return self.client.get(path, base_url=self.origin, buffered=True)
    def post(self, path, body, csrf=None, origin=None, method='POST'):
        headers = {'Origin': origin or self.origin}
        if csrf: headers['X-CSRF-Token'] = csrf
        return self.client.open(path, method=method, json=body, base_url=self.origin, headers=headers)
    def login(self):
        response = self.post('/api/login', {'password':'Example-owner-password-2026'})
        self.assertEqual(response.status_code, 200)
        return response.json['csrf']
    def test_public_and_admin_indexing(self):
        legacy = self.client.get('/?from=resume', base_url='https://lai-yoke-yau-resume.vercel.app')
        self.assertEqual(legacy.status_code, 308)
        self.assertEqual(legacy.headers['Location'], self.origin + '/?from=resume')
        response = self.get('/')
        self.assertEqual(response.status_code,200)
        self.assertNotIn('X-Robots-Tag', response.headers)
        self.assertEqual(self.get('/admin').headers['X-Robots-Tag'], 'noindex, nofollow')
        self.assertIn(b'noindex,nofollow', self.get('/admin').data)
        self.assertEqual(self.get('/api/records').status_code,401)
        self.assertEqual(self.get('/api/backup').status_code,401)
        for path in ['/backend/cloud.py','/.env','/data/portfolio.sqlite3','/contact.html','/pricing.html']:
            self.assertEqual(self.get(path).status_code,404)
    def test_closed_signup_and_owner_only(self):
        self.assertFalse(self.get('/api/session').json['setup'])
        self.assertEqual(self.post('/api/setup',{'password':'example'}).status_code,403)
        self.mock_auth.side_effect = lambda *a,**kw: {'user':{'id':'different-user'}}
        self.assertEqual(self.post('/api/login',{'password':'example'}).status_code,403)
    def test_host_origin_csrf_and_cookie(self):
        self.assertEqual(self.client.get('/api/session',base_url='https://attacker.example').status_code,403)
        self.assertEqual(self.post('/api/login',{'password':'x'},origin='https://attacker.example').status_code,403)
        response = self.post('/api/login',{'password':'Example-owner-password-2026'})
        for flag in ['Secure','HttpOnly','SameSite=Strict']: self.assertIn(flag,response.headers['Set-Cookie'])
        self.assertEqual(self.post('/api/jobs',{}).status_code,403)
    def test_login_rate_limit(self):
        for _ in range(10): self.assertEqual(self.post('/api/login',{'password':'wrong'}).status_code,401)
        self.assertEqual(self.post('/api/login',{'password':'wrong'}).status_code,429)
    def test_financial_records_and_backup(self):
        csrf=self.login()
        job=self.post('/api/jobs',{'name':'Fixture','client':'Example','fee':'3000'},csrf).json['id']
        invoice=self.post('/api/invoices',{'job_id':job,'number':'QA-1','issue_date':'2026-09-27','due_date':'2026-10-11','amount':'1500'},csrf).json['id']
        self.assertEqual(self.post('/api/payments',{'invoice_id':invoice,'date':'2026-09-27','amount':'750','method':'Transfer'},csrf).status_code,200)
        self.assertEqual(self.post('/api/expenses',{'date':'2026-09-27','payee':'Example','category':'Tools','amount':'200','business_percent':50},csrf).status_code,200)
        summary=self.get('/api/records?year=2026').json['summary']
        self.assertEqual((summary['received'],summary['expenses'],summary['net_cash'],summary['outstanding']),(75000,10000,65000,75000))
        backup=self.get('/api/backup')
        self.assertEqual(backup.json['format'],'portfolio-postgres-v1')
        self.assertNotIn('sessions',backup.json['tables'])
        self.assertNotIn('settings',backup.json['tables'])
        self.assertIn(b'750.00',self.get('/api/export?type=payments&year=2026').data)
    def invoice_setup(self, csrf):
        data={**cloud.local.billing.DEFAULTS,'bank':'Example Bank','account':'TEST-ACCOUNT-ONLY','holder':'Example Owner'}
        self.assertEqual(self.post('/api/invoice-settings',data,csrf,method='PUT').status_code,200)
        return data
    def invoice_payload(self, key='request-test-00000001'):
        return {'request_key':key,'client':'Client <script>alert(1)</script>', 'project':'Website',
                'amount':'1500.25','description':'50% deposit\nDevelopment & setup',
                'issue_date':'2026-09-28','due_date':'2026-10-12'}
    def test_invoice_generator_numbering_retries_and_payments(self):
        csrf=self.login();self.invoice_setup(csrf)
        payload=self.invoice_payload()
        first=self.post('/api/invoices/generate',payload,csrf)
        self.assertEqual(first.status_code,200,first.json)
        self.assertEqual(first.json['number'],'INV-000001')
        self.assertEqual(self.post('/api/invoices/generate',payload,csrf).json,first.json)
        self.assertEqual(self.post('/api/invoices/generate',{**payload,'amount':'200'},csrf).status_code,400)
        second=self.post('/api/invoices/generate',self.invoice_payload('request-test-00000002'),csrf)
        self.assertEqual(second.json['number'],'INV-000002')
        records=self.get('/api/records?year=2026').json
        self.assertEqual(len(records['jobs']),1)
        self.assertEqual(records['jobs'][0]['fee_known'],0)
        self.assertEqual(records['summary']['received'],0)
        ident=first.json['id']
        self.assertEqual(self.post('/api/payments',{'invoice_id':ident,'date':'2026-09-28','amount':'500','method':'Transfer'},csrf).status_code,200)
        html=self.get(f'/api/invoices/{ident}/print')
        self.assertIn(b'RM 1,000.25',html.data)
        self.assertIn(b'RM 500.00',html.data)
        self.assertIn(b'Client &lt;script&gt;',html.data)
        self.assertNotIn(b'<script>alert(1)</script>',html.data)
        self.assertEqual(html.headers['X-Robots-Tag'],'noindex, nofollow')
        self.assertEqual(html.headers['Cache-Control'],'no-store')
        backup=self.get('/api/backup').json['tables']
        self.assertEqual(len(backup['invoice_documents']),2)
        self.assertEqual(backup['invoice_counter'][0]['value'],2)
        self.assertEqual(backup['invoice_settings'][0]['id'],'issuer')
    def test_invoice_snapshot_void_and_collision(self):
        csrf=self.login();settings=self.invoice_setup(csrf)
        job=self.post('/api/jobs',{'name':'Website','client':'Existing','fee':'3000'},csrf).json['id']
        legacy=self.post('/api/invoices',{'job_id':job,'number':'INV-000042','issue_date':'2026-09-28','due_date':'2026-10-12','amount':'50'},csrf)
        self.assertEqual(legacy.status_code,200)
        self.assertEqual(self.get(f"/api/invoices/{legacy.json['id']}/print").status_code,200)
        payload={**self.invoice_payload(),'client':'Existing'}
        generated=self.post('/api/invoices/generate',payload,csrf).json
        self.assertEqual(generated['number'],'INV-000043')
        record=next(i for i in self.get('/api/records').json['invoices'] if i['id']==generated['id'])
        update={k:record[k] for k in ('job_id','number','issue_date','due_date','description')}
        update.update(amount='1500.25',void=0)
        self.assertEqual(self.post('/api/invoices/'+str(record['id']),{**update,'amount':'1'},csrf,method='PUT').status_code,400)
        self.assertEqual(self.post('/api/invoices/'+str(record['id']),{**update,'void':1},csrf,method='PUT').status_code,200)
        self.post('/api/jobs/'+str(job),{'name':'Renamed','client':'New client','fee':'3000'},csrf,method='PUT')
        self.post('/api/invoice-settings',{**settings,'account':'CHANGED-ACCOUNT'},csrf,method='PUT')
        html=self.get(f"/api/invoices/{record['id']}/print").data
        for expected in (b'TEST-ACCOUNT-ONLY',b'Existing',b'Website',b'VOID'):
            self.assertIn(expected,html)
        self.assertNotIn(b'CHANGED-ACCOUNT',html)
        self.assertEqual(self.post('/api/invoices/generate',self.invoice_payload('request-test-00000003'),csrf).json['number'],'INV-000044')
    def test_invoice_auth_validation_and_atomic_rollback(self):
        payload=self.invoice_payload()
        self.assertEqual(self.post('/api/invoices/generate',payload).status_code,401)
        self.assertEqual(self.get('/api/invoice-settings').status_code,401)
        self.assertEqual(self.get('/api/invoices/1/print').status_code,401)
        csrf=self.login()
        self.assertEqual(self.post('/api/invoices/generate',payload,csrf).status_code,400)
        self.invoice_setup(csrf)
        self.assertEqual(self.post('/api/invoices/generate',payload).status_code,403)
        for changes in [{'amount':'0'},{'amount':'1.001'},{'amount':'NaN'},{'client':''},{'description':''},{'due_date':'2026-01-01'}]:
            self.assertEqual(self.post('/api/invoices/generate',{**payload,**changes},csrf).status_code,400)
        actual_audit=cloud.local.audit
        def fail_invoice(*args):
            if args[2]=='invoices':raise RuntimeError('Simulated failure after inserts')
            return actual_audit(*args)
        with patch.object(cloud.local,'audit',side_effect=fail_invoice):
            self.assertEqual(self.post('/api/invoices/generate',payload,csrf).status_code,500)
        records=self.get('/api/records').json
        self.assertEqual(records['jobs'],[])
        self.assertEqual(records['invoices'],[])
        self.assertEqual(self.post('/api/invoices/generate',payload,csrf).json['number'],'INV-000001')
        self.assertNotIn(b'TEST-ACCOUNT-ONLY',self.get('/').data)
    def test_concurrent_invoice_requests(self):
        csrf=self.login();self.invoice_setup(csrf)
        token=self.client.get_cookie('portfolio_session',domain='portfolio.example').value
        def generate(index):
            client=cloud.app.test_client()
            client.set_cookie('portfolio_session',token,domain='portfolio.example')
            response=client.post('/api/invoices/generate',base_url=self.origin,
                headers={'Origin':self.origin,'X-CSRF-Token':csrf},
                json=self.invoice_payload(f'parallel-request-{index:08d}'))
            self.assertEqual(response.status_code,200,response.json)
            return response.json['number']
        with ThreadPoolExecutor(max_workers=4) as executor:
            numbers=list(executor.map(generate,[0,0,0,0,1,2,3,4]))
        self.assertEqual(len(set(numbers)),5)
        self.assertEqual(len(set(numbers[:4])),1)
        self.assertEqual(set(numbers),{f'INV-{n:06d}' for n in range(1,6)})
    def test_draft_and_image_privacy(self):
        csrf=self.login()
        name='a'*32+'.png'
        draft={'title':'Draft','category':'Client work','summary':'Draft summary','image':'/media/'+name,'published':0}
        ident=self.post('/api/projects',draft,csrf).json['id']
        self.post('/api/logout',{},csrf)
        self.assertEqual(len(self.get('/api/public/projects').json),1)
        self.assertEqual(self.get('/media/'+name).status_code,404)
        csrf=self.login()
        draft['published']=1
        self.assertEqual(self.post('/api/projects/'+str(ident),draft,csrf,method='PUT').status_code,200)
        self.post('/api/logout',{},csrf)
        self.assertEqual(self.get('/media/'+name).status_code,302)
    def test_password_change_clears_sessions(self):
        csrf=self.login()
        response=self.post('/api/password',{'current':'Example-owner-password-2026','password':'Another-secure-password-2026'},csrf)
        self.assertEqual(response.status_code,200)
        self.assertFalse(self.get('/api/session').json['authenticated'])

    def test_project_galleries_and_private_screenshots(self):
        csrf=self.login()
        cover='/media/'+'a'*32+'.png'
        second='/media/'+'b'*32+'.png'
        draft={'title':'Gallery','category':'Client work','summary':'Two screenshots','image':cover,'screenshots':[cover,second], 'published':0}
        ident=self.post('/api/projects',draft,csrf).json['id']
        other=self.post('/api/projects',{'title':'Other','category':'Personal','summary':'Different project','screenshots':['/assets/images/project/project-1.jpg'],'published':1},csrf).json['id']
        self.post('/api/logout',{},csrf)
        self.assertEqual(self.get(second).status_code,404)
        self.assertNotIn(ident,[p['id'] for p in self.get('/api/public/projects').json])
        csrf=self.login()
        draft['published']=1
        self.assertEqual(self.post('/api/projects/'+str(ident),draft,csrf,method='PUT').status_code,200)
        # Legacy clients omitting screenshots preserve the saved gallery.
        del draft['screenshots']
        self.assertEqual(self.post('/api/projects/'+str(ident),draft,csrf,method='PUT').status_code,200)
        public={p['id']:p for p in self.get('/api/public/projects').json}
        self.assertEqual(public[ident]['screenshots'],[cover,second])
        self.assertEqual(public[other]['screenshots'],['/assets/images/project/project-1.jpg'])
        for invalid in [['javascript:alert(1)'], ['/assets/images/../../.env'], 'not an array', [cover]*21]:
            self.assertEqual(self.post('/api/projects/'+str(ident),{**draft,'screenshots':invalid},csrf,method='PUT').status_code,400)
        self.post('/api/logout',{},csrf)
        self.assertEqual(self.get(second).status_code,302)
        csrf=self.login()
        self.post('/api/projects/'+str(ident),{**draft,'published':0},csrf,method='PUT')
        self.post('/api/logout',{},csrf)
        self.assertEqual(self.get(second).status_code,404)

    def test_site_content_permissions_revisions_and_rendering(self):
        self.assertEqual(self.get('/api/site-content').status_code,401)
        self.assertEqual(self.post('/api/site-content/profile',{},method='PUT').status_code,401)
        csrf=self.login()
        content=self.get('/api/site-content').json
        profile=content['sections']['profile']
        profile.update(name='Updated Owner',headline='A new headline',seo_title='Updated SEO <script>unsafe</script>')
        body={'content':profile,'revision':content['revisions']['profile']}
        self.assertEqual(self.post('/api/site-content/profile',body,method='PUT').status_code,403)
        saved=self.post('/api/site-content/profile',body,csrf,method='PUT')
        self.assertEqual(saved.status_code,200)
        self.assertEqual(self.post('/api/site-content/profile',body,csrf,method='PUT').status_code,409)
        html=self.get('/').data.decode()
        self.assertIn('Updated Owner',html)
        self.assertIn('A new headline',html)
        self.assertIn('&lt;script&gt;unsafe&lt;/script&gt;',html)
        self.assertNotIn('<script>unsafe</script>',html)
        self.assertIn('site_content',self.get('/api/backup').json['tables'])
        self.assertIn('site_content',[a['entity'] for a in self.get('/api/audit').json])

    def test_site_collections_visibility_and_image_access(self):
        csrf=self.login()
        path='/media/'+'c'*32+'.png'
        photos=[{'title':'Private event','group':'Events','image':path,'visible':False}]
        response=self.post('/api/site-content/photos',{'revision':0,'content':photos},csrf,method='PUT')
        self.assertEqual(response.status_code,200)
        self.post('/api/logout',{},csrf)
        self.assertEqual(self.get(path).status_code,404)
        self.assertNotIn('Private event',self.get('/').data.decode())
        csrf=self.login();photos[0]['visible']=True
        self.assertEqual(self.post('/api/site-content/photos',{'revision':1,'content':photos},csrf,method='PUT').status_code,200)
        self.post('/api/logout',{},csrf)
        self.assertEqual(self.get(path).status_code,302)
        self.assertIn('Private event',self.get('/').data.decode())
        csrf=self.login();page=self.get('/api/site-content').json['sections']['page'];page['show_photos']=False
        self.post('/api/site-content/page',{'revision':0,'content':page},csrf,method='PUT')
        self.post('/api/logout',{},csrf)
        self.assertEqual(self.get(path).status_code,404)

    def test_site_content_rejects_unsafe_links_and_oversize_lists(self):
        csrf=self.login()
        contact=self.get('/api/site-content').json['sections']['contact']
        for url in ['javascript:alert(1)','data:text/html,test','//attacker.example','https://user:pass@example.com']:
            response=self.post('/api/site-content/contact',{'revision':0,'content':{**contact,'linkedin':url}},csrf,method='PUT')
            self.assertEqual(response.status_code,400)
        self.assertEqual(self.post('/api/site-content/photos',{'revision':0,'content':[{}]*81},csrf,method='PUT').status_code,400)
        self.assertEqual(self.post('/api/site-content/unknown',{'revision':0,'content':{}},csrf,method='PUT').status_code,404)

    def test_journey_auth_csrf_and_origin(self):
        self.assertEqual(self.get('/api/journey').status_code,401)
        self.assertEqual(self.post('/api/journey/years/2026',{'theme':'Focus'},method='PUT').status_code,401)
        self.assertEqual(self.post('/api/journey/entries',{'year':2026,'kind':'learned','title':'T','summary':'S'}).status_code,401)
        self.assertEqual(self.post('/api/journey/entries/1',{'year':2026,'kind':'learned','title':'T','summary':'S'},method='PUT').status_code,401)
        self.assertEqual(self.post('/api/journey/entries/1',{},method='DELETE').status_code,401)
        csrf=self.login()
        self.assertEqual(self.post('/api/journey/years/2026',{'theme':'Focus'},method='PUT').status_code,403)
        self.assertEqual(self.post('/api/journey/entries',{'year':2026,'kind':'learned','title':'T','summary':'S'}).status_code,403)
        self.assertEqual(self.post('/api/journey/entries',{'year':2026,'kind':'learned','title':'T','summary':'S'},csrf,origin='https://attacker.example').status_code,403)
        self.assertEqual(self.post('/api/journey/entries/1',{},method='DELETE').status_code,403)
        self.assertEqual(self.get('/journey-editor.js').headers['X-Robots-Tag'],'noindex, nofollow')

    def test_journey_hybrid_privacy_and_image_access(self):
        csrf=self.login()
        priv_entry_img='/media/'+'1'*32+'.png'
        pub_entry_img='/media/'+'2'*32+'.png'
        year_img='/media/'+'3'*32+'.png'
        # Private year overview + private entry + public entry in 2026
        yr=self.post('/api/journey/years/2026',{'theme':'Secret Theme','summary':'Private reflection','highlights':'Point A','photos':[year_img],'published':0},csrf,method='PUT')
        self.assertEqual(yr.status_code,200,yr.json)
        priv_id=self.post('/api/journey/entries',{'year':2026,'entry_date':'2026-03','kind':'reflection','title':'Private note','summary':'Only owner','images':[priv_entry_img],'published':0},csrf).json['id']
        pub_id=self.post('/api/journey/entries',{'year':2026,'entry_date':'2026-06-15','kind':'learned','title':'Learned SQL','summary':'Deepened indexing','tags':'sql,postgres','images':[pub_entry_img],'published':1},csrf).json['id']
        # Private-only year 2025 should not appear publicly
        self.post('/api/journey/years/2025',{'theme':'Hidden 2025','published':0},csrf,method='PUT')
        self.post('/api/journey/entries',{'year':2025,'kind':'done','title':'Hidden 2025 win','summary':'Secret','published':0},csrf)

        self.post('/api/logout',{},csrf)
        pub=self.get('/api/public/journey').json
        self.assertEqual([y['year'] for y in pub['years']],[2026])
        self.assertIsNone(pub['years'][0]['overview'])
        self.assertEqual([e['id'] for e in pub['years'][0]['entries']],[pub_id])
        self.assertEqual(pub['stats'],{'years_count':1,'learned_count':1,'done_count':0,'reflection_count':0,'total_entries':1,'goals_total':0,'goals_achieved':0})
        self.assertEqual(self.get(priv_entry_img).status_code,404)
        self.assertEqual(self.get(year_img).status_code,404)
        self.assertEqual(self.get(pub_entry_img).status_code,302)

        # Publish the 2026 overview and private entry
        csrf=self.login()
        owner=self.get('/api/journey').json
        self.assertEqual(owner['stats']['private_count'],2)
        self.assertEqual(self.post('/api/journey/years/2026',{'theme':'Public Theme','summary':'Open summary','highlights':'Shipped v1','photos':[year_img],'published':1},csrf,method='PUT').status_code,200)
        self.assertEqual(self.post(f'/api/journey/entries/{priv_id}',{'year':2026,'entry_date':'2026-03','kind':'reflection','title':'Public note','summary':'Shared','images':[priv_entry_img],'published':1},csrf,method='PUT').status_code,200)
        self.post('/api/logout',{},csrf)
        pub2=self.get('/api/public/journey').json
        self.assertEqual(pub2['years'][0]['overview']['theme'],'Public Theme')
        self.assertEqual(len(pub2['years'][0]['entries']),2)
        self.assertEqual(self.get(priv_entry_img).status_code,302)
        self.assertEqual(self.get(year_img).status_code,302)

        # Unpublish overview -> year photo becomes private again
        csrf=self.login()
        self.assertEqual(self.post('/api/journey/years/2026',{'theme':'Public Theme','photos':[year_img],'published':0},csrf,method='PUT').status_code,200)
        self.post('/api/logout',{},csrf)
        self.assertEqual(self.get(year_img).status_code,404)

    def test_journey_validation_crud_backup_and_csv(self):
        csrf=self.login()
        self.assertEqual(self.post('/api/journey/years/1800',{'theme':'Bad'},csrf,method='PUT').status_code,400)
        self.assertEqual(self.post('/api/journey/years/2026',{'photos':['/media/'+'a'*32+'.png']*13},csrf,method='PUT').status_code,400)
        base={'year':2026,'kind':'learned','title':'Valid','summary':'Valid summary'}
        for bad in [
            {**base,'year':1800},
            {**base,'entry_date':'2025-05'},
            {**base,'entry_date':'2026-13'},
            {**base,'kind':'invalid'},
            {**base,'link':'javascript:alert(1)'},
            {**base,'images':['/assets/images/../../.env']},
            {**base,'images':['/media/'+'a'*32+'.png']*9},
        ]:
            self.assertEqual(self.post('/api/journey/entries',bad,csrf).status_code,400,bad)
        created=self.post('/api/journey/entries',{**base,'title':'=SUM(A1)','entry_date':'2026-08','tags':'excel, safety'},csrf)
        self.assertEqual(created.status_code,200)
        ident=created.json['id']
        self.assertEqual(self.post(f'/api/journey/entries/{ident}',{**base,'title':'@danger','entry_date':'2026-08-20'},csrf,method='PUT').status_code,200)
        backup=self.get('/api/backup').json['tables']
        self.assertIn('journey_years',backup)
        self.assertIn('journey_entries',backup)
        self.assertEqual(len(backup['journey_entries']),1)
        csv_resp=self.get('/api/export?type=journey&year=2026')
        self.assertEqual(csv_resp.status_code,200)
        self.assertIn(b"'@danger",csv_resp.data)
        self.assertNotIn(b'currency',csv_resp.data)
        # Delete existing entry & verify 404 on missing entry
        self.assertEqual(self.client.delete(f'/api/journey/entries/{ident}',base_url=self.origin,headers={'Origin':self.origin,'X-CSRF-Token':csrf}).status_code,200)
        self.assertEqual(self.client.delete(f'/api/journey/entries/{ident}',base_url=self.origin,headers={'Origin':self.origin,'X-CSRF-Token':csrf}).status_code,404)
        self.assertEqual(self.post('/api/jobs/999',{},csrf,method='DELETE').status_code,405)
        audit_actions=[(a['entity'],a['action']) for a in self.get('/api/audit').json]
        for expected in [('journey_entries','create'),('journey_entries','update'),('journey_entries','delete')]:
            self.assertIn(expected,audit_actions)

    def test_journey_public_page_and_homepage_preview(self):
        csrf=self.login()
        self.post('/api/journey/years/2026',{'theme':'Building <script>bad()</script>','summary':'Public year summary','highlights':'Shipped X','published':1},csrf,method='PUT')
        self.post('/api/journey/entries',{'year':2026,'entry_date':'2026-04','kind':'learned','title':'Learned <b>Rust</b>','summary':'Memory safety','details':'Ownership rules','tags':'rust','published':1},csrf)
        self.post('/api/journey/entries',{'year':2026,'entry_date':'2026-05','kind':'reflection','title':'SECRET PRIVATE NOTE','summary':'Must stay hidden','published':0},csrf)
        self.post('/api/logout',{},csrf)
        page=self.get('/journey')
        self.assertEqual(page.status_code,200)
        self.assertNotIn('X-Robots-Tag',page.headers)
        html=page.data.decode()
        self.assertIn('aria-current="page"',html)
        self.assertIn('Building &lt;script&gt;bad()&lt;/script&gt;',html)
        self.assertNotIn('<script>bad()</script>',html)
        self.assertIn('Learned &lt;b&gt;Rust&lt;/b&gt;',html)
        self.assertNotIn('SECRET PRIVATE NOTE',html)
        home=self.get('/').data.decode()
        self.assertIn('id="journey"',home)
        self.assertIn('/journey?year=2026',home)
        self.assertNotIn('SECRET PRIVATE NOTE',home)
        self.assertNotIn('RM ',home)

    def test_journey_goals_crud_privacy_export_and_rendering(self):
        # Auth, CSRF, and Origin enforcement
        payload={'year':2026,'title':'Ship v2','category':'Career','target':'Launch publicly','status':'planned','review':'','published':0}
        self.assertEqual(self.post('/api/journey/goals',payload).status_code,401)
        self.assertEqual(self.post('/api/journey/goals/1',payload,method='PUT').status_code,401)
        self.assertEqual(self.post('/api/journey/goals/1',{},method='DELETE').status_code,401)
        csrf=self.login()
        self.assertEqual(self.post('/api/journey/goals',payload).status_code,403)
        self.assertEqual(self.post('/api/journey/goals',payload,csrf,origin='https://attacker.example').status_code,403)
        self.assertEqual(self.post('/api/journey/goals/1',{},method='DELETE').status_code,403)

        # Validation rejects invalid status, empty title, invalid year
        for bad in [
            {**payload,'status':'unknown'},
            {**payload,'title':'   '},
            {**payload,'year':1800},
            {**payload,'position':1000},
        ]:
            self.assertEqual(self.post('/api/journey/goals',bad,csrf).status_code,400,bad)

        # Create private goal + public goal (including a goal-only year 2027)
        priv_id=self.post('/api/journey/goals',{**payload,'title':'PRIVATE GOAL SECRET','review':'Keep hidden'},csrf).json['id']
        pub_id=self.post('/api/journey/goals',{
            'year':2027,'title':'Build <script>xss()</script> tool','category':'Learning',
            'target':'Ship 1 usable app','status':'achieved','review':'Completed <b>well</b>','published':1,
        },csrf).json['id']
        # Update title to formula string after checking CSV later, or test formula goal separately
        csv_goal_id=self.post('/api/journey/goals',{
            'year':2026,'title':'=SUM(A1)','status':'partial','review':'@formula','published':0,
        },csrf).json['id']

        owner=self.get('/api/journey').json
        self.assertEqual(owner['stats']['goals_total'],3)
        self.assertEqual(owner['stats']['goals_achieved'],1)
        self.assertEqual(owner['stats']['goals_private'],2)

        # Public API & /journey & / hide private goals, show public goal-only year 2027 escaped
        self.post('/api/logout',{},csrf)
        pub=self.get('/api/public/journey').json
        self.assertEqual([y['year'] for y in pub['years']],[2027])
        self.assertEqual(pub['stats']['goals_total'],1)
        self.assertEqual(pub['stats']['goals_achieved'],1)
        self.assertEqual([g['id'] for g in pub['years'][0]['goals']],[pub_id])

        journey_html=self.get('/journey').data.decode()
        self.assertNotIn('PRIVATE GOAL SECRET',journey_html)
        self.assertIn('Build &lt;script&gt;xss()&lt;/script&gt; tool',journey_html)
        self.assertNotIn('<script>xss()</script>',journey_html)
        self.assertIn('Completed &lt;b&gt;well&lt;/b&gt;',journey_html)
        self.assertIn('data-filter-kind="goals"',journey_html)
        self.assertIn('1/1 achieved',journey_html)

        home_html=self.get('/').data.decode()
        self.assertIn('Goals: 1/1 achieved',home_html)
        self.assertNotIn('PRIVATE GOAL SECRET',home_html)

        # Backup, CSV export formula escaping, update, delete, audit
        csrf=self.login()
        self.assertEqual(self.post(f'/api/journey/goals/{priv_id}',{**payload,'status':'dropped','review':'Pivoted'},csrf,method='PUT').status_code,200)
        backup=self.get('/api/backup').json['tables']
        self.assertIn('journey_goals',backup)
        self.assertEqual(len(backup['journey_goals']),3)
        csv_resp=self.get('/api/export?type=goals&year=2026')
        self.assertEqual(csv_resp.status_code,200)
        self.assertIn(b"'=SUM(A1)",csv_resp.data)
        self.assertIn(b"'@formula",csv_resp.data)
        self.assertNotIn(b'currency',csv_resp.data)

        self.assertEqual(self.client.delete(f'/api/journey/goals/{csv_goal_id}',base_url=self.origin,headers={'Origin':self.origin,'X-CSRF-Token':csrf}).status_code,200)
        self.assertEqual(self.client.delete(f'/api/journey/goals/{csv_goal_id}',base_url=self.origin,headers={'Origin':self.origin,'X-CSRF-Token':csrf}).status_code,404)
        audit_actions=[(a['entity'],a['action']) for a in self.get('/api/audit').json]
        for expected in [('journey_goals','create'),('journey_goals','update'),('journey_goals','delete')]:
            self.assertIn(expected,audit_actions)

    def test_ui_ssr_projects_a11y_and_static_caching(self):
        csrf=self.login()
        self.post('/api/projects',{'title':'Draft Secret','category':'Client','summary':'Should not SSR','published':0},csrf)
        self.post('/api/projects',{'title':'Public App','category':'Client','summary':'SSR visible','image':'/assets/images/project/project-1.jpg','screenshots':['/assets/images/project/project-1.jpg','/assets/images/project/project-2.jpg'],'published':1},csrf)
        self.post('/api/journey/entries',{'year':2026,'entry_date':'2026-08','kind':'done','title':'Single year win','summary':'One year only','published':1},csrf)
        self.post('/api/logout',{},csrf)

        home_resp=self.get('/')
        self.assertEqual(home_resp.status_code,200)
        self.assertEqual(home_resp.headers['Cache-Control'],'no-store')
        home=home_resp.data.decode()
        self.assertIn('Public App',home)
        self.assertNotIn('Draft Secret',home)
        self.assertIn('aria-label="View screenshots (2) — Public App"',home)
        self.assertIn('fetchpriority="high"',home)
        self.assertIn('fonts.googleapis.com/css2?',home)
        self.assertIn('journey-preview-single',home)

        journey_resp=self.get('/journey')
        self.assertEqual(journey_resp.headers['Cache-Control'],'no-store')
        journey_html=journey_resp.data.decode()
        self.assertNotIn('aria-label="Filter by year"',journey_html)

        # Static public assets should be cached; private/API routes remain no-store
        for path in ['/styles.css','/portfolio.css','/portfolio.js','/journey.js']:
            r=self.get(path)
            self.assertEqual(r.status_code,200)
            self.assertEqual(r.headers['Cache-Control'],'public, max-age=3600, stale-while-revalidate=86400')
        self.assertEqual(self.get('/admin').headers['Cache-Control'],'no-store')
        self.assertEqual(self.get('/api/public/projects').headers['Cache-Control'],'no-store')

        # Adding a second public year restores the year filter bar
        csrf=self.login()
        self.post('/api/journey/entries',{'year':2025,'entry_date':'2025-05','kind':'learned','title':'Earlier year win','summary':'Second year','published':1},csrf)
        self.post('/api/logout',{},csrf)
        self.assertIn('aria-label="Filter by year"',self.get('/journey').data.decode())
        self.assertNotIn('journey-preview-single',self.get('/').data.decode())

    def test_goal_progress_updates_privacy_and_journey_sync(self):
        # Auth, CSRF, and Origin enforcement
        self.assertEqual(self.post('/api/journey/goals/1/updates',{'progress':50,'learned':'x'}).status_code,401)
        self.assertEqual(self.post('/api/journey/goal-updates/1',{},method='DELETE').status_code,401)
        csrf=self.login()
        self.assertEqual(self.post('/api/journey/goals/1/updates',{'progress':50,'learned':'x'}).status_code,403)
        self.assertEqual(self.post('/api/journey/goals/1/updates',{'progress':50,'learned':'x'},csrf,origin='https://attacker.example').status_code,403)
        self.assertEqual(self.post('/api/journey/goal-updates/1',{},method='DELETE').status_code,403)

        # Missing goal returns 404
        self.assertEqual(self.post('/api/journey/goals/999/updates',{'progress':40,'learned':'Test'},csrf).status_code,404)

        # Create a PUBLIC goal (status=planned, published=1)
        gid=self.post('/api/journey/goals',{
            'year':2026,'title':'Master PostgreSQL','category':'Database',
            'target':'Build 2 production schemas','status':'planned','published':1,
        },csrf).json['id']

        # Validation rejects invalid progress, empty learned, bad date
        for bad in [
            {'progress':101,'learned':'Too high'},
            {'progress':-1,'learned':'Too low'},
            {'progress':40,'learned':'   '},
            {'progress':40,'learned':'Bad date','recorded_date':'2026/05/01'},
        ]:
            self.assertEqual(self.post(f'/api/journey/goals/{gid}/updates',bad,csrf).status_code,400,bad)

        # Log first progress update with log_to_journey=1
        u1=self.post(f'/api/journey/goals/{gid}/updates',{
            'recorded_date':'2026-04-10','progress':45,
            'learned':'Mastered Postgres RLS','log_to_journey':1,
        },csrf)
        self.assertEqual(u1.status_code,200,u1.json)
        self.assertEqual(u1.json['status'],'in_progress')
        self.assertIsNotNone(u1.json['journey_entry_id'])

        owner=self.get('/api/journey').json
        y2026=next(y for y in owner['years'] if y['year']==2026)
        goal=y2026['goals'][0]
        self.assertEqual(goal['progress'],45)
        self.assertEqual(goal['status'],'in_progress')
        self.assertEqual(len(goal['updates']),1)
        self.assertEqual(goal['updates'][0]['learned'],'Mastered Postgres RLS')
        self.assertEqual(y2026['goal_summary']['avg_progress'],45)
        self.assertEqual(y2026['goal_summary']['updates_count'],1)
        self.assertEqual(owner['stats']['goal_updates_total'],1)

        # Synced journey entry must be PRIVATE (published=0) and kind=learned
        synced=next(e for e in y2026['entries'] if e['id']==u1.json['journey_entry_id'])
        self.assertEqual(synced['kind'],'learned')
        self.assertEqual(synced['published'],0)

        # Strict public privacy: progress, updates, learned text, and synced entry MUST NOT leak
        self.post('/api/logout',{},csrf)
        pub=self.get('/api/public/journey').json
        pub_goal=pub['years'][0]['goals'][0]
        self.assertEqual(pub_goal['title'],'Master PostgreSQL')
        self.assertEqual(pub_goal['status'],'in_progress')
        self.assertNotIn('progress',pub_goal)
        self.assertNotIn('updates',pub_goal)
        self.assertNotIn('avg_progress',pub['years'][0]['goal_summary'])
        self.assertNotIn('updates_count',pub['years'][0]['goal_summary'])
        self.assertNotIn('goal_updates_total',pub['stats'])
        self.assertEqual(pub['years'][0]['entries'],[])

        j_html=self.get('/journey').data.decode()
        self.assertIn('Master PostgreSQL',j_html)
        self.assertNotIn('45%',j_html)
        self.assertNotIn('Mastered Postgres RLS',j_html)

        # Second check-in at 100% auto-promotes status to achieved
        csrf=self.login()
        u2=self.post(f'/api/journey/goals/{gid}/updates',{
            'recorded_date':'2026-12-01','progress':100,
            'learned':'Completed both schemas in prod',
        },csrf)
        self.assertEqual(u2.status_code,200,u2.json)
        self.assertEqual(u2.json['status'],'achieved')

        # Backup includes journey_goal_updates; goals CSV includes progress
        backup=self.get('/api/backup').json['tables']
        self.assertIn('journey_goal_updates',backup)
        self.assertEqual(len(backup['journey_goal_updates']),2)
        csv_resp=self.get('/api/export?type=goals&year=2026')
        self.assertIn(b'progress',csv_resp.data)
        self.assertIn(b',100,',csv_resp.data)

        # Delete single update (200 then 404); delete parent goal cascades
        self.assertEqual(self.client.delete(f"/api/journey/goal-updates/{u1.json['id']}",base_url=self.origin,headers={'Origin':self.origin,'X-CSRF-Token':csrf}).status_code,200)
        self.assertEqual(self.client.delete(f"/api/journey/goal-updates/{u1.json['id']}",base_url=self.origin,headers={'Origin':self.origin,'X-CSRF-Token':csrf}).status_code,404)
        self.assertEqual(self.client.delete(f'/api/journey/goals/{gid}',base_url=self.origin,headers={'Origin':self.origin,'X-CSRF-Token':csrf}).status_code,200)
        self.assertEqual(self.get('/api/backup').json['tables']['journey_goal_updates'],[])

if __name__ == '__main__': unittest.main()
