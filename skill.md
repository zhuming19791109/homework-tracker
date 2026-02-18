# Homework Tracker 技术文档

## 项目概述

儿子每日作业管理系统，用于管理每日学习任务（学校作业、三语朗读、日语日记）、录音提交与语音转写、星星奖励系统、目标管理。

**技术栈：**
- 后端：Python 3.9 + FastAPI + aiosqlite (异步 SQLite)
- 前端：Vue 3 (CDN，无构建工具) 单页应用
- 语音识别：faster-whisper (medium 模型)
- 音频处理：Web Audio API + MediaRecorder
- 视频处理：FFmpeg (提取音频)

---

## 目录结构

```
homework-tracker/
├── app.py                  # FastAPI 主应用 (API 路由)
├── database.py             # 数据库操作 (异步)
├── config.py               # 配置 & 任务规则
├── models.py               # Pydantic 请求/响应模型
├── whisper_service.py      # 语音识别服务
├── requirements.txt        # Python 依赖
├── data/
│   ├── homework.db         # SQLite 数据库
│   ├── recordings/         # 录音文件 (webm/m4a/ogg)
│   └── videos/             # 视频素材
└── static/
    ├── index.html           # 单页应用入口
    ├── css/style.css        # 样式
    └── js/
        ├── api.js           # API 客户端
        ├── app.js           # Vue 3 主应用
        └── recorder.js      # 浏览器录音工具
```

---

## 启动方式

```bash
cd homework-tracker
python3 -m uvicorn app:app --host 0.0.0.0 --port 8080
```

管理密码：`parent123`（定义在 `config.py`）

---

## 数据库表结构

共 9 张表，使用 WAL 模式，启用外键约束。

### daily_tasks — 每日任务

| 字段 | 类型 | 说明 |
|------|------|------|
| id | INTEGER PK | 自增 |
| date | TEXT | 日期 YYYY-MM-DD |
| task_type | TEXT | 任务类型 (homework/chinese_read/japanese_read/english_read/diary/cram) |
| label | TEXT | 显示名称 |
| task_mode | TEXT | 模式：checkbox / recording / diary |
| duration_minutes | INTEGER | 录音要求时长 |
| skippable | INTEGER | 是否可跳过 |
| skipped | INTEGER | 已跳过 |
| completed | INTEGER | 已完成 |
| quality_stars | INTEGER | 质量星星 (0/1/2) |
| day_type | TEXT | 日类型 (weekday/wednesday/saturday/sunday) |
| UNIQUE(date, task_type) | | 每天每种任务只生成一次 |

### recordings — 录音记录

| 字段 | 类型 | 说明 |
|------|------|------|
| id | INTEGER PK | 自增 |
| task_id | INTEGER FK | 关联 daily_tasks |
| date | TEXT | 日期 |
| task_type | TEXT | 任务类型 |
| filename | TEXT | 文件名 |
| duration_seconds | REAL | 录音时长 |
| transcript | TEXT | 转写文本 |
| language | TEXT | 语言 (zh/ja/en) |
| similarity | REAL | 与参考文本相似度 (0-100%) |

### diaries — 日语日记

| 字段 | 类型 | 说明 |
|------|------|------|
| id | INTEGER PK | 自增 |
| date | TEXT UNIQUE | 日期 |
| content | TEXT | 日记内容 |

### diary_reviews — 日记复习记录

| 字段 | 类型 | 说明 |
|------|------|------|
| diary_id | INTEGER FK | 关联 diaries |
| review_date | TEXT | 复习日期 |
| recited | INTEGER | 是否已背诵 |
| UNIQUE(diary_id, review_date) | | |

### weekly_plans — 周计划

| 字段 | 类型 | 说明 |
|------|------|------|
| id | INTEGER PK | 自增 |
| name | TEXT | 计划名称 |
| start_date | TEXT | 开始日期 |
| end_date | TEXT | 结束日期 |
| status | TEXT | 状态 (active) |

### plan_items — 计划项目

| 字段 | 类型 | 说明 |
|------|------|------|
| id | INTEGER PK | 自增 |
| plan_id | INTEGER FK | 关联 weekly_plans (CASCADE) |
| date | TEXT | 日期 |
| subject | TEXT | 科目 (chinese_read/japanese_read/english_read) |
| title | TEXT | 标题/内容 |
| reference_text | TEXT | 参考原文 |
| video_id | INTEGER | 关联 reference_videos |

### reference_videos — 参考视频

