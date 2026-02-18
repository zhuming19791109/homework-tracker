"""Pydantic models for request/response validation."""

from pydantic import BaseModel
from typing import Optional
from datetime import date


class TaskUpdate(BaseModel):
    completed: bool
    skipped: bool = False


class DiaryCreate(BaseModel):
    date: date
    content: str


class DiaryReviewUpdate(BaseModel):
    recited: bool


class GoalCreate(BaseModel):
    name: str
    reward: str = ""
    stars_required: int


class GoalUpdate(BaseModel):
    name: Optional[str] = None
    reward: Optional[str] = None
    stars_required: Optional[int] = None
    achieved: Optional[bool] = None


class WeeklyPlanCreate(BaseModel):
    start_date: date
    end_date: date
    name: str = ""


class PlanItemCreate(BaseModel):
    plan_id: int
    date: date
    subject: str  # chinese_read, japanese_read, english_read
    title: str
    reference_text: Optional[str] = None
    video_filename: Optional[str] = None


class PlanItemUpdate(BaseModel):
    title: Optional[str] = None
    reference_text: Optional[str] = None


class AdminAuth(BaseModel):
    password: str


class SkipConfigUpdate(BaseModel):
    """For updating which subject to skip on 私塾 days."""
    date: date
    skip_subject: Optional[str] = None  # chinese_read, english_read, or None
