// Khởi tạo biến biểu đồ
let trafficChart = null;
let controlSubmitting = false;
let controlError = '';
let controlErrorUntil = 0;
let statusRequestVersion = 0;

function renderPriorityControls(data) {
    const buttons = [document.getElementById('control-auto'),
                     document.getElementById('control-p1'),
                     document.getElementById('control-p2')];
    const status = document.getElementById('priority-status');
    const priority = data?.priority || { active: false, axis: 0, stage: 'IDLE', message: '' };
    const connected = Boolean(data?.mqtt_connected && data?.esp32_online);
    const locked = controlSubmitting || priority.active || !connected;
    buttons.forEach(button => { if (button) button.disabled = locked; });

    if (!status) return;
    if (controlSubmitting) {
        status.innerText = 'Đang gửi yêu cầu tới Dashboard...';
    } else if (controlError && Date.now() < controlErrorUntil) {
        status.innerText = controlError;
    } else if (!data) {
        status.innerText = 'Không truy cập được Dashboard.';
    } else if (priority.active) {
        const seconds = priority.stage === 'RUNNING' ? ` Còn ${data.esp32_countdown} giây xanh.` : '';
        status.innerText = (priority.message || 'Sẵn sàng nhận yêu cầu ưu tiên.') + seconds;
    } else if (!connected) {
        status.innerText = 'Cần MQTT và ESP32 trực tuyến để gửi lệnh ưu tiên.';
    } else {
        status.innerText = priority.message || 'Sẵn sàng nhận yêu cầu ưu tiên.';
    }
}

function initChart() {
    const ctx = document.getElementById('trafficChart');
    if (!ctx) return;

    trafficChart = new Chart(ctx, {
        type: 'line',
        data: {
            labels: [],
            datasets: [
                {
                    label: 'Trục 1: Đông - Tây (N1)',
                    data: [],
                    borderColor: '#f97316',
                    backgroundColor: 'rgba(249, 115, 22, 0.1)',
                    borderWidth: 2,
                    tension: 0.3,
                    fill: true
                },
                {
                    label: 'Trục 2: Bắc - Nam (N2)',
                    data: [],
                    borderColor: '#0284c7',
                    backgroundColor: 'rgba(2, 132, 199, 0.1)',
                    borderWidth: 2,
                    tension: 0.3,
                    fill: true
                }
            ]
        },
        options: {
            responsive: true,
            maintainAspectRatio: false,
            scales: {
                x: {
                    grid: { color: '#334155' },
                    ticks: { color: '#94a3b8' }
                },
                y: {
                    beginAtZero: true,
                    suggestedMax: 8,
                    grid: { color: '#334155' },
                    ticks: { color: '#94a3b8', stepSize: 1 }
                }
            },
            plugins: {
                legend: {
                    labels: { color: '#f8fafc', font: { size: 13 } }
                }
            }
        }
    });
}

function getAxisLights(state, countdown, yellow) {
    const remaining = Math.max(0, Number(countdown) || 0);
    const yellowSeconds = Math.max(0, Number(yellow) || 0);
    switch (state) {
        case 'PHASE1_GREEN':
            return [{ color: 'green', seconds: remaining },
                    { color: 'red', seconds: remaining + yellowSeconds }];
        case 'PHASE1_YELLOW':
            return [{ color: 'yellow', seconds: remaining },
                    { color: 'red', seconds: remaining }];
        case 'PHASE2_GREEN':
            return [{ color: 'red', seconds: remaining + yellowSeconds },
                    { color: 'green', seconds: remaining }];
        case 'PHASE2_YELLOW':
            return [{ color: 'red', seconds: remaining },
                    { color: 'yellow', seconds: remaining }];
        default:
            return null;
    }
}

function updateAxisLight(axis, light, offline) {
    const state = document.getElementById(`light${axis}-state`);
    const countdown = document.getElementById(`light${axis}-countdown`);
    const names = { red: 'ĐỎ', yellow: 'VÀNG', green: 'XANH' };
    if (state) {
        state.className = `light-status light-${light ? light.color : 'unknown'}`;
        state.innerText = light ? names[light.color] : (offline ? 'Mất tín hiệu ESP32' : 'Chờ ESP32');
    }
    if (countdown) countdown.innerText = light ? `${light.seconds} giây` : '-- giây';
}

