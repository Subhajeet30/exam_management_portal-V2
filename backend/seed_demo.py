"""Optional local demo data. Run: python -m backend.seed_demo"""
from datetime import datetime, timedelta
from werkzeug.security import generate_password_hash
from backend.models.db import get_db, init_db

init_db(); db=get_db()
try:
    def user(name,email,password,role,department='Computer Science'):
        row=db.execute('SELECT id FROM users WHERE email=?',(email,)).fetchone()
        if row:return row['id']
        cur=db.execute('INSERT INTO users(name,email,password_hash,role,department) VALUES(?,?,?,?,?)',(name,email,generate_password_hash(password),role,department));return cur.lastrowid
    examiner=user('Dr. Asha Rao','examiner@emp.local','Examiner@123','examiner')
    student=user('Riya Sharma','student@emp.local','Student@123','student')
    course=db.execute('SELECT id FROM courses WHERE code=?',('CS401',)).fetchone()
    course_id=course['id'] if course else db.execute('INSERT INTO courses(code,name,description) VALUES(?,?,?)',('CS401','Software Engineering','Design and development of software systems')).lastrowid
    start=(datetime.now()-timedelta(days=1)).replace(hour=8,minute=0,second=0,microsecond=0)
    slot_start=(datetime.now()-timedelta(days=1)).replace(hour=9,minute=0,second=0,microsecond=0)
    book_start=(datetime.now()-timedelta(days=1)).replace(hour=10,minute=0,second=0,microsecond=0)
    book_end=(datetime.now()+timedelta(days=30)).replace(hour=23,minute=59,second=0,microsecond=0)
    exam=db.execute('SELECT id FROM examinations WHERE name=?',('Software Engineering Viva',)).fetchone()
    if not exam:
        eid=db.execute('''INSERT INTO examinations(course_id,name,exam_type,duration_minutes,max_marks,instructions,slot_creation_start,slot_creation_end,booking_start,booking_end,status) VALUES(?,?,?,?,?,?,?,?,?,?,?)''',(course_id,'Software Engineering Viva','Viva',20,100,'Bring your student identity card.',start.isoformat(sep=' ',timespec='minutes'),(datetime.now()+timedelta(days=20)).isoformat(sep=' ',timespec='minutes'),book_start.isoformat(sep=' ',timespec='minutes'),book_end.isoformat(sep=' ',timespec='minutes'),'Booking Open')).lastrowid
        db.execute('INSERT INTO examiner_assignments(examination_id,examiner_id) VALUES(?,?)',(eid,examiner))
        db.execute('INSERT INTO rubrics(examination_id,criterion_name,max_marks,weightage,description) VALUES(?,?,?,?,?)',(eid,'Conceptual understanding',40,1,'Understanding of core concepts'))
        db.execute('INSERT INTO rubrics(examination_id,criterion_name,max_marks,weightage,description) VALUES(?,?,?,?,?)',(eid,'Practical application',40,1,'Ability to apply concepts'))
        db.execute('INSERT INTO rubrics(examination_id,criterion_name,max_marks,weightage,description) VALUES(?,?,?,?,?)',(eid,'Communication',20,1,'Clarity and structure'))
        db.execute('INSERT INTO slots(examination_id,examiner_id,exam_date,start_time,end_time,capacity,available_seats) VALUES(?,?,?,?,?,?,?)',(eid,examiner,(datetime.now()+timedelta(days=5)).date().isoformat(),'10:00','10:20',5,5))
    db.commit()
    print('Demo data ready:')
    print('Admin: admin@emp.local / Admin@123')
    print('Examiner: examiner@emp.local / Examiner@123')
    print('Student: student@emp.local / Student@123')
finally:db.close()
