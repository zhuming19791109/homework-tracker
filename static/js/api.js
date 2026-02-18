/**
 * API client for homework tracker.
 */
const API = {
    async request(method, url, data = null, isForm = false) {
        const opts = { method, headers: {} };
        if (data) {
            if (isForm) {
                opts.body = data; // FormData
            } else {
                opts.headers['Content-Type'] = 'application/json';
                opts.body = JSON.stringify(data);
            }
        }
        const res = await fetch(url, opts);
        if (!res.ok) {
            const err = await res.json().catch(() => ({ detail: res.statusText }));
            throw new Error(err.detail || '请求失败');
        }
        return res.json();
    },

    // Auth
    auth(password) {
        return this.request('POST', '/api/auth', { password });
    },

    // Tasks
    getTasks(dateStr) {
        return this.request('GET', `/api/tasks/${dateStr}`);
    },
    updateTask(taskId, completed, skipped = false) {
        return this.request('PUT', `/api/tasks/${taskId}`, { completed, skipped });
    },
    skipTask(taskId) {
        return this.request('POST', `/api/tasks/${taskId}/skip`);
    },

    // Recordings
    uploadRecording(formData) {
        return this.request('POST', '/api/recordings/upload', formData, true);
    },
    transcribeRecording(recordingId, language = '') {
        return this.request('POST', `/api/recordings/${recordingId}/transcribe?language=${language}`);
    },
    getRecordings(taskId) {
        return this.request('GET', `/api/recordings/${taskId}`);
    },

    // Diaries
    saveDiary(dateStr, content) {
        return this.request('POST', '/api/diaries', { date: dateStr, content });
    },
    getDiary(dateStr) {
        return this.request('GET', `/api/diaries/${dateStr}`);
    },
    listDiaries(limit = 100, offset = 0) {
        return this.request('GET', `/api/diaries?limit=${limit}&offset=${offset}`);
    },
    getReviewDiaries(dateStr) {
        return this.request('GET', `/api/diaries/review/${dateStr}`);
    },
    saveReview(diaryId, reviewDate, recited) {
        const form = new FormData();
        form.append('diary_id', diaryId);
        form.append('review_date', reviewDate);
        form.append('recited', recited);
        return this.request('POST', '/api/diaries/review', form, true);
    },

    // Plans
    listPlans() {
        return this.request('GET', '/api/plans');
    },
    createPlan(name, startDate, endDate) {
        return this.request('POST', '/api/plans', { name, start_date: startDate, end_date: endDate });
    },
    getPlan(planId) {
        return this.request('GET', `/api/plans/${planId}`);
    },
    deletePlan(planId) {
        return this.request('DELETE', `/api/plans/${planId}`);
    },
    createPlanItem(planId, dateStr, subject, title, referenceText = '', videoFilename = '') {
        return this.request('POST', `/api/plans/${planId}/items`, {
            plan_id: planId, date: dateStr, subject, title,
            reference_text: referenceText, video_filename: videoFilename,
        });
    },
    updatePlanItem(itemId, title, referenceText) {
        return this.request('PUT', `/api/plans/items/${itemId}`, { title, reference_text: referenceText });
    },
    deletePlanItem(itemId) {
        return this.request('DELETE', `/api/plans/items/${itemId}`);
    },

    // Videos
    uploadVideo(formData) {
        return this.request('POST', '/api/videos/upload', formData, true);
    },
    getVideoStatus(videoId) {
        return this.request('GET', `/api/videos/${videoId}`);
    },

    // Stars & Goals
    getStars(dateStr) {
        return this.request('GET', `/api/stars/${dateStr}`);
    },
    getStarsRange(startDate, endDate) {
        return this.request('GET', `/api/stars/range/${startDate}/${endDate}`);
    },
    listGoals() {
        return this.request('GET', '/api/goals');
    },
    getCurrentGoal() {
        return this.request('GET', '/api/goals/current');
    },
    createGoal(name, starsRequired, reward = '') {
        return this.request('POST', '/api/goals', { name, stars_required: starsRequired, reward });
    },
    updateGoal(goalId, data) {
        return this.request('PUT', `/api/goals/${goalId}`, data);
    },
    deleteGoal(goalId) {
        return this.request('DELETE', `/api/goals/${goalId}`);
    },

    // Skip override
    setSkipOverride(dateStr, skipSubject) {
        return this.request('POST', '/api/skip-override', { date: dateStr, skip_subject: skipSubject });
    },

    // Stats
    getStats(startDate = '', endDate = '') {
        return this.request('GET', `/api/stats?start_date=${startDate}&end_date=${endDate}`);
    },

    // Compare
    compareTexts(recordingText, referenceText) {
        const form = new FormData();
        form.append('recording_text', recordingText);
        form.append('reference_text', referenceText);
        return this.request('POST', '/api/compare', form, true);
    },
};
