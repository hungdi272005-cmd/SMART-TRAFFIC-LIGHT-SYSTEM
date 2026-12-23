// Dashboard: hỏi API định kỳ, vẽ biểu đồ và gửi lệnh ưu tiên.
const LIVE_INTERVAL_MS = 1000;
const HISTORY_INTERVAL_MS = 2000;
const ERROR_SHOW_MS = 10000;
const TABLE_ROWS = 10;
const CONTROL_IDS = ['control-auto', 'control-p1', 'control-p2'];
const LIGHT_NAMES = { red: 'ĐỎ', yellow: 'VÀNG', green: 'XANH' };
const READY_TEXT = 'Sẵn sàng nhận yêu cầu ưu tiên.';

// Màu đèn [trục 1, trục 2] theo trạng thái ESP32; true = đèn đỏ phải chờ thêm thời gian vàng.
const LIGHT_TABLE = {
    PHASE1_GREEN:  [['green', false], ['red', true]],
    PHASE1_YELLOW: [['yellow', false], ['red', false]],
    PHASE2_GREEN:  [['red', true], ['green', false]],
    PHASE2_YELLOW: [['red', false], ['yellow', false]],
};

const ui = { chart: null, sending: false, error: '', errorUntil: 0, liveTicket: 0 };

const byId = id => document.getElementById(id);
function setText(id, text) {
    const el = byId(id);
    if (el) el.innerText = text;
}
function escapeHtml(value) {
    const map = { '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' };
    return String(value).replace(/[&<>"']/g, ch => map[ch]);
}

// ---------------------------------------------------------------- bảng điều khiển
function controlMessage(data, priority, connected) {
    if (ui.sending) return 'Đang gửi yêu cầu tới Dashboard...';
    if (ui.error && Date.now() < ui.errorUntil) return ui.error;
    if (!data) return 'Không truy cập được Dashboard.';
    if (priority.active) {
        const extra = priority.stage === 'RUNNING' ? ` Còn ${data.esp32_countdown} giây xanh.` : '';
        return (priority.message || READY_TEXT) + extra;
    }
    if (!connected) return 'Cần MQTT và ESP32 trực tuyến để gửi lệnh ưu tiên.';
    return priority.message || READY_TEXT;
}

function paintControlPanel(data) {
    const priority = data?.priority || { active: false, stage: 'IDLE', message: '' };
    const connected = Boolean(data?.mqtt_connected && data?.esp32_online);
    const locked = ui.sending || priority.active || !connected;
    CONTROL_IDS.forEach(id => {
        const button = byId(id);
        if (button) button.disabled = locked;
    });
    setText('priority-status', controlMessage(data, priority, connected));
}

// ---------------------------------------------------------------- trạng thái trực tiếp
function lightsForState(state, countdown, yellow) {
    const row = LIGHT_TABLE[state];
    if (!row) return null;
    const left = Math.max(0, Number(countdown) || 0);
    const extra = Math.max(0, Number(yellow) || 0);
    return row.map(([color, waitsYellow]) => ({ color, seconds: left + (waitsYellow ? extra : 0) }));
}

function paintAxisLight(axis, light, offline) {
    const el = byId(`light${axis}-state`);
    if (el) {
        el.className = `light-status light-${light ? light.color : 'unknown'}`;
        el.innerText = light ? LIGHT_NAMES[light.color] : (offline ? 'Mất tín hiệu ESP32' : 'Chờ ESP32');
    }
    setText(`light${axis}-countdown`, light ? `${light.seconds} giây` : '-- giây');
}

function paintBadge(id, online, text) {
    const el = byId(id);
    if (!el) return;
    el.className = `badge ${online ? 'badge-online' : 'badge-offline'}`;
    el.innerText = text;
}

function paintLive(data) {
    paintControlPanel(data);
    setText('n1-val', `${data.n1} xe`);
    setText('n2-val', `${data.n2} xe`);
    setText('green1-val', `${data.green1} giây`);
    setText('green2-val', `${data.green2} giây`);

    const online = data.esp32_online;
    const lights = online ? lightsForState(data.esp32_state, data.esp32_countdown, data.esp32_active_yellow) : null;
    [1, 2].forEach(axis => paintAxisLight(axis, lights ? lights[axis - 1] : null, !online));
    setText('esp32-mode', online ? data.esp32_mode : 'OFFLINE');

    paintBadge('mqtt-badge', data.mqtt_connected, `MQTT: ${data.mqtt_connected ? 'ONLINE' : 'OFFLINE'}`);
    const lastSeen = data.esp32_status_age === null ? 'chưa nhận dữ liệu' : `lần cuối ${data.esp32_last_seen}`;
    paintBadge('esp32-badge', online,
        online ? `ESP32: ONLINE (${data.esp32_last_seen})` : `ESP32: MẤT TÍN HIỆU (${lastSeen})`);
}

async function refreshLive() {
    const ticket = ++ui.liveTicket;   // Bỏ qua phản hồi cũ đến muộn
    try {
        const data = await (await fetch('/api/status')).json();
        if (ticket === ui.liveTicket) paintLive(data);
    } catch (err) {
        if (ticket !== ui.liveTicket) return;
        paintControlPanel(null);
        console.error('Lỗi cập nhật status:', err);
    }
}

// ---------------------------------------------------------------- lịch sử & biểu đồ
function axisDataset(label, line, fill) {
    return { label, data: [], borderColor: line, backgroundColor: fill, borderWidth: 2, tension: 0.3, fill: true };
}

function createDensityChart() {
    const canvas = byId('trafficChart');
    if (!canvas || typeof Chart === 'undefined') return null;
    const grid = { color: '#334155' };
    return new Chart(canvas, {
        type: 'line',
        data: {
            labels: [],
            datasets: [
                axisDataset('Trục 1: Bắc - Nam (N1)', '#f97316', 'rgba(249, 115, 22, 0.1)'),
                axisDataset('Trục 2: Đông - Tây (N2)', '#0284c7', 'rgba(2, 132, 199, 0.1)'),
            ],
        },
        options: {
            responsive: true,
            maintainAspectRatio: false,
            scales: {
                x: { grid, ticks: { color: '#94a3b8' } },
                y: { beginAtZero: true, suggestedMax: 8, grid, ticks: { color: '#94a3b8', stepSize: 1 } },
            },
            plugins: { legend: { labels: { color: '#f8fafc', font: { size: 13 } } } },
        },
    });
}

function historyRow(r) {
    const tag = r.mode === 'AUTO' || r.mode === 'ADAPTIVE_AI' ? 'tag-auto' : 'tag-emergency';
    return `<tr>
        <td class="cell-time">${escapeHtml(r.full_time)}</td>
        <td class="val-orange cell-strong">${escapeHtml(r.n1)} xe</td>
        <td class="val-blue cell-strong">${escapeHtml(r.n2)} xe</td>
        <td>${escapeHtml(r.green1)}s</td>
        <td>${escapeHtml(r.green2)}s</td>
        <td><span class="mode-tag ${tag}">${escapeHtml(r.mode)}</span></td>
    </tr>`;
}

function paintHistory({ history = [], stats = {} }) {
    setText('total-logs', stats.total_records);
    setText('avg-n1', `${stats.avg_n1} xe`);
    setText('avg-n2', `${stats.avg_n2} xe`);
    setText('max-vehicles', `${Math.max(stats.max_n1, stats.max_n2)} xe`);
    if (!history.length) return;

    if (ui.chart) {
        ui.chart.data.labels = history.map(r => r.time);
        ui.chart.data.datasets[0].data = history.map(r => r.n1);
        ui.chart.data.datasets[1].data = history.map(r => r.n2);
        ui.chart.update('none');   // Cập nhật không hiệu ứng để khỏi giật
    }
    const body = byId('db-table-body');
    if (body) body.innerHTML = history.slice(-TABLE_ROWS).reverse().map(historyRow).join('');
}

async function refreshHistory() {
    try {
        paintHistory(await (await fetch('/api/history')).json());
    } catch (err) {
        console.error('Lỗi cập nhật history DB:', err);
    }
}

// ---------------------------------------------------------------- gửi lệnh
async function sendCommand(mode) {
    if (ui.sending) return;
    ui.sending = true;
    ui.error = '';
    paintControlPanel(null);
    try {
        const response = await fetch('/api/control', {
            method: 'POST',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify({ mode }),
        });
        const result = await response.json();
        if (!response.ok) throw new Error(result.message || 'Không gửi được lệnh ưu tiên.');
        refreshHistory();
    } catch (err) {
        ui.error = err.message;
        ui.errorUntil = Date.now() + ERROR_SHOW_MS;
        console.error('Lỗi gửi lệnh ưu tiên:', err);
    } finally {
        ui.sending = false;
        refreshLive();
    }
}

document.addEventListener('DOMContentLoaded', () => {
    ui.chart = createDensityChart();
    document.querySelectorAll('[data-mode]').forEach(button =>
        button.addEventListener('click', () => sendCommand(button.dataset.mode)));
    refreshLive();
    refreshHistory();
    setInterval(refreshLive, LIVE_INTERVAL_MS);
    setInterval(refreshHistory, HISTORY_INTERVAL_MS);
});
