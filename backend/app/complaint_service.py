from datetime import datetime, timezone
from .config import settings
from .database import connection
def generate(detection_id,latitude,longitude,address,captured_at):
    with connection() as con:
        d=con.execute("SELECT * FROM detections WHERE id=?",(detection_id,)).fetchone()
        if not d: raise ValueError("Detection not found.")
        if not d["pothole_detected"] or d["confidence"]<settings.pothole_min_confidence: raise PermissionError("This detection is not eligible for a complaint.")
        old=con.execute("SELECT * FROM complaints WHERE detection_id=?",(detection_id,)).fetchone()
        if old:return dict(old)
        when=(captured_at or datetime.now(timezone.utc)).isoformat(); addr=address or f"Coordinates: {latitude:.6f}, {longitude:.6f}"; title=f"Road Pothole Report — {d['severity'] or 'unassessed'}"; body=f"A pothole was AI-detected at {addr}. Confidence: {d['confidence']}%. Severity: {d['severity'] or 'not assessed'}. Evidence: {d['description']}"
        con.execute("INSERT OR REPLACE INTO locations(detection_id,latitude,longitude,address,captured_at) VALUES(?,?,?,?,?)",(detection_id,latitude,longitude,address,when))
        cur=con.execute("INSERT INTO complaints(detection_id,title,description,latitude,longitude,address,status) VALUES(?,?,?,?,?,?,?)",(detection_id,title,body,latitude,longitude,address,"READY TO SUBMIT"))
        return dict(con.execute("SELECT * FROM complaints WHERE id=?",(cur.lastrowid,)).fetchone())
def submit(complaint_id):
    with connection() as con:
        row=con.execute("SELECT * FROM complaints WHERE id=?",(complaint_id,)).fetchone()
        if not row:raise LookupError("Complaint not found.")
        if not row["complaint_number"]: con.execute("UPDATE complaints SET complaint_number=?,status='SUBMITTED — DEMO',submitted_at=CURRENT_TIMESTAMP WHERE id=?",(f"POT-{datetime.now().year}-{complaint_id:04d}",complaint_id))
        return dict(con.execute("SELECT * FROM complaints WHERE id=?",(complaint_id,)).fetchone())
