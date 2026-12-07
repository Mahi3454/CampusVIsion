import os, io, csv, hmac, hashlib, secrets, base64, json, time
from pathlib import Path
from dotenv import load_dotenv
import datetime as dt
from zoneinfo import ZoneInfo
from typing import Optional
from fastapi import FastAPI, HTTPException, Depends, Header, Query
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import StreamingResponse
from pydantic import BaseModel, Field
from sqlalchemy import *
from sqlalchemy.orm import declarative_base, sessionmaker
# Load backend/.env regardless of the directory used to launch uvicorn.
load_dotenv(Path(__file__).resolve().parent / ".env", override=True)
from model_service import monitor
DB = os.getenv("DATABASE_URL")
if not DB:
    raise RuntimeError("DATABASE_URL is missing. Create backend/.env using .env.example.")
IST = ZoneInfo("Asia/Kolkata")
engine = create_engine(DB); S = sessionmaker(engine); Base = declarative_base()
FK = ForeignKey
class Department(Base):
    __tablename__ = "departments"
    id = Column(Integer, primary_key=True); code = Column(String(10), unique=True); name = Column(String(100))
    created_at = Column(DateTime(timezone=True), server_default=func.now())
class Classroom(Base):
    __tablename__ = "classrooms"
    id = Column(Integer, primary_key=True); department_id = Column(Integer, FK("departments.id"), index=True)
    room_code = Column(String(10), unique=True); capacity = Column(Integer); is_active = Column(Boolean, default=True)
class TimeSlot(Base):
    __tablename__ = "time_slots"
    id = Column(Integer, primary_key=True); slot_number = Column(Integer, unique=True)
    start_time = Column(Time); end_time = Column(Time); is_active = Column(Boolean, default=True)
class Camera(Base):
    __tablename__ = "cameras"
    id = Column(Integer, primary_key=True); classroom_id = Column(Integer, FK("classrooms.id"), index=True)
    camera_name = Column(String(50)); camera_status = Column(String(20), default="offline")
    is_demo = Column(Boolean, default=False); last_seen_at = Column(DateTime(timezone=True))
class Sample(Base):
    __tablename__ = "headcount_samples"
    id = Column(Integer, primary_key=True); classroom_id = Column(Integer, FK("classrooms.id"))
    camera_id = Column(Integer, FK("cameras.id")); time_slot_id = Column(Integer, FK("time_slots.id"))
    detected_at = Column(DateTime(timezone=True)); detected_people = Column(Integer)
    source = Column(String(10), default="YOLO"); created_at = Column(DateTime(timezone=True), server_default=func.now())
    __table_args__ = (UniqueConstraint("classroom_id", "detected_at"), Index("ix_s_room_time", "classroom_id", "detected_at"))
class Summary(Base):
    __tablename__ = "slot_headcount_summary"
    id = Column(Integer, primary_key=True); classroom_id = Column(Integer, FK("classrooms.id"))
    time_slot_id = Column(Integer, FK("time_slots.id")); summary_date = Column(Date, index=True)
    average_count = Column(Float); maximum_count = Column(Integer); minimum_count = Column(Integer)
    latest_count = Column(Integer); total_samples = Column(Integer); last_updated_at = Column(DateTime(timezone=True))
    max_count_frame = Column(LargeBinary, nullable=True)
    __table_args__ = (UniqueConstraint("classroom_id", "time_slot_id", "summary_date"),)
class User(Base):
    __tablename__ = "users"
    id = Column(Integer, primary_key=True)
    name = Column(String(120), nullable=False)
    email = Column(String(120), unique=True, index=True, nullable=False)
    phone = Column(String(30), nullable=True)
    role = Column(String(20), nullable=False, default="prof")
    department_id = Column(Integer, FK("departments.id"), nullable=True, index=True)
    password_hash = Column(String(256), nullable=False)
    is_active = Column(Boolean, default=True)
    created_at = Column(DateTime(timezone=True), server_default=func.now())
