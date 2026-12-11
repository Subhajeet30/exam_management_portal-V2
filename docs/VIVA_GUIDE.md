# EMP V2 — Viva learning guide

## 1. Explain the project in 30 seconds
ExamFlow is a role-based Examination Management Portal. Admins configure courses, examinations, examiners, timelines and rubrics. Examiners publish availability and assess booked students. Students register, find examinations, reserve slots, cancel within the permitted period and view published results. Flask exposes the API, Vue renders the interface, SQLite stores the records, Redis caches frequently requested data and Celery runs asynchronous and scheduled jobs.

## 2. Architecture
Browser (Vue 3 + Bootstrap) → Flask API → SQLite. The Flask API validates input, checks the session and role, applies business rules and reads/writes the database. Redis is used for cached examination/rubric data. Celery workers execute background tasks; Celery Beat sends scheduled tasks to the worker through Redis.

## 3. Flask
Flask is a Python web framework. A route maps an HTTP method and URL to a Python function. The project groups API endpoints in a Blueprint under `/api`. JSON request bodies are validated by the route before database changes are made.

## 4. Vue
Vue is a JavaScript framework for building reactive user interfaces. `data()` stores state, `computed` derives filtered values, and methods call Flask endpoints using `fetch`. When state changes, Vue updates the relevant parts of the page. Bootstrap provides layout, form controls, tables, buttons and responsive styling.

## 5. Authentication vs authorization
Authentication answers “Who are you?” The login route checks the password hash and establishes a signed session. Authorization answers “What are you allowed to do?” Each protected API route checks the session role. Hiding a button in Vue is not security; the backend must enforce permissions.

## 6. Password hashing
The database stores a password hash, not the plain-text password. Werkzeug's password hashing utility creates a salted hash. At login, the submitted password is checked against the stored hash.

## 7. SQLite and relationships
SQLite is a file-based relational database. Primary keys uniquely identify rows; foreign keys connect related records. Course has many Examinations. Examination has many Slots and Rubrics. Slot has many Bookings. Booking has at most one Evaluation. Evaluation has multiple criterion-level Evaluation Details.

## 8. Why booking uses a transaction
Suppose one seat remains and two students click Book at almost the same moment. Without transaction/locking, both requests might read one remaining seat and both insert a booking. `BEGIN IMMEDIATE` obtains a write reservation before checking capacity. The code checks current availability, inserts the booking and decrements the seat count as one transaction. If a step fails, it rolls back.

## 9. Redis caching
A cache stores frequently requested data in memory so the application can avoid repeatedly querying SQLite. This project caches examination and rubric lists with a time-to-live. When Admin changes relevant data, the matching cache entries are invalidated. Redis is not the system of record; SQLite remains the persistent database.

## 10. Celery and Redis
Celery is a task queue. The Flask request enqueues a task and returns without waiting for lengthy processing. A Celery worker consumes queued tasks. Celery Beat is a scheduler: it periodically places scheduled tasks on the queue. Redis acts as broker and result backend. Worker and Beat are separate processes.

## 11. Three background jobs
- Daily reminder: finds students with an examination tomorrow, creates in-app notifications and attempts email if SMTP is configured.
- Monthly report: calculates counts and examiner activity and generates an HTML email body; email needs SMTP settings.
- CSV export: a student action enqueues a task; the worker writes a CSV file and creates a notification containing the download filename.

## 12. Important distinction: cache vs database
Database = durable source of truth. Cache = temporary performance layer. A cache miss reads from the database. Cache expiry prevents old values remaining indefinitely. Updates should invalidate affected cache keys.

## 13. HTTP status codes
200 success; 201 resource created; 202 asynchronous task accepted; 400 invalid request/business rule; 401 not authenticated; 403 authenticated but forbidden; 404 resource not found.

## 14. Questions to practise
1. Why Flask instead of Django? Flask is lightweight and gives explicit control over routes and components for this API-sized project.
2. Why Vue? It supports reactive UI state and component-driven frontend development.
3. Why SQLite? It is required by the specification, easy to run locally and needs no separate database server.
4. Why Redis? It provides fast in-memory caching and can broker Celery tasks.
5. Why Celery? It moves exports and scheduled reports out of the interactive request/response path.
6. Why role-based access? Admin, Examiner and Student have different responsibilities and data permissions.
7. How do you prevent overbooking? An immediate SQLite transaction serializes the critical booking operation; capacity is checked and decremented within that transaction.
8. How are duplicate examination bookings prevented? The API checks for an existing active booking for the same student and examination inside the booking transaction.
9. Can a Student see unpublished marks? No. The results endpoint returns only evaluations whose status is Published.
10. What happens if Redis is down? Cache operations fall back to a small in-process cache so basic pages can still operate, but Celery jobs cannot run. For the required background-job demonstration, Redis must be running.
11. Does the app send email by default? No. Email needs valid SMTP configuration. In-app notifications are still recorded.
12. What is the limitation of the current demo? It is an academic local application, not a production-ready platform; security hardening, audit logs, test coverage and deployment controls need further work.

## 15. Honest AI declaration
Use your university's declaration format. State accurately that AI assistance helped with planning, code drafting/review and documentation. You must personally run the app, inspect the code, understand the main flows and be able to modify it during viva.
