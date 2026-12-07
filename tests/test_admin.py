"""Administrator integration and authorization tests."""
import sqlite3

import pytest
from fastapi.testclient import TestClient

import database
from auth import hash_password
from main import app


@pytest.fixture
def client(tmp_path, monkeypatch):
    monkeypatch.setattr(database, "DB_PATH", tmp_path / "admin_test.db")
    database.initialize_database()
    with database.get_connection() as c:
        c.execute("INSERT INTO instructors (id,name) VALUES (1,'Smith')")
        c.execute("INSERT INTO students (id,name) VALUES (1,'Alice')")
        c.execute("INSERT INTO courses (id,name,instructor_id) VALUES (1,'CptS 322',1)")
        c.execute("INSERT INTO enrollments (student_id,course_id) VALUES (1,1)")
        for name,role,student_id,instructor_id in [
            ("admin_test","admin",None,None),
            ("student_test","student",1,None),
            ("instructor_test","instructor",None,1),
        ]:
            c.execute("""INSERT INTO users
                (username,password_hash,role,student_id,instructor_id)
                VALUES (?,?,?,?,?)""",
                (name, hash_password("SecureDemo123!"),role,student_id,instructor_id))
    with TestClient(app) as client:
        yield client


def login(c,name="admin_test"):
    r=c.post('/login',json={'username':name,'password':'SecureDemo123!'})
    assert r.status_code==200,r.text
    return r


def test_admin_role_can_login_and_open_dashboard(client):
    assert login(client).json()['role']=='admin'
    assert client.get('/admin').status_code==200
    assert client.get('/static/admin.html',follow_redirects=False).status_code==303
    assert client.get('/admin/api/overview').status_code==200


def test_unprivileged_users_cannot_access_admin(client):
    assert client.get('/admin/api/overview').status_code==401
    assert client.post('/admin/api/courses',json={'name':'CptS 321','instructor_id':1}).status_code==401
    for role in ('student_test','instructor_test'):
        login(client,role)
        assert client.get('/admin').status_code==403
        assert client.get('/admin/api/overview').status_code==403
        assert client.post('/admin/api/students',json={'name':'X','username':'xxxy','password':'12345678'}).status_code==403


def test_create_instructor_course_student_and_enroll(client):
    login(client)
    inst=client.post('/admin/api/instructors',json={'name':'Prof Lee','username':'lee','password':'TestPassword123!'})
    assert inst.status_code==201,inst.text
    teacher=inst.json()['id']
    course=client.post('/admin/api/courses',json={'name':'CptS 360','instructor_id':teacher})
    assert course.status_code==201,course.text
    course_id=course.json()['id']
    student=client.post('/admin/api/students',json={'name':'Student Charlie','username':'charlie','password':'TestPassword123!'})
    assert student.status_code==201,student.text
    student_id=student.json()['id']
    enroll=client.post('/admin/api/enrollments',json={'student_id':student_id,'course_id':course_id})
    assert enroll.status_code==201,enroll.text
    assert client.post('/admin/api/enrollments',json={'student_id':student_id,'course_id':course_id}).status_code==409
    overview=client.get('/admin/api/overview').json()
    assert any(c['name']=='CptS 360' for c in overview['courses'])
    assert any(e['student_id']==student_id and e['course_id']==course_id for e in overview['enrollments'])
    assert all('password_hash' not in account for account in overview['accounts'])
    assert client.delete(f'/admin/api/enrollments/{student_id}/{course_id}').status_code==200
    assert client.delete(f'/admin/api/courses/{course_id}').status_code==200
    # Accounts created by admins have working logins.
    r=client.post('/login',json={'username':'charlie','password':'TestPassword123!'})
    assert r.status_code==200 and r.json()['student_id']==student_id


def test_course_edit_and_invalid_instructor(client):
    login(client)
    assert client.post('/admin/api/courses',json={'name':'Bad','instructor_id':9999}).status_code==404
    assert client.put('/admin/api/courses/1',json={'name':'CptS 321','instructor_id':1}).status_code==200
    assert client.get('/admin/api/overview').json()['courses'][0]['name']=='CptS 321'


def test_cannot_remove_enrollment_or_course_with_grades(client):
    login(client)
    with database.get_connection() as c:
        c.execute('INSERT INTO grades (student_id,course_id,score) VALUES (1,1,90)')
    assert client.delete('/admin/api/enrollments/1/1').status_code==409
    assert client.delete('/admin/api/courses/1').status_code==409
    with database.get_connection() as c:
        assert c.execute('SELECT COUNT(*) FROM grades').fetchone()[0]==1


def test_duplicate_username_rejected(client):
    login(client)
    data={'name':'Duplicate','username':'student_test','password':'TestPassword123!'}
    assert client.post('/admin/api/students',json=data).status_code==409


def test_rename_people(client):
    login(client)
    assert client.put('/admin/api/students/1',json={'name':'Alice Updated'}).status_code==200
    assert client.put('/admin/api/instructors/1',json={'name':'Professor Updated'}).status_code==200
    d=client.get('/admin/api/overview').json()
    assert d['students'][0]['name']=='Alice Updated'
    assert d['instructors'][0]['name']=='Professor Updated'


def test_existing_database_role_migration_preserves_sessions(tmp_path,monkeypatch):
    """Existing student and instructor sessions must survive the CHECK upgrade."""
    path=tmp_path/'old.db'
    monkeypatch.setattr(database,'DB_PATH',path)
    with sqlite3.connect(path) as c:
        c.executescript('''
            CREATE TABLE students(id INTEGER PRIMARY KEY,name TEXT NOT NULL);
            CREATE TABLE instructors(id INTEGER PRIMARY KEY,name TEXT NOT NULL);
            CREATE TABLE users(id INTEGER PRIMARY KEY,username TEXT UNIQUE NOT NULL,
                password_hash TEXT NOT NULL,role TEXT CHECK (role IN ('student','instructor')),
                student_id INTEGER UNIQUE,instructor_id INTEGER UNIQUE,
                FOREIGN KEY(student_id) REFERENCES students(id),
                FOREIGN KEY(instructor_id) REFERENCES instructors(id));
            CREATE TABLE sessions(token_hash TEXT PRIMARY KEY,user_id INTEGER NOT NULL,
                expires_at INTEGER NOT NULL, FOREIGN KEY(user_id) REFERENCES users(id) ON DELETE CASCADE);
            INSERT INTO students VALUES (1,'Alice');
            INSERT INTO users VALUES (10,'alice','hash','student',1,NULL);
            INSERT INTO sessions VALUES ('sessionhash',10,9999999999);
        ''')
    database.initialize_database()
    with database.get_connection() as c:
        assert c.execute('SELECT username FROM users WHERE id=10').fetchone()[0]=='alice'
        assert c.execute('SELECT user_id FROM sessions WHERE token_hash="sessionhash"').fetchone()[0]==10
        assert c.execute('PRAGMA foreign_key_check').fetchall()==[]
        c.execute("INSERT INTO users(username,password_hash,role) VALUES ('admin','hash','admin')")
