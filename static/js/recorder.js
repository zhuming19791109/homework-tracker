/**
 * Browser audio recorder with Safari compatibility.
 */
class AudioRecorder {
    constructor() {
        this.mediaRecorder = null;
        this.audioChunks = [];
        this.stream = null;
        this.startTime = null;
        this.timerInterval = null;
        this.elapsedSeconds = 0;
        this.onTick = null;
        this.onError = null;
    }

    async start() {
        this.audioChunks = [];
        this.elapsedSeconds = 0;

        // Check for secure context
        if (!navigator.mediaDevices || !navigator.mediaDevices.getUserMedia) {
            const msg = window.isSecureContext === false
                ? '录音需要HTTPS连接。请用 localhost 访问，或配置HTTPS。'
                : '此浏览器不支持录音功能。请使用 Chrome 或 Safari。';
            throw new Error(msg);
        }

        // Check if any microphone is available
        const devices = await navigator.mediaDevices.enumerateDevices();
        const hasAudioInput = devices.some(d => d.kind === 'audioinput');
        if (!hasAudioInput) {
            throw new Error('未检测到麦克风。Mac Mini 没有内置麦克风，请连接耳机或外接麦克风后重试。');
        }

        try {
            this.stream = await navigator.mediaDevices.getUserMedia({ audio: true });
        } catch (e) {
            if (e.name === 'NotAllowedError') {
                throw new Error('麦克风权限被拒绝。请在 Safari 设置和系统设置中允许麦克风权限。');
            }
            throw new Error('无法访问麦克风 (' + e.name + ': ' + e.message + ')。请检查是否有麦克风连接。');
        }

        // Detect supported MIME type (Safari only supports mp4)
        const mimeType = this._detectMimeType();

        const opts = {};
        if (mimeType) opts.mimeType = mimeType;

        this.mediaRecorder = new MediaRecorder(this.stream, opts);

        this.mediaRecorder.ondataavailable = (e) => {
            if (e.data.size > 0) {
                this.audioChunks.push(e.data);
            }
        };

        this.mediaRecorder.onerror = (e) => {
            console.error('MediaRecorder error:', e);
            if (this.onError) this.onError('录音出错: ' + (e.error?.message || '未知错误'));
        };

        this.mediaRecorder.start(1000);
        this.startTime = Date.now();

        this.timerInterval = setInterval(() => {
            this.elapsedSeconds = Math.floor((Date.now() - this.startTime) / 1000);
            if (this.onTick) this.onTick(this.elapsedSeconds);
        }, 500);
    }

    _detectMimeType() {
        const types = [
            'audio/webm;codecs=opus',
            'audio/webm',
            'audio/mp4',
            'audio/ogg;codecs=opus',
            'audio/ogg',
        ];
        for (const t of types) {
            if (MediaRecorder.isTypeSupported(t)) {
                return t;
            }
        }
        return ''; // let browser choose default
    }

    stop() {
        return new Promise((resolve) => {
            if (!this.mediaRecorder || this.mediaRecorder.state === 'inactive') {
                resolve(null);
                return;
            }

            this.mediaRecorder.onstop = () => {
                clearInterval(this.timerInterval);
                const actualMime = this.mediaRecorder.mimeType || 'audio/webm';
                const blob = new Blob(this.audioChunks, { type: actualMime });
                if (this.stream) {
                    this.stream.getTracks().forEach(t => t.stop());
                }
                resolve({
                    blob,
                    duration: this.elapsedSeconds,
                    mimeType: actualMime,
                });
            };

            this.mediaRecorder.stop();
        });
    }

    isRecording() {
        return this.mediaRecorder && this.mediaRecorder.state === 'recording';
    }
}

/**
 * Get file extension from MIME type.
 */
function getExtFromMime(mimeType) {
    if (mimeType.includes('mp4')) return '.m4a';
    if (mimeType.includes('ogg')) return '.ogg';
    return '.webm';
}

/**
 * Format seconds to MM:SS.
 */
function formatTime(seconds) {
    const m = Math.floor(seconds / 60);
    const s = seconds % 60;
    return `${String(m).padStart(2, '0')}:${String(s).padStart(2, '0')}`;
}
