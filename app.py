"""FastAPI main application for homework tracker."""

import os
import uuid
import asyncio
from datetime import date, datetime, timedelta
from pathlib import Path

from fastapi import FastAPI, UploadFile, File, Form, HTTPException, Query
from fastapi.staticfiles import StaticFiles
from fastapi.responses import FileResponse, JSONResponse

import database as db
from models import (
    TaskUpdate, DiaryCreate, DiaryReviewUpdate,
    GoalCreate, GoalUpdate, WeeklyPlanCreate, PlanItemCreate, PlanItemUpdate,
    AdminAuth, SkipConfigUpdate,
)
from whisper_service import transcribe_audio, extract_audio_from_video, compute_similarity
from config import (
    HOST, PORT, ADMIN_PASSWORD,
    RECORDINGS_DIR, VIDEOS_DIR, DATA_DIR,
)

app = FastAPI(title="Homework Tracker")


@app.on_event("startup")
async def startup():
    await db.init_db()


# --- Static files ---
app.mount("/static", StaticFiles(directory="static"), name="static")
app.mount("/data/recordings", StaticFiles(directory=str(RECORDINGS_DIR)), name="recordings")
app.mount("/data/videos", StaticFiles(directory=str(VIDEOS_DIR)), name="videos")


@app.get("/")
async def index():
    return FileResponse("static/index.html")


# --- Auth ---
@app.post("/api/auth")
async def authenticate(auth: AdminAuth):
    if auth.password == ADMIN_PASSWORD:
        return {"success": True}
    raise HTTPException(status_code=403, detail="密码错误")


# --- Tasks ---
@app.get("/api/tasks/{date_str}")
async def get_tasks(date_str: str):
    tasks = await db.get_tasks_for_date(date_str)
    # Attach plan items and recordings
    for task in tasks:
        task["recordings"] = await db.get_recordings_for_task(task["id"])
        plan_item = await db.get_plan_item_for_date(date_str, task["task_type"])
        task["plan_item"] = plan_item
    stars = await db.get_stars_for_date(date_str)
    return {"tasks": tasks, "stars": stars}


@app.put("/api/tasks/{task_id}")
async def update_task(task_id: int, update: TaskUpdate):
    await db.update_task(task_id, update.completed, update.skipped)
    return {"success": True}


@app.post("/api/tasks/{task_id}/skip")
async def skip_task(task_id: int):
    await db.update_task(task_id, completed=False, skipped=True)
    return {"success": True}


# --- Recordings ---
@app.post("/api/recordings/upload")
async def upload_recording(
    file: UploadFile = File(...),
    task_id: int = Form(...),
    date_str: str = Form(...),
    task_type: str = Form(...),
    duration_seconds: float = Form(0),
    language: str = Form(""),
):
    # Save file
    ext = Path(file.filename).suffix or ".webm"
    filename = f"{date_str}_{task_type}_{uuid.uuid4().hex[:8]}{ext}"
    filepath = RECORDINGS_DIR / filename

    content = await file.read()
    with open(filepath, "wb") as f:
        f.write(content)

    # Save to database
    rec_id = await db.save_recording(
        task_id, date_str, task_type, filename, duration_seconds
    )

    # Mark task as completed
    await db.update_task(task_id, completed=True)

    return {
        "id": rec_id,
        "filename": filename,
        "message": "录音已保存",
    }


