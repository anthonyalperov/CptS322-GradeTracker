"""Sprint 3 course gradebook, analytics and audit endpoints (#20/#21/#22).

Routes enforce session roles and matching account IDs.
"""
from fastapi import HTTPException, Depends
from database import get_connection


def register_sprint3_routes(app, require_student, require_instructor,
                            check_student_access, check_instructor_access):
    @app.get('/students/{student_id}/analytics')
    def student_analytics(student_id: int, user: dict = Depends(require_student)):
        """Enrollment-aware course averages, plus an unweighted recorded-grade average."""
        check_student_access(user, student_id)
        with get_connection() as conn:
            if conn.execute('SELECT 1 FROM students WHERE id=?', (student_id,)).fetchone() is None:
                raise HTTPException(status_code=404, detail='Student not found')
            rows = conn.execute('''
                SELECT c.id AS course_id, c.name AS course_name,
                       COUNT(g.id) AS grade_count, AVG(g.score) AS average
                FROM enrollments e
                JOIN courses c ON c.id=e.course_id
                LEFT JOIN grades g ON g.student_id=e.student_id AND g.course_id=e.course_id
                WHERE e.student_id=?
                GROUP BY c.id,c.name ORDER BY c.name,c.id
            ''',(student_id,)).fetchall()
            courses=[{'course_id':r['course_id'], 'course_name':r['course_name'],
                      'grade_count':r['grade_count'],
                      'average':round(r['average'],2) if r['average'] is not None else None}
                     for r in rows]
            summary=conn.execute('SELECT COUNT(*) as n, AVG(score) as avg FROM grades WHERE student_id=?',(student_id,)).fetchone()
            return {'student_id':student_id,'course_count':len(courses),
                    'grade_count':summary['n'],
                    'overall_recorded_average':round(summary['avg'],2) if summary['avg'] is not None else None,
                    'courses':courses,
                    'note':'Unweighted grade-record percentages; not a credit-weighted or cumulative GPA.'}

    @app.get('/instructors/{instructor_id}/courses')
    def instructor_courses(instructor_id: int, user: dict = Depends(require_instructor)):
        check_instructor_access(user, instructor_id)
        with get_connection() as conn:
            if conn.execute('SELECT 1 FROM instructors WHERE id=?',(instructor_id,)).fetchone() is None:
                raise HTTPException(status_code=404,detail='Instructor not found')
            courses=conn.execute('SELECT id,name FROM courses WHERE instructor_id=? ORDER BY name,id',(instructor_id,)).fetchall()
            return {'instructor_id':instructor_id,'courses':[{'course_id':c['id'],'course_name':c['name']} for c in courses]}

    @app.get('/instructors/{instructor_id}/courses/{course_id}/gradebook')
    def instructor_gradebook(instructor_id: int, course_id: int, user: dict = Depends(require_instructor)):
        check_instructor_access(user, instructor_id)
        with get_connection() as conn:
            course=conn.execute('SELECT id,name FROM courses WHERE id=? AND instructor_id=?',(course_id,instructor_id)).fetchone()
            if course is None:
                raise HTTPException(status_code=403,detail='Instructor is not assigned to this course')
            students=conn.execute('''SELECT s.id,s.name FROM students s
                JOIN enrollments e ON e.student_id=s.id WHERE e.course_id=? ORDER BY s.name,s.id''',(course_id,)).fetchall()
            grade_rows=conn.execute('''SELECT id,student_id,score FROM grades
                WHERE course_id=? ORDER BY student_id,id''',(course_id,)).fetchall()
            by_student={s['id']:[] for s in students}
            for g in grade_rows:
                if g['student_id'] in by_student:
                    by_student[g['student_id']].append({'grade_id':g['id'],'score':g['score']})
            return {'instructor_id':instructor_id,'course_id':course_id,'course_name':course['name'],
                    'students':[{'student_id':s['id'],'student_name':s['name'],'grades':by_student[s['id']]}
                                for s in students]}

    @app.get('/grades/{grade_id}/history')
    def grade_history(grade_id: int, instructor_id: int, user: dict = Depends(require_instructor)):
        check_instructor_access(user, instructor_id)
        with get_connection() as conn:
            grade=conn.execute('''SELECT g.id,g.student_id,g.course_id,g.score,c.instructor_id
                FROM grades g JOIN courses c ON g.course_id=c.id WHERE g.id=?''',(grade_id,)).fetchone()
            if grade is None:
                raise HTTPException(status_code=404,detail='Grade not found')
            if grade['instructor_id'] != instructor_id:
                raise HTTPException(status_code=403,detail='Instructor is not assigned to this course')
            changes=conn.execute('''SELECT id,old_score,new_score,instructor_id,changed_at
                FROM grade_change_history WHERE grade_id=? ORDER BY id DESC''',(grade_id,)).fetchall()
            return {'grade_id':grade_id,'current_score':grade['score'],
                    'history':[{'id':c['id'],'old_score':c['old_score'],'new_score':c['new_score'],
                                'instructor_id':c['instructor_id'],'changed_at':c['changed_at']}
                               for c in changes]}
