import sqlite3
from datetime import datetime
from pathlib import Path
from typing import Any

DB_PATH = Path(__file__).resolve().parent / "investiq.db"


def get_connection(db_path: Path | str = DB_PATH) -> sqlite3.Connection:
    conn = sqlite3.connect(db_path)
    conn.row_factory = sqlite3.Row
    return conn


def init_db(db_path: Path | str = DB_PATH) -> None:
    """يتحقق من وجود قاعدة البيانات والجداول، وينشئها تلقائياً إذا لم تكن موجودة."""
    with get_connection(db_path) as conn:
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS messages (
                idpk INTEGER PRIMARY KEY AUTOINCREMENT,
                text TEXT NOT NULL,
                time TEXT NOT NULL,
                created_at TEXT NOT NULL
            )
            """
        )
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS tasks (
                idpk INTEGER PRIMARY KEY AUTOINCREMENT,
                task VARCHAR(255) NOT NULL,
                schedule_type TEXT NOT NULL DEFAULT 'once',
                date TEXT,
                interval_minutes INTEGER,
                created_at TEXT NOT NULL
            )
            """
        )
        conn.commit()


# ==========================================
# 1. عمليات جدول الرسائل (messages)
# ==========================================

def add_message(
    text: str,
    time: str | None = None,
    db_path: Path | str = DB_PATH,
) -> int:
    """إضافة رسالة جديدة وإرجاع idpk الخاص بها."""
    init_db(db_path)
    now = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    msg_time = time or now
    with get_connection(db_path) as conn:
        cursor = conn.execute(
            "INSERT INTO messages (text, time, created_at) VALUES (?, ?, ?)",
            (text, msg_time, now),
        )
        conn.commit()
        return int(cursor.lastrowid)


def get_all_messages(db_path: Path | str = DB_PATH) -> list[dict[str, Any]]:
    """جلب كل الرسائل مرتبة من الأحدث للأقدم."""
    init_db(db_path)
    with get_connection(db_path) as conn:
        rows = conn.execute("SELECT * FROM messages ORDER BY idpk DESC").fetchall()
        return [dict(row) for row in rows]


def update_message(
    idpk: int,
    text: str | None = None,
    time: str | None = None,
    db_path: Path | str = DB_PATH,
) -> bool:
    """تعديل نص أو وقت رسالة محددة عبر idpk."""
    init_db(db_path)
    fields: list[str] = []
    values: list[Any] = []

    if text is not None:
        fields.append("text = ?")
        values.append(text)
    if time is not None:
        fields.append("time = ?")
        values.append(time)

    if not fields:
        return False

    values.append(idpk)
    with get_connection(db_path) as conn:
        cursor = conn.execute(
            f"UPDATE messages SET {', '.join(fields)} WHERE idpk = ?",
            values,
        )
        conn.commit()
        return cursor.rowcount > 0


def delete_message(idpk: int, db_path: Path | str = DB_PATH) -> bool:
    """حذف رسالة عبر idpk."""
    init_db(db_path)
    with get_connection(db_path) as conn:
        cursor = conn.execute("DELETE FROM messages WHERE idpk = ?", (idpk,))
        conn.commit()
        return cursor.rowcount > 0


# ==========================================
# 2. عمليات جدول المهام (tasks)
# ==========================================

def add_task(
    task: str,
    date: str | None = None,
    interval_minutes: int | None = None,
    schedule_type: str = "once",
    db_path: Path | str = DB_PATH,
) -> int:
    """
    إضافة مهمة جديدة:
    - لموعد محدد (يوم ووقت): schedule_type='once' مع date='2026-11-25 14:30:00'
    - لتكرار دوري بالدقائق: schedule_type='interval' مع interval_minutes=20 (أو 1 أو 50)
    """
    init_db(db_path)
    if schedule_type not in ("once", "interval"):
        raise ValueError("schedule_type يجب أن يكون 'once' أو 'interval'")
    if schedule_type == "once" and not date:
        raise ValueError("يجب تحديد 'date' عند اختيار موعد محدد (once)")
    if schedule_type == "interval" and (not interval_minutes or interval_minutes <= 0):
        raise ValueError("يجب تحديد 'interval_minutes' برقم أكبر من 0 عند اختيار التكرار")

    now = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    with get_connection(db_path) as conn:
        cursor = conn.execute(
            """
            INSERT INTO tasks (task, schedule_type, date, interval_minutes, created_at)
            VALUES (?, ?, ?, ?, ?)
            """,
            (task, schedule_type, date, interval_minutes, now),
        )
        conn.commit()
        return int(cursor.lastrowid)


def get_all_tasks(db_path: Path | str = DB_PATH) -> list[dict[str, Any]]:
    """جلب كل المهام."""
    init_db(db_path)
    with get_connection(db_path) as conn:
        rows = conn.execute("SELECT * FROM tasks ORDER BY idpk DESC").fetchall()
        return [dict(row) for row in rows]


def update_task(
    idpk: int,
    task: str | None = None,
    date: str | None = None,
    interval_minutes: int | None = None,
    schedule_type: str | None = None,
    db_path: Path | str = DB_PATH,
) -> bool:
    """تعديل بيانات مهمة عبر idpk."""
    init_db(db_path)
    fields: list[str] = []
    values: list[Any] = []

    if task is not None:
        fields.append("task = ?")
        values.append(task)
    if schedule_type is not None:
        fields.append("schedule_type = ?")
        values.append(schedule_type)
    if date is not None:
        fields.append("date = ?")
        values.append(date)
    if interval_minutes is not None:
        fields.append("interval_minutes = ?")
        values.append(interval_minutes)

    if not fields:
        return False

    values.append(idpk)
    with get_connection(db_path) as conn:
        cursor = conn.execute(
            f"UPDATE tasks SET {', '.join(fields)} WHERE idpk = ?",
            values,
        )
        conn.commit()
        return cursor.rowcount > 0


def delete_task(idpk: int, db_path: Path | str = DB_PATH) -> bool:
    """حذف مهمة عبر idpk."""
    init_db(db_path)
    with get_connection(db_path) as conn:
        cursor = conn.execute("DELETE FROM tasks WHERE idpk = ?", (idpk,))
        conn.commit()
        return cursor.rowcount > 0


# إنشاء القاعدة تلقائياً بمجرد استيراد الملف أو تشغيله
init_db()