DEPTS = [
    ("Computer Engineering & IT", "COMP"),
    ("Electrical Engineering", "ELEC"),
    ("Civil & Environmental Engineering", "CIVIL"),
    ("Mechanical Engineering", "MECH"),
    ("Chemical & Applied Chemistry", "CHEM"),
    ("Textile Engineering", "TEXT"),
    ("Production Engineering", "PROD"),
    ("Electronics Engineering", "EXTC"),
    ("Humanities & Management", "HUM"),
    ("Mathematics", "MATH"),
    ("MCA (Master of Computer Applications)", "MCA"),
    ("Physics", "PHYS"),
    ("Structural Engineering", "STRUCT"),
]
DEPT_CODES = {code for _, code in DEPTS}
AUTH_SECRET = os.getenv("AUTH_SECRET") or "campusvision-dev-secret-change-in-prod"
ADMIN_PASSWORD = os.getenv("ADMIN_PASSWORD") or "admin@2026"
DEFAULT_USER_PASSWORD = os.getenv("DEFAULT_USER_PASSWORD") or "vjti@2026"
ROLES = {"admin", "director", "dean", "hod", "prof"}
SEEDED_USERS = [
    ("System Administrator", "admin@vjti.ac.in", None, "admin", None, ADMIN_PASSWORD),
    ("Dr. Sachin D. Kore", "director@vjti.ac.in", "022-65398101", "director", None, DEFAULT_USER_PASSWORD),
    ("Dr. A. V. Deshpande", "dean_ap@vjti.ac.in", "022-65398111", "dean", None, DEFAULT_USER_PASSWORD),
    # Degree Department Heads (HoDs)
    ("Dr. Sameer U. Sayyed", "hod_degree@ci.vjti.ac.in", "022-65389201", "hod", "CIVIL", DEFAULT_USER_PASSWORD),
    ("Dr. V. B. Nikam", "hod_degree@ce.vjti.ac.in", "022-65389301", "hod", "COMP", DEFAULT_USER_PASSWORD),
    ("Prof. H. B. Chaudhari", "hod_degree@ee.vjti.ac.in", "022-65389421", "hod", "ELEC", DEFAULT_USER_PASSWORD),
    ("Dr. R. A. Patil", "hod_degree@el.vjti.ac.in", "022-65389401", "hod", "EXTC", DEFAULT_USER_PASSWORD),
    ("Dr. Neha Mehra", "hod_humanities@hs.vjti.ac.in", "022-65389703", "hod", "HUM", DEFAULT_USER_PASSWORD),
    ("Dr. Neha Mehra", "hod_math@hs.vjti.ac.in", "022-65389707", "hod", "MATH", DEFAULT_USER_PASSWORD),
    ("Dr. Archana Pai", "hod@mc.vjti.ac.in", "022-65389806", "hod", "MCA", DEFAULT_USER_PASSWORD),
    ("Dr. Sachin S. Naik", "hod_degree@me.vjti.ac.in", "022-65389501", "hod", "MECH", DEFAULT_USER_PASSWORD),
    ("Dr. D. S. Wavhal", "hod_physics@hs.vjti.ac.in", "022-65389705", "hod", "PHYS", DEFAULT_USER_PASSWORD),
    ("Dr. D. N. Raut", "hod_degree@pe.vjti.ac.in", "022-65389601", "hod", "PROD", DEFAULT_USER_PASSWORD),
    ("Dr. V. B. Deshmukh", "hod_degree@st.vjti.ac.in", "022-65389206", "hod", "STRUCT", DEFAULT_USER_PASSWORD),
    ("Dr. Vitthalrao S. Kashid", "hod_chemistry@hs.vjti.ac.in", "022-65389701", "hod", "CHEM", DEFAULT_USER_PASSWORD),
    ("Dr. S. P. Borkar", "hod_degree@tx.vjti.ac.in", "022-65389801", "hod", "TEXT", DEFAULT_USER_PASSWORD),
    # Diploma Section In-Charges
    ("Prof. Mahendra Thorat", "hod_diploma_chem@hs.vjti.ac.in", None, "hod", "CHEM", DEFAULT_USER_PASSWORD),
    ("Prof. C. R. Bhole", "hod_diploma@ci.vjti.ac.in", None, "hod", "CIVIL", DEFAULT_USER_PASSWORD),
    ("Dr. Jyoti A. Gondane", "hod_diploma@ee.vjti.ac.in", None, "hod", "ELEC", DEFAULT_USER_PASSWORD),
    ("Dr. Yogesh Wankhede", "hod_diploma@el.vjti.ac.in", None, "hod", "EXTC", DEFAULT_USER_PASSWORD),
    ("Dr. V. N. Palaskar", "hod_diploma@me.vjti.ac.in", None, "hod", "MECH", DEFAULT_USER_PASSWORD),
    ("Prof. Sunil Tetambe", "hod_diploma_mfg@tx.vjti.ac.in", None, "hod", "TEXT", DEFAULT_USER_PASSWORD),
    # Computer Engineering & IT Faculty (Regular)
    ("Dr. V. B. Nikam", "vbnikam@it.vjti.ac.in", None, "hod", "COMP", DEFAULT_USER_PASSWORD),
    ("Prof. P. M. Chawan", "pmchawan@ce.vjti.ac.in", None, "prof", "COMP", DEFAULT_USER_PASSWORD),
    ("Dr. M. R. Shirole", "mrshirole@it.vjti.ac.in", None, "prof", "COMP", DEFAULT_USER_PASSWORD),
    ("Dr. M. M. Chandane", "mmchandane@it.vjti.ac.in", None, "prof", "COMP", DEFAULT_USER_PASSWORD),
    ("Prof. S. C. Shrawne", "scshrawne@ce.vjti.ac.in", None, "prof", "COMP", DEFAULT_USER_PASSWORD),
    ("Dr. V. K. Sambhe", "vksambhe@it.vjti.ac.in", None, "prof", "COMP", DEFAULT_USER_PASSWORD),
    ("Dr. S. S. Udmale", "ssudmale@it.vjti.ac.in", None, "prof", "COMP", DEFAULT_USER_PASSWORD),
    ("Prof. M. U. Kulkarni", "mukulkarni@ce.vjti.ac.in", None, "prof", "COMP", DEFAULT_USER_PASSWORD),
    ("Dr. S. T. Shingade", "stshingade@it.vjti.ac.in", None, "prof", "COMP", DEFAULT_USER_PASSWORD),
    ("Prof. K. K. Joshi", "kkjoshi@it.vjti.ac.in", None, "prof", "COMP", DEFAULT_USER_PASSWORD),
    ("Dr. Varshapriya N. Jyotinagar", "varshapriyajn@ce.vjti.ac.in", None, "prof", "COMP", DEFAULT_USER_PASSWORD),
    ("Dr. S. S. Suratkar", "sssuratkar@ce.vjti.ac.in", None, "prof", "COMP", DEFAULT_USER_PASSWORD),
    ("Prof. V. D. Dhore", "vddhore@ce.vjti.ac.in", None, "prof", "COMP", DEFAULT_USER_PASSWORD),
    ("Prof. S. A. Khedkar", "sakhedkar@ce.vjti.ac.in", None, "prof", "COMP", DEFAULT_USER_PASSWORD),
    ("Prof. S. S. Lachure", "sslachure@it.vjti.ac.in", None, "prof", "COMP", DEFAULT_USER_PASSWORD),
    # Computer Engineering & IT Faculty (Contractual: Tenure & Adhoc)
    ("Dr. Sopan Govind Kolte", "sgkolte@ce.vjti.ac.in", None, "prof", "COMP", DEFAULT_USER_PASSWORD),
    ("Dr. Noshin Abizer Sabuwala", "nasabuwala@ce.vjti.ac.in", None, "prof", "COMP", DEFAULT_USER_PASSWORD),
    ("Dr. Neha Singh", "nsingh@ce.vjti.ac.in", None, "prof", "COMP", DEFAULT_USER_PASSWORD),
    ("Dr. Ritika Singh", "rsingh@ce.vjti.ac.in", None, "prof", "COMP", DEFAULT_USER_PASSWORD),
    ("Mr. Akhil Kulal", "arkulal@ce.vjti.ac.in", None, "prof", "COMP", DEFAULT_USER_PASSWORD),
    ("Mr. Akshay Mhalaskar", "armhalaskar@ce.vjti.ac.in", None, "prof", "COMP", DEFAULT_USER_PASSWORD),
    ("Ms. Isaivani Mathiyalagan", "imathiyalagan@ce.vjti.ac.in", None, "prof", "COMP", DEFAULT_USER_PASSWORD),
    ("Ms. Harshala Dalal", "hcdalal@ce.vjti.ac.in", None, "prof", "COMP", DEFAULT_USER_PASSWORD),
    ("Ms. Prachi Shinde", "psshinde@ce.vjti.ac.in", None, "prof", "COMP", DEFAULT_USER_PASSWORD),
    ("Ms. Pragati Vaishnav", "psvaishnav@ce.vjti.ac.in", None, "prof", "COMP", DEFAULT_USER_PASSWORD),
    ("Mr. Saurabh Dalvi", "ssdalvi@ce.vjti.ac.in", None, "prof", "COMP", DEFAULT_USER_PASSWORD),
    ("Ms. Riddhi Patil", "rnpatil@ce.vjti.ac.in", None, "prof", "COMP", DEFAULT_USER_PASSWORD),
    ("Mr. Mandar K. Sase", "mksase@ce.vjti.ac.in", None, "prof", "COMP", DEFAULT_USER_PASSWORD),
    ("Ms. Prajkta Salunkhe", "ppsalunkhe@ce.vjti.ac.in", None, "prof", "COMP", DEFAULT_USER_PASSWORD),
    ("Mr. Ankit Nimbolkar", "adnimbolkar@ce.vjti.ac.in", None, "prof", "COMP", DEFAULT_USER_PASSWORD),
    ("Ms. Gayatri Pawar", "grpawar@ce.vjti.ac.in", None, "prof", "COMP", DEFAULT_USER_PASSWORD),
]
def hash_password(password: str) -> str:
    salt = secrets.token_bytes(16)
    digest = hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), salt, 100_000)
    return f"{salt.hex()}:{digest.hex()}"
