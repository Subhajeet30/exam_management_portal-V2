from datetime import datetime, date
from flask import Blueprint, request, session, jsonify, make_response, send_from_directory, abort
from werkzeug.security import check_password_hash, generate_password_hash
from backend.models.db import get_db
from backend.services.cache import get_cache, set_cache, delete_pattern
from backend.tasks.jobs import export_student_history
from backend.config import BASE_DIR

api = Blueprint('api', __name__, url_prefix='/api')

def ok(data=None, message="OK", status=200): return jsonify({"success": True, "message": message, "data": data}), status
def fail(message, status=400): return jsonify({"success": False, "message": message}), status

def current_user(): return session.get('user')
def require(*roles):
    user = current_user()
    if not user: return None, fail("Authentication required", 401)
    if roles and user['role'] not in roles: return None, fail("You do not have permission for this action", 403)
    return user, None

def body(): return request.get_json(silent=True) or {}
def asdict(row): return dict(row) if row else None

def invalidate():
    delete_pattern("emp:*")

@api.get('/health')
def health():
    return ok({"api":"running", "time":datetime.now().isoformat()})

@api.post('/auth/register')
def register():
    d=body(); name=(d.get('name') or '').strip(); email=(d.get('email') or '').strip().lower(); password=d.get('password') or ''
    if not name or not email or len(password)<8: return fail("Name, valid email and password (minimum 8 characters) are required")
    db=get_db()
    try:
        cur=db.execute("INSERT INTO users(name,email,password_hash,role,phone,department,student_number) VALUES(?,?,?,'student',?,?,?)",
          (name,email,generate_password_hash(password),d.get('phone',''),d.get('department',''),d.get('student_number','')))
        db.commit(); user=dict(db.execute("SELECT id,name,email,role,phone,department,student_number FROM users WHERE id=?",(cur.lastrowid,)).fetchone())
        session['user']=user; return ok(user,"Student account created",201)
    except Exception as e:
        db.rollback(); return fail("Email already registered or invalid registration details")
    finally: db.close()

@api.post('/auth/login')
def login():
    d=body(); email=(d.get('email') or '').strip().lower(); password=d.get('password') or ''
    db=get_db()
    try:
        row=db.execute("SELECT * FROM users WHERE email=? AND active=1",(email,)).fetchone()
        if not row or not check_password_hash(row['password_hash'],password): return fail("Invalid email or password",401)
        user={k:row[k] for k in ('id','name','email','role','phone','department','student_number')}
        session.clear(); session['user']=user; return ok(user,"Login successful")
    finally: db.close()

@api.post('/auth/logout')
def logout(): session.clear(); return ok(message="Logged out")

@api.get('/auth/me')
def me():
    u=current_user()
    return ok(u) if u else fail("Not logged in",401)

@api.put('/profile')
def update_profile():
    u,err=require('student','examiner','admin')
    if err:return err
    d=body(); db=get_db()
    try:
        db.execute("UPDATE users SET name=?,phone=?,department=? WHERE id=?",(d.get('name',u['name']),d.get('phone',''),d.get('department',''),u['id']))
        db.commit(); u.update({k:d.get(k,u.get(k,'')) for k in ('name','phone','department')}); session['user']=u
        return ok(u,"Profile updated")
    finally:db.close()

@api.get('/public/examinations')
def public_examinations():
    key='emp:public:examinations'; cached=get_cache(key)
    if cached is not None:return ok(cached)
    db=get_db()
    try:
        rows=[dict(r) for r in db.execute("SELECT e.id,e.name,e.exam_type,e.duration_minutes,e.max_marks,e.status,e.booking_start,e.booking_end,c.code course_code,c.name course_name FROM examinations e JOIN courses c ON c.id=e.course_id WHERE e.status IN ('Slot Creation','Booking Open','Closed') ORDER BY e.booking_start DESC").fetchall()]
        set_cache(key,rows,90); return ok(rows)
    finally:db.close()

