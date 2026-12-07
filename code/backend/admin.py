"""Protected administrator APIs for GradeTracker Sprint 3 #5 and #6.

All endpoints require an authenticated admin session. No user password hashes
are returned and dependent grades are never silently deleted.
"""
import sqlite3

from fastapi import Depends, HTTPException
from pydantic import BaseModel, Field

from auth import hash_password
from database import get_connection


class PersonInput(BaseModel):
    name: str = Field(min_length=1, max_length=100)
    username: str = Field(min_length=3, max_length=80, pattern=r"^[A-Za-z0-9_.-]+$")
    password: str = Field(min_length=8, max_length=200)


class PersonName(BaseModel):
    name: str = Field(min_length=1, max_length=100)


class CourseInput(BaseModel):
    name: str = Field(min_length=1, max_length=100)
    instructor_id: int = Field(gt=0)


class EnrollmentInput(BaseModel):
    student_id: int = Field(gt=0)
    course_id: int = Field(gt=0)


def clean_name(name):
    name = name.strip()
    if not name:
        raise HTTPException(status_code=422, detail="Name cannot be empty")
    return name


def require_record(connection, table, row_id):
    # Only called with internal constant table names, never user-provided SQL.
    if connection.execute(f"SELECT 1 FROM {table} WHERE id=?", (row_id,)).fetchone() is None:
        raise HTTPException(status_code=404, detail=f"{table[:-1].capitalize()} not found")


