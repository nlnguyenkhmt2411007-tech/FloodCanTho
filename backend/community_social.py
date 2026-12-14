"""Social interactions on approved public flood reports only."""
import json
import unicodedata
from typing import Annotated
from fastapi import APIRouter, Depends, HTTPException, Request, Query, Path
from fastapi.responses import JSONResponse
from backend.database import database_session
from backend.auth_dependencies import get_optional_user, get_current_user, require_trusted_origin

router = APIRouter(prefix='/api/community/social', tags=['Community social'])
Id = Annotated[int, Path(ge=1, le=9223372036854775807)]
HEADERS = {'Cache-Control':'no-store, private','X-Content-Type-Options':'nosniff','Referrer-Policy':'no-referrer'}

def install_schema(conn):
    # No changes to existing report, user, or authorization columns.
    conn.execute('''CREATE TABLE IF NOT EXISTS community_reactions (
        report_id INTEGER NOT NULL REFERENCES flood_reports(id) ON DELETE CASCADE,
        user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
        created_at TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%SZ','now')),
        PRIMARY KEY(report_id,user_id))''')
    conn.execute('''CREATE TABLE IF NOT EXISTS community_comments (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        report_id INTEGER NOT NULL REFERENCES flood_reports(id) ON DELETE CASCADE,
        user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
        body TEXT NOT NULL CHECK(length(body) BETWEEN 1 AND 1000),
        created_at TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%SZ','now')),
        deleted_at TEXT, deleted_by INTEGER REFERENCES users(id) ON DELETE SET NULL)''')
    conn.execute('CREATE INDEX IF NOT EXISTS idx_community_comments_report ON community_comments(report_id,deleted_at,id)')
    conn.execute('CREATE INDEX IF NOT EXISTS idx_community_comments_rate ON community_comments(user_id,created_at)')

def fail(code, message):
    raise HTTPException(code, message, headers=HEADERS)

def visible_report(conn, report_id):
    row = conn.execute('''SELECT r.id,r.created_at,u.full_name,u.avatar_url
        FROM flood_reports r LEFT JOIN users u ON u.id=r.user_id AND u.is_active=1 AND u.email_verified=1
        WHERE r.id=? AND r.status='approved' AND r.is_hidden=0''',(report_id,)).fetchone()
    if row is None: fail(404,'Report unavailable.')
    return row

def author(row):
    return {'full_name': row['full_name'] or 'Thành viên cộng đồng', 'avatar_url': row['avatar_url'] if row['full_name'] else None}

def active_actor(conn, user):
    row=conn.execute('SELECT id,role FROM users WHERE id=? AND is_active=1 AND email_verified=1',(user.id,)).fetchone()
    if not row or row['role'] not in ('member','moderator','super_admin'): fail(401,'Authentication required.')
    return row

def stats(conn, report_id, user):
    report=visible_report(conn,report_id)
    return {'author':author(report),'created_at':report['created_at'],
        'likes':conn.execute('SELECT count(*) FROM community_reactions WHERE report_id=?',(report_id,)).fetchone()[0],
        'comments':conn.execute('SELECT count(*) FROM community_comments WHERE report_id=? AND deleted_at IS NULL',(report_id,)).fetchone()[0],
        'liked':bool(user and conn.execute('SELECT 1 FROM community_reactions WHERE report_id=? AND user_id=?',(report_id,user.id)).fetchone())}

def result(data): return JSONResponse(data,headers=HEADERS)

@router.get('/{report_id}')
def read_stats(report_id:Id, user=Depends(get_optional_user)):
    with database_session() as conn:
        conn.execute("BEGIN")
        return result(stats(conn,report_id,user))