def verify_password(password: str, stored: str) -> bool:
    try:
        salt_hex, digest_hex = stored.split(":", 1)
        expected = hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), bytes.fromhex(salt_hex), 100_000)
        return hmac.compare_digest(expected.hex(), digest_hex)
    except Exception:
        return False
def make_token(user_id: int) -> str:
    payload = base64.urlsafe_b64encode(json.dumps({"uid": user_id, "exp": int(time.time()) + 86400 * 7}).encode()).decode()
    sig = hmac.new(AUTH_SECRET.encode(), payload.encode(), hashlib.sha256).hexdigest()
    return f"{payload}.{sig}"
def read_token(token: str) -> Optional[int]:
    try:
        payload, sig = token.split(".", 1)
        expected = hmac.new(AUTH_SECRET.encode(), payload.encode(), hashlib.sha256).hexdigest()
        if not hmac.compare_digest(sig, expected):
            return None
        data = json.loads(base64.urlsafe_b64decode(payload.encode()))
        if data.get("exp", 0) < time.time():
            return None
        return int(data["uid"])
    except Exception:
        return None
def serialize_user(u: User, dept: Optional[Department]) -> dict:
    return {
        "id": u.id, "name": u.name, "email": u.email, "phone": u.phone,
        "role": u.role, "department_id": u.department_id,
        "department_name": dept.name if dept else None,
        "department_code": dept.code if dept else None,
        "is_active": u.is_active,
    }
