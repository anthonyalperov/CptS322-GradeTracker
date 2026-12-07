"""Sprint 3 #20/#21/#22 backend regression tests (isolated SQLite per test)."""
import sys
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'code' / 'backend'))
import database
from main import app

client=TestClient(app)


@pytest.fixture(autouse=True)
def fresh_db(tmp_path, monkeypatch):
    monkeypatch.setattr(database,'DB_PATH',tmp_path/'sprint3.db')
    database.initialize_database()
    with database.get_connection() as con:
        con.executemany('INSERT INTO instructors (id,name) VALUES (?,?)',[(1,'Prof One'),(2,'Prof Two')])
        con.executemany('INSERT INTO students (id,name) VALUES (?,?)',[(1,'Alice'),(2,'Bob')])
        con.executemany('INSERT INTO courses (id,name,instructor_id) VALUES (?,?,?)',[(1,'CptS 322',1),(2,'CptS 321',2)])
        con.executemany('INSERT INTO enrollments (student_id,course_id) VALUES (?,?)',[(1,1),(2,1)])
        con.executemany('INSERT INTO grades (id,student_id,course_id,score) VALUES (?,?,?,?)',[(11,1,1,90),(12,1,1,80)])


def test_analytics_course_average(authenticate):
    authenticate(client, 'student', 1)
    response=client.get('/students/1/analytics')
    assert response.status_code==200
    data=response.json()
    assert data['course_count']==1
    assert data['grade_count']==2
    assert data['overall_recorded_average']==85
    assert data['courses'][0]['average']==85
    assert 'not a credit-weighted' in data['note']


def test_analytics_no_grades_and_unknown_student(authenticate):
    authenticate(client, 'student', 2)
    empty=client.get('/students/2/analytics')
    assert empty.status_code==200
    assert empty.json()['grade_count']==0
    assert empty.json()['courses'][0]['average'] is None
    assert client.get('/students/100/analytics').status_code==403


def test_instructor_course_and_gradebook(authenticate):
    authenticate(client, 'instructor', 1)
    response=client.get('/instructors/1/courses')
    assert response.status_code==200
    assert response.json()['courses']==[{'course_id':1,'course_name':'CptS 322'}]
    book=client.get('/instructors/1/courses/1/gradebook')
    assert book.status_code==200
    students=book.json()['students']
    assert len(students)==2
    assert students[0]['student_name']=='Alice'
    assert [g['grade_id'] for g in students[0]['grades']]==[11,12]
    assert students[1]['grades']==[]
    assert client.get('/instructors/2/courses/1/gradebook').status_code==403


def test_grade_edit_creates_history_and_keeps_old_api_shape(authenticate):
    authenticate(client, 'instructor', 1)
    updated=client.put('/grades/11',json={'instructor_id':1,'score':95})
    assert updated.status_code==200
    assert updated.json()['score']==95
    history=client.get('/grades/11/history',params={'instructor_id':1})
    assert history.status_code==200
    assert history.json()['current_score']==95
    changes=history.json()['history']
    assert len(changes)==1
    assert changes[0]['old_score']==90
    assert changes[0]['new_score']==95
    assert changes[0]['changed_at']
    assert client.get('/grades/11/history',params={'instructor_id':2}).status_code==403


def test_failed_or_unchanged_updates_not_added_to_history(authenticate):
    authenticate(client, 'instructor', 2)
    assert client.put('/grades/11',json={'instructor_id':2,'score':91}).status_code==403
    authenticate(client, 'instructor', 1)
    assert client.put('/grades/11',json={'instructor_id':1,'score':90}).status_code==200
    history=client.get('/grades/11/history',params={'instructor_id':1}).json()
    assert history['history']==[]


def test_history_unknown_grade(authenticate):
    authenticate(client, 'instructor', 1)
    assert client.get('/grades/999/history',params={'instructor_id':1}).status_code==404



