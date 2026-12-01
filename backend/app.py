import os, io, csv
from pathlib import Path
from dotenv import load_dotenv
import datetime as dt
from zoneinfo import ZoneInfo
from typing import Optional
from fastapi import FastAPI, HTTPException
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
    __table_args__ = (UniqueConstraint("classroom_id", "time_slot_id", "summary_date"),)
DEPTS = [("Computer & IT", "COMP"), ("Electrical Engineering", "ELEC"), ("Civil Engineering", "CIVIL"),
         ("Mechanical Engineering", "MECH"), ("Chemical Engineering", "CHEM"), ("Textile Engineering", "TEXT"),
         ("Production Engineering", "PROD")]
DEPT_CODES = {code for _, code in DEPTS}
ROOMS = [("AL001", 60), ("AL004", 60), ("AL201", 70), ("AL202", 70), ("AL203", 60), ("AL301", 75), ("AL303", 75)]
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
    if rows: save_summary(db, rid, s.id, day, [r[0] for r in rows], rows[-1][1])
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
def seed():
    Base.metadata.create_all(engine)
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
        if existing:
            for camera in db.query(Camera):
                camera.camera_status = "offline"
                camera.is_demo = False
            db.commit()
            return

        for i in range(8):
            h = 8 + i; db.add(TimeSlot(slot_number=i + 1, start_time=dt.time(h, 30), end_time=dt.time(h + 1, 30)))
        rooms = [Classroom(department_id=comp.id, room_code=c, capacity=k) for c, k in ROOMS]
        db.add_all(rooms); db.flush()
        for r in rooms:
            db.add(Camera(classroom_id=r.id, camera_name=f"CAM-{r.room_code}",
                          camera_status="offline", is_demo=False))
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
@app.get("/api/time-slots")
def api_slots():
    with S() as db: return [{"id": s.id, "number": s.slot_number, "label": label(s)} for s in slots(db)]
@app.get("/api/headcount/live")
def live():
    with S() as db:
        t = now_local(); s = slot_at(db, t)
        rooms = [room_live(db, r, s, t.date()) for r in db.query(Classroom).order_by(Classroom.room_code)]
        return {"now": t.isoformat(), "mode": "Live Model", "demo": False,
                "slot": {"id": s.id, "label": label(s)} if s else None, "outside_hours": s is None, "rooms": rooms,
                "monitoring": monitor.status()}
@app.get("/api/classrooms")
def classrooms():
    t = now_local()
    with S() as db:
        s = slot_at(db, t); return [room_live(db, r, s, t.date()) for r in db.query(Classroom).order_by(Classroom.room_code)]
@app.get("/api/classrooms/{rid}")
def classroom(rid: int):
    with S() as db:
        r = db.get(Classroom, rid)
        if not r: raise HTTPException(404, "Classroom not found")
        t = now_local(); return room_live(db, r, slot_at(db, t), t.date())
@app.get("/api/classrooms/{rid}/frame")
def classroom_frame(rid: int):
    with S() as db:
        if not db.get(Classroom, rid): raise HTTPException(404, "Classroom not found")
    frame = monitor.frame(rid)
    if not frame: raise HTTPException(503, "No model frame is available yet. Start monitoring and wait for a successful capture.")
    return StreamingResponse(iter([frame]), media_type="image/jpeg",
                             headers={"Cache-Control": "no-store"})
@app.get("/api/monitoring/status")
def monitoring_status():
    with S() as db:
        configured = {
            r.id: bool(rtsp_url(r.room_code))
            for r in db.query(Classroom)
        }
        states = {room["room_code"]: room for room in monitor.status()["rooms"]}
        rooms = []
        for r in db.query(Classroom).order_by(Classroom.room_code):
            state = states.get(r.room_code, {})
            rooms.append({"id": r.id, "room_code": r.room_code, "configured": configured[r.id],
                          "state": state.get("state", "stopped"), "last_error": state.get("last_error"),
                          "last_processed": state.get("last_processed")})
    return {**monitor.status(), "rooms": rooms}
@app.get("/api/departments")
def departments():
    t = now_local()
    with S() as db:
        s = slot_at(db, t); out = []
        for d in db.query(Department).order_by(Department.id):
            rs = db.query(Classroom).filter_by(department_id=d.id).all(); lv = [room_live(db, r, s, t.date()) for r in rs]
            out.append({"id": d.id, "name": d.name, "code": d.code, "rooms": len(rs), "capacity": sum(r.capacity for r in rs),
                        "detected": sum(x["latest"] or 0 for x in lv) if rs else None, "online": sum(x["camera"] == "online" for x in lv),
                        "status": "Monitoring" if rs else "Not Configured", "classrooms": lv})
        return out
@app.get("/api/departments/{did}")
def department(did: int):
    for d in departments():
        if d["id"] == did: return d
    raise HTTPException(404, "Department not found")
@app.get("/api/headcount/classroom/{rid}")
def room_detail(rid: int, date: Optional[dt.date] = None, slot_id: Optional[int] = None):
    with S() as db:
        r = db.get(Classroom, rid)
        if not r: raise HTTPException(404, "Classroom not found")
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
def matrix(date: Optional[dt.date] = None, department_id: Optional[int] = None, classroom_id: Optional[int] = None, format: str = "json"):
    with S() as db:
        day = date or now_local().date(); sl = slots(db)
        q = db.query(Classroom).order_by(Classroom.room_code)
        if department_id: q = q.filter_by(department_id=department_id)
        if classroom_id: q = q.filter_by(id=classroom_id)
        rooms = q.all(); cells = {}
        for x in db.query(Summary).filter(Summary.summary_date == day): cells[(x.time_slot_id, x.classroom_id)] = x.average_count
        grid = {s.id: {r.id: cells.get((s.id, r.id)) for r in rooms} for s in sl}
        if format == "csv":
            return as_csv(["Time Slot"] + [r.room_code for r in rooms], [[label(s)] + [grid[s.id][r.id] if grid[s.id][r.id] is not None else "-" for r in rooms] for s in sl], f"matrix_{day}.csv")
        return {"date": day.isoformat(), "slots": [{"id": s.id, "label": label(s)} for s in sl],
                "rooms": [{"id": r.id, "room_code": r.room_code, "capacity": r.capacity} for r in rooms], "cells": grid}
@app.get("/api/headcount/history")
def history(date_from: Optional[dt.date] = None, date_to: Optional[dt.date] = None, classroom_id: Optional[int] = None,
            department_id: Optional[int] = None, slot_id: Optional[int] = None, q: str = "", sort: str = "summary_date",
            order: str = "desc", page: int = 1, size: int = 25, format: str = "json"):
    with S() as db:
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
def save_model_count(camera, count, timestamp):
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
        if slot: recompute(db, room.id, slot, detected_at.date())
        db.commit()
@app.post("/api/monitoring/start")
def monitoring_start(b: MonitoringStart):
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
    return monitoring_status()
@app.post("/api/monitoring/pause")
def monitoring_pause():
    monitor.pause()
    return monitoring_status()