@api.get('/dashboard')
def dashboard():
    u,err=require('admin','examiner','student')
    if err:return err
    db=get_db()
    try:
        if u['role']=='admin':
            data={"courses":db.execute("SELECT COUNT(*) FROM courses").fetchone()[0],"examinations":db.execute("SELECT COUNT(*) FROM examinations").fetchone()[0],"students":db.execute("SELECT COUNT(*) FROM users WHERE role='student'").fetchone()[0],"examiners":db.execute("SELECT COUNT(*) FROM users WHERE role='examiner'").fetchone()[0],"slots":db.execute("SELECT COUNT(*) FROM slots").fetchone()[0],"bookings":db.execute("SELECT COUNT(*) FROM bookings WHERE status='Booked'").fetchone()[0],"pending_evaluations":db.execute("SELECT COUNT(*) FROM bookings b JOIN slots s ON s.id=b.slot_id WHERE b.status='Booked' AND s.exam_date<date('now') AND NOT EXISTS(SELECT 1 FROM evaluations e WHERE e.booking_id=b.id)").fetchone()[0]}
        elif u['role']=='examiner':
            data={"assigned_examinations":db.execute("SELECT COUNT(*) FROM examiner_assignments WHERE examiner_id=?",(u['id'],)).fetchone()[0],"slots":db.execute("SELECT COUNT(*) FROM slots WHERE examiner_id=?",(u['id'],)).fetchone()[0],"booked_students":db.execute("SELECT COUNT(*) FROM bookings b JOIN slots s ON s.id=b.slot_id WHERE s.examiner_id=? AND b.status='Booked'",(u['id'],)).fetchone()[0],"pending_evaluations":db.execute("SELECT COUNT(*) FROM bookings b JOIN slots s ON s.id=b.slot_id WHERE s.examiner_id=? AND b.status='Booked' AND NOT EXISTS(SELECT 1 FROM evaluations e WHERE e.booking_id=b.id)",(u['id'],)).fetchone()[0]}
        else:
            data={"available_examinations":db.execute("SELECT COUNT(*) FROM examinations WHERE status='Booking Open'").fetchone()[0],"bookings":db.execute("SELECT COUNT(*) FROM bookings WHERE student_id=? AND status='Booked'",(u['id'],)).fetchone()[0],"results":db.execute("SELECT COUNT(*) FROM evaluations WHERE student_id=?",(u['id'],)).fetchone()[0]}
        return ok(data)
    finally:db.close()

@api.get('/courses')
def courses():
    u,err=require('admin','examiner','student')
    if err:return err
    db=get_db()
    try:return ok([dict(r) for r in db.execute("SELECT * FROM courses ORDER BY name").fetchall()])
    finally:db.close()

@api.route('/courses',methods=['POST'])
def create_course():
    u,err=require('admin')
    if err:return err
    d=body()
    if not d.get('code') or not d.get('name'):return fail("Course code and name are required")
    db=get_db()
    try:
        cur=db.execute("INSERT INTO courses(code,name,description,status) VALUES(?,?,?,?)",(d['code'].strip().upper(),d['name'].strip(),d.get('description',''),d.get('status','Active')));db.commit();invalidate()
        return ok(asdict(db.execute("SELECT * FROM courses WHERE id=?",(cur.lastrowid,)).fetchone()),"Course created",201)
    except Exception:return fail("Course code already exists")
    finally:db.close()

@api.put('/courses/<int:cid>')
def update_course(cid):
    u,err=require('admin')
    if err:return err
    d=body();db=get_db()
    try:
        db.execute("UPDATE courses SET code=?,name=?,description=?,status=? WHERE id=?",(d.get('code','').upper(),d.get('name',''),d.get('description',''),d.get('status','Active'),cid));db.commit();invalidate();return ok(message="Course updated")
    finally:db.close()

@api.delete('/courses/<int:cid>')
def delete_course(cid):
    u,err=require('admin')
    if err:return err
    db=get_db()
    try:
        db.execute("DELETE FROM courses WHERE id=?",(cid,));db.commit();invalidate();return ok(message="Course deleted")
    except Exception:return fail("Course cannot be deleted because examinations are linked to it")
    finally:db.close()

