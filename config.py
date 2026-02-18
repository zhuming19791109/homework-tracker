"""Task rules configuration for each day of the week."""

import os
from pathlib import Path

BASE_DIR = Path(__file__).parent
DATA_DIR = BASE_DIR / "data"
DB_PATH = DATA_DIR / "homework.db"
RECORDINGS_DIR = DATA_DIR / "recordings"
VIDEOS_DIR = DATA_DIR / "videos"

# Ensure directories exist
DATA_DIR.mkdir(exist_ok=True)
RECORDINGS_DIR.mkdir(exist_ok=True)
VIDEOS_DIR.mkdir(exist_ok=True)

# Whisper model config
WHISPER_MODEL_SIZE = "medium"
WHISPER_DEVICE = "cpu"  # faster-whisper on Apple Silicon uses CPU with acceleration
WHISPER_COMPUTE_TYPE = "int8"

# Server config
HOST = "0.0.0.0"
PORT = 8080

# Admin password (change this)
ADMIN_PASSWORD = "parent123"

# Task types
TASK_HOMEWORK = "homework"          # 学校作业
TASK_CHINESE_READ = "chinese_read"  # 中文朗读
TASK_JAPANESE_READ = "japanese_read" # 日语朗读(抖音小新)
TASK_ENGLISH_READ = "english_read"  # 英语朗读(Little Fox+抖音)
TASK_DIARY = "diary"                # 日语日记
TASK_CRAM = "cram"                  # 补习班以及作业

# Day types: 0=Mon, 1=Tue, 2=Wed, 3=Thu, 4=Fri, 5=Sat, 6=Sun
# 周三=2(私塾), 周六=5(私塾+周末)

TASK_RULES = {
    # Monday, Tuesday, Thursday, Friday (0,1,3,4)
    "weekday": {
        TASK_HOMEWORK: {"enabled": True, "type": "checkbox", "label": "学校作业"},
        TASK_CHINESE_READ: {"enabled": True, "type": "recording", "label": "中文朗读", "duration_minutes": 20},
        TASK_JAPANESE_READ: {"enabled": True, "type": "recording", "label": "日语朗读(小新)", "duration_minutes": 30},
        TASK_ENGLISH_READ: {"enabled": True, "type": "recording", "label": "英语朗读", "duration_minutes": 20},
        TASK_DIARY: {"enabled": True, "type": "diary", "label": "日语日记", "new_count": 1, "review_count": 0},
    },
    # Wednesday (2) - 私塾日
    "wednesday": {
        TASK_HOMEWORK: {"enabled": True, "type": "checkbox", "label": "学校作业"},
        TASK_CRAM: {"enabled": True, "type": "checkbox", "label": "补习班以及作业", "max_stars": 2},
        TASK_CHINESE_READ: {"enabled": True, "type": "recording", "label": "中文朗读", "duration_minutes": 20, "skippable": True},
        TASK_JAPANESE_READ: {"enabled": True, "type": "recording", "label": "日语朗读(小新)", "duration_minutes": 30, "skippable": True},
        TASK_ENGLISH_READ: {"enabled": True, "type": "recording", "label": "英语朗读", "duration_minutes": 20, "skippable": True},
        TASK_DIARY: {"enabled": True, "type": "diary", "label": "日语日记", "new_count": 1, "review_count": 0},
    },
    # Saturday (5) - 私塾+周末
    "saturday": {
        TASK_HOMEWORK: {"enabled": False, "type": "checkbox", "label": "学校作业"},
        TASK_CRAM: {"enabled": True, "type": "checkbox", "label": "补习班以及作业", "max_stars": 2},
        TASK_CHINESE_READ: {"enabled": True, "type": "recording", "label": "中文朗读", "duration_minutes": 20},
        TASK_JAPANESE_READ: {"enabled": True, "type": "recording", "label": "日语朗读(小新)", "duration_minutes": 60},
        TASK_ENGLISH_READ: {"enabled": True, "type": "recording", "label": "英语朗读", "duration_minutes": 20},
        TASK_DIARY: {"enabled": True, "type": "diary", "label": "日语日记", "new_count": 1, "review_count": 2},
    },
    # Sunday (6)
    "sunday": {
        TASK_HOMEWORK: {"enabled": False, "type": "checkbox", "label": "学校作业"},
        TASK_CHINESE_READ: {"enabled": True, "type": "recording", "label": "中文朗读", "duration_minutes": 20},
        TASK_JAPANESE_READ: {"enabled": True, "type": "recording", "label": "日语朗读(小新)", "duration_minutes": 60},
        TASK_ENGLISH_READ: {"enabled": True, "type": "recording", "label": "英语朗读", "duration_minutes": 20},
        TASK_DIARY: {"enabled": True, "type": "diary", "label": "日语日记", "new_count": 1, "review_count": 2},
    },
}

DAY_TYPE_MAP = {
    0: "weekday",   # Monday
    1: "weekday",   # Tuesday
    2: "wednesday",  # Wednesday
    3: "weekday",   # Thursday
    4: "weekday",   # Friday
    5: "saturday",  # Saturday
    6: "sunday",    # Sunday
}


def get_task_rules_for_date(date_obj):
    """Get the task rules for a given date."""
    weekday = date_obj.weekday()
    day_type = DAY_TYPE_MAP[weekday]
    return TASK_RULES[day_type], day_type
