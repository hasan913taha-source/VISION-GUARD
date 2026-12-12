"""SQLite repository functions for application models."""
from __future__ import annotations

import datetime as dt
import enum
import json
import sqlite3
from typing import Dict, Iterable, List, Optional, Sequence, Tuple

from models import (Alert, AlertChannel, AuditLog, Camera, CameraStatus, Employee,
                    EmployeeSchedule, Event, EventStatus, EventType, SystemLog,
                    User, UserRole)


def _value(v):
    return v.value if isinstance(v, enum.Enum) else v


def _dt(value):
    if value is None or isinstance(value, dt.datetime):
        return value
    return dt.datetime.fromisoformat(value)


def _bool(value):
    return bool(value) if value is not None else value


def _model(cls, row):
    if row is None:
        return None
    data = dict(row)
    for key in ("created_on", "last_login_on", "added_on", "last_heartbeat", "timestamp", "alert_time", "log_time"):
        if key in data:
            data[key] = _dt(data[key])
    for key in ("is_active", "email_sent"):
        if key in data:
            data[key] = _bool(data[key])
    if cls is User and data.get("role") is not None: data["role"] = UserRole(data["role"])
    if cls is Alert and "email_sent" in data: data["email_sent"] = bool(data["email_sent"])
    if cls is Camera and data.get("status") is not None: data["status"] = CameraStatus(data["status"])
    if cls is Event:
        data["event_type"] = EventType(data["event_type"]); data["status"] = EventStatus(data["status"])
    if cls is Alert and data.get("channel") is not None: data["channel"] = AlertChannel(data["channel"])
    if cls is SystemLog and data.get("log_level") is not None:
        from models import LogLevel
        data["log_level"] = LogLevel(data["log_level"])
    return cls(**data)


def _insert(db, table, model):
    values = model.to_doc()
    values.pop("id", None)
    values = {k: (v.isoformat() if isinstance(v, dt.datetime) else int(v) if isinstance(v, bool) else _value(v)) for k,v in values.items()}
    cols = ",".join(values)
    cur = db.execute(f"INSERT INTO {table} ({cols}) VALUES ({','.join('?' for _ in values)})", tuple(values.values()))
    model.id = cur.lastrowid
    return model


def _get(db, table, cls, where, args=()):
    return _model(cls, db.execute(f"SELECT * FROM {table} WHERE {where} LIMIT 1", args).fetchone())


def _all(db, table, cls, where="1", args=(), order=""):
    q=f"SELECT * FROM {table} WHERE {where}"+(f" ORDER BY {order}" if order else "")
    return [_model(cls,r) for r in db.execute(q,args).fetchall()]


def _update(db, table, pk, fields):
    values={k:(v.isoformat() if isinstance(v,dt.datetime) else int(v) if isinstance(v,bool) else _value(v)) for k,v in fields.items()}
    db.execute(f"UPDATE {table} SET {','.join(k+'=?' for k in values)} WHERE id=?", (*values.values(),pk))


def insert_user(db,user): return _insert(db,"users",user)
def get_user_by_id(db,i): return _get(db,"users",User,"id=?",(i,))
def get_active_user_by_id(db,i): return _get(db,"users",User,"id=? AND is_active=1",(i,))
def get_user_by_username(db,n): return _get(db,"users",User,"username=?",(n,))
def get_active_user_by_username(db,n): return _get(db,"users",User,"username=? AND is_active=1",(n,))
def list_users(db): return _all(db,"users",User,order="username")
def update_user_fields(db,i,fields): _update(db,"users",i,fields)
def count_active_admins(db,excluding_id=None):
    q="SELECT count(*) FROM users WHERE role=? AND is_active=1"; args=[UserRole.ADMIN.value]
    if excluding_id is not None:q+=" AND id<>?";args.append(excluding_id)
    return db.execute(q,args).fetchone()[0]