@api.get('/examinations')
def examinations():
    u,err=require('admin','examiner','student')
    if err:return err
    key='emp:examinations:all'; rows=get_cache(key)
    if rows is None:
        db=get_db()
        try:rows=[dict(r) for r in db.execute("SELECT e.*,c.code course_code,c.name course_name,(SELECT group_concat(examiner_id, ',') FROM examiner_assignments a WHERE a.examination_id=e.id) assigned_examiner_ids FROM examinations e JOIN courses c ON c.id=e.course_id ORDER BY e.created_at DESC").fetchall()];set_cache(key,rows,90)
        finally:db.close()
    if u['role']=='examiner': rows=[r for r in rows if _assigned(u['id'],r['id'])]
    if u['role']=='student': rows=[r for r in rows if r['status']!='Draft']
    q=request.args.get('q','').lower()
    if q:rows=[r for r in rows if q in r['name'].lower() or q in r['course_name'].lower() or q in r['course_code'].lower()]
    return ok(rows)

def _assigned(exam_id, examiner_id):
    db=get_db()
    try:return bool(db.execute("SELECT 1 FROM examiner_assignments WHERE examination_id=? AND examiner_id=?",(examiner_id,exam_id)).fetchone())
    finally:db.close()

@api.post('/examinations')
def create_exam():
    u,err=require('admin')
    if err:return err
    d=body(); required=['course_id','name','exam_type','duration_minutes','max_marks','slot_creation_start','slot_creation_end','booking_start','booking_end']
    if any(d.get(k) in (None,'') for k in required):return fail("Complete all required examination fields")
    if not (d['slot_creation_start'] < d['slot_creation_end'] <= d['booking_start'] < d['booking_end']):return fail("Timeline must be ordered: slot creation start/end, then booking start/end")
    db=get_db()
    try:
        cur=db.execute("INSERT INTO examinations(course_id,name,exam_type,duration_minutes,max_marks,instructions,slot_creation_start,slot_creation_end,booking_start,booking_end,status) VALUES(?,?,?,?,?,?,?,?,?,?,?)",(d['course_id'],d['name'],d['exam_type'],int(d['duration_minutes']),float(d['max_marks']),d.get('instructions',''),d['slot_creation_start'],d['slot_creation_end'],d['booking_start'],d['booking_end'],d.get('status','Draft')))
        eid=cur.lastrowid
        for examiner_id in d.get('examiner_ids',[]):db.execute("INSERT OR IGNORE INTO examiner_assignments(examination_id,examiner_id) VALUES(?,?)",(eid,examiner_id))
        db.commit();invalidate();return ok({"id":eid},"Examination created",201)
    except Exception as e:db.rollback();return fail("Unable to create examination. Check course and examiner selections.")
    finally:db.close()

@api.put('/examinations/<int:eid>')
def update_exam(eid):
    u,err=require('admin')
    if err:return err
    d=body()
    if not (d.get('slot_creation_start','') < d.get('slot_creation_end','') <= d.get('booking_start','') < d.get('booking_end','')):return fail("Timeline must be ordered: slot creation start/end, then booking start/end")
    db=get_db()
    try:
        db.execute("UPDATE examinations SET course_id=?,name=?,exam_type=?,duration_minutes=?,max_marks=?,instructions=?,slot_creation_start=?,slot_creation_end=?,booking_start=?,booking_end=?,status=? WHERE id=?",(d['course_id'],d['name'],d['exam_type'],d['duration_minutes'],d['max_marks'],d.get('instructions',''),d['slot_creation_start'],d['slot_creation_end'],d['booking_start'],d['booking_end'],d['status'],eid))
        db.execute("DELETE FROM examiner_assignments WHERE examination_id=?",(eid,))
        for xid in d.get('examiner_ids',[]):db.execute("INSERT OR IGNORE INTO examiner_assignments(examination_id,examiner_id) VALUES(?,?)",(eid,xid))
        db.commit();invalidate();return ok(message="Examination updated")
    except Exception:db.rollback();return fail("Unable to update examination")
    finally:db.close()

@api.delete('/examinations/<int:eid>')
def delete_exam(eid):
    u,err=require('admin')
    if err:return err
    db=get_db()
    try:db.execute("DELETE FROM examinations WHERE id=?",(eid,));db.commit();invalidate();return ok(message="Examination deleted")
    except Exception:return fail("Cannot delete an examination with existing slots or bookings")
    finally:db.close()

