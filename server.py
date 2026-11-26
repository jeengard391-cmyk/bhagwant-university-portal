"""
Bhagwant University Official Portal - Local Web & API Server
Zero-dependency Python 3 standard library server (http.server + sqlite3)
serving the official multi-view SPA and backing interactive admissions,
student results, portal authentication, notices, and contact inquiries.
"""

from http.server import ThreadingHTTPServer, SimpleHTTPRequestHandler
from pathlib import Path
from urllib.parse import urlparse, parse_qs
import json
import os
import sqlite3
import datetime
import secrets
import socket

BASE_DIR = Path(__file__).resolve().parent
PUBLIC_DIR = BASE_DIR / "public"
DB_PATH = BASE_DIR / "university.db"
DATABASE_URL = os.environ.get("DATABASE_URL", "").strip()
if DATABASE_URL.startswith("postgres://"):
    DATABASE_URL = "postgresql://" + DATABASE_URL[len("postgres://"):]
IS_POSTGRES = bool(DATABASE_URL)
HOST = os.environ.get("HOST", "0.0.0.0")
PORT = int(os.environ.get("PORT", "8080"))


class DbCursor:
    def __init__(self, raw_cur):
        self._cur = raw_cur

    def _adapt(self, sql):
        if IS_POSTGRES:
            return sql.replace("?", "%s").replace("INTEGER PRIMARY KEY AUTOINCREMENT", "SERIAL PRIMARY KEY")
        return sql

    def execute(self, sql, params=()):
        self._cur.execute(self._adapt(sql), params)
        return self

    def executemany(self, sql, seq_params):
        self._cur.executemany(self._adapt(sql), seq_params)
        return self

    def insert_returning_id(self, sql, params=()):
        if IS_POSTGRES:
            self._cur.execute(self._adapt(sql) + " RETURNING id", params)
            return self._cur.fetchone()["id"]
        self._cur.execute(sql, params)
        return self._cur.lastrowid

    def fetchone(self):
        return self._cur.fetchone()

    def fetchall(self):
        return self._cur.fetchall()

    @property
    def rowcount(self):
        return self._cur.rowcount


class DbConn:
    def __init__(self, raw_conn):
        self._conn = raw_conn

    def cursor(self):
        return DbCursor(self._conn.cursor())

    def execute(self, sql, params=()):
        cur = self.cursor()
        cur.execute(sql, params)
        return cur

    def commit(self):
        self._conn.commit()

    def rollback(self):
        self._conn.rollback()

    def close(self):
        self._conn.close()


def get_db():
    if IS_POSTGRES:
        import psycopg
        from psycopg.rows import dict_row

        conn = psycopg.connect(DATABASE_URL, row_factory=dict_row)
        return DbConn(conn)
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    return DbConn(conn)


