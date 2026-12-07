from pathlib import Path

from fastapi import FastAPI, HTTPException, Request, Response, Depends
from fastapi.responses import FileResponse, RedirectResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

from database import get_connection, initialize_database
from auth import (
    verify_password,
    create_session,
    get_session_user,
    delete_session
)

app = FastAPI(
    title="GradeTracker API",
    description="Backend API for GradeTracker",
    version="0.1.0"
)

initialize_database()


def require_user(request: Request):
    token = request.cookies.get("session_token")

    if not token:
        raise HTTPException(
            status_code=401,
            detail="Login required"
        )

    user = get_session_user(token)

    if user is None:
        raise HTTPException(
            status_code=401,
            detail="Invalid or expired session"
        )

    return dict(user)


def require_instructor(user: dict = Depends(require_user)):
    if user["role"] != "instructor":
        raise HTTPException(status_code=403, detail="Instructor access required")
    return user


def require_student(user: dict = Depends(require_user)):
    if user["role"] != "student":
        raise HTTPException(status_code=403, detail="Student access required")
    return user


def check_student_access(user, student_id):
    if user["role"] != "student" or user["student_id"] != student_id:
        raise HTTPException(status_code=403, detail="Access denied")


def check_instructor_access(user, instructor_id):
    if user["role"] != "instructor" or user["instructor_id"] != instructor_id:
        raise HTTPException(status_code=403, detail="Access denied")




# Locate the frontend folder relative to this file.
FRONTEND_DIR = Path(__file__).resolve().parent.parent / "frontend"

# Serve frontend CSS and JavaScript files.
class ProtectedStaticFiles(StaticFiles):
    async def get_response(self, path, scope):
        if Path(path).name.lower() == "index.html":
            return RedirectResponse("/dashboard", status_code=303)

        if Path(path).name.lower() == "student.html":
            return RedirectResponse("/student", status_code=303)

        if Path(path).name.lower() == "admin.html":
            return RedirectResponse("/admin", status_code=303)

        return await super().get_response(path, scope)


app.mount(
    "/static",
    ProtectedStaticFiles(directory=FRONTEND_DIR),
    name="static"
)


@app.get("/dashboard", include_in_schema=False)
def instructor_dashboard(request: Request):
    """Display the instructor grade management dashboard."""
    try:
        user = require_user(request)
    except HTTPException:
        return RedirectResponse("/static/login.html", status_code=303)

    if user["role"] != "instructor":
        raise HTTPException(status_code=403, detail="Instructor access required")

    return FileResponse(FRONTEND_DIR / "index.html")


@app.get("/student")
def student_dashboard(request: Request):
    """Serve the student grades dashboard."""
    try:
        user = require_user(request)
    except HTTPException:
        return RedirectResponse("/static/login.html", status_code=303)

    if user["role"] != "student":
        raise HTTPException(status_code=403, detail="Student access required")

    return FileResponse(FRONTEND_DIR / "student.html")


@app.get("/admin", include_in_schema=False)
def admin_dashboard(request: Request):
    try:
        user = require_user(request)
    except HTTPException:
        return RedirectResponse("/static/login.html", status_code=303)
    if user["role"] != "admin":
        raise HTTPException(status_code=403, detail="Administrator access required")
    return FileResponse(FRONTEND_DIR / "admin.html")


class GradeInput(BaseModel):
    instructor_id: int
    student_id: int
    course_id: int
    score: float = Field(ge=0, le=100)


class GradeUpdate(BaseModel):
    instructor_id: int
    score: float = Field(ge=0, le=100)


class FeedbackInput(BaseModel):
    instructor_id: int
    comment: str = Field(min_length=1)


@app.get("/", include_in_schema=False)
def home():
    return RedirectResponse(
        url="/static/login.html",
        status_code=302
    )