@api.get('/users')
def users():
    u,err=require('admin')
    if err:return err
    role=request.args.get('role');db=get_db()
    try:
        sql="SELECT id,name,email,role,phone,department,student_number,active,created_at FROM users";params=()
        if role:sql+=" WHERE role=?";params=(role,)
        return ok([dict(r) for r in db.execute(sql+" ORDER BY name",params).fetchall()])
    finally:db.close()

@api.post('/examiners')
def create_examiner():
    u,err=require('admin')
    if err:return err
    d=body()
    if not d.get('name') or not d.get('email') or len(d.get('password',''))<8:return fail("Name, email and password (minimum 8 characters) are required")
    db=get_db()
    try:
        cur=db.execute("INSERT INTO users(name,email,password_hash,role,phone,department) VALUES(?,?,?,'examiner',?,?)",(d['name'],d['email'].lower(),generate_password_hash(d['password']),d.get('phone',''),d.get('department','')));db.commit()
        return ok({"id":cur.lastrowid},"Examiner created",201)
    except Exception:return fail("Email already exists")
    finally:db.close()

@api.put('/users/<int:uid>/status')
def user_status(uid):
    u,err=require('admin')
    if err:return err
    active=1 if body().get('active',True) else 0;db=get_db()
    try:db.execute("UPDATE users SET active=? WHERE id=? AND role!='admin'",(active,uid));db.commit();return ok(message="User status updated")
    finally:db.close()

@api.get('/rubrics/<int:eid>')
def get_rubrics(eid):
    u,err=require('admin','examiner','student')
    if err:return err
    key=f'emp:rubrics:{eid}'; rows=get_cache(key)
    if rows is None:
        db=get_db()
        try:rows=[dict(r) for r in db.execute("SELECT * FROM rubrics WHERE examination_id=?",(eid,)).fetchall()];set_cache(key,rows,180)
        finally:db.close()
    return ok(rows)

@api.post('/rubrics/<int:eid>')
def add_rubric(eid):
    u,err=require('admin')
    if err:return err
    d=body()
    if not d.get('criterion_name') or float(d.get('max_marks',0))<=0:return fail("Criterion and positive maximum marks are required")
    db=get_db()
    try:
        cur=db.execute("INSERT INTO rubrics(examination_id,criterion_name,max_marks,weightage,description) VALUES(?,?,?,?,?)",(eid,d['criterion_name'],d['max_marks'],d.get('weightage',1),d.get('description','')));db.commit();delete_pattern(f'emp:rubrics:{eid}');return ok({"id":cur.lastrowid},"Rubric added",201)
    finally:db.close()

@api.delete('/rubrics/item/<int:rid>')
def delete_rubric(rid):
    u,err=require('admin')
    if err:return err
    db=get_db()
    try:
        row=db.execute("SELECT examination_id FROM rubrics WHERE id=?",(rid,)).fetchone();db.execute("DELETE FROM rubrics WHERE id=?",(rid,));db.commit()
        if row:delete_pattern(f'emp:rubrics:{row[0]}')
        return ok(message="Rubric deleted")
    finally:db.close()

@api.get('/slots')
def slots():
    u,err=require('admin','examiner','student')
    if err:return err
    db=get_db()
    try:
        sql="SELECT s.*,e.name examination_name,x.name examiner_name,(SELECT COUNT(*) FROM bookings b WHERE b.slot_id=s.id AND b.status='Booked') booked_count FROM slots s JOIN examinations e ON e.id=s.examination_id JOIN users x ON x.id=s.examiner_id"
        params=[]
        if u['role']=='examiner':sql+=" WHERE s.examiner_id=?";params.append(u['id'])
        elif u['role']=='student':sql+=" WHERE s.status='Available' AND s.available_seats>0 AND e.status='Booking Open'"
        sql+=" ORDER BY s.exam_date,s.start_time"
        return ok([dict(r) for r in db.execute(sql,params).fetchall()])
    finally:db.close()

