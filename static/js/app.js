/**
 * Main Vue 3 application for Homework Tracker.
 * Pages: home (calendar) → tasks → recording → admin
 */
const { createApp, ref, computed, reactive, onMounted, watch } = Vue;

const app = createApp({
    setup() {
        // --- State ---
        const currentPage = ref('home');
        const today = new Date();
        const selectedDate = ref(formatDate(today));
        const calendarMonth = ref(today.getMonth());
        const calendarYear = ref(today.getFullYear());
        const tasks = ref([]);
        const stars = ref({ stars: 0, max_stars: 0, total_tasks: 0, completed_tasks: 0 });
        const loading = ref(false);

        // Recording state
        const recorder = new AudioRecorder();
        const isRecording = ref(false);
        const recordingSeconds = ref(0);
        const recordingTask = ref(null);
        const transcribing = ref(false);
        const transcriptResult = ref(null);
        const comparisonResult = ref(null);

        // Diary state
        const diaryContent = ref('');
        const reviewDiaries = ref([]);

        // Admin state
        const adminAuthed = ref(false);
        const adminPassword = ref('');
        const adminTab = ref('goals');
        const plans = ref([]);
        const currentPlan = ref(null);
        const planItems = ref([]);
        const newPlan = reactive({ name: '', start_date: '', end_date: '' });
        const newPlanItem = reactive({ date: '', subject: 'chinese_read', title: '', reference_text: '' });
        const newPlanItemVideoFile = ref(null);

        // Goals state
        const goals = ref([]);
        const totalStars = ref(0);
        const newGoal = reactive({ name: '', reward: '', stars_required: 10 });
        const currentGoal = ref(null);
        const goalTotalStars = ref(0);

        // Stats state
        const stats = ref(null);
        const statsRange = reactive({ start: '', end: '' });

        // Calendar stars
        const monthStars = ref({});

        // --- Helpers ---
        function formatDate(d) {
            const y = d.getFullYear();
            const m = String(d.getMonth() + 1).padStart(2, '0');
            const day = String(d.getDate()).padStart(2, '0');
            return `${y}-${m}-${day}`;
        }

        function getDayOfWeek(dateStr) {
            const d = new Date(dateStr + 'T00:00:00');
            return ['日', '月', '火', '水', '木', '金', '土'][d.getDay()];
        }

        const todayStr = formatDate(new Date());
        const selectedDayOfWeek = computed(() => getDayOfWeek(selectedDate.value));

        const calendarDays = computed(() => {
            const firstDay = new Date(calendarYear.value, calendarMonth.value, 1);
            const lastDay = new Date(calendarYear.value, calendarMonth.value + 1, 0);
            const startPad = firstDay.getDay();
            const days = [];
            for (let i = 0; i < startPad; i++) {
                const d = new Date(calendarYear.value, calendarMonth.value, -startPad + i + 1);
                days.push({ date: formatDate(d), day: d.getDate(), current: false });
            }
            for (let i = 1; i <= lastDay.getDate(); i++) {
                const d = new Date(calendarYear.value, calendarMonth.value, i);
                days.push({ date: formatDate(d), day: i, current: true });
            }
            const remainder = days.length % 7;
            if (remainder > 0) {
                for (let i = 1; i <= 7 - remainder; i++) {
                    const d = new Date(calendarYear.value, calendarMonth.value + 1, i);
                    days.push({ date: formatDate(d), day: d.getDate(), current: false });
                }
            }
            return days;
        });

        const calendarMonthLabel = computed(() => {
            return `${calendarYear.value}年${calendarMonth.value + 1}月`;
        });

        const incompleteTasks = computed(() => tasks.value.filter(t => !t.completed && !t.skipped));
        const completedTasks = computed(() => tasks.value.filter(t => t.completed || t.skipped));

        // --- Calendar stars ---
        async function loadMonthStars() {
            const firstDay = new Date(calendarYear.value, calendarMonth.value, 1);
            const lastDay = new Date(calendarYear.value, calendarMonth.value + 1, 0);
            try {
                const data = await API.getStarsRange(formatDate(firstDay), formatDate(lastDay));
                const map = {};
                for (const d of data.daily_stars) { map[d.date] = d; }
                monthStars.value = map;
            } catch (e) { console.error(e); }
        }

        watch([calendarMonth, calendarYear], () => { loadMonthStars(); });

        // --- Calendar ---
        function prevMonth() {
            if (calendarMonth.value === 0) { calendarMonth.value = 11; calendarYear.value--; }
            else { calendarMonth.value--; }
        }
        function nextMonth() {
            if (calendarMonth.value === 11) { calendarMonth.value = 0; calendarYear.value++; }
            else { calendarMonth.value++; }
        }
        function goToday() {
            const t = new Date();
            calendarMonth.value = t.getMonth();
            calendarYear.value = t.getFullYear();
            openDate(formatDate(t));
        }
        function openDate(dateStr) {
            selectedDate.value = dateStr;
            currentPage.value = 'tasks';
            loadTasks();
            loadDiary();
        }

        // --- Tasks ---
        async function loadTasks() {
            loading.value = true;
            try {
                const data = await API.getTasks(selectedDate.value);
                tasks.value = data.tasks;
                stars.value = data.stars;
            } catch (e) { console.error('Failed to load tasks:', e); }
            loading.value = false;
            loadCurrentGoal();
            loadMonthStars();
        }

        async function toggleTask(task) {
            const newState = !task.completed;
            await API.updateTask(task.id, newState, false);
            await loadTasks();
        }

        async function skipTask(task) {
            await API.skipTask(task.id);
            await loadTasks();
        }

        // --- Recording ---
        function openRecording(task) {
            recordingTask.value = task;
            transcriptResult.value = null;
            comparisonResult.value = null;
            currentPage.value = 'recording';
        }

        async function startRecording() {
            try {
                recorder.onTick = (sec) => { recordingSeconds.value = sec; };
                recorder.onError = (msg) => { alert(msg); isRecording.value = false; };
                await recorder.start();
                isRecording.value = true;
                recordingSeconds.value = 0;
            } catch (e) {
                alert('无法开始录音: ' + e.message);
                isRecording.value = false;
            }
        }

        async function stopRecording() {
            const result = await recorder.stop();
            isRecording.value = false;
            if (!result) return;

            const task = recordingTask.value;
            const form = new FormData();
            const ext = getExtFromMime(result.mimeType);
            form.append('file', result.blob, `recording${ext}`);
            form.append('task_id', task.id);
            form.append('date_str', selectedDate.value);
            form.append('task_type', task.task_type);
            form.append('duration_seconds', result.duration);

            try {
                const uploadRes = await API.uploadRecording(form);
                transcribing.value = true;
                const lang = task.task_type === 'chinese_read' ? 'zh'
                    : task.task_type === 'japanese_read' ? 'ja'
                    : task.task_type === 'english_read' ? 'en' : '';
                try {
                    const txResult = await API.transcribeRecording(uploadRes.id, lang);
                    transcriptResult.value = txResult;
                    if (txResult.comparison) comparisonResult.value = txResult.comparison;
                } catch (e) {
                    transcriptResult.value = { text: '(转写失败: ' + e.message + ')', segments: [] };
                }
                transcribing.value = false;
                loadCurrentGoal();
            } catch (e) {
                alert('上传失败: ' + e.message);
            }
        }

        function backFromRecording() {
            if (isRecording.value) return;
            recordingTask.value = null;
            currentPage.value = 'tasks';
            loadTasks();
        }

        const recordingTimeFormatted = computed(() => formatTime(recordingSeconds.value));
        const requiredMinutes = computed(() => recordingTask.value ? recordingTask.value.duration_minutes : 0);
        const requiredSeconds = computed(() => requiredMinutes.value * 60);
        const timeProgress = computed(() => {
            if (requiredSeconds.value === 0) return 100;
            return Math.min(100, Math.round((recordingSeconds.value / requiredSeconds.value) * 100));
        });

        // --- Diary (inline in task page) ---
        async function loadDiary() {
            try {
                const data = await API.getDiary(selectedDate.value);
                diaryContent.value = data.diary ? data.diary.content : '';
            } catch (e) { console.error(e); }
            try {
                const reviewData = await API.getReviewDiaries(selectedDate.value);
                reviewDiaries.value = (reviewData.review_diaries || []).map(d => ({ ...d, _recited: false }));
            } catch (e) { console.error(e); }
        }

        async function saveDiary() {
            if (!diaryContent.value.trim()) return;
            await API.saveDiary(selectedDate.value, diaryContent.value);
            alert('日记已保存！');
            await loadTasks();
        }

        async function markReviewRecited(diary, recited) {
            await API.saveReview(diary.id, selectedDate.value, recited);
            diary._recited = recited;
        }

        // --- Goal bar ---
        async function loadCurrentGoal() {
            try {
                const data = await API.getCurrentGoal();
                currentGoal.value = data.goal;
                goalTotalStars.value = data.total_stars;
            } catch (e) { console.error(e); }
        }

        // --- Admin ---
        function openAdmin() {
            currentPage.value = 'admin';
            if (adminAuthed.value) {
                loadPlans();
                loadGoals();
                loadStats();
            }
        }

        async function adminLogin() {
            try {
                await API.auth(adminPassword.value);
                adminAuthed.value = true;
                await loadPlans();
                await loadGoals();
                await loadStats();
            } catch (e) { alert('密码错误'); }
        }

        async function loadPlans() {
            const data = await API.listPlans();
            plans.value = data.plans;
        }

        async function createNewPlan() {
            if (!newPlan.start_date || !newPlan.end_date) return;
            const res = await API.createPlan(newPlan.name, newPlan.start_date, newPlan.end_date);
            newPlan.name = ''; newPlan.start_date = ''; newPlan.end_date = '';
            await loadPlans();
            await openPlan(res.id);
        }

        async function openPlan(planId) {
            const data = await API.getPlan(planId);
            currentPlan.value = data.plan;
            planItems.value = data.items;
        }

        async function deletePlan(planId) {
            if (!confirm('确定删除此计划？')) return;
            await API.deletePlan(planId);
            currentPlan.value = null; planItems.value = [];
            await loadPlans();
        }

        async function addPlanItem() {
            if (!currentPlan.value || !newPlanItem.date || !newPlanItem.title) return;
            const res = await API.createPlanItem(
                currentPlan.value.id, newPlanItem.date,
                newPlanItem.subject, newPlanItem.title, newPlanItem.reference_text,
            );
            // Auto-upload video if file was selected
            if (newPlanItemVideoFile.value) {
                const form = new FormData();
                form.append('file', newPlanItemVideoFile.value);
                form.append('plan_item_id', res.id);
                const lang = newPlanItem.subject === 'japanese_read' ? 'ja'
                    : newPlanItem.subject === 'english_read' ? 'en' : '';
                form.append('language', lang);
                try {
                    const vRes = await API.uploadVideo(form);
                    alert(vRes.message);
                    pollVideoStatus(vRes.id);
                } catch (e) { alert('视频上传失败: ' + e.message); }
            }
            newPlanItem.date = ''; newPlanItem.title = ''; newPlanItem.reference_text = '';
            newPlanItemVideoFile.value = null;
            await openPlan(currentPlan.value.id);
        }

        function onPlanItemFileChange(event) {
            newPlanItemVideoFile.value = event.target.files[0] || null;
        }

        function pollVideoStatus(videoId) {
            const check = async () => {
                const status = await API.getVideoStatus(videoId);
                if (status.processing_status === 'completed') {
                    alert('视频转写完成！');
                    if (currentPlan.value) await openPlan(currentPlan.value.id);
                } else if (status.processing_status === 'failed') {
                    alert('视频转写失败');
                } else { setTimeout(check, 3000); }
            };
            setTimeout(check, 3000);
        }

        async function removePlanItem(itemId) {
            await API.deletePlanItem(itemId);
            await openPlan(currentPlan.value.id);
        }

        async function uploadVideoForItem(itemId, event) {
            const file = event.target.files[0];
            if (!file) return;
            const form = new FormData();
            form.append('file', file);
            form.append('plan_item_id', itemId);
            const item = planItems.value.find(i => i.id === itemId);
            const lang = item && item.subject === 'japanese_read' ? 'ja'
                : item && item.subject === 'english_read' ? 'en' : '';
            form.append('language', lang);
            try {
                const res = await API.uploadVideo(form);
                alert(res.message);
                pollVideoStatus(res.id);
            } catch (e) { alert('上传失败: ' + e.message); }
        }

        // --- Goals (admin) ---
        async function loadGoals() {
            const data = await API.listGoals();
            goals.value = data.goals;
            totalStars.value = data.total_stars;
        }

        async function addGoal() {
            if (!newGoal.name || newGoal.stars_required <= 0) return;
            await API.createGoal(newGoal.name, newGoal.stars_required, newGoal.reward);
            newGoal.name = ''; newGoal.reward = ''; newGoal.stars_required = 10;
            await loadGoals();
            await loadCurrentGoal();
        }

        async function removeGoal(goalId) {
            if (!confirm('确定删除此目标？')) return;
            await API.deleteGoal(goalId);
            await loadGoals();
            await loadCurrentGoal();
        }

        // --- Stats (admin) ---
        async function loadStats() {
            const t = new Date();
            if (!statsRange.start) {
                const first = new Date(t.getFullYear(), t.getMonth(), 1);
                statsRange.start = formatDate(first);
                statsRange.end = formatDate(t);
            }
            const data = await API.getStats(statsRange.start, statsRange.end);
            stats.value = data;
        }

        // --- Init ---
        onMounted(() => {
            loadCurrentGoal();
            loadMonthStars();
        });

        return {
            currentPage, selectedDate, calendarMonth, calendarYear,
            tasks, stars, loading, monthStars,
            isRecording, recordingSeconds, recordingTask, transcribing,
            transcriptResult, comparisonResult,
            diaryContent, reviewDiaries,
            adminAuthed, adminPassword, adminTab, plans, currentPlan, planItems, newPlan, newPlanItem, newPlanItemVideoFile,
            goals, totalStars, newGoal, currentGoal, goalTotalStars,
            stats, statsRange,

            todayStr, calendarDays, calendarMonthLabel, selectedDayOfWeek,
            incompleteTasks, completedTasks,
            recordingTimeFormatted, requiredMinutes, requiredSeconds, timeProgress,

            prevMonth, nextMonth, goToday, openDate,
            loadTasks, toggleTask, skipTask,
            openRecording, startRecording, stopRecording, backFromRecording,
            saveDiary, markReviewRecited,
            openAdmin, adminLogin,
            createNewPlan, openPlan, deletePlan,
            addPlanItem, removePlanItem, uploadVideoForItem, onPlanItemFileChange,
            addGoal, removeGoal,
            loadStats, formatTime,
        };
    }
});

app.mount('#app');