function updateStatus() {
    const requestVersion = ++statusRequestVersion;
    fetch('/api/status')
        .then(res => res.json())
        .then(data => {
            if (requestVersion !== statusRequestVersion) return;
            renderPriorityControls(data);
            const n1Elem = document.getElementById('n1-val');
            const n2Elem = document.getElementById('n2-val');
            const green1Elem = document.getElementById('green1-val');
            const green2Elem = document.getElementById('green2-val');
            const badge = document.getElementById('mqtt-badge');
            const esp32Badge = document.getElementById('esp32-badge');
            const esp32Mode = document.getElementById('esp32-mode');

            if (n1Elem) n1Elem.innerText = data.n1 + " xe";
            if (n2Elem) n2Elem.innerText = data.n2 + " xe";
            if (green1Elem) green1Elem.innerText = data.green1 + " giây";
            if (green2Elem) green2Elem.innerText = data.green2 + " giây";
            const lights = data.esp32_online
                ? getAxisLights(data.esp32_state, data.esp32_countdown, data.esp32_active_yellow)
                : null;
            updateAxisLight(1, lights ? lights[0] : null, !data.esp32_online);
            updateAxisLight(2, lights ? lights[1] : null, !data.esp32_online);
            if (esp32Mode) esp32Mode.innerText = data.esp32_online ? data.esp32_mode : 'OFFLINE';

            if (badge) {
                if (data.mqtt_connected) {
                    badge.className = 'badge badge-online';
                    badge.innerText = 'MQTT: ONLINE';
                } else {
                    badge.className = 'badge badge-offline';
                    badge.innerText = 'MQTT: OFFLINE';
                }
            }

            if (esp32Badge) {
                if (data.esp32_online) {
                    esp32Badge.className = 'badge badge-online';
                    esp32Badge.innerText = `ESP32: ONLINE (${data.esp32_last_seen})`;
                } else {
                    esp32Badge.className = 'badge badge-offline';
                    const lastSeen = data.esp32_status_age === null
                        ? 'chưa nhận dữ liệu'
                        : `lần cuối ${data.esp32_last_seen}`;
                    esp32Badge.innerText = `ESP32: MẤT TÍN HIỆU (${lastSeen})`;
                }
            }
        })
        .catch(err => {
            if (requestVersion !== statusRequestVersion) return;
            renderPriorityControls(null);
            console.error("Lỗi cập nhật status:", err);
        });
}

function updateHistoryAndStats() {
    fetch('/api/history')
        .then(res => res.json())
        .then(res => {
            const logs = res.history || [];
            const stats = res.stats || {};

            // 1. Cập nhật thống kê
            const totalElem = document.getElementById('total-logs');
            const avgN1Elem = document.getElementById('avg-n1');
            const avgN2Elem = document.getElementById('avg-n2');
            const maxElem = document.getElementById('max-vehicles');

            if (totalElem) totalElem.innerText = stats.total_records;
            if (avgN1Elem) avgN1Elem.innerText = stats.avg_n1 + " xe";
            if (avgN2Elem) avgN2Elem.innerText = stats.avg_n2 + " xe";
            if (maxElem) maxElem.innerText = Math.max(stats.max_n1, stats.max_n2) + " xe";

            // 2. Cập nhật biểu đồ Chart.js
            if (trafficChart && logs.length > 0) {
                trafficChart.data.labels = logs.map(l => l.time);
                trafficChart.data.datasets[0].data = logs.map(l => l.n1);
                trafficChart.data.datasets[1].data = logs.map(l => l.n2);
                trafficChart.update('none'); // Cập nhật mượt mà không giật
            }

            // 3. Cập nhật bảng dữ liệu lịch sử
            const tbody = document.getElementById('db-table-body');
            if (tbody && logs.length > 0) {
                const recentLogs = [...logs].reverse().slice(0, 10);
                tbody.innerHTML = recentLogs.map(l => `
                    <tr>
                        <td style="color: #94a3b8;">${l.full_time}</td>
                        <td class="val-orange" style="font-weight: bold;">${l.n1} xe</td>
                        <td class="val-blue" style="font-weight: bold;">${l.n2} xe</td>
                        <td>${l.green1}s</td>
                        <td>${l.green2}s</td>
                        <td><span class="mode-tag ${l.mode === 'AUTO' || l.mode === 'ADAPTIVE_AI' ? 'tag-auto' : 'tag-emergency'}">${l.mode}</span></td>
                    </tr>
                `).join('');
            }
        })
        .catch(err => console.error("Lỗi cập nhật history DB:", err));
}

async function setMode(mode) {
    if (controlSubmitting) return;
    controlSubmitting = true;
    controlError = '';
    renderPriorityControls(null);
    try {
        const response = await fetch('/api/control', {
            method: 'POST',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify({ mode })
        });
        const result = await response.json();
        if (!response.ok) throw new Error(result.message || 'Không gửi được lệnh ưu tiên.');
        updateHistoryAndStats();
    } catch (err) {
        controlError = err.message;
        controlErrorUntil = Date.now() + 10000;
        console.error('Lỗi gửi lệnh ưu tiên:', err);
    } finally {
        controlSubmitting = false;
        updateStatus();
    }
}

document.addEventListener('DOMContentLoaded', () => {
    initChart();
    updateStatus();
    updateHistoryAndStats();

    // Lặp cập nhật
    setInterval(updateStatus, 1000);
    setInterval(updateHistoryAndStats, 2000);
});