@api.post('/slots')
def create_slot():
    u,err=require('examiner')
    if err:return err
    d=body();db=get_db()
    try:
        exam=db.execute("SELECT * FROM examinations WHERE id=?",(d.get('examination_id'),)).fetchone()
        now=datetime.now().strftime('%Y-%m-%d %H:%M')
        if not exam or exam['status']!='Slot Creation' or not (exam['slot_creation_start']<=now<=exam['slot_creation_end']):return fail("Slot creation is not currently open for this examination")
        if not d.get('exam_date') or d.get('exam_date','')<date.today().isoformat() or not d.get('start_time') or not d.get('end_time') or d['end_time']<=d['start_time'] or int(d.get('capacity',0))<1:return fail("Valid date, ordered times and positive capacity are required")
        assigned=db.execute("SELECT 1 FROM examiner_assignments WHERE examination_id=? AND examiner_id=?",(exam['id'],u['id'])).fetchone()
        if not assigned:return fail("You are not assigned to this examination",403)
        cur=db.execute("INSERT INTO slots(examination_id,examiner_id,exam_date,start_time,end_time,capacity,available_seats,meeting_link) VALUES(?,?,?,?,?,?,?,?)",(exam['id'],u['id'],d['exam_date'],d['start_time'],d['end_time'],int(d['capacity']),int(d['capacity']),d.get('meeting_link','')));db.commit();return ok({"id":cur.lastrowid},"Slot created",201)
    except Exception:return fail("Slot overlaps an existing unique time or has invalid values")
    finally:db.close()

@api.put('/slots/<int:sid>')
def update_slot(sid):
    u,err=require('examiner','admin')
    if err:return err
    d=body();db=get_db()
    try:
        slot=db.execute("SELECT * FROM slots WHERE id=?",(sid,)).fetchone()
        if not slot:return fail("Slot not found",404)
        if u['role']=='examiner' and slot['examiner_id']!=u['id']:return fail("Not your slot",403)
        exam=db.execute("SELECT status,booking_start FROM examinations WHERE id=?",(slot['examination_id'],)).fetchone()
        if u['role']=='examiner' and (exam['status']!='Slot Creation' or datetime.now().strftime('%Y-%m-%d %H:%M')>=exam['booking_start']):return fail("Slots can only be edited before student booking begins")
        if db.execute("SELECT COUNT(*) FROM bookings WHERE slot_id=?",(sid,)).fetchone()[0]>0:return fail("Slots with booking history cannot be edited; ask Admin to reschedule")
        new_start=d.get('start_time',slot['start_time']);new_end=d.get('end_time',slot['end_time']);new_capacity=int(d.get('capacity',slot['capacity']))
        if new_end<=new_start or new_capacity<1:return fail("End time must be after start time and capacity must be positive")
        db.execute("UPDATE slots SET exam_date=?,start_time=?,end_time=?,capacity=?,available_seats=?,meeting_link=? WHERE id=?",(d.get('exam_date',slot['exam_date']),new_start,new_end,new_capacity,new_capacity,d.get('meeting_link',slot['meeting_link']),sid));db.commit();return ok(message="Slot updated")
    finally:db.close()

@api.delete('/slots/<int:sid>')
def delete_slot(sid):
    u,err=require('examiner','admin')
    if err:return err
    db=get_db()
    try:
        slot=db.execute("SELECT * FROM slots WHERE id=?",(sid,)).fetchone()
        if not slot:return fail("Slot not found",404)
        if u['role']=='examiner' and slot['examiner_id']!=u['id']:return fail("Not your slot",403)
        exam=db.execute("SELECT status,booking_start FROM examinations WHERE id=?",(slot['examination_id'],)).fetchone()
        if slot['status'] not in ('Available','Full') or db.execute("SELECT COUNT(*) FROM bookings WHERE slot_id=?",(sid,)).fetchone()[0]>0:return fail("A slot with booking history cannot be removed")
        if u['role']=='examiner' and (exam['status']!='Slot Creation' or datetime.now().strftime('%Y-%m-%d %H:%M')>=exam['booking_start']):return fail("Slots can only be removed before student booking begins")
        db.execute("DELETE FROM slots WHERE id=?",(sid,));db.commit();return ok(message="Slot removed")
    finally:db.close()