def insert_audit_log(db,e): return _insert(db,"audit_logs",e)
def insert_employee(db,e): return _insert(db,"employees",e)
def get_employee_by_id(db,i): return _get(db,"employees",Employee,"id=?",(i,))
def get_employee_by_employee_id(db,i): return _get(db,"employees",Employee,"employee_id=?",(i,))
def get_employees_by_ids(db,ids):
    ids=list({i for i in ids if i is not None})
    return {e.id:e for e in _all(db,"employees",Employee,"id IN ("+",".join("?" for _ in ids)+")",ids)} if ids else {}
def list_employees(db,active_only=True): return _all(db,"employees",Employee,"is_active=1" if active_only else "1",order="name")
def list_active_employees_with_embeddings(db): return _all(db,"employees",Employee,"is_active=1 AND face_embedding IS NOT NULL")
def count_active_employees(db): return db.execute("SELECT count(*) FROM employees WHERE is_active=1").fetchone()[0]
def update_employee(db,e): _update(db,"employees",e.id,{k:v for k,v in e.to_doc().items() if k!="id"})
def delete_employee(db,i):
    with db:
        db.execute("DELETE FROM employee_schedules WHERE employee_id_fk=?",(i,)); db.execute("UPDATE events SET person_id=NULL WHERE person_id=?",(i,)); db.execute("DELETE FROM employees WHERE id=?",(i,))
def insert_camera(db,c): return _insert(db,"cameras",c)
def get_camera_by_id(db,i): return _get(db,"cameras",Camera,"id=?",(i,))
def get_camera_by_camera_id(db,i): return _get(db,"cameras",Camera,"camera_id=?",(i,))
def list_cameras(db): return _all(db,"cameras",Camera,order="camera_id")
def list_camera_ids(db): return {r[0] for r in db.execute("SELECT camera_id FROM cameras")}
def list_cameras_excluding_status(db,s): return _all(db,"cameras",Camera,"status<>?",(s.value,))
def update_camera(db,c): _update(db,"cameras",c.id,{k:v for k,v in c.to_doc().items() if k!="id"})
def update_camera_status(db,camera_id,status,last_heartbeat,last_error):
    fields={"status":status,"last_error":last_error}
    if last_heartbeat is not None: fields["last_heartbeat"]=last_heartbeat
    _update(db,"cameras",db.execute("SELECT id FROM cameras WHERE camera_id=?",(camera_id,)).fetchone()[0],fields)
def delete_camera(db,i):
    with db: db.execute("UPDATE events SET camera_id_fk=NULL WHERE camera_id_fk=?",(i,));db.execute("DELETE FROM cameras WHERE id=?",(i,))

def _event_where(camera_id=None,event_type=None,event_type_in=None,status=None,person_id=None,ts_gte=None,ts_lte=None):
    terms=[];args=[]
    for k,v in (("camera_id",camera_id),("event_type",_value(event_type)),("status",_value(status)),("person_id",person_id)):
        if v is not None: terms.append(k+"=?");args.append(v)
    if event_type_in is not None:
        vals=[_value(x) for x in event_type_in]
        if vals: terms.append("event_type IN ("+",".join("?" for _ in vals)+")");args+=vals
    for op,v in ((">=",ts_gte),("<=",ts_lte)):
        if v is not None:terms.append("timestamp"+op+"?");args.append(v.isoformat())
    return (" AND ".join(terms) or "1"),args
def insert_event(db,e):return _insert(db,"events",e)
def get_event_by_id(db,i):return _get(db,"events",Event,"id=?",(i,))
def count_events(db,**filters):
    w,a=_event_where(**filters);return db.execute("SELECT count(*) FROM events WHERE "+w,a).fetchone()[0]
def list_events(db,sort_desc=True,skip=0,limit=None,**filters):
    w,a=_event_where(**filters);q="SELECT * FROM events WHERE "+w+" ORDER BY timestamp "+("DESC" if sort_desc else "ASC")
    if limit is not None:q+=" LIMIT ? OFFSET ?";a += [limit,skip]
    elif skip:q+=" LIMIT -1 OFFSET ?";a += [skip]
    return [_model(Event,r) for r in db.execute(q,a)]
