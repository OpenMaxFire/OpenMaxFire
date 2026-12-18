import {
  S, $, api, button, card, closeModal, download, esc, fileText, icon,
  label, message, modal, pill, run, table, toast, view,
} from './ui.js';
import {chart} from './chart.js';

const num = n => n.toLocaleString();
const plural = (n, name) => `${num(n)} ${name}${n === 1 ? '' : 's'}`;
const hex = n => n == null ? '—' : n.toString(16).toUpperCase().padStart(2, '0');
const disabled = condition => condition ? 'disabled' : '';
const active = () => ['recording', 'paused'].includes(S.log.state);
const pageSize = 60;
let draft, options, toolbarKey, review;

const presetNames = {
  essentials:'Everyday', fuel:'Fuel & air', safety:'Doors & alarms', flue:'Flue', bixcheck:'BixCheck',
};
const names = new Map([
  ['current_heat_level', 'Heat level'], ['target_heat_level', 'Requested heat level'],
  ['observed_utc', 'Date and time (UTC)'], ['operating_state.phase', 'Stove status'],
  ['telemetry.board_temperature_c', 'Board temperature (°C)'],
  ['telemetry.board_temperature_f', 'Board temperature (°F)'],
  ['telemetry.exhaust_fan_count', 'Exhaust fan (count)'],
  ['telemetry.exhaust_fan_rpm', 'Exhaust fan (RPM)'],
  ['telemetry.thermocouple_points', 'Exhaust sensor (thermocouple points)'],
  ['telemetry.convection_percent', 'Room fan (%)'],
  ['telemetry.ash_level', 'Ash level'],
  ['physical_inputs.fuel_a_corn', 'Fuel A selected'],
  ['physical_inputs.firebox_door_open', 'Firebox door open'],
  ['physical_inputs.ash_drawer_open', 'Ash drawer open'],
  ['ash_estimate.seconds', 'Time to ash dump (seconds)'],
  ['ash_estimate.log_value', 'Time to ash dump (BixCheck hours)'],
]);
const readingName = field => names.get(field) || label(field.replace(/^telemetry\./,''));

function updatePresets() {
  for (const btn of document.querySelectorAll('#lgPresets button')) {
    const fields = options.presets[btn.dataset.preset];
    const selected = draft.fields.size === fields.length && fields.every(f => draft.fields.has(f));
    btn.setAttribute('aria-pressed', String(selected));
    btn.disabled = active();
  }
  $('#lgColumnCount').textContent = plural(draft.fields.size, 'column');
}

function compact(value) {
  if (value == null) return '—';
  if (typeof value === 'object') return JSON.stringify(value);
  if (typeof value === 'number' && !Number.isInteger(value)) return String(+value.toFixed(3));
  return String(value);
}

function updatePreview() {
  const snapshot = S.status?.snapshot;
  for (const out of document.querySelectorAll('#lgSelected [data-preview]')) {
    const [root, key] = out.dataset.preview.split('.');
    const t = snapshot?.telemetry;
    const raw = root === 'ash_estimate' ? S.status?.ash_estimate?.[key] :
      key === 'feed_cycle_ticks' ? (t?.feed_cycle_seconds == null ? null : t.feed_on_ticks + t.feed_off_ticks) :
      key ? snapshot?.[root]?.[key] : snapshot?.[root];
    const text = compact(raw);
    out.textContent = text.length > 32 ? text.slice(0, 31) + '…' : text;
    out.title = text;
  }
}

function rememberLog({state, format, fields, rows}) {
  S.log = {state, format, fields, rows};
}

async function changeLog(operation) {
  const params = operation === 'start' ? {format:draft.format, fields:[...draft.fields]} : {};
  rememberLog(await api('log', {operation, ...params}));
  renderColumns();
  S.update();
  if (operation === 'start') {
    await S.poll();
    S.update();
  }
}

function command(op) {
  if (op === 'start' && S.log.state === 'stopped' && S.log.rows) {
    modal('Replace the stopped log?', `<div class="stack">
      <p>Starting another log will replace ${plural(S.log.rows,'row')} in this session. Download a copy first to keep them.</p>
      <div class="row">${button('Download log','download','id="lgKeep"')}
      ${button('Replace and start','play','id="lgReplace"','primary')}</div></div>`);
    $('#lgKeep').onclick = () => run(exportLog);
    $('#lgReplace').onclick = () => run(async () => { closeModal(); await changeLog(op); });
    return;
  }
  return changeLog(op);
}