def current_user(authorization: Optional[str] = Header(None), token: Optional[str] = Query(None)):
    raw = None
    if authorization and authorization.lower().startswith("bearer "):
        raw = authorization.split(" ", 1)[1].strip()
    elif token:
        raw = token.strip()
    uid = read_token(raw) if raw else None
    if not uid:
        raise HTTPException(401, "Authentication required. Please sign in.")
    with S() as db:
        u = db.get(User, uid)
        if not u or not u.is_active:
            raise HTTPException(401, "Invalid or inactive account.")
        dept = db.get(Department, u.department_id) if u.department_id else None
        return serialize_user(u, dept)
def require_admin(user: dict = Depends(current_user)):
    if user["role"] != "admin":
        raise HTTPException(403, "Admin access required to make changes.")
    return user
def is_dept_scoped(user: dict) -> bool:
    return user["role"] in ("hod", "prof")
def check_dept_access(user: dict, dept_id: Optional[int]):
    if is_dept_scoped(user) and dept_id != user["department_id"]:
        raise HTTPException(403, "Access denied: you can only view your own department's data.")
ROOMS = [
    ("AL001", 90, "COMP"), ("AL004", 90, "COMP"), ("AL201", 90, "COMP"),
    ("AL202", 90, "COMP"), ("AL207", 90, "COMP"), ("AL301", 90, "COMP"), ("AL302", 90, "COMP"),
    ("AL005", 90, "ELEC"), ("AL102", 90, "ELEC"), ("AL103", 90, "ELEC"),
    ("AL101", 90, "CIVIL"), ("AL203", 90, "CIVIL"), ("AL204", 90, "CIVIL"),
    ("AL205", 90, "CIVIL"), ("AL206", 90, "CIVIL"), ("AL303", 90, "CIVIL"),
    ("AL304", 90, "CIVIL"), ("AL305", 90, "CIVIL"), ("AT105", 90, "CIVIL"), ("AT106", 90, "CIVIL"),
]
DEFAULT_RTSP_URL = "rtsp://172.18.116.138:554/Streaming/channels/101"
def now_local(): return dt.datetime.now(IST)
def rtsp_url(room_code):
    return (os.getenv(f"RTSP_URL_{room_code}") or os.getenv("RTSP_URL") or DEFAULT_RTSP_URL).strip()
def window(day, s): return dt.datetime.combine(day, s.start_time, IST), dt.datetime.combine(day, s.end_time, IST)
def label(s): return f"{s.start_time:%I:%M %p} – {s.end_time:%I:%M %p}"
def slots(db): return db.query(TimeSlot).filter(TimeSlot.is_active).order_by(TimeSlot.slot_number).all()
def slot_at(db, t):
    for s in slots(db):
        if s.start_time <= t.time() < s.end_time: return s
def save_summary(db, rid, sid, day, c, last):
    row = db.query(Summary).filter_by(classroom_id=rid, time_slot_id=sid, summary_date=day).first() or \
        Summary(classroom_id=rid, time_slot_id=sid, summary_date=day)
    row.average_count = round(sum(c) / len(c), 1); row.maximum_count = max(c); row.minimum_count = min(c)
    row.latest_count = c[-1]; row.total_samples = len(c); row.last_updated_at = last
    db.add(row); return row
def recompute(db, rid, s, day):
    lo, hi = window(day, s)
    rows = db.query(Sample.detected_people, Sample.detected_at).filter(
        Sample.classroom_id == rid, Sample.detected_at >= lo, Sample.detected_at < hi).order_by(Sample.detected_at).all()
    if rows: return save_summary(db, rid, s.id, day, [r[0] for r in rows], rows[-1][1])
def remove_demo_data(db):
    if not db.query(Sample.id).filter_by(source="DEMO").first():
        return
    db.query(Sample).filter_by(source="DEMO").delete(synchronize_session=False)
    db.query(Summary).delete(synchronize_session=False)
    grouped = {}
    rows = db.query(Sample).filter(Sample.time_slot_id.isnot(None)).order_by(Sample.detected_at).all()
    for row in rows:
        day = row.detected_at.astimezone(IST).date()
        grouped.setdefault((row.classroom_id, row.time_slot_id, day), []).append(row)
    for (rid, sid, day), samples in grouped.items():
        save_summary(db, rid, sid, day, [sample.detected_people for sample in samples], samples[-1].detected_at)
def seed_users(db):
    depts = {d.code: d.id for d in db.query(Department).all()}
    existing_emails = {u.email.lower(): u for u in db.query(User).all()}
    for name, email, phone, role, dept_code, raw_pw in SEEDED_USERS:
        dept_id = depts.get(dept_code) if dept_code else None
        key = email.lower()
        if key in existing_emails:
            u = existing_emails[key]
            u.name = name
            u.phone = phone
            u.role = role
            u.department_id = dept_id
        else:
            db.add(User(
                name=name, email=key, phone=phone, role=role,
                department_id=dept_id, password_hash=hash_password(raw_pw), is_active=True,
            ))
def seed_rooms(db):
    depts = {d.code: d.id for d in db.query(Department).all()}
    existing_rooms = {r.room_code: r for r in db.query(Classroom).all()}
    for code, cap, dept_code in ROOMS:
        dept_id = depts[dept_code]
        room = existing_rooms.get(code)
        if room:
            room.department_id = dept_id
            room.capacity = cap
        else:
            room = Classroom(department_id=dept_id, room_code=code, capacity=cap)
            db.add(room)
            db.flush()
            db.add(Camera(classroom_id=room.id, camera_name=f"CAM-{code}",
                          camera_status="offline", is_demo=False))