@app.post("/grades", status_code=201)
def enter_grade(grade: GradeInput, user: dict = Depends(require_instructor)):
    check_instructor_access(user, grade.instructor_id)
    with get_connection() as connection:

        # Verify the instructor teaches this course.
        course = connection.execute(
            """
            SELECT id FROM courses
            WHERE id = ? AND instructor_id = ?
            """,
            (grade.course_id, grade.instructor_id)
        ).fetchone()

        if course is None:
            raise HTTPException(
                status_code=403,
                detail="Instructor is not assigned to this course"
            )

        # Verify the student is enrolled.
        enrollment = connection.execute(
            """
            SELECT student_id FROM enrollments
            WHERE student_id = ? AND course_id = ?
            """,
            (grade.student_id, grade.course_id)
        ).fetchone()

        if enrollment is None:
            raise HTTPException(
                status_code=403,
                detail="Student is not enrolled in this course"
            )

        # Save the grade.
        cursor = connection.execute(
            """
            INSERT INTO grades (student_id, course_id, score)
            VALUES (?, ?, ?)
            """,
            (grade.student_id, grade.course_id, grade.score)
        )

        connection.commit()

        return {
            "message": "Grade saved successfully",
            "grade_id": cursor.lastrowid,
            "student_id": grade.student_id,
            "course_id": grade.course_id,
            "score": grade.score
        }


@app.put("/grades/{grade_id}")
def update_grade(grade_id: int, grade: GradeUpdate, user: dict = Depends(require_instructor)):
    check_instructor_access(user, grade.instructor_id)
    with get_connection() as connection:

        # Find the existing grade.
        existing_grade = connection.execute(
            """
            SELECT id, student_id, course_id, score
            FROM grades
            WHERE id = ?
            """,
            (grade_id,)
        ).fetchone()

        if existing_grade is None:
            raise HTTPException(
                status_code=404,
                detail="Grade not found"
            )

        # Verify the instructor teaches the grade's course.
        course = connection.execute(
            """
            SELECT id FROM courses
            WHERE id = ? AND instructor_id = ?
            """,
            (existing_grade["course_id"], grade.instructor_id)
        ).fetchone()

        if course is None:
            raise HTTPException(
                status_code=403,
                detail="Instructor is not assigned to this course"
            )

        # Record an auditable edit before applying the grade change.
        if existing_grade["score"] != grade.score:
            connection.execute(
                """INSERT INTO grade_change_history
                   (grade_id, instructor_id, old_score, new_score)
                   VALUES (?, ?, ?, ?)""",
                (grade_id, grade.instructor_id, existing_grade["score"], grade.score)
            )

        # Update the existing grade.
        connection.execute(
            """
            UPDATE grades
            SET score = ?
            WHERE id = ?
            """,
            (grade.score, grade_id)
        )

        connection.commit()

        return {
            "message": "Grade updated successfully",
            "grade_id": grade_id,
            "student_id": existing_grade["student_id"],
            "course_id": existing_grade["course_id"],
            "score": grade.score
        }


@app.get("/students/{student_id}/grades")
def view_student_grades(student_id: int, user: dict = Depends(require_student)):
    check_student_access(user, student_id)
    with get_connection() as connection:

        # Check whether the student exists.
        student = connection.execute(
            "SELECT id FROM students WHERE id = ?",
            (student_id,)
        ).fetchone()

        if student is None:
            raise HTTPException(
                status_code=404,
                detail="Student not found"
            )

        # Retrieve grades with their course names.
        grades = connection.execute(
            """
            SELECT
                grades.course_id,
                courses.name AS course_name,
                grades.score
            FROM grades
            JOIN courses ON grades.course_id = courses.id
            WHERE grades.student_id = ?
            ORDER BY grades.id
            """,
            (student_id,)
        ).fetchall()

        return {
            "student_id": student_id,
            "grades": [
                {
                    "course_id": grade["course_id"],
                    "course_name": grade["course_name"],
                    "score": grade["score"]
                }
                for grade in grades
            ]
        }