def register_admin_routes(app, require_user):
    def require_admin(user: dict = Depends(require_user)):
        if user["role"] != "admin":
            raise HTTPException(status_code=403, detail="Administrator access required")
        return user

    @app.get("/admin/api/overview")
    def overview(_admin: dict = Depends(require_admin)):
        with get_connection() as conn:
            students = [dict(r) for r in conn.execute("SELECT id,name FROM students ORDER BY id")]
            instructors = [dict(r) for r in conn.execute("SELECT id,name FROM instructors ORDER BY id")]
            courses = [dict(r) for r in conn.execute("""
                SELECT c.id,c.name,c.instructor_id,i.name AS instructor_name
                FROM courses c JOIN instructors i ON i.id=c.instructor_id ORDER BY c.id
            """)]
            enrollments = [dict(r) for r in conn.execute("""
                SELECT e.student_id,e.course_id,s.name AS student_name,c.name AS course_name
                FROM enrollments e JOIN students s ON s.id=e.student_id
                JOIN courses c ON c.id=e.course_id ORDER BY e.course_id,e.student_id
            """)]
            accounts = [dict(r) for r in conn.execute("""
                SELECT id,username,role,student_id,instructor_id FROM users ORDER BY id
            """)]
        return {"students":students,"instructors":instructors,"courses":courses,
                "enrollments":enrollments,"accounts":accounts}

    def create_person(kind, data):
        name = clean_name(data.name)
        with get_connection() as conn:
            try:
                if conn.execute("SELECT 1 FROM users WHERE username=?", (data.username,)).fetchone():
                    raise HTTPException(status_code=409, detail="Username already exists")
                cursor = conn.execute(f"INSERT INTO {kind}s (name) VALUES (?)", (name,))
                person_id = cursor.lastrowid
                conn.execute("""INSERT INTO users
                    (username,password_hash,role,student_id,instructor_id)
                    VALUES (?,?,?,?,?)""",
                    (data.username, hash_password(data.password), kind,
                     person_id if kind == "student" else None,
                     person_id if kind == "instructor" else None))
                conn.commit()
            except sqlite3.IntegrityError as exc:
                raise HTTPException(status_code=409, detail="User already exists") from exc
        return {"id":person_id,"name":name,"username":data.username,"role":kind}

    @app.post("/admin/api/students", status_code=201)
    def add_student(data: PersonInput, _admin: dict = Depends(require_admin)):
        return create_person("student", data)

    @app.post("/admin/api/instructors", status_code=201)
    def add_instructor(data: PersonInput, _admin: dict = Depends(require_admin)):
        return create_person("instructor", data)

    @app.put("/admin/api/students/{student_id}")
    def edit_student(student_id: int, data: PersonName, _admin: dict = Depends(require_admin)):
        name = clean_name(data.name)
        with get_connection() as conn:
            require_record(conn, "students", student_id)
            conn.execute("UPDATE students SET name=? WHERE id=?", (name,student_id))
        return {"id":student_id,"name":name}

    @app.put("/admin/api/instructors/{instructor_id}")
    def edit_instructor(instructor_id: int, data: PersonName, _admin: dict = Depends(require_admin)):
        name = clean_name(data.name)
        with get_connection() as conn:
            require_record(conn, "instructors", instructor_id)
            conn.execute("UPDATE instructors SET name=? WHERE id=?", (name,instructor_id))
        return {"id":instructor_id,"name":name}

    def save_course(data, course_id=None):
        name=clean_name(data.name)
        with get_connection() as conn:
            require_record(conn, "instructors", data.instructor_id)
            if course_id is None:
                cursor=conn.execute("INSERT INTO courses (name,instructor_id) VALUES (?,?)",(name,data.instructor_id))
                course_id=cursor.lastrowid
            else:
                require_record(conn, "courses", course_id)
                conn.execute("UPDATE courses SET name=?,instructor_id=? WHERE id=?",
                             (name,data.instructor_id,course_id))
        return {"id":course_id,"name":name,"instructor_id":data.instructor_id}

    @app.post("/admin/api/courses", status_code=201)
    def add_course(data: CourseInput, _admin: dict = Depends(require_admin)):
        return save_course(data)

    @app.put("/admin/api/courses/{course_id}")
    def edit_course(course_id: int, data: CourseInput, _admin: dict = Depends(require_admin)):
        return save_course(data,course_id)

    @app.delete("/admin/api/courses/{course_id}")
    def delete_course(course_id: int, _admin: dict = Depends(require_admin)):
        with get_connection() as conn:
            require_record(conn, "courses", course_id)
            if conn.execute("SELECT 1 FROM enrollments WHERE course_id=?",(course_id,)).fetchone():
                raise HTTPException(status_code=409,detail="Remove course enrollments before deleting")
            if conn.execute("SELECT 1 FROM grades WHERE course_id=?",(course_id,)).fetchone():
                raise HTTPException(status_code=409,detail="Course has grades and cannot be deleted")
            conn.execute("DELETE FROM courses WHERE id=?",(course_id,))
        return {"message":"Course deleted","course_id":course_id}

    @app.post("/admin/api/enrollments", status_code=201)
    def add_enrollment(data: EnrollmentInput, _admin: dict = Depends(require_admin)):
        with get_connection() as conn:
            require_record(conn,"students",data.student_id)
            require_record(conn,"courses",data.course_id)
            try:
                conn.execute("INSERT INTO enrollments (student_id,course_id) VALUES (?,?)",
                             (data.student_id,data.course_id))
            except sqlite3.IntegrityError as exc:
                raise HTTPException(status_code=409,detail="Student is already enrolled") from exc
        return {"student_id":data.student_id,"course_id":data.course_id}

    @app.delete("/admin/api/enrollments/{student_id}/{course_id}")
    def remove_enrollment(student_id: int, course_id: int, _admin: dict = Depends(require_admin)):
        with get_connection() as conn:
            if not conn.execute("SELECT 1 FROM enrollments WHERE student_id=? AND course_id=?",
                                (student_id,course_id)).fetchone():
                raise HTTPException(status_code=404,detail="Enrollment not found")
            if conn.execute("SELECT 1 FROM grades WHERE student_id=? AND course_id=?",
                            (student_id,course_id)).fetchone():
                raise HTTPException(status_code=409,detail="Enrollment has grades; cannot remove")
            # academic_goals has ON DELETE CASCADE and is cleaned up with enrollment.
            conn.execute("DELETE FROM enrollments WHERE student_id=? AND course_id=?",
                         (student_id,course_id))
        return {"message":"Enrollment removed","student_id":student_id,"course_id":course_id}
