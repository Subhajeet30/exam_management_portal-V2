<<<<<<< HEAD
# ExamFlow — Examination Management Portal (EMP V2)

A local-first Examination Management Portal built to the supplied V2 specification. The application has three roles (Admin, Examiner and Student), a Flask JSON API, a Vue 3 frontend, Bootstrap styling, SQLite persistence, Redis caching and Celery background jobs.

## 1. Technology stack

- Python 3.10+ and Flask 3
- Vue 3 (browser build) and Bootstrap 5.3
- SQLite (database and tables are created by Python at first startup)
- Redis (cache and Celery broker/result backend)
- Celery (daily reminders, monthly report and student CSV export)

The Vue and Bootstrap browser builds are loaded from public CDNs. An internet connection is therefore needed for the browser to fetch those libraries unless you download and vendor the official distribution files locally. No additional frontend framework or CSS framework is used.

## 2. Project structure

```text
examination_management_portal/
├── backend/
│   ├── app.py
│   ├── config.py
│   ├── celery_app.py
│   ├── seed_demo.py
│   ├── models/db.py
│   ├── routes/api.py
│   ├── services/cache.py
│   └── tasks/jobs.py
├── frontend/
│   ├── index.html
│   └── src/
│       ├── app.js
│       ├── styles.css
│       ├── components/
│       ├── services/
│       └── views/
├── scripts/
├── requirements.txt
├── .env.example
├── run_windows.bat
├── start_redis_windows.bat
├── start_celery_worker_windows.bat
└── start_celery_beat_windows.bat
```

## 3. Windows setup

Prerequisites: Python 3.10+, Docker Desktop (for a local Redis container), and a modern browser.

1. Extract the ZIP to a folder such as `C:\EMP\examination_management_portal`.
2. Start Docker Desktop.
3. Double-click `start_redis_windows.bat` (first time only). If the container already exists, run `docker start emp-redis` in a terminal.
4. Double-click `run_windows.bat`. It creates `.venv`, installs Python packages, copies `.env.example` to `.env` if needed, initializes the SQLite database and starts Flask.
5. Open `http://127.0.0.1:5000`.
6. For asynchronous jobs, open a second terminal in the project folder and run `start_celery_worker_windows.bat`.
7. For scheduled daily/monthly jobs, open a third terminal and run `start_celery_beat_windows.bat`.

The Flask process and Redis container must remain running. Celery worker is required for CSV export and background jobs; Celery Beat is required for scheduled reminders and monthly reports.

## 4. Demo accounts

The only account created automatically at first database initialization is the Admin (as required by the specification):

- Admin: `admin@emp.local` / `Admin@123`

To add a ready-made local demo Examiner, Student, course, examination, rubric and slot, stop the Flask server and run:

```bash
python -m backend.seed_demo
```

Demo credentials:

- Examiner: `examiner@emp.local` / `Examiner@123`
- Student: `student@emp.local` / `Student@123`

The seed command is optional and safe to run more than once. Student self-registration is available from the login screen. Admin creates Examiner accounts; Examiner registration is intentionally not exposed.

## 5. Environment configuration

Copy `.env.example` to `.env`. At minimum, set a unique `SECRET_KEY` and a strong `ADMIN_PASSWORD` before using anything beyond a local viva demo. The application reads environment variables directly; for a shell session, export them before starting Python, or load them through your preferred environment setup.

Redis defaults to `redis://localhost:6379/0`. Optional SMTP values in `.env` enable outbound email. Without SMTP configuration, in-app notifications still work, but email delivery is not attempted.

## 6. Background jobs

- Daily reminders: Celery Beat schedules the reminder task daily at 08:00 Asia/Kolkata. It creates in-app notifications for students with an examination tomorrow and sends email when SMTP is configured.
- Monthly report: Celery Beat schedules the HTML report on the first day of each month at 08:00 Asia/Kolkata. It calculates examinations completed, students evaluated, completed bookings, pending evaluations and examiner activity; email delivery requires SMTP.
- Student CSV export: the Student dashboard's **Export history CSV** button enqueues a Celery task. The worker writes a CSV under `instance/exports` and creates an in-app notification with a download link.

For an immediate local test, you can invoke tasks from a Python shell after Redis and the worker are running, or use Celery's task invocation from the project root.

## 7. Main workflows

### Admin
1. Sign in with the pre-created Admin account.
2. Create Courses.
3. Add Examiner accounts.
4. Create an Examination, assign examiners and define slot/booking windows.
5. Set status to `Slot Creation` when examiner slots should be created.
6. Add rubric criteria.
7. Set status to `Booking Open` when students may reserve slots.
8. Review bookings, reschedule a booking to another slot for the same examination if needed, and publish results after evaluations are submitted.
9. Review dashboard and reports.

### Examiner
1. Sign in with credentials created by Admin.
2. View assigned examinations.
3. During the configured slot-creation window and while status is `Slot Creation`, create slots.
4. View students booked into their slots and submit marks against every configured rubric criterion.
5. Admin publishes the results.

### Student
1. Register and sign in.
2. Search examinations and view open slots.
3. Book one slot per examination, or cancel before the booking deadline.
4. View booking history, notifications and published results.
5. Queue a CSV export of examination history.

## 8. API resource endpoints

All endpoints are prefixed with `/api`. Authentication uses Flask's signed server-side session cookie (the session payload is stored in a signed cookie).