# Issue #4: Student can view course-specific grades.
@app.get("/students/{student_id}/courses/{course_id}/grades")
def view_course_grades(student_id: int, course_id: int, user: dict = Depends(require_student)):
    check_student_access(user, student_id)
    with get_connection() as connection:

        # Verify the student exists.
        student = connection.execute(
            "SELECT id FROM students WHERE id = ?",
            (student_id,)
        ).fetchone()

        if student is None:
            raise HTTPException(
                status_code=404,
                detail="Student not found"
            )

        # Verify the course exists.
        course = connection.execute(
            "SELECT id, name FROM courses WHERE id = ?",
            (course_id,)
        ).fetchone()

        if course is None:
            raise HTTPException(
                status_code=404,
                detail="Course not found"
            )

        # Verify the student is enrolled in the course.
        enrollment = connection.execute(
            """
            SELECT student_id FROM enrollments
            WHERE student_id = ? AND course_id = ?
            """,
            (student_id, course_id)
        ).fetchone()

        if enrollment is None:
            raise HTTPException(
                status_code=403,
                detail="Student is not enrolled in this course"
            )

        # Retrieve grades for this course only.
        grades = connection.execute(
            """
            SELECT id, score
            FROM grades
            WHERE student_id = ? AND course_id = ?
            ORDER BY id
            """,
            (student_id, course_id)
        ).fetchall()

        return {
            "student_id": student_id,
            "course_id": course_id,
            "course_name": course["name"],
            "grades": [
                {
                    "grade_id": grade["id"],
                    "score": grade["score"]
                }
                for grade in grades
            ]
        }


# Issue #8: Instructor can provide feedback to students.
@app.post("/grades/{grade_id}/feedback", status_code=201)
def submit_feedback(grade_id: int, feedback: FeedbackInput, user: dict = Depends(require_instructor)):
    check_instructor_access(user, feedback.instructor_id)
    if not feedback.comment.strip():
        raise HTTPException(
            status_code=422,
            detail="Feedback cannot be empty"
        )

    with get_connection() as connection:

        # Find the grade.
        grade = connection.execute(
            """
            SELECT id, student_id, course_id
            FROM grades
            WHERE id = ?
            """,
            (grade_id,)
        ).fetchone()

        if grade is None:
            raise HTTPException(
                status_code=404,
                detail="Grade not found"
            )

        # Verify the instructor teaches this course.
        course = connection.execute(
            """
            SELECT id FROM courses
            WHERE id = ? AND instructor_id = ?
            """,
            (grade["course_id"], feedback.instructor_id)
        ).fetchone()

        if course is None:
            raise HTTPException(
                status_code=403,
                detail="Instructor is not assigned to this course"
            )

        # Save the feedback.
        cursor = connection.execute(
            """
            INSERT INTO feedback (grade_id, instructor_id, comment)
            VALUES (?, ?, ?)
            """,
            (
                grade_id,
                feedback.instructor_id,
                feedback.comment.strip()
            )
        )

        connection.commit()

        return {
            "message": "Feedback saved successfully",
            "feedback_id": cursor.lastrowid,
            "grade_id": grade_id,
            "student_id": grade["student_id"],
            "comment": feedback.comment.strip()
        }


@app.get("/students/{student_id}/feedback")
def view_student_feedback(student_id: int, user: dict = Depends(require_student)):
    check_student_access(user, student_id)
    with get_connection() as connection:

        # Verify the student exists.
        student = connection.execute(
            "SELECT id FROM students WHERE id = ?",
            (student_id,)
        ).fetchone()

        if student is None:
            raise HTTPException(
                status_code=404,
                detail="Student not found"
            )

        # Retrieve feedback associated with the student's grades.
        feedback = connection.execute(
            """
            SELECT
                feedback.id,
                feedback.grade_id,
                feedback.comment,
                grades.course_id,
                courses.name AS course_name
            FROM feedback
            JOIN grades ON feedback.grade_id = grades.id
            JOIN courses ON grades.course_id = courses.id
            WHERE grades.student_id = ?
            ORDER BY feedback.id
            """,
            (student_id,)
        ).fetchall()

        return {
            "student_id": student_id,
            "feedback": [
                {
                    "feedback_id": item["id"],
                    "grade_id": item["grade_id"],
                    "course_id": item["course_id"],
                    "course_name": item["course_name"],
                    "comment": item["comment"]
                }
                for item in feedback
            ]
        }


# Sprint 3 Issue #25: Academic grade goals.
# Student session authorization is enforced below.
class AcademicGoalInput(BaseModel):
    target_percentage: float = Field(ge=0, le=100, allow_inf_nan=False)


def _student_exists(connection, student_id: int) -> bool:
    return connection.execute(
        "SELECT 1 FROM students WHERE id = ?", (student_id,)
    ).fetchone() is not None


