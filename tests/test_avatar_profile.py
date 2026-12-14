import base64
import io
import tempfile
import unittest
from contextlib import redirect_stdout
from pathlib import Path
from unittest.mock import patch
from PIL import Image
from pydantic import ValidationError
from backend import database, auth_service
from backend.auth_schemas import UpdateProfileRequest
from backend.database_migrations_v2 import run_all_migrations
from backend.database_migrations_v3 import run_migration_v3

class AvatarProfileTest(unittest.TestCase):
    def test_profile_image(self):
        buf=io.BytesIO()
        Image.new('RGB',(192,192),(40,82,65)).save(buf,format='JPEG')
        photo='data:image/jpeg;base64,'+base64.b64encode(buf.getvalue()).decode('ascii')
        for bad in ('https://example.com/x.jpg','data:image/svg+xml;base64,AAAA','data:image/jpeg;base64,AAAA','data:image/jpeg;base64,'+'A'*12000):
            with self.assertRaises(ValidationError):
                UpdateProfileRequest(full_name='Test Member',avatar_data=bad)
        with self.assertRaises(ValidationError):
            UpdateProfileRequest(full_name='Test Member',role='super_admin')
        with tempfile.TemporaryDirectory() as folder:
            root=Path(folder)
            with patch.multiple(database,COMMUNITY_DIR=root,COMMUNITY_DB_PATH=root/'avatar_test.db',COMMUNITY_UPLOADS_DIR=root/'uploads'):
                with redirect_stdout(io.StringIO()):
                    run_all_migrations();run_migration_v3()
                with database.database_session() as conn:
                    ids=[]
                    for role in ('member','moderator','super_admin'):
                        ids.append(conn.execute('INSERT INTO users(full_name,email,role,email_verified,is_active) VALUES(?,?,?,1,1)',('Test Account',role+'@example.com',role)).lastrowid)
                for uid,role in zip(ids,('member','moderator','super_admin')):
                    result=auth_service.update_profile(uid,UpdateProfileRequest(full_name='Test Account',avatar_data=photo))
                    self.assertEqual(result.role,role)
                    self.assertTrue(result.avatar_url.startswith('data:image/jpeg;base64,'))
                    with database.database_session() as conn:
                        saved=conn.execute('SELECT avatar_url FROM users WHERE id=?',(uid,)).fetchone()[0]
                    self.assertEqual(saved,result.avatar_url)
                    changed=auth_service.update_profile(uid,UpdateProfileRequest(full_name='Changed Name'))
                    self.assertEqual(changed.avatar_url,saved)
                    removed=auth_service.update_profile(uid,UpdateProfileRequest(full_name='Changed Name',avatar_data=None))
                    self.assertIsNone(removed.avatar_url)
                    self.assertEqual(removed.role,role)