def seed():
    Base.metadata.create_all(engine)
    with engine.begin() as conn:
        conn.execute(text("ALTER TABLE slot_headcount_summary ADD COLUMN IF NOT EXISTS max_count_frame BYTEA"))
    with S() as db:
        remove_demo_data(db)
        existing = {d.code: d for d in db.query(Department).all()}
        for name, code in DEPTS:
            if code in existing:
                existing[code].name = name
            else:
                db.add(Department(name=name, code=code))
        db.flush()
        comp = db.query(Department).filter_by(code="COMP").one()
        legacy_it = db.query(Department).filter_by(code="IT").first()
        if legacy_it:
            db.query(Classroom).filter_by(department_id=legacy_it.id).update(
                {Classroom.department_id: comp.id}, synchronize_session=False)
            db.delete(legacy_it)
        for code, department in existing.items():
            if code not in DEPT_CODES and code != "IT":
                if not db.query(Classroom.id).filter_by(department_id=department.id).first():
                    db.delete(department)
        db.flush()
        seed_users(db)
        seed_rooms(db)
        if existing:
            for camera in db.query(Camera):
                camera.camera_status = "offline"
                camera.is_demo = False
            db.commit()
            return

        for i in range(8):
            h = 8 + i; db.add(TimeSlot(slot_number=i + 1, start_time=dt.time(h, 30), end_time=dt.time(h + 1, 30)))
        db.commit()
app = FastAPI(title="CampusVision API")
app.add_middleware(CORSMiddleware, allow_origins=["*"], allow_methods=["*"], allow_headers=["*"])
@app.on_event("startup")
def start(): seed()
def as_csv(head, rows, name):
    b = io.StringIO(); w = csv.writer(b); w.writerow(head); w.writerows(rows)
    return StreamingResponse(iter([b.getvalue()]), media_type="text/csv", headers={"Content-Disposition": f"attachment; filename={name}"})
def room_live(db, r, s, day):
    cam = db.query(Camera).filter_by(classroom_id=r.id).first()
    sm = db.query(Summary).filter_by(classroom_id=r.id, time_slot_id=s.id, summary_date=day).first() if s else None
    last = db.query(Sample).filter_by(classroom_id=r.id).order_by(Sample.detected_at.desc()).first()
    states = {item["room_code"]: item for item in monitor.status()["rooms"]}
    model_state = states.get(r.room_code, {}).get("state")
    if model_state == "paused": st = "Monitoring Paused"
    elif model_state == "stream_error": st = "Camera Offline"
    elif model_state in ("starting", "connecting"): st = "Connecting"
    elif not last or abs((now_local() - last.detected_at).total_seconds()) > 900: st = "No Recent Data"
    elif cam.camera_status != "online": st = "Camera Offline"
    else: st = "Monitoring"
    lat = last.detected_people if last else (sm.latest_count if sm else None)
    return {"id": r.id, "room_code": r.room_code, "capacity": r.capacity, "camera": cam.camera_status, "camera_name": cam.camera_name,
            "latest": lat, "average": sm.average_count if sm else None, "occupancy": round(lat / r.capacity * 100, 1) if lat is not None else None,
            "over_capacity": lat is not None and lat > r.capacity, "status": st,
            "last_detection": last.detected_at.astimezone(IST).isoformat() if last else None}
class LoginIn(BaseModel):
    email: str
    password: str
class UserCreate(BaseModel):
    name: str
    email: str
    phone: Optional[str] = None
    role: str = "prof"
    department_id: Optional[int] = None
    password: str = Field(min_length=4)
class UserUpdate(BaseModel):
    name: Optional[str] = None
    phone: Optional[str] = None
    role: Optional[str] = None
    department_id: Optional[int] = None
    is_active: Optional[bool] = None
    password: Optional[str] = None
@app.post("/api/auth/login")
def login(b: LoginIn):
    email = b.email.strip().lower()
    with S() as db:
        u = db.query(User).filter(func.lower(User.email) == email).first()
        if not u or not u.is_active or not verify_password(b.password, u.password_hash):
            raise HTTPException(401, "Invalid email or password.")
        dept = db.get(Department, u.department_id) if u.department_id else None
        return {"token": make_token(u.id), "user": serialize_user(u, dept)}
@app.get("/api/auth/me")
def auth_me(user: dict = Depends(current_user)):
    return user
@app.get("/api/users")
def list_users(user: dict = Depends(require_admin)):
    with S() as db:
        depts = {d.id: d for d in db.query(Department).all()}
        return [serialize_user(u, depts.get(u.department_id)) for u in db.query(User).order_by(User.role, User.name).all()]