@api.post('/slots/<int:sid>/book')
def book_slot(sid):
    u,err=require('student')
    if err:return err
    db=get_db()
    try:
        db.execute("BEGIN IMMEDIATE")
        slot=db.execute("SELECT s.*,e.status exam_status,e.booking_start,e.booking_end FROM slots s JOIN examinations e ON e.id=s.examination_id WHERE s.id=?",(sid,)).fetchone()
        now=datetime.now().strftime('%Y-%m-%d %H:%M')
        if not slot or slot['exam_status']!='Booking Open' or slot['exam_date']<date.today().isoformat() or not (slot['booking_start']<=now<=slot['booking_end']):db.rollback();return fail("Booking is not open for this examination")
        if slot['status']!='Available' or slot['available_seats']<=0:db.rollback();return fail("This slot is full or unavailable")
        duplicate=db.execute("SELECT 1 FROM bookings b JOIN slots s ON s.id=b.slot_id WHERE b.student_id=? AND s.examination_id=? AND b.status IN ('Booked','Completed')",(u['id'],slot['examination_id'])).fetchone()
        if duplicate:db.rollback();return fail("You already have a booking for this examination")
        cur=db.execute("INSERT INTO bookings(student_id,slot_id) VALUES(?,?)",(u['id'],sid))
        remaining=slot['available_seats']-1;status='Full' if remaining==0 else 'Available'
        db.execute("UPDATE slots SET available_seats=?,status=? WHERE id=?",(remaining,status,sid));db.commit()
        return ok({"booking_id":cur.lastrowid,"remaining_seats":remaining},"Slot booked successfully",201)
    except Exception:db.rollback();return fail("Unable to book this slot; it may have just been taken")
    finally:db.close()

@api.post('/bookings/<int:bid>/cancel')
def cancel_booking(bid):
    u,err=require('student','admin')
    if err:return err
    db=get_db()
    try:
        db.execute("BEGIN IMMEDIATE")
        row=db.execute("SELECT b.*,s.id slot_id,s.available_seats,s.capacity,s.examination_id,e.booking_end FROM bookings b JOIN slots s ON s.id=b.slot_id JOIN examinations e ON e.id=s.examination_id WHERE b.id=?",(bid,)).fetchone()
        if not row:return fail("Booking not found",404)
        if u['role']=='student' and row['student_id']!=u['id']:return fail("Not your booking",403)
        if row['status']!='Booked' or datetime.now().strftime('%Y-%m-%d %H:%M')>row['booking_end']:return fail("Booking can no longer be cancelled")
        db.execute("UPDATE bookings SET status='Cancelled' WHERE id=?",(bid,));db.execute("UPDATE slots SET available_seats=MIN(capacity,available_seats+1),status='Available' WHERE id=?",(row['slot_id'],));db.commit();return ok(message="Booking cancelled")
    finally:db.close()

@api.get('/bookings')
def bookings():
    u,err=require('admin','examiner','student')
    if err:return err
    db=get_db()
    try:
        sql="SELECT b.*,u.name student_name,u.email student_email,s.exam_date,s.start_time,s.end_time,s.examiner_id,x.name examiner_name,e.name examination_name,e.id examination_id,c.name course_name,CASE WHEN v.status='Published' THEN v.total_marks ELSE NULL END total_marks,CASE WHEN v.status='Published' THEN v.remarks ELSE NULL END remarks FROM bookings b JOIN users u ON u.id=b.student_id JOIN slots s ON s.id=b.slot_id JOIN users x ON x.id=s.examiner_id JOIN examinations e ON e.id=s.examination_id JOIN courses c ON c.id=e.course_id LEFT JOIN evaluations v ON v.booking_id=b.id"
        params=[]
        if u['role']=='student':sql+=" WHERE b.student_id=?";params=[u['id']]
        elif u['role']=='examiner':sql+=" WHERE s.examiner_id=?";params=[u['id']]
        sql+=" ORDER BY s.exam_date DESC,s.start_time"
        return ok([dict(r) for r in db.execute(sql,params).fetchall()])
    finally:db.close()

