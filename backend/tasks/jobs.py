import csv, io, smtplib, uuid
from pathlib import Path
from email.message import EmailMessage
from datetime import date, timedelta
from backend.celery_app import celery
from backend.models.db import get_db
from backend.config import SMTP_HOST, SMTP_PORT, SMTP_USER, SMTP_PASSWORD, MAIL_FROM, ADMIN_EMAIL, BASE_DIR

def send_email(to_addr, subject, html):
    if not SMTP_HOST or not to_addr:
        return False
    msg = EmailMessage(); msg["Subject"] = subject; msg["From"] = MAIL_FROM; msg["To"] = to_addr
    msg.set_content("Please view this message in an HTML-capable email client.")
    msg.add_alternative(html, subtype="html")
    with smtplib.SMTP(SMTP_HOST, SMTP_PORT, timeout=15) as server:
        server.starttls()
        if SMTP_USER: server.login(SMTP_USER, SMTP_PASSWORD)
        server.send_message(msg)
    return True

@celery.task(name="backend.tasks.jobs.daily_exam_reminders")
def daily_exam_reminders():
    db = get_db()
    try:
        tomorrow = (date.today() + timedelta(days=1)).isoformat()
        rows = db.execute("""SELECT u.id,u.email,u.name,e.name exam_name,s.exam_date,s.start_time,s.end_time,x.name examiner,e.instructions
          FROM bookings b JOIN users u ON u.id=b.student_id JOIN slots s ON s.id=b.slot_id
          JOIN examinations e ON e.id=s.examination_id JOIN users x ON x.id=s.examiner_id
          WHERE b.status='Booked' AND s.exam_date=?""", (tomorrow,)).fetchall()
        sent = 0
        for r in rows:
            html = f"<h2>Examination reminder</h2><p>Hello {r['name']},</p><p><b>{r['exam_name']}</b> is scheduled for {r['exam_date']} from {r['start_time']} to {r['end_time']}.</p><p>Examiner: {r['examiner']}</p><p>{r['instructions'] or ''}</p>"
            if send_email(r['email'], "Upcoming examination reminder", html): sent += 1
            db.execute("INSERT INTO notifications(user_id,title,message) VALUES(?,?,?)", (r['id'],"Upcoming examination",f"{r['exam_name']} on {r['exam_date']} at {r['start_time']}"))
        db.commit(); return {"reminders": len(rows), "emails_sent": sent}
    finally: db.close()

@celery.task(name="backend.tasks.jobs.monthly_exam_report")
def monthly_exam_report():
    db = get_db()
    try:
        today = date.today()
        first_this_month = today.replace(day=1)
        last_month_end = first_this_month - timedelta(days=1)
        last_month_start = last_month_end.replace(day=1)
        start = last_month_start.isoformat()
        end = (first_this_month - timedelta(days=1)).isoformat()
        stats = {
          "examinations_conducted": db.execute("SELECT COUNT(DISTINCT e.id) FROM examinations e JOIN slots s ON s.examination_id=e.id WHERE e.status='Completed' AND s.exam_date BETWEEN ? AND ?", (start,end)).fetchone()[0],
          "students_evaluated": db.execute("SELECT COUNT(*) FROM evaluations WHERE date(evaluation_date) BETWEEN ? AND ?", (start,end)).fetchone()[0],
          "completed_bookings": db.execute("SELECT COUNT(*) FROM bookings b JOIN slots s ON s.id=b.slot_id WHERE b.status='Completed' AND s.exam_date BETWEEN ? AND ?", (start,end)).fetchone()[0],
          "pending_evaluations": db.execute("SELECT COUNT(*) FROM bookings b JOIN slots s ON s.id=b.slot_id WHERE b.status='Booked' AND s.exam_date BETWEEN ? AND ? AND NOT EXISTS(SELECT 1 FROM evaluations v WHERE v.booking_id=b.id)", (start,end)).fetchone()[0],
        }
        active = db.execute("SELECT u.name,COUNT(*) total FROM evaluations v JOIN users u ON u.id=v.examiner_id WHERE date(v.evaluation_date) BETWEEN ? AND ? GROUP BY v.examiner_id ORDER BY total DESC LIMIT 5", (start,end)).fetchall()
        html = f"<h1>Monthly Examination Report — {last_month_start.strftime('%B %Y')}</h1><ul>" + "".join(f"<li>{k.replace('_',' ').title()}: {v}</li>" for k,v in stats.items()) + "</ul><h2>Most active examiners</h2><ol>" + "".join(f"<li>{r['name']}: {r['total']}</li>" for r in active) + "</ol>"
        emailed = send_email(ADMIN_EMAIL, "Monthly examination report", html)
        return {**stats, "period": f"{start} to {end}", "email_sent": emailed}
    finally: db.close()

@celery.task(name="backend.tasks.jobs.export_student_history")
def export_student_history(student_id):
    db = get_db()
    try:
        rows = db.execute("""SELECT COALESCE(NULLIF(u.student_number,''),CAST(u.id AS TEXT)) student_id,e.name examination,c.name course,s.exam_date,
          x.name examiner,ev.total_marks,b.status booking_status
          FROM bookings b JOIN slots s ON s.id=b.slot_id JOIN examinations e ON e.id=s.examination_id
          JOIN courses c ON c.id=e.course_id JOIN users u ON u.id=b.student_id JOIN users x ON x.id=s.examiner_id
          LEFT JOIN evaluations ev ON ev.booking_id=b.id WHERE b.student_id=? ORDER BY s.exam_date DESC""", (student_id,)).fetchall()
        output = io.StringIO(); writer = csv.writer(output)
        writer.writerow(["Student ID","Examination Name","Course","Examination Date","Examiner","Marks Obtained","Booking Status"])
        for r in rows: writer.writerow([r[k] for k in r.keys()])
        content = output.getvalue()
        export_dir = BASE_DIR / "instance" / "exports"
        export_dir.mkdir(parents=True, exist_ok=True)
        filename = f"history-{student_id}-{uuid.uuid4().hex[:10]}.csv"
        (export_dir / filename).write_text(content, encoding="utf-8-sig")
        db.execute("INSERT INTO notifications(user_id,title,message) VALUES(?,?,?)", (student_id,"History export ready",f"Your CSV export is ready: {filename}")); db.commit()
        return {"filename": filename, "rows": len(rows)}
    finally: db.close()
