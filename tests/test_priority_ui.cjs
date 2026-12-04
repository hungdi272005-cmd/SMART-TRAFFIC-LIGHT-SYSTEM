const assert = require('node:assert/strict');
const fs = require('node:fs');
const vm = require('node:vm');
const path = require('node:path');

const elements = Object.fromEntries(
    ['control-auto', 'control-p1', 'control-p2', 'priority-status']
        .map(id => [id, { disabled: true, innerText: '' }])
);
const source = fs.readFileSync(path.join(__dirname, '..', 'dashboard', 'static', 'js', 'main.js'), 'utf8');
const context = {
    document: {
        getElementById: id => elements[id],
        addEventListener: () => {}
    },
    console,
    Date
};
vm.runInNewContext(source, context);

const status = (active, stage, axis) => ({
    mqtt_connected: true,
    esp32_online: true,
    esp32_countdown: 40,
    priority: { active, stage, axis, message: `Trục ${axis}: ${stage}` }
});

context.renderPriorityControls(status(false, 'IDLE', 0));
assert.equal(elements['control-p1'].disabled, false);
assert.equal(elements['control-p2'].disabled, false);

for (const axis of [1, 2]) {
    context.renderPriorityControls(status(true, 'QUEUED', axis));
    assert.equal(elements['control-p1'].disabled, true);
    assert.equal(elements['control-p2'].disabled, true);
    context.renderPriorityControls(status(true, 'RUNNING', axis));
    assert.match(elements['priority-status'].innerText, /Còn 40 giây xanh/);
    context.renderPriorityControls(status(false, 'IDLE', 0));
    assert.equal(elements['control-p1'].disabled, false);
    assert.equal(elements['control-p2'].disabled, false);
}

context.renderPriorityControls({ mqtt_connected: true, esp32_online: false });
assert.equal(elements['control-p1'].disabled, true);
console.log('Priority UI state transitions: OK');