@api.post('/evaluations/<int:bid>')
def evaluate(bid):
    u,err=require('examiner')
    if err:return err
    d=body();db=get_db()
    try:
        booking=db.execute("SELECT b.*,s.examiner_id,s.examination_id FROM bookings b JOIN slots s ON s.id=b.slot_id WHERE b.id=? AND b.status IN ('Booked','Completed')",(bid,)).fetchone()
        if not booking:return fail("Active booking not found",404)
        if booking['examiner_id']!=u['id']:return fail("You can evaluate only students booked into your slots",403)
        rubrics=db.execute("SELECT * FROM rubrics WHERE examination_id=?",(booking['examination_id'],)).fetchall()
        details=d.get('criteria',[])
        if not rubrics:return fail("Admin must configure the evaluation rubric first")
        marks_by_id={int(x['rubric_id']):float(x['marks']) for x in details if 'rubric_id' in x and 'marks' in x}
        if set(marks_by_id)!=set(r['id'] for r in rubrics):return fail("Submit marks for every rubric criterion")
        for r in rubrics:
            if marks_by_id[r['id']]<0 or marks_by_id[r['id']]>r['max_marks']:return fail(f"Marks exceed allowed range for {r['criterion_name']}")
        total=sum(marks_by_id.values()); max_total=sum(r['max_marks'] for r in rubrics)
        if total>max_total:return fail("Total marks exceed rubric maximum")
        db.execute("INSERT INTO evaluations(booking_id,student_id,examiner_id,total_marks,remarks,status) VALUES(?,?,?,?,?,'Submitted') ON CONFLICT(booking_id) DO UPDATE SET total_marks=excluded.total_marks,remarks=excluded.remarks,evaluation_date=CURRENT_TIMESTAMP,status='Submitted'",(bid,booking['student_id'],u['id'],total,d.get('remarks','')))
        ev=db.execute("SELECT id FROM evaluations WHERE booking_id=?",(bid,)).fetchone()['id'];db.execute("DELETE FROM evaluation_details WHERE evaluation_id=?",(ev,))
        for rid,marks in marks_by_id.items():db.execute("INSERT INTO evaluation_details(evaluation_id,rubric_id,marks_awarded) VALUES(?,?,?)",(ev,rid,marks))
        db.execute("UPDATE bookings SET status='Completed' WHERE id=?",(bid,))
        db.commit();return ok({"total_marks":total,"maximum_marks":max_total},"Evaluation saved; booking marked completed")
    except Exception as e:db.rollback();return fail("Unable to save evaluation")
    finally:db.close()

@api.post('/examinations/<int:eid>/complete')
def examiner_complete_exam(eid):
    u,err=require('examiner')
    if err:return err
    db=get_db()
    try:
        assigned=db.execute("SELECT 1 FROM examiner_assignments WHERE examination_id=? AND examiner_id=?",(eid,u['id'])).fetchone()
        if not assigned:return fail("You are not assigned to this examination",403)
        pending=db.execute("SELECT COUNT(*) FROM bookings b JOIN slots s ON s.id=b.slot_id WHERE s.examination_id=? AND b.status='Booked' AND NOT EXISTS(SELECT 1 FROM evaluations v WHERE v.booking_id=b.id)",(eid,)).fetchone()[0]
        if pending:return fail(f"There are {pending} pending evaluations")
        db.execute("UPDATE examinations SET status='Completed' WHERE id=?",(eid,));db.commit();return ok(message="Examination marked completed; Admin can now publish results")
    finally:db.close()

@api.post('/examinations/<int:eid>/publish')
def publish_results(eid):
    u,err=require('admin')
    if err:return err
    db=get_db()
    try:
        db.execute("UPDATE examinations SET status='Completed' WHERE id=?",(eid,));db.execute("UPDATE evaluations SET status='Published' WHERE booking_id IN (SELECT b.id FROM bookings b JOIN slots s ON s.id=b.slot_id WHERE s.examination_id=?)",(eid,));db.commit();return ok(message="Results published and examination marked completed")
    finally:db.close()