async function exportLog() {
  const data = await api('log', {operation:'export'});
  const name = draft.name.trim().replace(/[/\\:*?"<>|]/g,'-').replace(/\.(csv|jsonl?)$/i, '');
  const stamp = new Date().toISOString().slice(0,19).replace(/[T:]/g,'-');
  download((name || 'openmaxfire-' + stamp) + '.' + data.format, data.text);
}

function drawToolbar() {
  const paused = S.log.state === 'paused';
  const tools = $('#lgActions');
  tools.innerHTML = (active() ?
    button(paused ? 'Resume log' : 'Pause log', paused ? 'play' : 'pause',
      `data-log="${paused ? 'resume' : 'pause'}" ${disabled(!S.connection.connected)}`) +
    button('Stop', 'stop', 'data-log="stop"') +
    button('Stop & save', 'download', 'id="lgFinish"', 'primary') :
    button(S.log.state === 'stopped' ? 'Start new log' : 'Start logging', 'play',
      `data-log="start" ${disabled(!draft.fields.size || !S.connection.connected)}`, 'primary')) +
    (S.log.state !== 'idle' ? button('Export ' + S.log.format.toUpperCase(), 'download',
      'id="lgExport"', S.log.state === 'stopped' ? 'primary' : '') : '');
  tools.querySelectorAll('[data-log]').forEach(b => {
    b.onclick = () => run(() => command(b.dataset.log));
  });
  if ($('#lgExport')) $('#lgExport').onclick = () => run(exportLog);
  if ($('#lgFinish')) $('#lgFinish').onclick = () => run(async () => {
    await changeLog('stop');
    await exportLog();
  });
}

export function refreshLog() {
  if (!$('#lgPage')) return;
  const {state, rows, fields, format} = S.log;
  const recording = state === 'recording';
  $('#lgCount').textContent = plural(rows, 'row');
  const key = [state, format, S.paused, S.interval, S.connection.connected, !!draft.fields.size].join('/');
  if (key !== toolbarKey) {
    toolbarKey = key;
    drawToolbar();
    $('#lgState').innerHTML = pill(state === 'idle' ? 'Ready' : label(state),
      recording && !S.paused ? 'good' : active() ? 'warn' : '');
    const hint = $('#lgHint');
    if (!S.connection.connected) hint.textContent = 'Disconnected. Choose a source to record new readings.';
    else if (state === 'paused') hint.textContent = 'Logging paused. The recorder skips new readings until you resume.';
    else if (state === 'stopped') hint.textContent =
      `${fields.length} columns saved as ${format.toUpperCase()} in this session. Export before changing sources.`;
    else if (S.paused) hint.textContent = recording ?
      'Polling paused. Resume polling in the header to add more rows.' :
      'Polling paused. Starting a log will take one reading.';
    else hint.textContent = `One reading about every ${S.interval / 1000} s. Save before changing sources.`;
  }
  updatePreview();
  $('#lgInspect').disabled = !rows;
  if (!review) drawTrend();
}

const groups = {
  any:'All fields', selected:'Selected', telemetry:'Measurements',
  alarms:'Alarms', flue:'Flue readings', raw:'Raw values', timing:'Timing',
};
const rawRoots = ['controller_registers', 'telemetry_bytes', 'diagnostic_bytes', 'status_payloads'];
const matchesGroup = key => {
  const root = key.split('.')[0];
  switch (draft.group) {
    case 'selected': return draft.fields.has(key);
    case 'flue': return root.startsWith('flue_');
    case 'raw': return rawRoots.includes(root);
    case 'timing': return root.startsWith('sample_') || root === 'telemetry_sweeps';
    case 'any': return true;
    default: return root === draft.group;
  }
};

function renderChoices(resetScroll = true) {
  const query = draft.query.toLowerCase().trim().split(/\s+/);
  const matches = options.available.filter(field => {
    if (!matchesGroup(field)) return false;
    if (!query[0]) return true;
    const terms = (field + ' ' + readingName(field)).toLowerCase();
    return query.every(word => terms.includes(word));
  });
  const pages = Math.max(1, Math.ceil(matches.length / pageSize));
  draft.page = Math.min(draft.page, pages - 1);
  const begin = draft.page * pageSize;
  const shown = matches.slice(begin, begin + pageSize);
  const list = $('#lgChoices');
  const scroll = list.scrollTop;
  list.innerHTML = shown.map(field => `<label>
    <input type="checkbox" value="${esc(field)}" ${draft.fields.has(field) ? 'checked' : ''} ${disabled(active())}>
    <span>${names.has(field) ? `<b>${esc(names.get(field))}</b>` : ''}${esc(field)}</span></label>`).join('') ||
    '<p class="lg-empty">No matching fields. Try a shorter name or another category.</p>';
  list.scrollTop = resetScroll ? 0 : scroll;
  list.onchange = event => {
    if (active()) return;
    const {value, checked} = event.target;
    if (checked) draft.fields.add(value);
    else draft.fields.delete(value);
    if (draft.group === 'selected') renderChoices(false);
    renderSelected();
  };
  $('#lgPageCount').textContent = matches.length ?
    `${num(begin + 1)}–${num(begin + shown.length)} of ${num(matches.length)}` : '0 results';
  $('#lgPrev').disabled = draft.page === 0;
  $('#lgNext').disabled = draft.page === pages - 1;
  $('#lgAdd').disabled = active() || !shown.length;
  $('#lgAdd').onclick = () => {
    shown.forEach(field => draft.fields.add(field));
    renderChoices(false);
    renderSelected();
  };
}

function renderSelected() {
  const selected = $('#lgSelected');
  const scroll = selected.scrollTop;
  $('#lgTotal').textContent = plural(draft.fields.size, 'column');
  updatePresets();
  $('#lgClear').disabled = active() || !draft.fields.size;
  selected.innerHTML = [...draft.fields].map((field, i) => `<div>
    <span class="lg-index">${i + 1}</span><span>${esc(field)}</span>
    <span class="lg-value mono" data-preview="${esc(field)}"></span>
    ${active() ? '' : button('', 'x', `data-remove="${esc(field)}" aria-label="Remove ${esc(field)}"`,'ghost square small')}
    </div>`).join('') || '<p class="lg-empty">Choose at least one field to start logging.</p>';
  selected.scrollTop = scroll;
  selected.onclick = event => {
    const item = event.target.closest('[data-remove]');
    if (!item || active()) return;
    draft.fields.delete(item.dataset.remove);
    renderChoices(false);
    renderSelected();
  };
  refreshLog();
}

function customFields() {
  modal('Custom columns', `<div class="stack">
    <label class="field">Field names in export order
    <textarea id="lgCustomText" class="mono" rows="10" spellcheck="false">${esc([...draft.fields].join('\n'))}</textarea>
    </label><div class="muted">Use one field per line or separate names with commas.</div>
    <div class="row">${button('Apply columns','check','id="lgApply"','primary')}</div></div>`);
  $('#lgApply').onclick = () => run(() => {
    const fields = $('#lgCustomText').value.split(/[,\r\n]+/).map(item=>item.trim()).filter(Boolean);
    if (!fields.length) throw new Error('Enter at least one field.');
    const invalid = fields.find(k => !options.known.has(k));
    if (invalid) throw new Error('Unknown field “' + invalid + '”. Check the available names.');
    if (new Set(fields).size !== fields.length) throw new Error('Remove duplicate field names.');
    draft.fields = new Set(fields);
    closeModal(); renderChoices(false); renderSelected();
  });
}

function renderColumns() {
  const lock = disabled(active());
  $('#lgColumns').innerHTML = `<div class="lg-panel">
    <div class="row between lg-title"><h2>Available fields</h2>
      ${button('Add page', 'plus', 'id="lgAdd"', 'small')}</div>
    <div class="lg-filters">
      <label class="lg-search">${icon('search',16)}<input type="search" placeholder="Search fields or addresses" aria-label="Search fields or addresses" id="lgSearch" value="${esc(draft.query)}"></label>
      <select id="lgGroup" aria-label="Field category">${Object.entries(groups).map(([k, name])=>
        `<option value="${k}" ${k===draft.group?'selected':''}>${name}</option>`).join('')}</select>
    </div>
    <div class="lg-list" id="lgChoices" role="group" aria-label="Available fields"></div>
    <div class="row between lg-foot">
      <span class="muted" id="lgPageCount"></span>
      <div class="row">${button('Previous','','id="lgPrev"','small ghost')}${button('Next','','id="lgNext"','small ghost')}</div>
    </div>
  </div>
  <div class="lg-panel">
    <div class="row between lg-title"><h2 id="lgTotal"></h2>
      <div class="row">${button('Custom','edit',`id="lgCustom" ${lock}`,'small')}
      ${button('Defaults','reset',`id="lgDefaults" ${lock}`,'small ghost')}
      ${button('Clear','',`id="lgClear" ${lock}`,'small ghost')}</div>
    </div>
    <div class="row between lg-filters muted"><span>Export order</span><span>Last reading</span></div>
    <div class="lg-list" id="lgSelected" role="group" aria-label="Selected columns"></div>
    <div class="lg-foot muted">${active() ? 'Stop logging to change the columns or file format.' :
      'Missing readings leave an empty cell in CSV and null in JSON.'}</div>
  </div>`;
  $('#lgFormat').disabled = active();
  $('#lgSearch').oninput = e => {draft.query=e.target.value; draft.page=0; renderChoices();};
  $('#lgGroup').onchange = e => {draft.group=e.target.value; draft.page=0; renderChoices();};
  $('#lgPrev').onclick = () => {draft.page--; renderChoices();};
  $('#lgNext').onclick = () => {draft.page++; renderChoices();};
  $('#lgCustom').onclick = customFields;
  $('#lgDefaults').onclick = () => {
    draft.fields = new Set(options.defaults);
    renderChoices(false); renderSelected();
  };
  $('#lgClear').onclick = () => {draft.fields.clear(); renderChoices(false); renderSelected();};
  renderChoices();
  renderSelected();
}

async function loadAudit(save = false) {
  const {audit, jsonl} = await api('audit');
  const {event_count, tx_bytes, rx_bytes, sha256} = audit.span;
  const skipped = audit.metadata.discarded_events || 0;
  $('#lgAuditDetails').innerHTML = `<div class="lg-facts">
    <span>Events <strong>${num(event_count)}</strong></span>
    <span>Received <strong>${num(rx_bytes)} B</strong></span>
    <span>Sent <strong>${num(tx_bytes)} B</strong></span>
    <span>As of <strong>${esc(new Date().toLocaleTimeString())}</strong></span>
  </div>
  ${skipped ? message(`${num(skipped)} earlier events were rotated out of this session.`,'warn') : ''}
  <details><summary>SHA-256 of traffic</summary><code>${esc(sha256)}</code></details>`;
  if (save) download('openmaxfire-traffic.jsonl', jsonl);
}

function liveFields() {
  const keys = [S.unit === 'F' ? 'board_temperature_f' : 'board_temperature_c',
    'current_heat_level', 'thermocouple_points',
    S.connection.profile === '2.02' ? 'exhaust_fan_count' : 'exhaust_fan_rpm',
    'convection_percent', 'ash_level'];
  return keys.map(k => [k, names.get(k) || names.get('telemetry.' + k)]);
}

function drawTrend() {
  const field = $('#lgMeasure').value;
  const data = review?.data;
  const points = data ? data.points :
    S.history.filter(p => p.time >= S.history.at(-1).time - 300000);
  const key = data ? 'value' : field;
  const values = points.map(p => p[key]).filter(Number.isFinite);
  const summary = data?.summary || {
    minimum:Math.min(...values), maximum:Math.max(...values),
    average:values.reduce((a,b) => a+b, 0) / values.length, count:values.length,
  };
  const timed = points.every((p,i) => Number.isFinite(p.time) && (!i || p.time >= points[i-1].time));
  const source = data ? review.name + ' · ' + plural(data.rows,'row') +
    (data.sampled ? ' · Chart sampled, statistics use all rows' : '') :
    (S.paused || !S.connection.connected ? 'Last readings' : 'Live readings') + ' · Last 5 minutes';
  $('#lgSource').textContent = source;
  $('#lgStats').textContent = summary.count ?
    'Low ' + compact(summary.minimum) + '   ·   Average ' + compact(summary.average) +
    '   ·   High ' + compact(summary.maximum) : '';
  $('#lgTrend').innerHTML = chart(points, key, '', '#25837c', timed ? 'time' : 'index');
}

function selectTrend(saved = null) {
  review = saved;
  const chooser = $('#lgMeasure');
  const entries = review ? review.data.measures.map(k => [k,readingName(k)]) : liveFields();
  chooser.innerHTML = entries.map(([k,name]) =>
    `<option value="${esc(k)}">${esc(name)}</option>`).join('');
  if (review) chooser.value = review.data.field;
  $('#lgLive').hidden = !review;
  drawTrend();
}

async function openLog(text, name, field) {
  const data = await api('log', {operation:'review', text, field});
  selectTrend({name, text, data});
}

function setupTrend() {
  $('#lgInspect').onclick = () => run(async () => {
    const data = await api('log', {operation:'export'});
    await openLog(data.text, 'Recording as of ' + new Date().toLocaleTimeString());
  });
  $('#lgOpen').onclick = () => $('#lgInput').click();
  $('#lgInput').onchange = e => {
    const file = e.target.files[0];
    e.target.value = '';
    if (file) run(async () => openLog(await fileText(file), file.name));
  };
  $('#lgLive').onclick = () => selectTrend();
  $('#lgMeasure').onchange = e => {
    if (!review) return drawTrend();
    const field = e.target.value;
    e.target.value = review.data.field;
    run(() => openLog(review.text, review.name, field));
  };
  selectTrend();
}

export async function renderLogs() {
  const data = await api('log', {operation:'fields'});
  rememberLog(data);
  const defaults = data.default_fields;
  const known = new Set(data.available_fields);
  // Put common readings before the hundreds of individual byte selectors.
  const common = data.available_fields.filter(k => !k.includes('.') ||
    /^(telemetry|alarms|physical_inputs|operating_state|flue_monitor|flue_log_fields|ash_estimate)\./.test(k));
  const available = [...new Set([...defaults, ...common, ...data.available_fields])];
  options = {available, known, defaults, presets:data.presets};
  if (!draft || draft.session !== S.connection.session_id) {
    const fields = data.state === 'idle' ? data.presets.essentials : data.fields;
    draft = {session:S.connection.session_id, fields:new Set(fields), format:data.format,
             name:'', query:'', group:'any', page:0};
  } else if (active()) {
    draft.fields = new Set(data.fields);
    draft.format = data.format;
  }
  toolbarKey = null;
  const source = S.connection.simulated ? 'Simulator' : 'Serial';
  view(`<div id="lgPage" class="lg-page stack">
    <section class="card lg-recorder">
      <div class="row between">
        <div class="row"><span class="lg-mark">${icon('database',21)}</span>
          <div><div class="row"><h2>Record readings</h2><span id="lgState"></span></div>
          <div class="lg-source muted">${esc(source)} · ${esc(S.connection.profile)} · <span id="lgCount" aria-live="polite"></span></div></div>
        </div>
        <div class="row lg-commands">
          <select id="lgFormat" aria-label="Log format">${['csv','json','jsonl'].map(fmt=>
            `<option value="${fmt}" ${draft.format===fmt?'selected':''}>${fmt.toUpperCase()}</option>`).join('')}</select>
          <div class="row" id="lgActions"></div>
        </div>
      </div>
      <div class="row between lg-sub">
        <div class="row" id="lgPresets" role="group" aria-label="What to record">
          ${Object.keys(data.presets).map(k => button(presetNames[k], '', `data-preset="${k}"`, 'small')).join('')}
        </div>
        <label class="row muted">File name
          <input id="lgName" value="${esc(draft.name)}" maxlength="100" placeholder="Use date and time">
        </label>
      </div>
      <div class="muted lg-source" id="lgHint"></div>
    </section>
    ${card('Trends', `<div class="stack">
      <div class="row between"><select id="lgMeasure" aria-label="Reading to plot"></select>
      <span id="lgStats" class="muted"></span></div>
      <div id="lgTrend"></div>
      <div class="row between"><span class="muted" id="lgSource"></span>
      ${button('Back to live', 'pulse', 'id="lgLive" hidden', 'small')}</div></div>`,
      `<div class="row">${button('View recording','chart','id="lgInspect"','small')}
      ${button('Open log','upload','id="lgOpen"','small')}
      <input id="lgInput" type="file" hidden accept=".csv,.txt,.json,.jsonl,.ndjson"></div>`)}
    <details class="card lg-details">
      <summary>Choose individual readings <span class="muted" id="lgColumnCount"></span></summary>
      <section class="lg-columns" id="lgColumns" aria-label="Log columns"></section>
    </details>
    ${card('Serial audit', `<div class="stack">
      <div class="muted">Use this JSONL file for replay. The audit includes raw traffic and can contain controller identifiers.</div>
      <div id="lgAuditDetails"></div></div>`,
      `<div class="row">${button('Refresh','refresh','id="lgAuditRefresh"','small')}${button('Download JSONL','download','id="lgAuditDownload"','small')}</div>`)}
    </div>`);
  $('#lgFormat').onchange = e => {draft.format=e.target.value;};
  $('#lgName').oninput = e => {draft.name=e.target.value;};
  $('#lgPresets').onclick = e => {
    const key = e.target.closest('button')?.dataset.preset;
    if (!key || active()) return;
    draft.fields = new Set(data.presets[key]);
    renderChoices(false);
    renderSelected();
  };
  setupTrend();
  $('#lgAuditRefresh').onclick = () => run(() => loadAudit());
  $('#lgAuditDownload').onclick = () => run(() => loadAudit(true));
  renderColumns();
  await loadAudit();
}

let recording;
const metrics = [
  ['exhaust_fan_rpm','Exhaust fan','rpm','#d86629'],
  ['board_temperature_c','Board temperature','°C','#d86629'],
  ['thermocouple_points','Thermocouple','points','#25837c'],
  ['target_heat_level','Selected level','level','#536d9c'],
  ['current_heat_level','Current level','level','#536d9c'],
];

function elapsed(t) {
  if (!Number.isFinite(t)) return '—';
  const secs = Math.floor(t);
  const pad = x => String(x).padStart(2, '0');
  return (secs >= 3600 ? Math.floor(secs / 3600) + ':' : '') +
    pad(Math.floor(secs / 60) % 60) + ':' + pad(secs % 60);
}

function stamp(utc) {
  const ms = Date.parse(utc);
  return Number.isFinite(ms) ? new Date(ms).toISOString().slice(0, 19).replace('T',' ') : '—';
}

function findings(data) {
  const notes = [];
  if (!data.parsed_frames) notes.push('No complete incoming frames were recorded.');
  else {
    if (!data.snapshot.profile_key) notes.push('The capture does not establish an exact firmware profile.');
    if (!data.snapshot.fresh) notes.push('Readings had expired by the end of the recording.');
    if (data.last_monotonic_ns == null) notes.push('Timing is unavailable. Samples are shown in capture order.');
    if (data.history_sampled) notes.push('The chart uses a selection of 1,024 points. Short changes may be omitted.');
  }
  if (data.malformed_lines) notes.push(`Skipped ${plural(data.malformed_lines, 'malformed line')}.`);
  if (data.trailing_bytes_hex) notes.push(`The last frame is incomplete (${plural(data.trailing_bytes_hex.length / 2, 'byte')}).`);
  if (data.session_metadata.discarded_events > 0) notes.push('The audit retained only the last part of the session.');
  return notes.length ? message(notes.join(' '), 'warn') : '';
}

function plotReplay(data) {
  const history = data.history;
  if (!history.length) return;
  const timed = history.some(p => Number.isFinite(p.elapsed_seconds));
  const choices = metrics.filter(([key]) => history.some(p => Number.isFinite(p[key])));
  const selector = $('#rpMetric');
  const steps = $('#rpStep');
  const graph = $('#rpChart');
  const max = history.length - 1;
  selector.innerHTML = choices.map(([key,name]) => `<option value="${key}">${name}</option>`).join('');
  selector.hidden = !choices.length || !timed;
  steps.max = max;
  steps.value = max;
  steps.disabled = max === 0;

  function inspect(index) {
    const p = history[index];
    steps.value = index;
    $('#rpBack').disabled = index === 0;
    $('#rpForward').disabled = index === max;
    const when = timed ? elapsed(p.elapsed_seconds) : `#${index + 1}`;
    $('#rpWhen').textContent = when;
    steps.setAttribute('aria-valuetext', `Sample ${index + 1} of ${max + 1}, ${when}`);
    const cells = [
      ['State', p.phase ? label(p.phase) : '—'],
      ['Current level', p.current_heat_level],
      ['Selected level', p.target_heat_level],
      ['Board', p.board_temperature_c == null ? '—' : p.board_temperature_c + ' °C'],
      ['Exhaust fan', p.exhaust_fan_rpm == null ? '—' : num(p.exhaust_fan_rpm) + ' rpm'],
      [data.snapshot.data_format === '04' ? 'Held mask' : 'Alarm byte', hex(p.alarm)]
    ];
    $('#rpValues').innerHTML = cells.map(([key,value])=>
      `<div><span>${key}</span><strong>${esc(value ?? '—')}</strong></div>`).join('');
    const marker = $('#rpMarker');
    if (marker) {
      const first = history.find(x => Number.isFinite(x.elapsed_seconds))?.elapsed_seconds;
      const total = history[max].elapsed_seconds - first;
      marker.hidden = !Number.isFinite(p.elapsed_seconds);
      marker.style.left = `${total > 0 ? 100 * (p.elapsed_seconds - first) / total : 100 * index / max}%`;
    }
  }

  function draw() {
    const series = choices.find(([key]) => key === selector.value);
    graph.hidden = !timed || !series;
    if (!graph.hidden) {
      const [key, ,unit,color] = series;
      graph.innerHTML = chart(history, key, unit, color, 'elapsed_seconds');
      $('.plot-area', graph)?.insertAdjacentHTML('beforeend','<span id="rpMarker" aria-hidden="true"></span>');
    }
    inspect(Number(steps.value));
  }

  selector.onchange = draw;
  steps.oninput = () => inspect(Number(steps.value));
  $('#rpBack').onclick = () => inspect(Math.max(0, Number(steps.value) - 1));
  $('#rpForward').onclick = () => inspect(Math.min(max, Number(steps.value) + 1));
  draw();
}

function replaySummary(data) {
  const {snapshot, history, alarm_history:alarms} = data;
  const fields = [
    ['Elapsed', elapsed(history.at(-1)?.elapsed_seconds)],
    ['Decoded frames', num(data.parsed_frames)],
    ['Final state', snapshot.operating_state?.label || '—'],
    ['Alarm observations', num(alarms.length)],
  ];
  const stats = `<div class="rp-stats">${fields.map(([name,value])=>
    `<div><span>${name}</span><strong>${esc(value)}</strong></div>`).join('')}</div>`;
  const plot = history.length ? card('Recorded readings', `<div id="rpChart"></div>
    <div class="rp-controls">
      ${button('', 'minus', 'id="rpBack" aria-label="Previous sample"', 'small square')}
      <input type="range" id="rpStep" min="0" step="1" aria-label="Inspect recording">
      ${button('', 'plus', 'id="rpForward" aria-label="Next sample"', 'small square')}
      <output for="rpStep" id="rpWhen" class="mono"></output>
    </div>
    <div id="rpValues"></div>`,
    '<select aria-label="Recorded trend" id="rpMetric"></select>') : '';
  const phases = history.flatMap((point,i) => {
    if (!point.phase || point.phase === history[i-1]?.phase) return [];
    return [[point.elapsed_seconds == null ? '#' + (i+1) : elapsed(point.elapsed_seconds),
      esc(label(point.phase)), esc(point.target_heat_level ?? '—')]];
  });
  const alarmRows = alarms.map(a => [
    esc(stamp(a.observed_utc)), esc(a.source), hex(a.raw), hex(a.indicator_mask),
    a.after_gap ? pill('After gap','warn') : '—',
  ]);
  const changes = `<div class="rp-tables">
    ${card('State changes', phases.length ? table(['Offset','State','Selected level'],phases) :
      '<span class="muted">No operating state was recorded.</span>')}
    ${card('Alarm history', alarmRows.length ?
      table(['Time (UTC)','Source','Byte','Held mask','Gap'],alarmRows) :
      '<span class="muted">No alarm samples could be identified.</span>')}
  </div>`;
  const readings = data.readings.map(r => [esc(r.label),esc(compact(r.value)),esc(r.unit),esc(r.source),
      esc(r.raw ?? '—'),r.stale ? pill('Stale','warn') : (r.age_seconds == null || data.last_monotonic_ns == null ? '—' : r.age_seconds.toFixed(2))]);
  const details = readings.length ? `<details class="card rp-final">
      <summary>Final readings · ${num(readings.length)}</summary>
      ${table(['Reading','Value','Unit','Source','Raw','Age (s)'], readings)}
    </details>` : '';
  return stats + findings(data) + plot + changes + details;
}

async function loadRecording(name, text) {
  const {connection, session_features, ...data} = await api('replay', {text});
  recording = {name, data};
  await renderReplay();
}

export async function renderReplay() {
  const fileInput = '<input id="rpInput" type="file" accept=".jsonl,.ndjson,.txt" hidden>';
  const upload = button(recording ? 'Open another' : 'Choose JSONL', 'upload', 'id="rpOpen"',
    recording ? '' : 'primary');
  if (!recording) {
    view(`<div class="lg-page stack">
      <section id="rpDrop" class="card">
        <span class="rp-icon">${icon('history',32)}</span>
        <h2>Open a recording</h2>
        <p>Drop a serial capture or audit here to review recorded readings, state changes and alarm history.</p>
        ${fileInput}${upload}
        <small>Raw traffic JSONL · Up to 24 MiB</small>
      </section>
      ${card('Session audit', `<div class="row between">
        <span class="muted">Review the traffic already captured from this session.</span>
        ${button('Replay session audit','history','id="rpAudit"')}</div>`)}
      <div class="lg-note">${icon('shield',16)} Replay reads a local copy. The current connection and its polling settings stay unchanged.</div>
    </div>`);
    $('#rpAudit').onclick = () => run(async()=>{
      const {jsonl} = await api('audit');
      await loadRecording('Session audit', jsonl);
    });
    const drop = $('#rpDrop');
    drop.ondragover = e => { e.preventDefault(); drop.classList.add('lg-drag'); };
    drop.ondragleave = () => drop.classList.remove('lg-drag');
    drop.ondrop = e => {
      e.preventDefault();
      drop.classList.remove('lg-drag');
      openFile(e.dataTransfer.files);
    };
  } else {
    const {name, data} = recording;
    const source = data.session_metadata.simulated === true ? 'Recorded simulator' : 'Recorded traffic';
    const firmware = data.snapshot.firmware_version;
    const identity = firmware ? `Firmware ${firmware} · Format ${data.snapshot.data_format}` : 'Profile unconfirmed';
    view(`<div class="lg-page stack">
      <section class="card rp-file">
        <div class="row between">
          <div class="rp-name">${pill(source)}<strong>${esc(name)}</strong></div>
          <div class="row">
            ${fileInput}${upload}
            ${button('Export summary','download','id="rpSave"','primary')}
            ${button('','x','id="rpClear" title="Close recording" aria-label="Close recording"','square ghost')}
          </div>
        </div>
        <div class="lg-sub muted">
          ${esc(identity)} · ${num(data.rx_bytes)} bytes received · Last frame ${esc(stamp(data.snapshot.observed_utc))} UTC
        </div>
      </section>
      ${replaySummary(data)}
    </div>`);
    $('#rpSave').onclick = () => download('openmaxfire-replay.json', data);
    $('#rpClear').onclick = () => run(async()=>{recording=null; await renderReplay();});
    plotReplay(data);
  }
  function openFile(files) {
    if (!files.length) return;
    run(async () => {
      if (files.length !== 1) throw new Error('Choose one recording at a time.');
      const file = files[0];
      await loadRecording(file.name, await fileText(file));
      toast('Recording opened.');
    });
  }
  $('#rpOpen').onclick = () => $('#rpInput').click();
  $('#rpInput').onchange = e => { openFile([...e.target.files]); e.target.value=''; };
}