| Method | Endpoint | Access / purpose |
|---|---|---|
| GET | `/health` | Health check |
| POST | `/auth/register` | Student registration |
| POST | `/auth/login` | Login |
| POST | `/auth/logout` | Logout |
| GET | `/auth/me` | Current session |
| GET | `/dashboard` | Role dashboard metrics |
| GET/POST | `/courses` | List / create courses |
| PUT/DELETE | `/courses/<id>` | Update / delete course (Admin) |
| GET/POST | `/examinations` | List / create examinations |
| PUT/DELETE | `/examinations/<id>` | Update / delete examination (Admin) |
| GET | `/users` | List users (Admin) |
| POST | `/examiners` | Create examiner (Admin) |
| GET/POST | `/rubrics/<exam_id>` | List / add rubric criteria |
| DELETE | `/rubrics/item/<id>` | Delete rubric criterion |
| GET/POST | `/slots` | List / create slots |
| PUT | `/slots/<id>` | Update unbooked slot |
| POST | `/slots/<id>/book` | Book slot (Student) |
| GET | `/bookings` | Role-filtered bookings |
| POST | `/bookings/<id>/cancel` | Cancel booking before deadline |
| POST | `/evaluations/<booking_id>` | Submit rubric evaluation (Examiner) |
| POST | `/examinations/<id>/complete` | Mark assigned examination completed (Examiner) |
| POST | `/examinations/<id>/publish` | Publish results (Admin) |
| POST | `/admin/bookings/<id>/reschedule` | Reschedule booking (Admin) |
| GET | `/results` | Published results |
| POST | `/exports/history` | Queue CSV export (Student) |
| GET | `/exports/<filename>` | Download own generated CSV |
| GET | `/notifications` | Current user's notifications |
| GET | `/reports/summary` | Admin analytics |

## 9. Database / ER model

SQLite tables are created programmatically in `backend/models/db.py` on application startup. No manual database creation is needed.

```mermaid
erDiagram
  USERS ||--o{ EXAMINER_ASSIGNMENTS : assigned
  EXAMINATIONS ||--o{ EXAMINER_ASSIGNMENTS : has
  COURSES ||--o{ EXAMINATIONS : contains
  EXAMINATIONS ||--o{ RUBRICS : defines
  EXAMINATIONS ||--o{ SLOTS : schedules
  USERS ||--o{ SLOTS : creates
  USERS ||--o{ BOOKINGS : makes
  SLOTS ||--o{ BOOKINGS : receives
  BOOKINGS ||--o| EVALUATIONS : evaluated_by
  USERS ||--o{ EVALUATIONS : examiner
  EVALUATIONS ||--o{ EVALUATION_DETAILS : contains
  RUBRICS ||--o{ EVALUATION_DETAILS : scored_against
  USERS ||--o{ NOTIFICATIONS : receives
```

## 10. Business rules implemented

- Only one Admin is created programmatically; no Admin registration exists.
- Only Students can self-register. Examiner accounts are created by Admin.
- Role checks are enforced on API routes, not only by hiding frontend buttons.
- Examiner slot creation checks assignment, examination status and slot-creation dates.
- Student booking checks booking dates, examination status, slot availability and one active booking per examination.
- Booking uses a SQLite immediate transaction to reduce race-condition/overbooking risk.
- Slot seat count and Full/Available status are updated on booking/cancellation.
- Examiners can evaluate only students booked into their own slots.
- Marks are validated against every rubric criterion's maximum.
- Results are visible to students only after Admin publishes them.
- CSV download checks that the export filename belongs to the signed-in student.

## 11. Testing checklist for viva

- [ ] Admin login works; no Admin registration route exists.
- [ ] Student can register and log in.
- [ ] Examiner cannot self-register; Admin can create an Examiner.
- [ ] Admin can create a course and examination.
- [ ] Examiner not assigned to an examination cannot create its slot.
- [ ] Examiner cannot create slots outside the slot creation window.
- [ ] Student cannot book before/after booking window.
- [ ] Two booking attempts cannot consume the same final seat.
- [ ] Student cannot hold two active bookings for one examination.
- [ ] Student cannot cancel after the deadline.
- [ ] Examiner cannot evaluate another examiner's booking.
- [ ] Marks above rubric maximum are rejected.
- [ ] Unpublished result is not shown to Student; published result is shown.
- [ ] Student CSV export creates a file and notification when Celery worker is running.
- [ ] Redis cache is reachable and Celery tasks execute when Redis is running.
- [ ] Monthly report email works after SMTP configuration.

## 12. Security and academic-use notes

This is a local academic project baseline, not a production-hardened examination platform. Before production use, add CSRF protection for cookie-authenticated state-changing requests, stricter password policy/rate limiting, secure HTTPS cookies, audit logs, stronger administrative account provisioning, formal timezone-aware scheduling, backups, retention policies and integration tests. Change all demo passwords and the Flask secret key.

AI/LLM declaration: adapt this statement to your institution's required form and your actual use. Example: “AI assistance was used to help plan the application structure, explain framework concepts, generate and review portions of implementation code, and prepare documentation. The student reviewed, tested, modified and is responsible for understanding and explaining the submitted code.” Do not claim work you did not personally verify or understand.

## 13. Viva preparation

Run `python scripts/verify_project.py` for dependency-free syntax/schema checks. Start with `docs/VIVA_GUIDE.md`. Be prepared to explain the request lifecycle, session authentication, role-based authorization, SQLite transactions, database relationships, Redis caching, Celery worker/beat distinction, scheduled jobs, and why booking uses a transaction.
=======
# exam_management_portal-V2
>>>>>>> eee92c187989ae6ee1e24fde9b2d327f4a73344f
