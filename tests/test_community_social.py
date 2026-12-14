import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch
from fastapi import FastAPI, HTTPException
from fastapi.testclient import TestClient
from backend import database, community_social as social
from backend.database_migrations_v2 import run_all_migrations
from backend.database_migrations_v3 import run_migration_v3
from contextlib import redirect_stdout
import io

class CommunitySocialTest(unittest.TestCase):
    def test_social_flow(self):
        with tempfile.TemporaryDirectory() as directory:
            root=Path(directory)
            with patch.multiple(database,COMMUNITY_DIR=root,COMMUNITY_DB_PATH=root/'social.db',COMMUNITY_UPLOADS_DIR=root/'uploads'):
                with redirect_stdout(io.StringIO()):
                    run_all_migrations();run_migration_v3()
                with database.database_session() as conn:
                    social.install_schema(conn)
                    ids=[]
                    for role in ('member','member','moderator'):
                        ids.append(conn.execute('INSERT INTO users(full_name,email,role,email_verified,is_active) VALUES(?,?,?,1,1)',('Test '+str(len(ids)),str(len(ids))+'@example.com',role)).lastrowid)
                    rid=conn.execute("INSERT INTO flood_reports(user_id,latitude,longitude,location_name,severity,observed_at,status,is_hidden) VALUES(?,10.04,105.75,'Test report','unknown','2026-01-01T00:00:00Z','approved',0)",(ids[0],)).lastrowid
                # Real routes, DB transactions and authorization rules; session dependency mocked.
                actor=[None]
                def required():
                    if actor[0] is None:raise HTTPException(401)
                    return actor[0]
                app=FastAPI();app.include_router(social.router)
                app.dependency_overrides[social.get_optional_user]=lambda:actor[0]
                app.dependency_overrides[social.get_current_user]=required
                client=TestClient(app);p=f'/api/community/social/{rid}';h={'Origin':'http://localhost:3000','Content-Type':'application/json'}
                r=client.get(p);self.assertEqual(r.status_code,200);self.assertEqual(r.json()['author']['full_name'],'Test 0');self.assertNotIn('email',r.json()['author']);self.assertIn('no-store',r.headers['cache-control'])
                self.assertEqual(client.post(p+'/comments',json={'body':'Hello'},headers=h).status_code,401)
                actor[0]=SimpleNamespace(id=ids[0],role='member')
                self.assertEqual(client.put(p+'/like',headers={'Origin':'https://untrusted.example'}).status_code,403)
                self.assertEqual(client.put(p+'/like',headers=h).json()['likes'],1)
                self.assertEqual(client.put(p+'/like',headers=h).json()['likes'],1)
                self.assertEqual(client.delete(p+'/like',headers=h).json()['likes'],0)
                self.assertEqual(client.post(p+'/comments',json={'body':' '},headers=h).status_code,422)
                self.assertEqual(client.post(p+'/comments',json={'body':'Test','user_id':ids[2]},headers=h).status_code,422)
                self.assertEqual(client.post(p+'/comments',json={'body':'Bình luận thử nghiệm'},headers=h).status_code,200)
                comment=client.get(p+'/comments').json()['items'][0];self.assertEqual(comment['body'],'Bình luận thử nghiệm');self.assertTrue(comment['can_delete']);self.assertNotIn('email',comment['author'])
                cp=p+'/comments/'+str(comment['id']);actor[0]=SimpleNamespace(id=ids[1],role='member')
                self.assertEqual(client.delete(cp,headers=h).status_code,403)
                actor[0]=SimpleNamespace(id=ids[2],role='moderator');self.assertEqual(client.delete(cp,headers=h).json()['comments'],0)
                self.assertEqual(client.get(p+'/comments').json()['items'],[])
                for i in range(5):self.assertEqual(client.post(p+'/comments',json={'body':'Test '+str(i)},headers=h).status_code,200)
                self.assertEqual(client.post(p+'/comments',json={'body':'Spam'},headers=h).status_code,429)
                with database.database_session() as conn:conn.execute('UPDATE flood_reports SET is_hidden=1 WHERE id=?',(rid,))
                self.assertEqual(client.get(p).status_code,404);self.assertEqual(client.get(p+'/comments').status_code,404);self.assertEqual(client.put(p+'/like',headers=h).status_code,404)
                with database.database_session() as conn:conn.execute("UPDATE flood_reports SET is_hidden=0,status='pending' WHERE id=?",(rid,))
                self.assertEqual(client.get(p).status_code,404)
                self.assertEqual(client.get('/api/community/social/999999999999999999999').status_code,422)
