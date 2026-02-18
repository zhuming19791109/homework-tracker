"""Database initialization and operations using aiosqlite."""

import aiosqlite
from datetime import date, datetime, timedelta
from config import DB_PATH, get_task_rules_for_date

DB = None


async def get_db():
    global DB
    if DB is None:
        DB = await aiosqlite.connect(str(DB_PATH))
        DB.row_factory = aiosqlite.Row
        await DB.execute("PRAGMA journal_mode=WAL")
        await DB.execute("PRAGMA foreign_keys=ON")
    return DB


async def init_db():
    db = await get_db()
    await db.executescript("""
        CREATE TABLE IF NOT EXISTS daily_tasks (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            date TEXT NOT NULL,
            task_type TEXT NOT NULL,
            label TEXT NOT NULL,
            task_mode TEXT NOT NULL DEFAULT 'checkbox',
            duration_minutes INTEGER DEFAULT 0,
            skippable INTEGER DEFAULT 0,
            skipped INTEGER DEFAULT 0,
            completed INTEGER DEFAULT 0,
            quality_stars INTEGER DEFAULT 0,
            new_count INTEGER DEFAULT 0,
            review_count INTEGER DEFAULT 0,
            day_type TEXT DEFAULT '',
            created_at TEXT DEFAULT (datetime('now')),
            UNIQUE(date, task_type)
        );

        CREATE TABLE IF NOT EXISTS recordings (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            task_id INTEGER,
            date TEXT NOT NULL,
            task_type TEXT NOT NULL,
            filename TEXT NOT NULL,
            duration_seconds REAL DEFAULT 0,
            transcript TEXT DEFAULT '',
            language TEXT DEFAULT '',
            similarity REAL DEFAULT 0,
            created_at TEXT DEFAULT (datetime('now')),
            FOREIGN KEY (task_id) REFERENCES daily_tasks(id)
        );

        CREATE TABLE IF NOT EXISTS reference_videos (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            plan_item_id INTEGER,
            filename TEXT NOT NULL,
            audio_filename TEXT DEFAULT '',
            transcript TEXT DEFAULT '',
            language TEXT DEFAULT '',
            processing_status TEXT DEFAULT 'pending',
            created_at TEXT DEFAULT (datetime('now')),
            FOREIGN KEY (plan_item_id) REFERENCES plan_items(id)
        );

        CREATE TABLE IF NOT EXISTS diaries (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            date TEXT NOT NULL UNIQUE,
            content TEXT NOT NULL,
            created_at TEXT DEFAULT (datetime('now')),
            updated_at TEXT DEFAULT (datetime('now'))
        );

        CREATE TABLE IF NOT EXISTS diary_reviews (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            diary_id INTEGER NOT NULL,
            review_date TEXT NOT NULL,
            recited INTEGER DEFAULT 0,
            created_at TEXT DEFAULT (datetime('now')),
            FOREIGN KEY (diary_id) REFERENCES diaries(id),
            UNIQUE(diary_id, review_date)
        );

        CREATE TABLE IF NOT EXISTS weekly_plans (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            name TEXT DEFAULT '',
            start_date TEXT NOT NULL,
            end_date TEXT NOT NULL,
            status TEXT DEFAULT 'active',
            created_at TEXT DEFAULT (datetime('now'))
        );

        CREATE TABLE IF NOT EXISTS plan_items (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            plan_id INTEGER NOT NULL,
            date TEXT NOT NULL,
            subject TEXT NOT NULL,
            title TEXT NOT NULL,
            reference_text TEXT DEFAULT '',
            video_filename TEXT DEFAULT '',
            video_id INTEGER DEFAULT NULL,
            created_at TEXT DEFAULT (datetime('now')),
            FOREIGN KEY (plan_id) REFERENCES weekly_plans(id) ON DELETE CASCADE
        );

        CREATE TABLE IF NOT EXISTS daily_stars (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            date TEXT NOT NULL UNIQUE,
            stars INTEGER DEFAULT 0,
            max_stars INTEGER DEFAULT 0,
            total_tasks INTEGER DEFAULT 0,
            completed_tasks INTEGER DEFAULT 0,
            created_at TEXT DEFAULT (datetime('now'))
        );

        CREATE TABLE IF NOT EXISTS goals (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            name TEXT NOT NULL,
            reward TEXT DEFAULT '',
            stars_required INTEGER NOT NULL,
            stars_accumulated INTEGER DEFAULT 0,
            achieved INTEGER DEFAULT 0,
            achieved_at TEXT DEFAULT NULL,
            created_at TEXT DEFAULT (datetime('now'))
        );

        CREATE TABLE IF NOT EXISTS skip_overrides (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            date TEXT NOT NULL UNIQUE,
            skip_subject TEXT DEFAULT NULL
        );
    """)
    await db.commit()