@app.post("/api/users")
def create_user(b: UserCreate, user: dict = Depends(require_admin)):
    if b.role not in ROLES:
        raise HTTPException(422, f"Invalid role. Must be one of: {', '.join(sorted(ROLES))}")
    if b.role in ("hod", "prof") and not b.department_id:
        raise HTTPException(422, "HoD and Professor accounts must be assigned to a department.")
    email = b.email.strip().lower()
    with S() as db:
        if db.query(User.id).filter(func.lower(User.email) == email).first():
            raise HTTPException(409, "An account with this email already exists.")
        dept = db.get(Department, b.department_id) if b.department_id else None
        if b.department_id and not dept:
            raise HTTPException(404, "Department not found.")
        u = User(name=b.name.strip(), email=email, phone=b.phone.strip() if b.phone else None,
                 role=b.role, department_id=b.department_id if b.role in ("hod", "prof") else None,
                 password_hash=hash_password(b.password), is_active=True)
        db.add(u); db.commit(); db.refresh(u)
        return serialize_user(u, dept if u.department_id else None)
@app.patch("/api/users/{uid}")
def update_user(uid: int, b: UserUpdate, user: dict = Depends(require_admin)):
    with S() as db:
        u = db.get(User, uid)
        if not u: raise HTTPException(404, "User not found.")
        if b.name is not None: u.name = b.name.strip()
        if b.phone is not None: u.phone = b.phone.strip() or None
        if b.role is not None:
            if b.role not in ROLES: raise HTTPException(422, "Invalid role.")
            u.role = b.role
        if b.department_id is not None:
            if b.department_id == 0:
                u.department_id = None
            else:
                if not db.get(Department, b.department_id): raise HTTPException(404, "Department not found.")
                u.department_id = b.department_id
        if u.role in ("hod", "prof") and not u.department_id:
            raise HTTPException(422, "HoD and Professor accounts must be assigned to a department.")
        if b.is_active is not None:
            if uid == user["id"] and not b.is_active:
                raise HTTPException(400, "You cannot deactivate your own admin account.")
            u.is_active = b.is_active
        if b.password:
            if len(b.password) < 4: raise HTTPException(422, "Password must be at least 4 characters.")
            u.password_hash = hash_password(b.password)
        db.commit(); db.refresh(u)
        dept = db.get(Department, u.department_id) if u.department_id else None
        return serialize_user(u, dept)
@app.delete("/api/users/{uid}")
def delete_user(uid: int, user: dict = Depends(require_admin)):
    if uid == user["id"]:
        raise HTTPException(400, "You cannot delete your own account.")
    with S() as db:
        u = db.get(User, uid)
        if not u: raise HTTPException(404, "User not found.")
        db.delete(u); db.commit()
        return {"deleted": uid}
@app.get("/api/time-slots")
def api_slots(user: dict = Depends(current_user)):
    with S() as db: return [{"id": s.id, "number": s.slot_number, "label": label(s)} for s in slots(db)]
@app.get("/api/headcount/live")
def live(user: dict = Depends(current_user)):
    with S() as db:
        t = now_local(); s = slot_at(db, t)
        q = db.query(Classroom).order_by(Classroom.room_code)
        if is_dept_scoped(user): q = q.filter_by(department_id=user["department_id"])
        rooms = [room_live(db, r, s, t.date()) for r in q]
        return {"now": t.isoformat(), "mode": "Live Model", "demo": False,
                "slot": {"id": s.id, "label": label(s)} if s else None, "outside_hours": s is None, "rooms": rooms,
                "monitoring": monitor.status()}
@app.get("/api/classrooms")
def classrooms(user: dict = Depends(current_user)):
    t = now_local()
    with S() as db:
        s = slot_at(db, t)
        q = db.query(Classroom).order_by(Classroom.room_code)
        if is_dept_scoped(user): q = q.filter_by(department_id=user["department_id"])
        return [room_live(db, r, s, t.date()) for r in q]
@app.get("/api/classrooms/{rid}")
def classroom(rid: int, user: dict = Depends(current_user)):
    with S() as db:
        r = db.get(Classroom, rid)
        if not r: raise HTTPException(404, "Classroom not found")
        check_dept_access(user, r.department_id)
        t = now_local(); return room_live(db, r, slot_at(db, t), t.date())
@app.get("/api/classrooms/{rid}/frame")
def classroom_frame(rid: int, user: dict = Depends(current_user)):
    with S() as db:
        r = db.get(Classroom, rid)
        if not r: raise HTTPException(404, "Classroom not found")
        check_dept_access(user, r.department_id)
    frame = monitor.frame(rid)
    if not frame: raise HTTPException(503, "No model frame is available yet. Start monitoring and wait for a successful capture.")
    return StreamingResponse(iter([frame]), media_type="image/jpeg",
                             headers={"Cache-Control": "no-store"})
@app.get("/api/classrooms/{rid}/max-frame")
def classroom_max_frame(rid: int, date: Optional[dt.date] = None, slot_id: Optional[int] = None, user: dict = Depends(current_user)):
    with S() as db:
        r = db.get(Classroom, rid)
        if not r: raise HTTPException(404, "Classroom not found")
        check_dept_access(user, r.department_id)
        t = now_local(); day = date or t.date()
        s = db.get(TimeSlot, slot_id) if slot_id else slot_at(db, t)
        if not s: raise HTTPException(404, "No active time slot.")
        row = db.query(Summary).filter_by(classroom_id=rid, time_slot_id=s.id, summary_date=day).first()
        if not row or not row.max_count_frame:
            raise HTTPException(404, "No max-count frame saved for this slot.")
        return StreamingResponse(iter([row.max_count_frame]), media_type="image/jpeg",
                                 headers={"Cache-Control": "no-store"})