@api.post('/admin/bookings/<int:bid>/reschedule')
def reschedule_booking(bid):
    u,err=require('admin')
    if err:return err
    d=body();new_slot=d.get('slot_id')
    if not new_slot:return fail("A destination slot is required")
    db=get_db()
    try:
        db.execute("BEGIN IMMEDIATE")
        old=db.execute("SELECT b.*,s.examination_id FROM bookings b JOIN slots s ON s.id=b.slot_id WHERE b.id=?",(bid,)).fetchone()
        target=db.execute("SELECT * FROM slots WHERE id=?",(new_slot,)).fetchone()
        if not old or old['status']!='Booked' or not target or old['slot_id']==int(new_slot) or old['examination_id']!=target['examination_id'] or target['status']!='Available' or target['available_seats']<1:db.rollback();return fail("Invalid destination slot or no capacity")
        db.execute("UPDATE bookings SET slot_id=? WHERE id=?",(new_slot,bid));db.execute("UPDATE slots SET available_seats=available_seats+1,status='Available' WHERE id=?",(old['slot_id'],));left=target['available_seats']-1;db.execute("UPDATE slots SET available_seats=?,status=? WHERE id=?",(left,'Full' if left==0 else 'Available',new_slot));db.commit();return ok(message="Booking rescheduled")
    except Exception:db.rollback();return fail("Unable to reschedule booking")
    finally:db.close()

@api.get('/results')
def results():
    u,err=require('student','admin','examiner')
    if err:return err
    db=get_db()
    try:
        sql="SELECT v.*,e.name examination_name,c.name course_name,s.exam_date,x.name examiner_name,b.id booking_id FROM evaluations v JOIN bookings b ON b.id=v.booking_id JOIN slots s ON s.id=b.slot_id JOIN examinations e ON e.id=s.examination_id JOIN courses c ON c.id=e.course_id JOIN users x ON x.id=v.examiner_id WHERE v.status='Published'"
        params=[]
        if u['role']=='student':sql+=" AND v.student_id=?";params=[u['id']]
        elif u['role']=='examiner':sql+=" AND v.examiner_id=?";params=[u['id']]
        return ok([dict(r) for r in db.execute(sql+" ORDER BY v.evaluation_date DESC",params).fetchall()])
    finally:db.close()

@api.post('/exports/history')
def export_history():
    u,err=require('student')
    if err:return err
    task=export_student_history.delay(u['id'])
    return ok({"task_id":task.id},"CSV export queued. You will receive an in-app notification when it completes",202)


@api.get('/exports/<filename>')
def download_export(filename):
    u,err=require('student')
    if err:return err
    if not filename.startswith(f"history-{u['id']}-") or not filename.endswith('.csv') or '/' in filename or '\\' in filename:
        return fail("Export not found",404)
    export_dir=BASE_DIR / 'instance' / 'exports'
    path=export_dir / filename
    if not path.is_file():return fail("Export is not ready or has expired",404)
    return send_from_directory(export_dir,filename,as_attachment=True,mimetype='text/csv')

@api.get('/notifications')
def notifications():
    u,err=require('admin','examiner','student')
    if err:return err
    db=get_db()
    try:return ok([dict(r) for r in db.execute("SELECT * FROM notifications WHERE user_id=? ORDER BY created_at DESC LIMIT 50",(u['id'],)).fetchall()])
    finally:db.close()

@api.post('/notifications/<int:nid>/read')
def read_notification(nid):
    u,err=require('admin','examiner','student')
    if err:return err
    db=get_db()
    try:db.execute("UPDATE notifications SET is_read=1 WHERE id=? AND user_id=?",(nid,u['id']));db.commit();return ok(message="Notification marked read")
    finally:db.close()

@api.get('/reports/summary')
def report_summary():
    u,err=require('admin')
    if err:return err
    db=get_db()
    try:
        monthly=[dict(r) for r in db.execute("SELECT strftime('%Y-%m',s.exam_date) month,COUNT(DISTINCT e.id) examinations,COUNT(b.id) bookings FROM slots s JOIN examinations e ON e.id=s.examination_id LEFT JOIN bookings b ON b.slot_id=s.id GROUP BY month ORDER BY month DESC LIMIT 12").fetchall()]
        active=[dict(r) for r in db.execute("SELECT u.name,COUNT(v.id) evaluations FROM users u LEFT JOIN evaluations v ON v.examiner_id=u.id WHERE u.role='examiner' GROUP BY u.id ORDER BY evaluations DESC").fetchall()]
        return ok({"monthly":monthly,"examiner_activity":active})
    finally:db.close()