async def ensure_tasks_for_date(date_str: str):
    """Generate daily tasks for a date if they don't exist yet."""
    db = await get_db()
    cursor = await db.execute(
        "SELECT COUNT(*) as cnt FROM daily_tasks WHERE date = ?", (date_str,)
    )
    row = await cursor.fetchone()
    if row[0] > 0:
        return

    date_obj = date.fromisoformat(date_str)
    rules, day_type = get_task_rules_for_date(date_obj)

    # Check skip overrides
    cursor = await db.execute(
        "SELECT skip_subject FROM skip_overrides WHERE date = ?", (date_str,)
    )
    skip_row = await cursor.fetchone()
    skip_subject = skip_row[0] if skip_row else None

    for task_type, rule in rules.items():
        if not rule["enabled"]:
            continue
        skippable = 1 if rule.get("skippable", False) else 0
        skipped = 1 if (skip_subject and task_type == skip_subject) else 0

        await db.execute(
            """INSERT OR IGNORE INTO daily_tasks
               (date, task_type, label, task_mode, duration_minutes, skippable, skipped,
                new_count, review_count, day_type)
               VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
            (
                date_str, task_type, rule["label"], rule["type"],
                rule.get("duration_minutes", 0), skippable, skipped,
                rule.get("new_count", 0), rule.get("review_count", 0), day_type,
            ),
        )
    await db.commit()


async def get_tasks_for_date(date_str: str):
    db = await get_db()
    await ensure_tasks_for_date(date_str)
    cursor = await db.execute(
        "SELECT * FROM daily_tasks WHERE date = ? ORDER BY id", (date_str,)
    )
    rows = await cursor.fetchall()
    return [dict(r) for r in rows]


async def update_task(task_id: int, completed: bool, skipped: bool = False):
    db = await get_db()
    quality = 0
    if completed and not skipped:
        quality = await evaluate_task_quality(task_id)
    await db.execute(
        "UPDATE daily_tasks SET completed = ?, skipped = ?, quality_stars = ? WHERE id = ?",
        (1 if completed else 0, 1 if skipped else 0, quality, task_id),
    )
    await db.commit()
    cursor = await db.execute("SELECT date FROM daily_tasks WHERE id = ?", (task_id,))
    row = await cursor.fetchone()
    if row:
        await recalculate_stars(row[0])


async def evaluate_task_quality(task_id: int) -> int:
    """Evaluate quality for a task. Returns 1 (completed) or 2 (good quality)."""
    db = await get_db()
    cursor = await db.execute("SELECT * FROM daily_tasks WHERE id = ?", (task_id,))
    task = await cursor.fetchone()
    if not task:
        return 1

    task = dict(task)
    task_type = task["task_type"]
    task_mode = task["task_mode"]

    # Checkbox tasks: 1 star, except cram (补习班) gets 2 stars
    if task_mode == "checkbox":
        return 2 if task_type == "cram" else 1

    # Recording tasks: check similarity with reference
    if task_mode == "recording":
        cursor = await db.execute(
            "SELECT similarity FROM recordings WHERE task_id = ? ORDER BY created_at DESC LIMIT 1",
            (task_id,),
        )
        rec = await cursor.fetchone()
        if rec and rec[0] >= 60:
            return 2
        # No reference or low similarity → 1 star
        return 1

    # Diary task: check content length
    if task_mode == "diary":
        cursor = await db.execute(
            "SELECT content FROM diaries WHERE date = ?", (task["date"],)
        )
        diary = await cursor.fetchone()
        if diary and len(diary[0].strip()) >= 50:
            return 2
        return 1

    return 1


async def recalculate_stars(date_str: str):
    """Recalculate stars for a date based on quality_stars of each task."""
    db = await get_db()
    cursor = await db.execute(
        """SELECT COUNT(*) as total,
                  SUM(CASE WHEN completed = 1 THEN 1 ELSE 0 END) as done,
                  COALESCE(SUM(quality_stars), 0) as stars,
                  SUM(CASE WHEN task_mode = 'checkbox' AND task_type != 'cram' THEN 1 ELSE 2 END) as max_possible
           FROM daily_tasks WHERE date = ? AND skipped = 0""",
        (date_str,),
    )
    row = await cursor.fetchone()
    total = row[0] or 0
    done = row[1] or 0
    stars = row[2] or 0
    max_stars = row[3] or 0

    await db.execute(
        """INSERT INTO daily_stars (date, stars, max_stars, total_tasks, completed_tasks)
           VALUES (?, ?, ?, ?, ?)
           ON CONFLICT(date) DO UPDATE SET
           stars = excluded.stars,
           max_stars = excluded.max_stars,
           total_tasks = excluded.total_tasks,
           completed_tasks = excluded.completed_tasks""",
        (date_str, stars, max_stars, total, done),
    )
    await db.commit()

    # Update all active goals
    total_stars = await get_total_stars()
    await db.execute(
        "UPDATE goals SET stars_accumulated = ? WHERE achieved = 0",
        (total_stars,),
    )
    await db.execute(
        """UPDATE goals SET achieved = 1, achieved_at = datetime('now')
           WHERE achieved = 0 AND stars_accumulated >= stars_required""",
    )
    await db.commit()


async def get_total_stars():
    db = await get_db()
    cursor = await db.execute("SELECT COALESCE(SUM(stars), 0) FROM daily_stars")
    row = await cursor.fetchone()
    return row[0]


async def get_stars_for_date(date_str: str):
    db = await get_db()
    cursor = await db.execute(
        "SELECT * FROM daily_stars WHERE date = ?", (date_str,)
    )
    row = await cursor.fetchone()
    if row:
        return dict(row)
    return {"date": date_str, "stars": 0, "max_stars": 0, "total_tasks": 0, "completed_tasks": 0}


async def get_stars_range(start_date: str, end_date: str):
    db = await get_db()
    cursor = await db.execute(
        "SELECT * FROM daily_stars WHERE date BETWEEN ? AND ? ORDER BY date",
        (start_date, end_date),
    )
    rows = await cursor.fetchall()
    return [dict(r) for r in rows]


# --- Recordings ---

async def save_recording(task_id: int, date_str: str, task_type: str,
                         filename: str, duration_seconds: float,
                         transcript: str = "", language: str = ""):
    db = await get_db()
    await db.execute(
        """INSERT INTO recordings (task_id, date, task_type, filename, duration_seconds, transcript, language)
           VALUES (?, ?, ?, ?, ?, ?, ?)""",
        (task_id, date_str, task_type, filename, duration_seconds, transcript, language),
    )
    await db.commit()
    cursor = await db.execute("SELECT last_insert_rowid()")
    row = await cursor.fetchone()
    return row[0]


async def get_recordings_for_task(task_id: int):
    db = await get_db()
    cursor = await db.execute(
        "SELECT * FROM recordings WHERE task_id = ? ORDER BY created_at DESC", (task_id,)
    )
    rows = await cursor.fetchall()
    return [dict(r) for r in rows]


async def update_recording_transcript(recording_id: int, transcript: str, language: str, similarity: float = 0):
    db = await get_db()
    await db.execute(
        "UPDATE recordings SET transcript = ?, language = ?, similarity = ? WHERE id = ?",
        (transcript, language, similarity, recording_id),
    )
    await db.commit()
    # Re-evaluate task quality after transcription
    cursor = await db.execute("SELECT task_id FROM recordings WHERE id = ?", (recording_id,))
    row = await cursor.fetchone()
    if row and row[0]:
        task_id = row[0]
        quality = await evaluate_task_quality(task_id)
        await db.execute("UPDATE daily_tasks SET quality_stars = ? WHERE id = ?", (quality, task_id))
        await db.commit()
        cursor2 = await db.execute("SELECT date FROM daily_tasks WHERE id = ?", (task_id,))
        row2 = await cursor2.fetchone()
        if row2:
            await recalculate_stars(row2[0])


# --- Diaries ---

async def save_diary(date_str: str, content: str):
    db = await get_db()
    await db.execute(
        """INSERT INTO diaries (date, content, updated_at)
           VALUES (?, ?, datetime('now'))
           ON CONFLICT(date) DO UPDATE SET content = excluded.content, updated_at = datetime('now')""",
        (date_str, content),
    )
    await db.commit()
    # Mark diary task complete and evaluate quality
    quality = 2 if len(content.strip()) >= 50 else 1
    await db.execute(
        "UPDATE daily_tasks SET completed = 1, quality_stars = ? WHERE date = ? AND task_type = 'diary'",
        (quality, date_str),
    )
    await db.commit()
    await recalculate_stars(date_str)


async def get_diary(date_str: str):
    db = await get_db()
    cursor = await db.execute("SELECT * FROM diaries WHERE date = ?", (date_str,))
    row = await cursor.fetchone()
    return dict(row) if row else None


async def get_all_diaries(limit: int = 100, offset: int = 0):
    db = await get_db()
    cursor = await db.execute(
        "SELECT * FROM diaries ORDER BY date DESC LIMIT ? OFFSET ?",
        (limit, offset),
    )
    rows = await cursor.fetchall()
    return [dict(r) for r in rows]


async def get_random_diaries_for_review(date_str: str, count: int = 2):
    """Get random past diaries for review, excluding today's."""
    db = await get_db()
    cursor = await db.execute(
        "SELECT * FROM diaries WHERE date != ? ORDER BY RANDOM() LIMIT ?",
        (date_str, count),
    )
    rows = await cursor.fetchall()
    return [dict(r) for r in rows]


async def save_diary_review(diary_id: int, review_date: str, recited: bool):
    db = await get_db()
    await db.execute(
        """INSERT INTO diary_reviews (diary_id, review_date, recited)
           VALUES (?, ?, ?)
           ON CONFLICT(diary_id, review_date) DO UPDATE SET recited = excluded.recited""",
        (diary_id, review_date, 1 if recited else 0),
    )
    await db.commit()


async def get_diary_reviews(review_date: str):
    db = await get_db()
    cursor = await db.execute(
        """SELECT dr.*, d.content, d.date as diary_date
           FROM diary_reviews dr
           JOIN diaries d ON dr.diary_id = d.id
           WHERE dr.review_date = ?""",
        (review_date,),
    )
    rows = await cursor.fetchall()
    return [dict(r) for r in rows]


# --- Weekly Plans ---

async def create_weekly_plan(name: str, start_date: str, end_date: str):
    db = await get_db()
    await db.execute(
        "INSERT INTO weekly_plans (name, start_date, end_date) VALUES (?, ?, ?)",
        (name, start_date, end_date),
    )
    await db.commit()
    cursor = await db.execute("SELECT last_insert_rowid()")
    row = await cursor.fetchone()
    return row[0]


async def get_weekly_plans():
    db = await get_db()
    cursor = await db.execute(
        "SELECT * FROM weekly_plans ORDER BY start_date DESC"
    )
    rows = await cursor.fetchall()
    return [dict(r) for r in rows]


async def get_weekly_plan(plan_id: int):
    db = await get_db()
    cursor = await db.execute("SELECT * FROM weekly_plans WHERE id = ?", (plan_id,))
    row = await cursor.fetchone()
    return dict(row) if row else None


async def delete_weekly_plan(plan_id: int):
    db = await get_db()
    await db.execute("DELETE FROM weekly_plans WHERE id = ?", (plan_id,))
    await db.commit()


async def create_plan_item(plan_id: int, date_str: str, subject: str,
                           title: str, reference_text: str = "",
                           video_filename: str = "", video_id: int = None):
    db = await get_db()
    await db.execute(
        """INSERT INTO plan_items (plan_id, date, subject, title, reference_text, video_filename, video_id)
           VALUES (?, ?, ?, ?, ?, ?, ?)""",
        (plan_id, date_str, subject, title, reference_text, video_filename, video_id),
    )
    await db.commit()
    cursor = await db.execute("SELECT last_insert_rowid()")
    row = await cursor.fetchone()
    return row[0]


async def get_plan_items(plan_id: int):
    db = await get_db()
    cursor = await db.execute(
        "SELECT * FROM plan_items WHERE plan_id = ? ORDER BY date, subject", (plan_id,)
    )
    rows = await cursor.fetchall()
    return [dict(r) for r in rows]


async def get_plan_item_for_date(date_str: str, subject: str):
    """Get the plan item for a specific date and subject from any active plan."""
    db = await get_db()
    cursor = await db.execute(
        """SELECT pi.* FROM plan_items pi
           JOIN weekly_plans wp ON pi.plan_id = wp.id
           WHERE pi.date = ? AND pi.subject = ? AND wp.status = 'active'
           ORDER BY wp.created_at DESC LIMIT 1""",
        (date_str, subject),
    )
    row = await cursor.fetchone()
    return dict(row) if row else None


async def update_plan_item(item_id: int, title: str = None, reference_text: str = None):
    db = await get_db()
    if title is not None:
        await db.execute("UPDATE plan_items SET title = ? WHERE id = ?", (title, item_id))
    if reference_text is not None:
        await db.execute("UPDATE plan_items SET reference_text = ? WHERE id = ?", (reference_text, item_id))
    await db.commit()


async def delete_plan_item(item_id: int):
    db = await get_db()
    await db.execute("DELETE FROM plan_items WHERE id = ?", (item_id,))
    await db.commit()


# --- Reference Videos ---

async def save_reference_video(plan_item_id: int, filename: str):
    db = await get_db()
    await db.execute(
        "INSERT INTO reference_videos (plan_item_id, filename) VALUES (?, ?)",
        (plan_item_id, filename),
    )
    await db.commit()
    cursor = await db.execute("SELECT last_insert_rowid()")
    row = await cursor.fetchone()
    return row[0]


async def update_video_processing(video_id: int, audio_filename: str,
                                   transcript: str, language: str, status: str):
    db = await get_db()
    await db.execute(
        """UPDATE reference_videos
           SET audio_filename = ?, transcript = ?, language = ?, processing_status = ?
           WHERE id = ?""",
        (audio_filename, transcript, language, status, video_id),
    )
    await db.commit()


async def get_reference_video(video_id: int):
    db = await get_db()
    cursor = await db.execute("SELECT * FROM reference_videos WHERE id = ?", (video_id,))
    row = await cursor.fetchone()
    return dict(row) if row else None


# --- Goals ---

async def get_goals():
    db = await get_db()
    cursor = await db.execute("SELECT * FROM goals ORDER BY achieved, created_at DESC")
    rows = await cursor.fetchall()
    return [dict(r) for r in rows]


async def get_current_goal():
    """Get the active goal with the lowest stars_required (the next target)."""
    db = await get_db()
    total = await get_total_stars()
    cursor = await db.execute(
        "SELECT * FROM goals WHERE achieved = 0 ORDER BY stars_required ASC LIMIT 1"
    )
    row = await cursor.fetchone()
    if row:
        return {"goal": dict(row), "total_stars": total}
    return {"goal": None, "total_stars": total}


async def create_goal(name: str, stars_required: int, reward: str = ""):
    db = await get_db()
    total_stars = await get_total_stars()
    await db.execute(
        "INSERT INTO goals (name, reward, stars_required, stars_accumulated) VALUES (?, ?, ?, ?)",
        (name, reward, stars_required, total_stars),
    )
    await db.commit()
    cursor = await db.execute("SELECT last_insert_rowid()")
    row = await cursor.fetchone()
    return row[0]


async def update_goal(goal_id: int, name: str = None, reward: str = None,
                      stars_required: int = None, achieved: bool = None):
    db = await get_db()
    if name is not None:
        await db.execute("UPDATE goals SET name = ? WHERE id = ?", (name, goal_id))
    if reward is not None:
        await db.execute("UPDATE goals SET reward = ? WHERE id = ?", (reward, goal_id))
    if stars_required is not None:
        await db.execute("UPDATE goals SET stars_required = ? WHERE id = ?", (stars_required, goal_id))
    if achieved is not None:
        await db.execute(
            "UPDATE goals SET achieved = ?, achieved_at = ? WHERE id = ?",
            (1 if achieved else 0, datetime.now().isoformat() if achieved else None, goal_id),
        )
    await db.commit()


async def delete_goal(goal_id: int):
    db = await get_db()
    await db.execute("DELETE FROM goals WHERE id = ?", (goal_id,))
    await db.commit()


# --- Skip Overrides ---

async def set_skip_override(date_str: str, skip_subject: str = None):
    db = await get_db()
    if skip_subject:
        await db.execute(
            """INSERT INTO skip_overrides (date, skip_subject)
               VALUES (?, ?)
               ON CONFLICT(date) DO UPDATE SET skip_subject = excluded.skip_subject""",
            (date_str, skip_subject),
        )
    else:
        await db.execute("DELETE FROM skip_overrides WHERE date = ?", (date_str,))
    await db.commit()
    await db.execute("DELETE FROM daily_tasks WHERE date = ? AND completed = 0", (date_str,))
    await db.commit()
    await ensure_tasks_for_date(date_str)


# --- Statistics ---

async def get_stats(start_date: str, end_date: str):
    db = await get_db()

    cursor = await db.execute(
        """SELECT COUNT(*) as total,
                  SUM(CASE WHEN completed = 1 THEN 1 ELSE 0 END) as completed,
                  SUM(CASE WHEN skipped = 1 THEN 1 ELSE 0 END) as skipped
           FROM daily_tasks WHERE date BETWEEN ? AND ?""",
        (start_date, end_date),
    )
    task_stats = dict(await cursor.fetchone())

    cursor = await db.execute(
        """SELECT task_type, SUM(duration_seconds) as total_seconds, COUNT(*) as count
           FROM recordings WHERE date BETWEEN ? AND ?
           GROUP BY task_type""",
        (start_date, end_date),
    )
    recording_stats = [dict(r) for r in await cursor.fetchall()]

    cursor = await db.execute("SELECT date FROM diaries ORDER BY date DESC")
    diary_dates = [r[0] for r in await cursor.fetchall()]
    streak = 0
    if diary_dates:
        check_date = date.today()
        for d in diary_dates:
            if d == check_date.isoformat():
                streak += 1
                check_date -= timedelta(days=1)
            elif d == (check_date - timedelta(days=1)).isoformat():
                check_date = date.fromisoformat(d)
                streak += 1
                check_date -= timedelta(days=1)
            else:
                break

    total_stars = await get_total_stars()

    return {
        "task_stats": task_stats,
        "recording_stats": recording_stats,
        "diary_streak": streak,
        "total_stars": total_stars,
    }