@app.post("/api/recordings/{recording_id}/transcribe")
async def transcribe_recording(recording_id: int, language: str = Query(default="")):
    """Transcribe a saved recording using Whisper."""
    d = await db.get_db()
    cursor = await d.execute("SELECT * FROM recordings WHERE id = ?", (recording_id,))
    rec = await cursor.fetchone()
    if not rec:
        raise HTTPException(404, "录音不存在")

    filepath = str(RECORDINGS_DIR / rec[4])  # filename column
    if not os.path.exists(filepath):
        raise HTTPException(404, "录音文件不存在")

    try:
        result = await transcribe_audio(filepath, language or None)

        # Check for reference text comparison and compute similarity
        d2 = await db.get_db()
        cursor2 = await d2.execute("SELECT date, task_type FROM recordings WHERE id = ?", (recording_id,))
        rec_info = await cursor2.fetchone()
        comparison = None
        similarity_score = 0.0
        if rec_info:
            plan_item = await db.get_plan_item_for_date(rec_info[0], rec_info[1])
            if plan_item and plan_item["reference_text"]:
                comparison = compute_similarity(result["text"], plan_item["reference_text"])
                similarity_score = comparison["similarity"]

        # Save transcript with similarity (this also re-evaluates task quality)
        await db.update_recording_transcript(
            recording_id, result["text"], result["language"], similarity_score
        )

        return {
            "text": result["text"],
            "language": result["language"],
            "segments": result["segments"],
            "comparison": comparison,
        }
    except Exception as e:
        raise HTTPException(500, f"转写失败: {str(e)}")


@app.get("/api/recordings/{task_id}")
async def get_recordings(task_id: int):
    recordings = await db.get_recordings_for_task(task_id)
    return {"recordings": recordings}


# --- Diaries ---
@app.post("/api/diaries")
async def save_diary(diary: DiaryCreate):
    await db.save_diary(diary.date.isoformat(), diary.content)
    return {"success": True}


@app.get("/api/diaries/{date_str}")
async def get_diary(date_str: str):
    diary = await db.get_diary(date_str)
    return {"diary": diary}


@app.get("/api/diaries")
async def list_diaries(limit: int = 100, offset: int = 0):
    diaries = await db.get_all_diaries(limit, offset)
    return {"diaries": diaries}


@app.get("/api/diaries/review/{date_str}")
async def get_review_diaries(date_str: str):
    """Get random diaries for review on weekends."""
    reviews = await db.get_random_diaries_for_review(date_str, 2)
    existing_reviews = await db.get_diary_reviews(date_str)
    return {"review_diaries": reviews, "existing_reviews": existing_reviews}


@app.post("/api/diaries/review")
async def save_review(diary_id: int = Form(...), review_date: str = Form(...), recited: bool = Form(False)):
    await db.save_diary_review(diary_id, review_date, recited)
    return {"success": True}


# --- Weekly Plans ---
@app.get("/api/plans")
async def list_plans():
    plans = await db.get_weekly_plans()
    return {"plans": plans}


@app.post("/api/plans")
async def create_plan(plan: WeeklyPlanCreate):
    plan_id = await db.create_weekly_plan(
        plan.name, plan.start_date.isoformat(), plan.end_date.isoformat()
    )
    return {"id": plan_id}


@app.get("/api/plans/{plan_id}")
async def get_plan(plan_id: int):
    plan = await db.get_weekly_plan(plan_id)
    if not plan:
        raise HTTPException(404, "计划不存在")
    items = await db.get_plan_items(plan_id)
    return {"plan": plan, "items": items}


@app.delete("/api/plans/{plan_id}")
async def delete_plan(plan_id: int):
    await db.delete_weekly_plan(plan_id)
    return {"success": True}


@app.post("/api/plans/{plan_id}/items")
async def create_plan_item(plan_id: int, item: PlanItemCreate):
    item_id = await db.create_plan_item(
        plan_id, item.date.isoformat(), item.subject, item.title,
        item.reference_text or "", item.video_filename or "",
    )
    return {"id": item_id}


@app.put("/api/plans/items/{item_id}")
async def update_plan_item_endpoint(item_id: int, update: PlanItemUpdate):
    await db.update_plan_item(item_id, update.title, update.reference_text)
    return {"success": True}


@app.delete("/api/plans/items/{item_id}")
async def delete_plan_item_endpoint(item_id: int):
    await db.delete_plan_item(item_id)
    return {"success": True}