def init_db():
    conn = get_db()
    cur = conn.cursor()

    cur.execute(
        """
        CREATE TABLE IF NOT EXISTS admissions (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            reference_id TEXT UNIQUE NOT NULL,
            full_name TEXT NOT NULL,
            email TEXT NOT NULL,
            phone TEXT NOT NULL,
            program_category TEXT NOT NULL,
            course_name TEXT NOT NULL,
            qualification TEXT NOT NULL,
            state TEXT NOT NULL,
            message TEXT,
            status TEXT NOT NULL DEFAULT 'Submitted',
            created_at TEXT NOT NULL
        )
        """
    )

    cur.execute(
        """
        CREATE TABLE IF NOT EXISTS contact_inquiries (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            name TEXT NOT NULL,
            email TEXT NOT NULL,
            phone TEXT,
            department TEXT NOT NULL,
            subject TEXT NOT NULL,
            message TEXT NOT NULL,
            created_at TEXT NOT NULL
        )
        """
    )

    cur.execute(
        """
        CREATE TABLE IF NOT EXISTS student_results (
            roll_number TEXT PRIMARY KEY,
            enrollment_no TEXT NOT NULL,
            student_name TEXT NOT NULL,
            father_name TEXT NOT NULL,
            program TEXT NOT NULL,
            semester TEXT NOT NULL,
            session TEXT NOT NULL,
            sgpa REAL NOT NULL,
            cgpa REAL NOT NULL,
            result_status TEXT NOT NULL,
            subjects_json TEXT NOT NULL
        )
        """
    )

    cur.execute(
        """
        CREATE TABLE IF NOT EXISTS notices (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            title TEXT NOT NULL,
            category TEXT NOT NULL,
            published_date TEXT NOT NULL,
            summary TEXT NOT NULL,
            is_new INTEGER NOT NULL DEFAULT 1
        )
        """
    )

    cur.execute(
        """
        CREATE TABLE IF NOT EXISTS sessions (
            token TEXT PRIMARY KEY,
            user_id TEXT NOT NULL,
            role TEXT NOT NULL,
            created_at TEXT NOT NULL
        )
        """
    )

    # Seed sample results if empty
    cur.execute("SELECT COUNT(*) AS cnt FROM student_results")
    if cur.fetchone()["cnt"] == 0:
        sample_results = [
            (
                "BU2024001",
                "BU/AJM/2024/1042",
                "Aarav Sharma",
                "Rajesh Sharma",
                "B.Tech Computer Science & Engineering",
                "Semester IV",
                "May 2026",
                8.74,
                8.52,
                "PASS",
                json.dumps([
                    {"code": "BCS-401", "name": "Design & Analysis of Algorithms", "max": 100, "obt": 88, "grade": "A+"},
                    {"code": "BCS-402", "name": "Operating Systems", "max": 100, "obt": 84, "grade": "A"},
                    {"code": "BCS-403", "name": "Database Management Systems", "max": 100, "obt": 91, "grade": "O"},
                    {"code": "BCS-404", "name": "Computer Architecture", "max": 100, "obt": 79, "grade": "B+"},
                    {"code": "BCS-405", "name": "Software Engineering Lab", "max": 100, "obt": 92, "grade": "O"},
                ]),
            ),
            (
                "BU2024002",
                "BU/AJM/2024/1189",
                "Anjali Verma",
                "Mahendra Verma",
                "Master of Business Administration (MBA)",
                "Semester II",
                "May 2026",
                8.95,
                8.80,
                "PASS",
                json.dumps([
                    {"code": "MBA-201", "name": "Financial Management", "max": 100, "obt": 89, "grade": "A+"},
                    {"code": "MBA-202", "name": "Marketing Strategy", "max": 100, "obt": 92, "grade": "O"},
                    {"code": "MBA-203", "name": "Human Resource Management", "max": 100, "obt": 86, "grade": "A+"},
                    {"code": "MBA-204", "name": "Operations & Supply Chain", "max": 100, "obt": 84, "grade": "A"},
                    {"code": "MBA-205", "name": "Business Research Methods", "max": 100, "obt": 90, "grade": "O"},
                ]),
            ),
            (
                "BU2024003",
                "BU/AJM/2024/1305",
                "Rohit Meena",
                "Suresh Meena",
                "Diploma in Mechanical Engineering",
                "Semester VI",
                "May 2026",
                8.12,
                7.95,
                "PASS",
                json.dumps([
                    {"code": "DME-601", "name": "Machine Design", "max": 100, "obt": 80, "grade": "A"},
                    {"code": "DME-602", "name": "CAD / CAM Manufacturing", "max": 100, "obt": 85, "grade": "A+"},
                    {"code": "DME-603", "name": "Industrial Engineering", "max": 100, "obt": 76, "grade": "B+"},
                    {"code": "DME-604", "name": "Thermal Engineering II", "max": 100, "obt": 78, "grade": "B+"},
                    {"code": "DME-605", "name": "Major Project & Viva", "max": 100, "obt": 90, "grade": "O"},
                ]),
            ),
        ]
        cur.executemany(
            """
            INSERT INTO student_results
            (roll_number, enrollment_no, student_name, father_name, program, semester, session, sgpa, cgpa, result_status, subjects_json)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            sample_results,
        )

    cur.execute("SELECT COUNT(*) AS cnt FROM notices")
    if cur.fetchone()["cnt"] == 0:
        sample_notices = [
            (
                "Admissions Open for Academic Session 2026–27 (UG, PG, Diploma & Ph.D)",
                "Admission",
                "2026-11-20",
                "Online applications are invited across Engineering, Management, Pharmacy, Law, Agriculture, and Doctoral programs. Merit scholarships up to 100% available.",
                1,
            ),
            (
                "Ph.D Entrance Examination (BU-PET) & Interview Schedule Released",
                "Research",
                "2026-11-15",
                "Eligible candidates for Doctoral Programs may download admit cards from the Student Portal. Exemption applies to UGC-NET / GATE / JRF qualifiers.",
                1,
            ),
            (
                "CUET (PG) 2026 Counseling & Document Verification Notice",
                "Admission",
                "2026-11-10",
                "Candidates applying under CUET (PG) quota are requested to report to the Admission Cell, Sikar Road Campus with original academic certificates.",
                0,
            ),
            (
                "Annual International Conference on Sustainable Innovation (ICSI-2026)",
                "Conference",
                "2026-11-04",
                "Call for papers open for faculty, research scholars, and industry delegates. Selected papers will be published in indexed proceedings.",
                0,
            ),
            (
                "Anti-Ragging Compliance & Student Welfare Undertaking Guidelines",
                "Statutory",
                "2026-10-28",
                "All newly admitted students must submit the UGC Anti-Ragging Affidavit online prior to hostel allotment and semester registration.",
                0,
            ),
        ]
        cur.executemany(
            "INSERT INTO notices (title, category, published_date, summary, is_new) VALUES (?, ?, ?, ?, ?)",
            sample_notices,
        )

    conn.commit()
    conn.close()


class UniversityHandler(SimpleHTTPRequestHandler):
    def __init__(self, *args, **kwargs):
        super().__init__(*args, directory=str(PUBLIC_DIR), **kwargs)

    def end_headers(self):
        self.send_header("Cache-Control", "no-store")
        super().end_headers()

    def _send_json(self, status_code, payload):
        body = json.dumps(payload).encode("utf-8")
        self.send_response(status_code)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def _read_json_body(self):
        length = int(self.headers.get("Content-Length", "0"))
        if length <= 0 or length > 1_000_000:
            return {}
        raw = self.rfile.read(length)
        return json.loads(raw.decode("utf-8"))

    def _get_session_user(self):
        auth = self.headers.get("Authorization", "")
        if not auth.startswith("Bearer "):
            return None
        token = auth[7:].strip()
        if not token:
            return None
        conn = get_db()
        row = conn.execute("SELECT user_id, role FROM sessions WHERE token = ?", (token,)).fetchone()
        conn.close()
        return dict(row) if row else None

    def _require_admin(self):
        session = self._get_session_user()
        if not session or session.get("role") != "Admin":
            self._send_json(403, {"error": "Admin authentication required. Only authorized Exam Cell Admin can publish or manage results."})
            return False
        return True

    def do_GET(self):
        parsed = urlparse(self.path)
        if parsed.path == "/api/health":
            return self._send_json(200, {"status": "ok", "service": "bhagwant-university-portal"})

        if parsed.path == "/api/notices":
            conn = get_db()
            rows = conn.execute(
                "SELECT id, title, category, published_date, summary, is_new FROM notices ORDER BY published_date DESC, id DESC"
            ).fetchall()
            conn.close()
            return self._send_json(200, {"notices": [dict(r) for r in rows]})

        if parsed.path == "/api/results":
            qs = parse_qs(parsed.query)
            if qs.get("list", [""])[0] == "1":
                if not self._require_admin():
                    return
                conn = get_db()
                rows = conn.execute(
                    "SELECT roll_number, enrollment_no, student_name, program, semester, session, sgpa, cgpa, result_status FROM student_results ORDER BY roll_number DESC"
                ).fetchall()
                conn.close()
                return self._send_json(200, {"results": [dict(r) for r in rows]})

            roll = (qs.get("roll", [""])[0] or "").strip().upper()
            if not roll:
                return self._send_json(400, {"error": "Please enter a valid Roll Number (e.g., BU2024001)."})
            conn = get_db()
            row = conn.execute("SELECT * FROM student_results WHERE UPPER(roll_number) = ?", (roll,)).fetchone()
            conn.close()
            if not row:
                return self._send_json(404, {"error": f"No examination record found for Roll Number '{roll}'."})
            data = dict(row)
            data["subjects"] = json.loads(data.pop("subjects_json"))
            return self._send_json(200, {"result": data})

        if parsed.path == "/api/admissions":
            qs = parse_qs(parsed.query)
            ref = (qs.get("ref", [""])[0] or "").strip().upper()
            conn = get_db()
            if ref:
                row = conn.execute("SELECT * FROM admissions WHERE UPPER(reference_id) = ?", (ref,)).fetchone()
                conn.close()
                if not row:
                    return self._send_json(404, {"error": f"Application '{ref}' not found."})
                return self._send_json(200, {"application": dict(row)})
            rows = conn.execute(
                "SELECT reference_id, full_name, course_name, program_category, status, created_at FROM admissions ORDER BY id DESC LIMIT 10"
            ).fetchall()
            conn.close()
            return self._send_json(200, {"applications": [dict(r) for r in rows]})

        # SPA fallback for non-file routes
        target = PUBLIC_DIR / parsed.path.lstrip("/")
        if parsed.path != "/" and not target.exists() and not parsed.path.startswith("/assets/"):
            self.path = "/index.html"
        return super().do_GET()

    def do_POST(self):
        parsed = urlparse(self.path)
        try:
            body = self._read_json_body()
        except Exception:
            return self._send_json(400, {"error": "Invalid JSON payload."})

        if parsed.path == "/api/admissions":
            required = ["full_name", "email", "phone", "program_category", "course_name", "qualification", "state"]
            missing = [f for f in required if not str(body.get(f, "")).strip()]
            if missing:
                return self._send_json(400, {"error": f"Missing required fields: {', '.join(missing)}"})

            ref_id = f"BU-2026-{secrets.randbelow(9000) + 1000}"
            created_at = datetime.datetime.now(datetime.timezone.utc).strftime("%Y-%m-%d %H:%M UTC")
            conn = get_db()
            conn.execute(
                """
                INSERT INTO admissions
                (reference_id, full_name, email, phone, program_category, course_name, qualification, state, message, status, created_at)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, 'Application Received', ?)
                """,
                (
                    ref_id,
                    body["full_name"].strip(),
                    body["email"].strip(),
                    body["phone"].strip(),
                    body["program_category"].strip(),
                    body["course_name"].strip(),
                    body["qualification"].strip(),
                    body["state"].strip(),
                    str(body.get("message", "")).strip(),
                    created_at,
                ),
            )
            conn.commit()
            conn.close()
            return self._send_json(
                201,
                {
                    "message": "Admission application submitted successfully.",
                    "reference_id": ref_id,
                    "status": "Application Received",
                    "created_at": created_at,
                },
            )

        if parsed.path == "/api/contact":
            required = ["name", "email", "department", "subject", "message"]
            missing = [f for f in required if not str(body.get(f, "")).strip()]
            if missing:
                return self._send_json(400, {"error": f"Missing required fields: {', '.join(missing)}"})

            created_at = datetime.datetime.now(datetime.timezone.utc).strftime("%Y-%m-%d %H:%M UTC")
            conn = get_db()
            cur = conn.cursor()
            inserted_id = cur.insert_returning_id(
                """
                INSERT INTO contact_inquiries (name, email, phone, department, subject, message, created_at)
                VALUES (?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    body["name"].strip(),
                    body["email"].strip(),
                    str(body.get("phone", "")).strip(),
                    body["department"].strip(),
                    body["subject"].strip(),
                    body["message"].strip(),
                    created_at,
                ),
            )
            ticket_id = f"INQ-{inserted_id:04d}"
            conn.commit()
            conn.close()
            return self._send_json(
                201,
                {
                    "message": "Your inquiry has been logged with the University Helpdesk.",
                    "ticket_id": ticket_id,
                    "created_at": created_at,
                },
            )

        if parsed.path == "/api/results":
            if not self._require_admin():
                return
            records = body.get("records") if isinstance(body.get("records"), list) else [body]
            if not records:
                return self._send_json(400, {"error": "No result records provided."})

            required = ["roll_number", "enrollment_no", "student_name", "father_name", "program", "semester", "session", "sgpa", "cgpa", "result_status"]
            conn = get_db()
            cur = conn.cursor()
            saved = []
            try:
                for idx, rec in enumerate(records, start=1):
                    missing = [f for f in required if not str(rec.get(f, "")).strip()]
                    subjects = rec.get("subjects")
                    if missing or not isinstance(subjects, list) or len(subjects) == 0:
                        conn.rollback()
                        conn.close()
                        return self._send_json(
                            400,
                            {"error": f"Record #{idx}: missing fields ({', '.join(missing)}) or subjects list."},
                        )
                    roll = str(rec["roll_number"]).strip().upper()
                    cur.execute(
                        """
                        INSERT INTO student_results
                        (roll_number, enrollment_no, student_name, father_name, program, semester, session, sgpa, cgpa, result_status, subjects_json)
                        VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                        ON CONFLICT(roll_number) DO UPDATE SET
                            enrollment_no=excluded.enrollment_no,
                            student_name=excluded.student_name,
                            father_name=excluded.father_name,
                            program=excluded.program,
                            semester=excluded.semester,
                            session=excluded.session,
                            sgpa=excluded.sgpa,
                            cgpa=excluded.cgpa,
                            result_status=excluded.result_status,
                            subjects_json=excluded.subjects_json
                        """,
                        (
                            roll,
                            str(rec["enrollment_no"]).strip(),
                            str(rec["student_name"]).strip(),
                            str(rec["father_name"]).strip(),
                            str(rec["program"]).strip(),
                            str(rec["semester"]).strip(),
                            str(rec["session"]).strip(),
                            float(rec["sgpa"]),
                            float(rec["cgpa"]),
                            str(rec["result_status"]).strip().upper(),
                            json.dumps(subjects),
                        ),
                    )
                    saved.append(roll)
                conn.commit()
            except ValueError:
                conn.rollback()
                conn.close()
                return self._send_json(400, {"error": "SGPA, CGPA, and subject marks must be valid numbers."})
            conn.close()
            return self._send_json(
                201,
                {
                    "message": f"Published {len(saved)} student result(s) successfully.",
                    "roll_numbers": saved,
                },
            )

        if parsed.path == "/api/login":
            user_id = str(body.get("username", "")).strip().upper()
            password = str(body.get("password", "")).strip()
            demo_users = {
                "BU2024001": {
                    "id": "BU2024001",
                    "name": "Aarav Sharma",
                    "role": "Student",
                    "program": "B.Tech Computer Science & Engineering",
                    "semester": "Semester IV",
                    "attendance": "89.4%",
                    "fee_status": "Paid (2026–27 Odd Sem)",
                    "hostel": "Tagore Bhawan, Room 214",
                    "mentor": "Dr. R. K. Joshi (Assoc. Professor, CSE)",
                },
                "FACULTY01": {
                    "id": "FACULTY01",
                    "name": "Prof. Dr. Sunita Rathore",
                    "role": "Faculty",
                    "program": "School of Engineering & Technology",
                    "semester": "Academic Session 2026–27",
                    "attendance": "Active Faculty",
                    "fee_status": "N/A",
                    "hostel": "Faculty Quarters B-12",
                    "mentor": "Dean, Academic Affairs",
                },
                "ADMIN01": {
                    "id": "ADMIN01",
                    "name": "Controller of Examinations",
                    "role": "Admin",
                    "program": "University Examination & Result Cell",
                    "semester": "Academic Session 2026–27",
                    "attendance": "Full Admin Access",
                    "fee_status": "N/A",
                    "hostel": "Administrative Block, Room 102",
                    "mentor": "Registrar & Vice Chancellor Office",
                },
            }
            valid_passwords = {
                "BU2024001": "demo123",
                "FACULTY01": "demo123",
                "ADMIN01": "admin123",
            }
            if user_id in demo_users and password == valid_passwords.get(user_id):
                token = secrets.token_hex(24)
                created_at = datetime.datetime.now(datetime.timezone.utc).strftime("%Y-%m-%d %H:%M UTC")
                conn = get_db()
                conn.execute(
                    "INSERT INTO sessions (token, user_id, role, created_at) VALUES (?, ?, ?, ?)",
                    (token, user_id, demo_users[user_id]["role"], created_at),
                )
                conn.commit()
                conn.close()
                return self._send_json(200, {"token": token, "user": demo_users[user_id]})
            return self._send_json(401, {"error": "Invalid ID or Password. Student: BU2024001/demo123 | Admin: ADMIN01/admin123."})

        if parsed.path == "/api/logout":
            auth = self.headers.get("Authorization", "")
            if auth.startswith("Bearer "):
                token = auth[7:].strip()
                conn = get_db()
                conn.execute("DELETE FROM sessions WHERE token = ?", (token,))
                conn.commit()
                conn.close()
            return self._send_json(200, {"message": "Signed out."})

        return self._send_json(404, {"error": "API endpoint not found."})

    def do_DELETE(self):
        parsed = urlparse(self.path)
        if parsed.path == "/api/results":
            if not self._require_admin():
                return
            qs = parse_qs(parsed.query)
            roll = (qs.get("roll", [""])[0] or "").strip().upper()
            if not roll:
                return self._send_json(400, {"error": "Roll number is required."})
            conn = get_db()
            cur = conn.cursor()
            cur.execute("DELETE FROM student_results WHERE UPPER(roll_number) = ?", (roll,))
            deleted = cur.rowcount
            conn.commit()
            conn.close()
            if deleted == 0:
                return self._send_json(404, {"error": f"Roll Number '{roll}' not found."})
            return self._send_json(200, {"message": f"Deleted result for {roll}."})
        return self._send_json(404, {"error": "API endpoint not found."})


def get_lan_ip():
    try:
        sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        sock.connect(("8.8.8.8", 80))
        ip = sock.getsockname()[0]
        sock.close()
        return ip
    except Exception:
        return "127.0.0.1"


if __name__ == "__main__":
    init_db()
    server = ThreadingHTTPServer((HOST, PORT), UniversityHandler)
    lan_ip = get_lan_ip()
    print(f"Database Engine: {'PostgreSQL (Persistent Cloud)' if IS_POSTGRES else f'SQLite ({DB_PATH.name})'}")
    print(f"Bhagwant University Portal (Local):   http://127.0.0.1:{PORT}")
    print(f"Bhagwant University Portal (Network): http://{lan_ip}:{PORT}")
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\nServer stopped.")