@app.get("/api/monitoring/status")
def monitoring_status(user: dict = Depends(current_user)):
    with S() as db:
        q = db.query(Classroom).order_by(Classroom.room_code)
        if is_dept_scoped(user): q = q.filter_by(department_id=user["department_id"])
        room_list = q.all()
        configured = {r.id: bool(rtsp_url(r.room_code)) for r in room_list}
        states = {room["room_code"]: room for room in monitor.status()["rooms"]}
        rooms = []
        for r in room_list:
            state = states.get(r.room_code, {})
            rooms.append({"id": r.id, "room_code": r.room_code, "configured": configured[r.id],
                          "state": state.get("state", "stopped"), "last_error": state.get("last_error"),
                          "last_processed": state.get("last_processed")})
    return {**monitor.status(), "rooms": rooms}
@app.get("/api/departments")
def departments(user: dict = Depends(current_user)):
    t = now_local()
    with S() as db:
        s = slot_at(db, t); out = []
        q = db.query(Department).order_by(Department.id)
        if is_dept_scoped(user): q = q.filter_by(id=user["department_id"])
        for d in q:
            rs = db.query(Classroom).filter_by(department_id=d.id).all(); lv = [room_live(db, r, s, t.date()) for r in rs]
            out.append({"id": d.id, "name": d.name, "code": d.code, "rooms": len(rs), "capacity": sum(r.capacity for r in rs),
                        "detected": sum(x["latest"] or 0 for x in lv) if rs else None, "online": sum(x["camera"] == "online" for x in lv),
                        "status": "Monitoring" if rs else "Not Configured", "classrooms": lv})
        return out
@app.get("/api/departments/{did}")
def department(did: int, user: dict = Depends(current_user)):
    check_dept_access(user, did)
    for d in departments(user=user):
        if d["id"] == did: return d
    raise HTTPException(404, "Department not found")
@app.get("/api/headcount/classroom/{rid}")
def room_detail(rid: int, date: Optional[dt.date] = None, slot_id: Optional[int] = None, user: dict = Depends(current_user)):
    with S() as db:
        r = db.get(Classroom, rid)
        if not r: raise HTTPException(404, "Classroom not found")
        check_dept_access(user, r.department_id)
        t = now_local(); day = date or t.date(); s = db.get(TimeSlot, slot_id) if slot_id else slot_at(db, t)
        base = {"room": room_live(db, r, s, day), "date": day.isoformat(), "mode": "Live Model"}
        if not s: return {**base, "slot": None, "outside_hours": True, "samples": [], "summary": None}
        lo, hi = window(day, s)
        rows = db.query(Sample).filter(Sample.classroom_id == rid, Sample.detected_at >= lo, Sample.detected_at < hi).order_by(Sample.detected_at).all()
        c = [x.detected_people for x in rows]
        summ = {"latest": c[-1], "average": round(sum(c) / len(c), 1), "max": max(c), "min": min(c), "samples": len(c),
                "last_updated": rows[-1].detected_at.astimezone(IST).isoformat(),
                "occupancy": round(sum(c) / len(c) / r.capacity * 100, 1)} if c else None
        return {**base, "slot": {"id": s.id, "label": label(s)}, "outside_hours": False, "summary": summ,
                "samples": [{"t": x.detected_at.astimezone(IST).strftime("%H:%M:%S"), "count": x.detected_people} for x in rows]}
@app.get("/api/headcount/summary")
def matrix(date: Optional[dt.date] = None, date_from: Optional[dt.date] = None, date_to: Optional[dt.date] = None,
           department_id: Optional[int] = None, classroom_id: Optional[int] = None, format: str = "json",
           user: dict = Depends(current_user)):
    with S() as db:
        if is_dept_scoped(user):
            if department_id and department_id != user["department_id"]:
                raise HTTPException(403, "Access denied: you can only view your own department's data.")
            department_id = user["department_id"]
        if date_from or date_to:
            start = date_from or date_to
            end = date_to or date_from
            if start > end:
                start, end = end, start
        else:
            start = end = date or now_local().date()
        sl = slots(db)
        q = db.query(Classroom).order_by(Classroom.room_code)
        if department_id: q = q.filter_by(department_id=department_id)
        if classroom_id:
            rc = db.get(Classroom, classroom_id)
            if rc: check_dept_access(user, rc.department_id)
            q = q.filter_by(id=classroom_id)
        rooms = q.all(); grouped = {}
        for x in db.query(Summary).filter(Summary.summary_date >= start, Summary.summary_date <= end):
            grouped.setdefault((x.time_slot_id, x.classroom_id), []).append(x.average_count)
        cells = {k: round(sum(v) / len(v), 1) for k, v in grouped.items()}
        grid = {s.id: {r.id: cells.get((s.id, r.id)) for r in rooms} for s in sl}
        if format == "csv":
            tag = f"{start}_{end}" if start != end else f"{start}"
            return as_csv(["Time Slot"] + [r.room_code for r in rooms], [[label(s)] + [grid[s.id][r.id] if grid[s.id][r.id] is not None else "-" for r in rooms] for s in sl], f"matrix_{tag}.csv")
        return {"date": end.isoformat(), "date_from": start.isoformat(), "date_to": end.isoformat(),
                "slots": [{"id": s.id, "label": label(s)} for s in sl],
                "rooms": [{"id": r.id, "room_code": r.room_code, "capacity": r.capacity} for r in rooms], "cells": grid}
