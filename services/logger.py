from datetime import datetime
from sqlalchemy import text
from database import SessionLocal


def log_action(staff_name: str, action: str, target: str = ""):
    db = SessionLocal()
    try:
        db.execute(
            text(
                "INSERT INTO operation_logs (staff_name, action, target, created_at) "
                "VALUES (:sname, :action, :target, :now)"
            ),
            {"sname": staff_name, "action": action, "target": target,
             "now": datetime.now().strftime("%Y-%m-%d %H:%M:%S")},
        )
        db.commit()
    except Exception:
        pass
    finally:
        db.close()