@app.get("/students/{student_id}/goals")
def view_academic_goals(student_id: int, user: dict = Depends(require_student)):
    """Return every enrolled course, its average, and optional target."""
    check_student_access(user, student_id)
    with get_connection() as connection:
        if not _student_exists(connection, student_id):
            raise HTTPException(status_code=404, detail="Student not found")
        rows = connection.execute("""
            SELECT c.id AS course_id, c.name AS course_name,
                   ag.target_percentage AS target_percentage,
                   AVG(g.score) AS current_average,
                   COUNT(g.id) AS grade_count
            FROM enrollments e
            JOIN courses c ON c.id = e.course_id
            LEFT JOIN academic_goals ag
                ON ag.student_id = e.student_id AND ag.course_id = e.course_id
            LEFT JOIN grades g
                ON g.student_id = e.student_id AND g.course_id = e.course_id
            WHERE e.student_id = ?
            GROUP BY c.id, c.name, ag.target_percentage
            ORDER BY c.name, c.id
        """, (student_id,)).fetchall()
        courses = []
        for row in rows:
            target = row["target_percentage"]
            average = row["current_average"]
            if target is None:
                status = "not_set"
            elif average is None:
                status = "no_grades"
            else:
                status = "met" if average >= target else "below_target"
            courses.append({
                "course_id": row["course_id"],
                "course_name": row["course_name"],
                "target_percentage": target,
                "current_average": round(average, 2) if average is not None else None,
                "grade_count": row["grade_count"],
                "status": status,
            })
        return {"student_id": student_id, "courses": courses}


@app.put("/students/{student_id}/courses/{course_id}/goal")
def save_academic_goal(student_id: int, course_id: int, goal: AcademicGoalInput, user: dict = Depends(require_student)):
    """Create or replace an enrolled student's target."""
    check_student_access(user, student_id)
    with get_connection() as connection:
        if not _student_exists(connection, student_id):
            raise HTTPException(status_code=404, detail="Student not found")
        enrollment = connection.execute(
            "SELECT 1 FROM enrollments WHERE student_id = ? AND course_id = ?",
            (student_id, course_id)
        ).fetchone()
        if enrollment is None:
            raise HTTPException(status_code=403, detail="Student is not enrolled in this course")
        connection.execute("""
            INSERT INTO academic_goals (student_id, course_id, target_percentage)
            VALUES (?, ?, ?)
            ON CONFLICT(student_id, course_id) DO UPDATE SET
                target_percentage = excluded.target_percentage
        """, (student_id, course_id, goal.target_percentage))
        connection.commit()
        return {
            "student_id": student_id,
            "course_id": course_id,
            "target_percentage": goal.target_percentage,
            "message": "Academic goal saved"
        }


# Sprint 3 Issue #7: User authentication

class LoginInput(BaseModel):
    username: str
    password: str


@app.post("/login")
def login(credentials: LoginInput, response: Response):
    with get_connection() as connection:
        user = connection.execute(
            "SELECT * FROM users WHERE username = ?",
            (credentials.username,)
        ).fetchone()

    if user is None or not verify_password(
        credentials.password, user["password_hash"]
    ):
        raise HTTPException(
            status_code=401,
            detail="Invalid username or password"
        )

    token = create_session(user["id"])

    response.set_cookie(
        key="session_token",
        value=token,
        httponly=True,
        samesite="lax",
        max_age=86400
    )

    return {
        "message": "Login successful",
        "username": user["username"],
        "role": user["role"],
        "student_id": user["student_id"],
        "instructor_id": user["instructor_id"]
    }


@app.post("/logout")
def logout(request: Request, response: Response):
    token = request.cookies.get("session_token")

    if token:
        delete_session(token)

    response.delete_cookie("session_token")

    return {"message": "Logout successful"}


@app.get("/me")
def current_user(user: dict = Depends(require_user)):
    return {key: user[key] for key in ("username", "role", "student_id", "instructor_id")}

# Sprint 3 enhancements: instructor gradebook, analytics, and grade history.
from sprint3_features import register_sprint3_routes
register_sprint3_routes(app, require_student, require_instructor,
                        check_student_access, check_instructor_access)


# Sprint 3 Issues #5 and #6: administrative course and enrollment management.
from admin import register_admin_routes
register_admin_routes(app, require_user)