| 字段 | 类型 | 说明 |
|------|------|------|
| id | INTEGER PK | 自增 |
| plan_item_id | INTEGER FK | 关联 plan_items |
| filename | TEXT | 视频文件名 |
| audio_filename | TEXT | 提取的音频文件名 |
| transcript | TEXT | 视频转写文本 |
| processing_status | TEXT | pending / completed / failed |

### daily_stars — 每日星星汇总

| 字段 | 类型 | 说明 |
|------|------|------|
| date | TEXT UNIQUE | 日期 |
| stars | INTEGER | 当日获得星星 |
| max_stars | INTEGER | 当日最大可能星星 |
| total_tasks | INTEGER | 总任务数 |
| completed_tasks | INTEGER | 完成任务数 |

### goals — 目标

| 字段 | 类型 | 说明 |
|------|------|------|
| id | INTEGER PK | 自增 |
| name | TEXT | 目标名称 |
| reward | TEXT | 奖励内容 |
| stars_required | INTEGER | 所需星星数 |
| stars_accumulated | INTEGER | 创建时已有星星数 |
| achieved | INTEGER | 是否达成 |

### skip_overrides — 跳过覆盖

| 字段 | 类型 | 说明 |
|------|------|------|
| date | TEXT UNIQUE | 日期 |
| skip_subject | TEXT | 要跳过的 task_type |

---

## 任务规则系统

### 任务类型 (6种)

| 类型 | task_type | task_mode | 最大星星 | 说明 |
|------|-----------|-----------|---------|------|
| 学校作业 | homework | checkbox | 1★ | 勾选完成 |
| 补习班以及作业 | cram | checkbox | 2★ | 勾选完成，仅周三/周六 |
| 中文朗读 | chinese_read | recording | 2★ | 需录音 |
| 日语朗读 | japanese_read | recording | 2★ | 需录音 |
| 英语朗读 | english_read | recording | 2★ | 需录音 |
| 日语日记 | diary | diary | 2★ | 需写日记 |

### 每日任务安排

| 日 | 类型 | 任务 | 特殊说明 |
|----|------|------|---------|
| 周一/二/四/五 | weekday | 学校作业 + 中文朗读(20分) + 日语朗读(30分) + 英语朗读(20分) + 日记(写1) | 标准日 |
| 周三 | wednesday | 学校作业 + **补习班(2★)** + 中文朗读(20分,可跳) + 日语朗读(30分,可跳) + 英语朗读(20分,可跳) + 日记(写1) | 私塾日，朗读可跳过 |
| 周六 | saturday | **补习班(2★)** + 中文朗读(20分) + 日语朗读(60分) + 英语朗读(20分) + 日记(写1+复习2) | 私塾+周末，朗读加时 |
| 周日 | sunday | 中文朗读(20分) + 日语朗读(60分) + 英语朗读(20分) + 日记(写1+复习2) | 周末巩固 |

### 星星评定规则

| 任务模式 | 1★ 条件 | 2★ 条件 |
|---------|---------|---------|
| checkbox (homework) | 完成 | — (最大1★) |
| checkbox (cram) | — | 完成即得2★ |
| recording | 完成录音 | 与参考文本相似度 ≥ 60% |
| diary | 完成写日记 | 内容 ≥ 50字 |

---

## API 接口 (35个)

### 认证
| 方法 | 路径 | 说明 |
|------|------|------|
| POST | `/api/auth` | 管理员登录验证 |

### 任务
| 方法 | 路径 | 说明 |
|------|------|------|
| GET | `/api/tasks/{date_str}` | 获取某日任务列表 + 星星统计 |
| PUT | `/api/tasks/{task_id}` | 更新任务完成状态 |
| POST | `/api/tasks/{task_id}/skip` | 跳过任务 |

### 录音
| 方法 | 路径 | 说明 |
|------|------|------|
| POST | `/api/recordings/upload` | 上传录音 (FormData) |
| POST | `/api/recordings/{id}/transcribe?language=` | 转写录音 |
| GET | `/api/recordings/{task_id}` | 获取任务的录音列表 |

### 日记
| 方法 | 路径 | 说明 |
|------|------|------|
| POST | `/api/diaries` | 保存日记 |
| GET | `/api/diaries/{date_str}` | 获取某日日记 |
| GET | `/api/diaries?limit=&offset=` | 分页查询日记 |
| GET | `/api/diaries/review/{date_str}` | 获取需复习的历史日记 |
| POST | `/api/diaries/review` | 保存复习状态 |