@app.get("/api/headcount/history")
def history(date_from: Optional[dt.date] = None, date_to: Optional[dt.date] = None, classroom_id: Optional[int] = None,
            department_id: Optional[int] = None, slot_id: Optional[int] = None, q: str = "", sort: str = "summary_date",
            order: str = "desc", page: int = 1, size: int = 25, format: str = "json",
            user: dict = Depends(current_user)):
    with S() as db:
        if is_dept_scoped(user):
            if department_id and department_id != user["department_id"]:
                raise HTTPException(403, "Access denied: you can only view your own department's data.")
            department_id = user["department_id"]
        if classroom_id:
            rc = db.get(Classroom, classroom_id)
            if rc: check_dept_access(user, rc.department_id)
        today = now_local().date(); date_from = date_from or today - dt.timedelta(days=6); date_to = date_to or today
        qq = db.query(Summary, Classroom, TimeSlot, Department).join(Classroom, Classroom.id == Summary.classroom_id)\
            .join(TimeSlot, TimeSlot.id == Summary.time_slot_id).join(Department, Department.id == Classroom.department_id)\
            .filter(Summary.summary_date >= date_from, Summary.summary_date <= date_to)
        if department_id: qq = qq.filter(Classroom.department_id == department_id)
        if classroom_id: qq = qq.filter(Summary.classroom_id == classroom_id)
        if slot_id: qq = qq.filter(Summary.time_slot_id == slot_id)
        if q: qq = qq.filter(Classroom.room_code.ilike(f"%{q}%"))
        cols = {"summary_date": Summary.summary_date, "average_count": Summary.average_count, "maximum_count": Summary.maximum_count, "room_code": Classroom.room_code, "slot": TimeSlot.slot_number}
        col = cols.get(sort, Summary.summary_date); qq = qq.order_by(col.desc() if order == "desc" else col.asc(), Classroom.room_code, TimeSlot.slot_number)
        total = qq.count()
        if format != "csv": qq = qq.offset((page - 1) * size).limit(size)
        rows = [{"date": s.summary_date.isoformat(), "department": d.name, "classroom": c.room_code, "slot": label(t), "average": s.average_count,
                 "max": s.maximum_count, "min": s.minimum_count, "latest": s.latest_count, "capacity": c.capacity,
                 "occupancy": round(s.average_count / c.capacity * 100, 1), "samples": s.total_samples,
                 "updated": s.last_updated_at.astimezone(IST).strftime("%Y-%m-%d %H:%M")} for s, c, t, d in qq.all()]
        if format == "csv": return as_csv(list(rows[0].keys()) if rows else ["empty"], [list(r.values()) for r in rows], "history.csv")
        return {"total": total, "page": page, "size": size, "rows": rows}
class MonitoringStart(BaseModel):
    interval_seconds: int = Field(300, ge=5, le=3600, description="seconds between RTSP captures")
def save_model_count(camera, count, timestamp, frame_bytes=None):
    detected_at = dt.datetime.fromtimestamp(timestamp, IST)
    with S() as db:
        room = db.get(Classroom, camera["id"])
        if not room: raise RuntimeError(f"Classroom {camera['room_code']} no longer exists.")
        cam = db.query(Camera).filter_by(classroom_id=room.id).first()
        if not cam: raise RuntimeError(f"No camera record exists for {camera['room_code']}.")
        if db.query(Sample.id).filter_by(classroom_id=room.id, detected_at=detected_at).first():
            return
        slot = slot_at(db, detected_at)
        db.add(Sample(classroom_id=room.id, camera_id=cam.id, time_slot_id=slot.id if slot else None,
                      detected_at=detected_at, detected_people=count, source="YOLO"))
        cam.camera_status = "online"
        cam.is_demo = False
        cam.last_seen_at = detected_at
        db.flush()
        if slot:
            existing = db.query(Summary).filter_by(
                classroom_id=room.id, time_slot_id=slot.id, summary_date=detected_at.date()
            ).first()
            prev_max = existing.maximum_count if existing else None
            summary = recompute(db, room.id, slot, detected_at.date())
            if summary and frame_bytes and (prev_max is None or count >= prev_max):
                summary.max_count_frame = frame_bytes
        db.commit()
@app.post("/api/monitoring/start")
def monitoring_start(b: MonitoringStart, user: dict = Depends(require_admin)):
    with S() as db:
        cameras = []
        for room in db.query(Classroom).filter_by(is_active=True).all():
            cameras.append({
                "id": room.id, "room_code": room.room_code, "capacity": room.capacity,
                "rtsp_url": rtsp_url(room.room_code),
            })
    try:
        monitor.start(cameras, b.interval_seconds, save_model_count)
    except ValueError as error:
        raise HTTPException(422, str(error)) from error
    except RuntimeError as error:
        raise HTTPException(409, str(error)) from error
    return monitoring_status(user=user)
@app.post("/api/monitoring/pause")
def monitoring_pause(user: dict = Depends(require_admin)):
    monitor.pause()
    return monitoring_status(user=user)