@router.get('/{report_id}/comments')
def read_comments(report_id:Id, before:int=Query(9223372036854775807,ge=1,le=9223372036854775807), user=Depends(get_optional_user)):
    with database_session() as conn:
        conn.execute("BEGIN")
        visible_report(conn,report_id)
        rows=conn.execute('''SELECT c.id,c.user_id,c.body,c.created_at,u.full_name,u.avatar_url
           FROM community_comments c LEFT JOIN users u ON u.id=c.user_id AND u.is_active=1 AND u.email_verified=1
           WHERE c.report_id=? AND c.deleted_at IS NULL AND c.id<? ORDER BY c.id DESC LIMIT 21''',(report_id,before)).fetchall()
        return result({'items':[{'id':r['id'],'author':author(r),'body':r['body'],'created_at':r['created_at'],
           'can_delete':bool(user and (user.id==r['user_id'] or user.role in ('moderator','super_admin')))} for r in rows[:20]], 'next_before':rows[19]['id'] if len(rows)>20 else None})

@router.put('/{report_id}/like',dependencies=[Depends(require_trusted_origin)])
def add_like(report_id:Id,user=Depends(get_current_user)):
    with database_session() as conn:
        conn.execute('BEGIN IMMEDIATE');active_actor(conn,user);visible_report(conn,report_id)
        conn.execute('INSERT OR IGNORE INTO community_reactions(report_id,user_id) VALUES(?,?)',(report_id,user.id))
        return result(stats(conn,report_id,user))

@router.delete('/{report_id}/like',dependencies=[Depends(require_trusted_origin)])
def remove_like(report_id:Id,user=Depends(get_current_user)):
    with database_session() as conn:
        conn.execute('BEGIN IMMEDIATE');active_actor(conn,user);visible_report(conn,report_id)
        conn.execute('DELETE FROM community_reactions WHERE report_id=? AND user_id=?',(report_id,user.id))
        return result(stats(conn,report_id,user))

@router.post('/{report_id}/comments',dependencies=[Depends(require_trusted_origin)])
async def add_comment(report_id:Id,request:Request,user=Depends(get_current_user)):
    if request.headers.get('content-type','').split(';')[0].strip().lower()!='application/json': fail(415,'JSON required.')
    raw=bytearray()
    async for chunk in request.stream():
        if len(raw)+len(chunk)>8192: fail(413,'Comment too large.')
        raw.extend(chunk)
    try: data=json.loads(raw)
    except (ValueError,UnicodeError): fail(422,'Invalid comment.')
    if not isinstance(data,dict) or set(data)!={'body'} or not isinstance(data['body'],str): fail(422,'Invalid comment.')
    body=unicodedata.normalize('NFC',data['body']).strip()
    if not 1<=len(body)<=1000 or any(unicodedata.category(c) in ('Cc','Cs') and c not in '\n\t' for c in body): fail(422,'Invalid comment.')
    # DB access is synchronous and bounded; use the existing threadpool.
    from starlette.concurrency import run_in_threadpool
    return await run_in_threadpool(save_comment,report_id,user,body)

def save_comment(report_id,user,body):
    with database_session() as conn:
        conn.execute('BEGIN IMMEDIATE');active_actor(conn,user);visible_report(conn,report_id)
        n=conn.execute("SELECT count(*) FROM community_comments WHERE user_id=? AND created_at>=strftime('%Y-%m-%dT%H:%M:%SZ','now','-1 minute')",(user.id,)).fetchone()[0]
        if n>=5: fail(429,'Too many comments.')
        conn.execute('INSERT INTO community_comments(report_id,user_id,body) VALUES(?,?,?)',(report_id,user.id,body))
        return result(stats(conn,report_id,user))

@router.delete('/{report_id}/comments/{comment_id}',dependencies=[Depends(require_trusted_origin)])
def delete_comment(report_id:Id,comment_id:Id,user=Depends(get_current_user)):
    with database_session() as conn:
        conn.execute('BEGIN IMMEDIATE');actor=active_actor(conn,user);visible_report(conn,report_id)
        row=conn.execute('SELECT user_id FROM community_comments WHERE id=? AND report_id=? AND deleted_at IS NULL',(comment_id,report_id)).fetchone()
        if not row: fail(404,'Comment unavailable.')
        if row['user_id']!=user.id and actor['role'] not in ('moderator','super_admin'): fail(403,'Insufficient permissions.')
        conn.execute("UPDATE community_comments SET deleted_at=strftime('%Y-%m-%dT%H:%M:%SZ','now'),deleted_by=? WHERE id=?",(user.id,comment_id))
        return result(stats(conn,report_id,user))