# --- Video Upload & Processing ---
@app.post("/api/videos/upload")
async def upload_video(
    file: UploadFile = File(...),
    plan_item_id: int = Form(...),
    language: str = Form(""),
):
    ext = Path(file.filename).suffix or ".mp4"
    filename = f"ref_{plan_item_id}_{uuid.uuid4().hex[:8]}{ext}"
    filepath = VIDEOS_DIR / filename

    content = await file.read()
    with open(filepath, "wb") as f:
        f.write(content)

    video_id = await db.save_reference_video(plan_item_id, filename)

    # Process in background: extract audio + transcribe
    asyncio.create_task(_process_video(video_id, str(filepath), plan_item_id, language))

    return {
        "id": video_id,
        "filename": filename,
        "message": "视频已上传，正在后台处理转写...",
    }


async def _process_video(video_id: int, video_path: str, plan_item_id: int, language: str):
    """Background task: extract audio from video and transcribe."""
    try:
        audio_path = video_path.rsplit(".", 1)[0] + ".wav"
        success = await extract_audio_from_video(video_path, audio_path)
        if not success:
            await db.update_video_processing(video_id, "", "", "", "failed")
            return

        result = await transcribe_audio(audio_path, language or None)
        await db.update_video_processing(
            video_id, os.path.basename(audio_path),
            result["text"], result["language"], "completed"
        )
        # Also update the plan item's reference text
        await db.update_plan_item(plan_item_id, reference_text=result["text"])
    except Exception as e:
        print(f"Video processing error: {e}")
        await db.update_video_processing(video_id, "", "", "", "failed")


@app.get("/api/videos/{video_id}")
async def get_video_status(video_id: int):
    video = await db.get_reference_video(video_id)
    if not video:
        raise HTTPException(404, "视频不存在")
    return video


# --- Stars & Goals ---
@app.get("/api/stars/{date_str}")
async def get_stars(date_str: str):
    stars = await db.get_stars_for_date(date_str)
    return stars


@app.get("/api/stars/range/{start_date}/{end_date}")
async def get_stars_range(start_date: str, end_date: str):
    stars = await db.get_stars_range(start_date, end_date)
    total = await db.get_total_stars()
    return {"daily_stars": stars, "total_stars": total}


@app.get("/api/goals")
async def list_goals():
    goals = await db.get_goals()
    total = await db.get_total_stars()
    return {"goals": goals, "total_stars": total}


@app.get("/api/goals/current")
async def get_current_goal():
    return await db.get_current_goal()


@app.post("/api/goals")
async def create_goal(goal: GoalCreate):
    goal_id = await db.create_goal(goal.name, goal.stars_required, goal.reward)
    return {"id": goal_id}


@app.put("/api/goals/{goal_id}")
async def update_goal(goal_id: int, update: GoalUpdate):
    await db.update_goal(goal_id, update.name, update.reward, update.stars_required, update.achieved)
    return {"success": True}


@app.delete("/api/goals/{goal_id}")
async def delete_goal(goal_id: int):
    await db.delete_goal(goal_id)
    return {"success": True}


# --- Skip Overrides ---
@app.post("/api/skip-override")
async def set_skip(config: SkipConfigUpdate):
    await db.set_skip_override(config.date.isoformat(), config.skip_subject)
    return {"success": True}


# --- Statistics ---
@app.get("/api/stats")
async def get_stats(
    start_date: str = Query(default=""),
    end_date: str = Query(default=""),
):
    if not start_date:
        # Default to this month
        today = date.today()
        start_date = today.replace(day=1).isoformat()
        end_date = today.isoformat()
    stats = await db.get_stats(start_date, end_date)
    return stats


# --- Compare ---
@app.post("/api/compare")
async def compare_texts(
    recording_text: str = Form(...),
    reference_text: str = Form(...),
):
    result = compute_similarity(recording_text, reference_text)
    return result


if __name__ == "__main__":
    import uvicorn
    uvicorn.run("app:app", host=HOST, port=PORT, reload=True)