def exists_recent_event(db,p,t,ts):return db.execute("SELECT 1 FROM events WHERE person_id=? AND event_type=? AND timestamp>=? LIMIT 1",(p,t.value,ts.isoformat())).fetchone() is not None
def latest_event_timestamp(db,p,t,cameras,ts):
    if not cameras:return None
    q="SELECT timestamp FROM events WHERE person_id=? AND event_type=? AND timestamp>=? AND camera_id IN ("+",".join("?" for _ in cameras)+") ORDER BY timestamp DESC LIMIT 1"
    r=db.execute(q,[p,t.value,ts.isoformat(),*cameras]).fetchone();return _dt(r[0]) if r else None
def update_event_status(db,i,s):db.execute("UPDATE events SET status=? WHERE id=?",(s.value,i))
def acknowledge_events(db,**filters):
    w,a=_event_where(**filters)
    if filters.get("status") is None:w+=" AND status IN (?,?)";a += [EventStatus.NEW.value,EventStatus.ALERTED.value]
    return db.execute("UPDATE events SET status=? WHERE "+w,[EventStatus.REVIEWED.value,*a]).rowcount
def update_event_status_if(db,i,expected,new):db.execute("UPDATE events SET status=? WHERE id=? AND status=?",(new.value,i,expected.value))
def delete_events_before(db,cutoff):
    events=[_model(Event,r) for r in db.execute("SELECT * FROM events WHERE timestamp<?",(cutoff.isoformat(),))]
    with db:db.execute("DELETE FROM events WHERE timestamp<?",(cutoff.isoformat(),))
    return events
def aggregate_event_counts_by_camera_and_type(db,start,end):
    return [tuple(r) for r in db.execute("SELECT camera_id,event_type,count(*) FROM events WHERE timestamp>=? AND timestamp<=? GROUP BY camera_id,event_type",(start.isoformat(),end.isoformat()))]
def insert_alert(db,e):return _insert(db,"alerts",e)
def list_alerts_for_event(db,i):return _all(db,"alerts",Alert,"event_id=?",(i,),"alert_time DESC")
def count_alerts_since(db,ts):return db.execute("SELECT count(*) FROM alerts WHERE alert_time>=?",(ts.isoformat(),)).fetchone()[0]
def count_alerts_for_events_in_range(db,start,end,sent_only=False):
    q="SELECT count(*) FROM alerts a JOIN events e ON e.id=a.event_id WHERE e.timestamp>=? AND e.timestamp<=?";args=[start.isoformat(),end.isoformat()]
    if sent_only:q+=" AND a.email_sent=1"
    return db.execute(q,args).fetchone()[0]
def insert_schedule(db,e):return _insert(db,"employee_schedules",e)
def get_schedule_by_id(db,i):return _get(db,"employee_schedules",EmployeeSchedule,"id=?",(i,))
def list_schedules(db,employee_id_fk=None,active_only=True):
    terms=[];args=[]
    if employee_id_fk is not None:terms.append("employee_id_fk=?");args.append(employee_id_fk)
    if active_only:terms.append("is_active=1")
    return _all(db,"employee_schedules",EmployeeSchedule," AND ".join(terms) or "1",args)
def update_schedule(db,e):_update(db,"employee_schedules",e.id,{k:v for k,v in e.to_doc().items() if k!="id"})
def delete_schedule(db,i):db.execute("DELETE FROM employee_schedules WHERE id=?",(i,))
def insert_system_log(db,e):return _insert(db,"system_logs",e)
def list_recent_logs(db,limit=50,level=None):return _all(db,"system_logs",SystemLog,"log_level=?" if level else "1",(level,) if level else (),"log_time DESC")[:limit]
def delete_logs_older_than(db,cutoff):return db.execute("DELETE FROM system_logs WHERE log_time<?",(cutoff.isoformat(),)).rowcount
def ping(db):
    try:db.execute("SELECT 1");return True
    except sqlite3.Error:return False