### 周计划
| 方法 | 路径 | 说明 |
|------|------|------|
| GET | `/api/plans` | 列出所有计划 |
| POST | `/api/plans` | 创建计划 |
| GET | `/api/plans/{plan_id}` | 获取计划详情+项目列表 |
| DELETE | `/api/plans/{plan_id}` | 删除计划 |
| POST | `/api/plans/{plan_id}/items` | 添加计划项目 |
| PUT | `/api/plans/items/{item_id}` | 更新计划项目 |
| DELETE | `/api/plans/items/{item_id}` | 删除计划项目 |

### 视频
| 方法 | 路径 | 说明 |
|------|------|------|
| POST | `/api/videos/upload` | 上传视频 (FormData) |
| GET | `/api/videos/{video_id}` | 查询视频处理状态 |

### 星星 & 目标
| 方法 | 路径 | 说明 |
|------|------|------|
| GET | `/api/stars/{date_str}` | 获取某日星星 |
| GET | `/api/stars/range/{start}/{end}` | 获取日期范围的星星 |
| GET | `/api/goals` | 列出所有目标 |
| GET | `/api/goals/current` | 获取当前活跃目标 |
| POST | `/api/goals` | 创建目标 |
| PUT | `/api/goals/{goal_id}` | 更新目标 |
| DELETE | `/api/goals/{goal_id}` | 删除目标 |

### 管理
| 方法 | 路径 | 说明 |
|------|------|------|
| POST | `/api/skip-override` | 设置跳过覆盖 |
| GET | `/api/stats?start_date=&end_date=` | 获取统计数据 |
| POST | `/api/compare` | 文本相似度比较 |

---

## 前端架构

### 页面结构 (SPA, 4个视图)

**1. 首页 (home) — 日历**
- 月份日历网格，每格显示日期 + 星星数
- 全部完成 → 绿色背景，部分完成 → 淡黄色
- 点击日期进入任务页

**2. 任务页 (tasks) — 每日任务列表**
- 星星统计栏
- 未完成任务区（勾选/录音/跳过按钮）
- 已完成任务区（半透明，删除线）
- 内联日记编辑器（diary 类型任务）
- 周末日记复习区

**3. 录音页 (recording) — 录音 & 转写**
- 环形进度条 + 计时器
- 录音按钮（红色脉冲动画）
- 转写结果展示
- 相似度分析（匹配率、遗漏词汇）
- 历史录音列表（带播放器）

**4. 管理页 (admin) — 需密码登录**
- Tab 1：目标管理（创建/删除目标，查看进度）
- Tab 2：周计划管理（创建计划，添加每日项目，上传视频）
- Tab 3：统计（完成率、录音时长、日记连续天数、总星星）

**持久底栏：目标进度条**
- 固定在页面底部
- 显示当前目标名称、奖励、进度条、星星数

### JavaScript 模块

**api.js** — API 封装
- `API.request(method, url, data, isForm)` 通用请求方法
- 自动处理 JSON / FormData
- 错误处理返回 `detail` 字段

**app.js** — Vue 3 Composition API
- 状态管理：`ref()` / `reactive()` / `computed()`
- 月历星星数据：`monthStars` (通过 `getStarsRange` 加载)
- 录音流程：开始 → 停止 → 上传 → 转写 → 对比
- 视频上传：创建计划项时自动上传 + 轮询处理状态

**recorder.js** — 浏览器录音
- Safari 兼容：自动检测 MIME 类型 (webm → mp4 → 默认)
- 安全上下文检测：非 HTTPS 提示用户
- 麦克风检测：Mac Mini 无内置麦克风时提示连接外设
- 计时器：500ms 间隔更新

---

## 语音识别服务 (whisper_service.py)

- 模型：faster-whisper medium, CPU, int8 量化
- 支持语言：中文(zh)、日语(ja)、英语(en)
- `transcribe_audio(path, lang)` — 异步转写音频
- `extract_audio_from_video(video, audio)` — FFmpeg 提取音频 (PCM 16bit, 16kHz, mono)
- `compute_similarity(text1, text2)` — 词级相似度比较 (SequenceMatcher)
  - 返回：similarity%, matched_count, missed[], extra[]

---

## 部署说明

### 依赖安装
```bash
pip3 install -r requirements.txt
```

### 必要系统工具
- Python 3.9+
- FFmpeg（视频转音频功能需要）

### 远程访问 (Tailscale)
- 录音功能要求安全上下文 (HTTPS 或 localhost)
- 通过 Tailscale Serve 提供 HTTPS：
  ```bash
  tailscale serve --bg 8080
  ```
- 访问地址：`https://<机器名>.<tailnet>.ts.net`

### 数据目录
- 数据库：`data/homework.db`
- 录音文件：`data/recordings/`
- 视频文件：`data/videos/`
