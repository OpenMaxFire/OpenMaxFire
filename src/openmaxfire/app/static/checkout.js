import {
  api, S, $, esc, icon, button, pill, modal, closeModal, toast, download, fileText,
  view, message, run,
} from './ui.js';

const outcomes = {
  pass: ['Passed', 'good', 'check'],
  fail: ['Failed', 'bad', 'x'],
  indeterminate: ['Unclear', 'warn', 'alert'],
  not_run: ['Not run', '', 'minus'],
};
const kinds = {
  verification: 'Verification', passive: 'Input', manual: 'Operator', actuator: 'Output',
};
const sources = {
  simulated: 'Simulator', synthetic: 'Synthetic demonstration', live_read_only: 'Read-only session',
  mixed: 'Readings and recorded evidence', offline: 'Recorded evidence',
  offline_input: 'Recorded input', offline_observation: 'Operator observation',
  offline_sequence: 'Recorded sequence', none: 'No evidence',
};
const numberText = n => String(n).padStart(2, '0');
const status = result => pill(...outcomes[result].slice(0, 2));
const options = fields => Object.entries(fields).map(
  ([key, text]) => `<option value="${esc(key)}">${esc(text)}</option>`
).join('');
const disabled = when => when ? ' disabled' : '';

const sections = [
  [1, 3, 'Connection and settings'],
  [4, 10, 'Buttons and lights'],
  [11, 14, 'Door and ash drawer'],
  [15, 19, 'Burn plates and pump'],
  [20, 24, 'Room fan'],
  [25, 32, 'Temperature and trim knobs'],
  [33, 37, 'Thermostat, wiring and fuel'],
  [38, 45, 'Automatic checks'],
];
const sectionName = n => sections.find(([lo, hi]) => n >= lo && n <= hi)[2];
const asText = n => numberText(n) + ' of 45';

function hint(row) {
  if (row.outcome === 'indeterminate') {
    if (row.number === 18 || row.number === 19) return 'Check your pump observation against a fresh feedback reading.';
    return ['pass', 'fail'].includes(row.observations.register_outcome) ? 'The reading and the observation disagree. Check them again together.' :
      'There isn’t enough evidence to decide. Review the reading before trying again.';
  }
  if (row.outcome !== 'fail') return '';
  if (row.number === 16) return 'At least one drive signal is still on. This reading cannot show actual motor movement.';
  if (row.kind === 'passive') {
    return 'The switch or button was in a different state when sampled. Recheck that position before assuming a fault.';
  }
  return 'Review this item from the service guide — ' + row.failure_hint + '.';
}

function checkTitle(row) {
  const n = row.number;
  if (n >= 20 && n <= 23) return 'Room fan at ' + (n - 19) * 25 + '%';
  if (n === 24) return 'Room fan off';
  if (n === 25) return 'Control board temperature';
  if (n >= 26 && n <= 31) {
    return (n < 29 ? 'Fan' : 'Feed') + ' knob · ' + ['left', 'right', 'center'][(n - 26) % 3];
  }
  return row.title;
}

function goal(row) {
  const n = row.number;
  if (n === 9 || n === 10) return 'Did all the front panel lights turn ' + (n === 9 ? 'on?' : 'off?');
  if (n === 15) return 'Did the plate motor run?';
  if (n === 17) return 'Were the plates in the burn position?';
  if (n === 18 || n === 19) return 'Did the air pump ' + (n === 18 ? 'run?' : 'stop?');
  if (n === 24) return 'Did the room fan stop?';
  if (n === 32) return 'Was the thermocouple connected?';
  if (n >= 38) return 'Review a recorded test for ' + row.title.toLowerCase() + '.';
  if (n === 25) return 'Does the control board temperature look reasonable?';
  if (n >= 26 && n <= 31) {
    return 'Is the ' + (n < 29 ? 'fan' : 'feed') + ' knob settled ' +
      ['all the way left?', 'all the way right?', 'in the middle click?'][(n - 26) % 3];
  }
  if (n >= 20 && n <= 23) return 'Did the room fan run at ' + (n - 19) * 25 + '% power?';
  if (n === 35) return 'Has a qualified technician confirmed the power inlet wiring?';
  if (n === 16) return 'Both plate drive signals should be off. This cannot confirm that the motor stopped.';
  if (n >= 5 && n <= 8) return 'Expected reading · Only the ' + ['ON', 'OFF', 'UP', 'DOWN'][n - 5] + ' button was pressed.';
  if (row.kind === 'passive') return 'Expected reading · ' + row.title;
  return row.instruction;
}

function stageList(rows) {
  return rows.map(r => `<div class="co-stage"><span>${numberText(r.number)} &nbsp; ${esc(r.title)}</span>
    ${status(r.outcome)}${hint(r) ? `<div class="co-help">${esc(hint(r))}</div>` : ''}</div>`).join('');
}

function openReport(result) {
  const date = new Date().toISOString().slice(0, 10);
  const filename = 'checkout-' + result.report.source + '-' + date;
  modal('Checkout report', `<div class="stack co-dialog">
    <div class="row co-report-actions">
      ${button('Print or save PDF', 'file', 'id="coPrint"', 'primary')}
      ${button('Save text', 'download', 'id="coSaveText"')}
      ${button('Save JSON', 'download', 'id="coSaveJSON"')}
    </div>
    <pre id="coPaper">${esc(result.print_text)}</pre>
  </div>`);
  $('#coSaveText').onclick = () => download(filename + '.txt', result.print_text);
  $('#coSaveJSON').onclick = () => download(filename + '.json', result.report);
  $('#coPrint').onclick = () => {
    // A dialog is in the top layer and scroll-clipped in some print engines.
    const copy = document.createElement('pre');
    copy.id = 'coPrintCopy';
    copy.textContent = result.print_text;
    document.body.appendChild(copy);
    closeModal();
    try { window.print(); }
    finally { copy.remove(); openReport(result); }
  };
}

function summary(data) {
  const { counts, report } = data;
  const metrics = Object.entries(outcomes).map(([key, [text, , glyph]]) =>
    `<button type="button" class="co-metric co-${key}" data-outcome="${key}" aria-pressed="false">
      <span class="co-glyph">${icon(glyph, 15)}</span>
      <span><strong>${esc(counts[key])}</strong>${esc(text)}</span>
    </button>`
  ).join('');
  const segments = Object.keys(outcomes).map(key =>
    `<i class="co-${key}" style="width:${esc(100 * counts[key] / counts.listed)}%"></i>`
  ).join('');
  const source = report ? sources[report.source] : 'Catalog only';
  const host = report?.bixcheck ? `BixCheck ${report.bixcheck}` : 'No paired BixCheck';
  return `<section class="card co-summary" aria-label="Checkout progress">
    <div class="co-totals">
      <div class="co-progress">
        <div class="row between"><strong>${esc(counts.executed)} of ${esc(counts.listed)}</strong>
        <span class="muted">Checks run</span></div>
        <div class="co-track" aria-hidden="true">${segments}</div>
      </div>
      ${metrics}
    </div>
    <div class="co-context">
      ${icon(data.synthetic ? 'info' : 'shield', 16)}
      <strong>${esc(source)}</strong>
      ${report ? `<span>${esc(host)}</span>` : ''}
      <span>${data.synthetic ? 'Includes synthetic results. No stove was tested.' :
        'Physical output commands are disabled.'}</span>
    </div>
  </section>`;
}

function recent(row) {
  if (row.outcome === 'not_run') return '';
  const fields = [
    ['Source', sources[row.source] || row.source],
    ['Operator note', row.observations.operator_note],
    ['Duration', row.duration_seconds == null ? '' : `${row.duration_seconds.toFixed(2)} s`],
  ];
  const evidence = { ...row.observations };
  if (row.audit_span) evidence.audit_span = row.audit_span;
  return `<div class="co-recent">
    <strong>Latest result</strong>
    ${hint(row) ? `<div>${esc(hint(row))}</div>` : ''}
    ${row.outcome === 'fail' && row.kind === 'passive' ? `<div>Service hint · ${esc(row.failure_hint)}</div>` : ''}
    <dl>${fields.filter(([, value]) => value).map(([name, value]) =>
      `<dt>${esc(name)}</dt><dd>${esc(value)}</dd>`).join('')}</dl>
    <details><summary>View evidence</summary>
      ${row.message ? `<div>${esc(row.message)}</div>` : ''}
      <pre>${esc(JSON.stringify(evidence, null, 2))}</pre></details>
  </div>`;
}

function monitorReading(n) {
  const sample = S.status?.snapshot;
  const key = n === 25 ? 'CR04' : n < 29 ? 'CR09' : 'CR0A';
  const raw = sample?.controller_registers?.[key];
  if (S.failed || S.paused || !sample?.fresh || sample.profile_key !== S.connection.profile_key ||
      sample.stale_fields?.includes(key) || !raw) return '';
  const sensor = sample.telemetry;
  const value = parseInt(raw, 16);
  const display = n === 25 && sensor?.board_temperature_raw === value ?
    `${sensor.board_temperature_c} °C · ${sensor.board_temperature_f} °F` : `${value} (raw)`;
  return `<div class="row between co-instruction"><span>Last monitor reading · ${esc(key)}</span>
    <strong>${esc(display)}</strong></div>`;
}

function controls(row, simulated) {
  const n = row.number;
  const timed = n >= 38;
  const output = row.kind === 'actuator';
  const canRead = row.kind === 'verification' || row.kind === 'passive';
  const canObserve = !timed && row.kind !== 'verification';
  const pump = n === 18 || n === 19;
  const question = n === 25 ? 'Is the board temperature plausible?' :
    n >= 26 && n <= 31 ? 'Has the knob settled in the requested position?' :
    n === 32 ? 'Is the thermocouple connected?' : 'Did you observe the requested condition?';
  let html = '';
  if (timed) {
    const register = n <= 40 ? 'CR05' : n === 45 ? 'CR07' : n <= 42 ? 'SCAN, CR03 and CR06' : 'CR06';
    html += `<div class="co-help">Supply ${esc(register)} readings as a JSON array of
      <code>elapsed_ms</code>, <code>register</code>, <code>value</code> and <code>fresh</code> records.
      ${n >= 41 && n <= 44 ? 'One trace grades both sides.' : ''}</div>
      <label class="field">Recorded trace
        <textarea id="coTrace" rows="4" spellcheck="false" class="mono"></textarea></label>
      <label class="field">Load a JSON file<input type="file" accept=".json,application/json" id="coFile"></label>`;
  } else if (canObserve) {
    if (n >= 25 && n <= 31) html += monitorReading(n);
    html += `<label class="field">${esc(question)}
      <select id="coAnswer">
        <option value="">Select observation…</option>
        <option value="yes">Yes</option><option value="no">No</option>
      </select></label>`;
    if (pump) html += `<label class="field">Recorded CR03 byte for manual grading
      <input id="coByte" type="number" min="0" max="255" step="1" placeholder="0–255"></label>
      <label class="co-tick"><input type="checkbox" id="coFresh">This reading is fresh</label>
      <div class="co-help">A pump pass needs a matching fresh reading. Simulation checks its own feedback.</div>`;
    if (n >= 25 && n <= 31) html += `<div class="co-help">Recording an answer also reads the current sensor value.</div>`;
  }
  html += `<label class="field">Note <textarea id="coNote" rows="2" placeholder="Optional observation or test conditions"></textarea></label>
    <div class="row co-buttons">
      ${canRead ? button('Read now', 'refresh', 'data-grade="read"', 'primary') : ''}
      ${canObserve ? button('Record observation', 'check', 'data-grade="manual"', canRead ? '' : 'primary') : ''}
      ${timed ? button('Grade trace', 'check', 'data-grade="manual"', 'primary') : ''}
      ${simulated && output && n !== 15 ?
        button(n >= 41 ? 'Use synthetic trace' : 'Run simulated output', 'play', 'data-grade="simulate"') : ''}
    </div>`;
  return html;
}

function detail(row, connection, demo, execute) {
  const timed = row.number >= 38;
  const output = row.kind === 'actuator';
  const simulated = connection.simulated && !connection.read_only;
  const canRun = connection.connected;
  const explanation = output ? 'Use recorded observations or the simulator. This app cannot activate stove hardware.' :
    row.kind === 'manual' ? 'Use an existing observation. Skip this check if you’re unsure.' :
    'Only read a cold, idle stove. A position mismatch alone does not diagnose a faulty part.';
  const warning = demo ? 'Recording a new result starts a fresh report. Export the demonstration first to keep it.' : '';
  modal(`${numberText(row.number)} · ${checkTitle(row)}`, `<div class="stack co-dialog">
    <div class="row between"><span class="muted">${esc(kinds[row.kind])}</span>${status(row.outcome)}</div>
    <div class="co-instruction">${esc(goal(row))}</div>
    ${recent(row)}
    ${canRun ? `<div class="co-help">${esc(explanation)}</div>${warning ? message(warning, 'warn') : ''}
      ${controls(row, simulated)}` : message('Connect to run or record a check.')}
  </div>`);
  if (!canRun) return;
  const root = $('.co-dialog');
  const file = $('#coFile', root);
  if (file) file.onchange = () => run(async () => {
    if (file.files[0]) $('#coTrace', root).value = await fileText(file.files[0]);
  });
  root.querySelectorAll('[data-grade]').forEach(node => {
    node.onclick = () => run(async () => {
      const mode = node.dataset.grade;
      const params = { mode, number: row.number, note: $('#coNote', root).value.trim() };
      if (mode === 'simulate') params.apply = true;
      const answer = $('#coAnswer', root)?.value;
      if (mode === 'manual' && timed) {
        const input = $('#coTrace', root).value;
        let trace;
        try { trace = JSON.parse(input); }
        catch { throw new Error('Enter or load a valid JSON trace.'); }
        params.observations = { trace: Array.isArray(trace) ? trace : trace?.trace };
      } else if (mode !== 'read' && !timed) {
        if (!answer) throw new Error('Choose Yes or No to record your observation.');
        params.observed = answer === 'yes';
        const byte = $('#coByte', root);
        if (mode === 'manual' && byte && byte.value) {
          if (!byte.checkValidity()) throw new Error('CR03 must be an integer between 0 and 255.');
          params.observations = { CR03: byte.valueAsNumber, fresh: $('#coFresh', root).checked };
        }
      }
      const result = await execute(params);
      closeModal();
      const updated = result.rows[row.number - 1];
      const [text, tone] = outcomes[updated.outcome];
      toast(`Check ${row.number} · ${text}`, tone);
    });
  });
}

export async function renderCheckout() {
  let data = await api('checkout', { mode: 'list' });
  let query = '', kind = '', outcome = '';
  const connection = S.connection;
  const connected = connection.connected;
  const canSimulate = connected && connection.simulated && !connection.read_only;
  let operator = data.report?.operator_id || '';

  async function execute(params) {
    data = await api('checkout', { operator, ...params });
    if (params.mode === 'reset') operator = query = kind = outcome = '';
    draw();
    return data;
  }

  function confirm(title, description, caption, params) {
    modal(title, `<div class="stack co-dialog">
      <div>${esc(description)}</div>
      <div class="row co-buttons">
        ${button('Cancel', '', 'id="coCancel"')}
        ${button(caption, '', 'id="coProceed"', params.mode === 'reset' ? 'danger' : 'primary')}
      </div></div>`);
    $('#coCancel').onclick = closeModal;
    $('#coProceed').onclick = () => run(async () => {
      await execute(params);
      closeModal();
    });
  }

  const report = () => run(async () => openReport(await api('checkout', {mode:'print', operator})));

  function guide(n) {
    if (n > 45) {
      const {pass, fail, indeterminate, not_run} = data.counts;
      modal('Checkout summary', `<div class="stack co-dialog">
        <b>${pass} passed · ${fail} failed · ${indeterminate} unclear · ${not_run} not run</b>
        ${data.synthetic ? message('Some results are examples. They do not verify a real stove.') : ''}
        ${stageList(data.rows.filter(r => ['fail','indeterminate'].includes(r.outcome)))}
        <div class="row co-buttons">${button('Back to list','','id="coDone"')}
        ${button('View report','file','id="coFinish"','primary')}</div></div>`);
      $('#coFinish').onclick = report;
      $('#coDone').onclick = closeModal;
      return;
    }

    const first = n <= 3, automatic = n >= 38, group = first || automatic;
    const previous = first ? 1 : automatic ? 37 : n === 4 ? 1 : n-1;
    const next = first ? 4 : automatic ? 46 : n+1;
    const row = data.rows[n - 1];
    const block = first ? data.rows.slice(0,3) : automatic ? data.rows.slice(37) : [row];
    const hasResult = block.every(r => r.outcome !== 'not_run');
    const passive = row.kind === 'passive';
    const caption = first ? 'Connection and settings' : automatic ? 'Automatic checks' : checkTitle(row);
    const label = first ? '1–3 of 45' : automatic ? '38–45 of 45' : asText(n);
    const primary = (text, action, iconName = 'check') =>
      button(text, iconName, `data-guided="${action}"`, 'primary');
    let body;
    if (group) {
      const intro = first ? 'The first three checks read the controller and verify the stored settings.' :
        canSimulate ? 'Try all eight fan, igniter and feed tests with sample readings. This replaces any results for checks 38–45.' :
          'Use individual test details to grade recorded measurements. This connection cannot run output tests.';
      body = `<p>${esc(intro)}</p><div>${stageList(block)}</div>
        <div class="row">${first ? primary('Check again','prepare','refresh') :
          canSimulate ? primary('Simulate all eight','automatic','play') : ''}
        ${automatic ? button('View individual tests','','id="coAutoList"') : ''}</div>`;
    } else {
      const manual = row.kind === 'manual' || row.kind === 'actuator';
      const pump = n === 18 || n === 19;
      let actions = '';
      if (canSimulate) actions += primary('Try example', 'practice', 'play');
      if (passive) actions += button('Read now', 'refresh', 'data-guided="read"', canSimulate ? '' : 'primary');
      if (manual) actions += button('Yes', 'check', 'data-guided="yes"', canSimulate ? '' : 'primary') +
        button('No', 'x', 'data-guided="no"');
      const explanation = canSimulate ?
        'Try an example with sample readings in a separate simulator.' + (manual ? ' Yes and No record your own answer.' : '') :
        manual ? 'Record only what you have already observed. Skip if unsure.' :
        'Read the current position. Only check a cold, idle stove. Skip anything you cannot confirm.';
      body = `<div class="row between"><b>${esc(sectionName(n))}</b>${status(row.outcome)}</div>
        <div class="co-instruction">${esc(goal(row))}</div>
        ${n >= 25 && n <= 31 ? monitorReading(n) : ''}
        <div class="co-help">${esc(explanation)}</div>
        ${pump ? '<div class="co-help">A pump pass also needs recorded feedback. Use individual test details to enter it.</div>' : ''}
        <label class="field">Note<input id="coGuideNote" placeholder="Optional" value="${esc(row.observations.operator_note || '')}"></label>
        <div class="row">${actions}</div>${recent(row)}`;
    }
    modal(caption, `<div class="stack co-dialog">
      <div class="co-guide-progress"><b>Check ${label}</b><progress max="45" value="${first ? 3 : automatic ? 45 : n}"></progress></div>
      ${body}
      <div class="row between co-guide-nav">
        ${button('Back','','id="coPrev"'+disabled(first),'ghost')}
        ${button('Pause guide','','id="coPause"','ghost')}
        ${button(hasResult ? (automatic ? 'Finish' : 'Next') : 'Skip','right','id="coNext"',hasResult?'primary':'')}
      </div></div>`);
    $('#coPrev').onclick = () => guide(previous);
    $('#coNext').onclick = () => guide(next);
    $('#coPause').onclick = () => {
      closeModal();
      toast('Completed checks are kept in this session.');
    };
    if ($('#coAutoList')) $('#coAutoList').onclick = () => {
      closeModal();
      query = kind = outcome = '';
      draw();
      $('[data-check="38"]').focus();
    };
    document.querySelectorAll('[data-guided]').forEach(b => {
      b.onclick = () => run(async () => {
        const action = b.dataset.guided;
        const params = {mode: action};
        if (action === 'automatic' || action === 'practice') params.apply = true;
        if (!group) {
          params.number = n;
          params.note = $('#coGuideNote').value.trim();
          if (action === 'yes' || action === 'no') {
            params.mode = 'manual';
            params.observed = action === 'yes';
          }
        }
        const original = $('.co-dialog');
        await execute(params);
        if (!original.isConnected || !$('#modal').open) return;
        // Never auto-skip an unclear reading or failure.
        if (!group && data.rows[n - 1].outcome === 'pass') {
          guide(next);
          toast('Check ' + n + ' passed' + (action === 'practice' ? ' in the example' : ''),'good');
        } else guide(n);
      });
    });
  }

  async function begin() {
    if (data.report?.source === 'synthetic' || data.rows.slice(0,3).some(r => r.outcome === 'not_run')) {
      await execute({mode:'prepare'});
      guide(1);
    } else {
      const next = data.rows.find(r => r.outcome === 'not_run');
      guide(next ? next.number : 1);
    }
  }

  function startGuide() {
    if (data.report?.source !== 'synthetic') return run(begin);
    modal('Start a guided checkout?', `<div class="stack co-dialog">
       <p>This replaces the sample report with a new check of your current simulator. Save the report first to keep it.</p>
       <div class="row co-buttons">${button('Cancel','','id="coCancel"')}
       ${button('Start guide','play','id="coBegin"','primary')}</div></div>`);
    $('#coCancel').onclick = closeModal;
    $('#coBegin').onclick = () => run(begin);
  }

  function filterRows() {
    const key = query.trim().toLowerCase();
    const match = row => !key || [
      row.number, numberText(row.number), row.title, checkTitle(row), row.instruction, row.key, row.observations.operator_note,
      sectionName(row.number),
      ...row.expectations.map(e => e.register),
    ].some(value => String(value ?? '').toLowerCase().includes(key));
    const shown = data.rows.filter(row =>
      (!outcome || row.outcome === outcome) && (!kind || row.kind === kind) && match(row));
    $('#coShown').textContent = `${shown.length} of ${data.rows.length}`;
    $('#coKind').value = kind;
    $('#coOutcome').value = outcome;
    document.querySelectorAll('#view [data-outcome]').forEach(node => {
      node.setAttribute('aria-pressed', String(node.dataset.outcome === outcome));
    });
    $('#coRows').innerHTML = shown.map((row, i) => `
      ${!i || sectionName(row.number) !== sectionName(shown[i-1].number) ?
        `<li class="co-section">${esc(sectionName(row.number))}</li>` : ''}
      <li>
      <button type="button" class="co-test co-${esc(row.outcome)}" data-check="${esc(row.number)}">
        <span class="co-number mono">${esc(numberText(row.number))}</span>
        <span class="co-title">${esc(checkTitle(row))}</span>
        <span class="co-kind">${esc(kinds[row.kind])}</span>
        <span class="co-status">${status(row.outcome)}</span>
        ${icon('right', 15)}
      </button></li>`).join('');
    if (!shown.length) {
      $('#coRows').innerHTML = `<li class="co-empty">No checks match these filters.
        ${button('Clear filters', '', 'id="coClear"', 'small')}</li>`;
      $('#coClear').onclick = () => {
        $('#coSearch').value = query = kind = outcome = '';
        filterRows();
      };
    }
  }

  function draw() {
    const demo = data.report?.source === 'synthetic';
    view(`<div class="stack co-page">
      <section class="card co-intro">
        <div class="row between">
          <div><h2>Guided checkout</h2>
            <p class="muted">${canSimulate ? 'Practice one check at a time or try all 45 with sample readings.' :
              connected ? 'Work through a cold stove check. You can skip any item.' : 'Connect to run checks. You can still review this list.'}</p>
          </div>
          <div class="row">
            ${button(!demo && data.counts.executed ? data.counts.not_run ? 'Continue guide' : 'Review guide' : 'Start guide',
              'play', 'id="coGuide"' + disabled(!connected), 'primary')}
            ${canSimulate ? button('Full simulation', 'play', 'id="coDemo"') : ''}
          </div>
        </div>
        <div class="row between co-actions">
          <label class="co-operator">Operator<input id="coOperator" value="${esc(operator)}" placeholder="Your name or initials"></label>
          <div class="row">
            ${button('View report', 'file', 'id="coReport"' + disabled(!data.report))}
            ${button('Export JSON', 'download', 'id="coExport"' + disabled(!data.report))}
            ${button('Reset', 'reset', 'id="coReset"' + disabled(!data.counts.executed), 'ghost')}
          </div>
        </div>
      </section>
      ${summary(data)}
      <section class="card co-list" aria-label="Factory checks">
        <div class="row between co-batch">
          <div><h2>Individual checks</h2>
            <span class="co-help">A quick read tests all current inputs. Opposite switch positions can’t both pass at once.</span></div>
          <div class="row">
            ${button('Run read checks', 'refresh', 'id="coRead"' + disabled(!connected), 'small')}
            ${canSimulate ? button('Automatic checks', 'play', 'id="coAutomatic"', 'small') : ''}
          </div>
        </div>
        <div class="row between co-filters">
          <div class="row"><h2>Test list</h2><span id="coShown" class="muted" aria-live="polite"></span></div>
          <div class="row co-filter-inputs">
            <label class="co-search">${icon('search', 16)}
              <input id="coSearch" type="search" aria-label="Find a test" placeholder="Search tests" value="${esc(query)}"></label>
            <select id="coKind" aria-label="Filter by test type">
              <option value="">All types</option>${options(kinds)}</select>
            <select id="coOutcome" aria-label="Filter by result">
              <option value="">All results</option>${options(Object.fromEntries(
                Object.entries(outcomes).map(([key, values]) => [key, values[0]])))}</select>
          </div>
        </div>
        <ul id="coRows"></ul>
      </section>
    </div>`);
    $('#coGuide').onclick = startGuide;
    $('#coReport').onclick = report;
    if ($('#coAutomatic')) $('#coAutomatic').onclick = () => {
      if (demo) confirm('Start a new report?', 'This replaces the sample report with just eight automatic examples.',
        'Simulate eight checks', {mode: 'automatic', apply:true});
      else guide(38);
    };
    $('#coOperator').oninput = event => { operator = event.target.value.trim(); };
    $('#coRead').onclick = () => {
      if (demo) confirm('Start a new report?', 'This replaces the synthetic results with read-only checks of the active session.',
        'Run read checks', { mode: 'read' });
      else run(async () => { await execute({ mode: 'read' }); });
    };
    if (canSimulate) $('#coDemo').onclick = () => confirm('Run all 45 simulated checks?',
      'This replaces the current report with synthetic inputs, operator answers and timed traces. The active controller is unchanged.',
      'Run simulation', { mode: 'simulate', apply: true });
    $('#coExport').onclick = () => run(async () => {
      const { report } = await api('checkout', { mode: 'report', operator });
      if (!report) throw new Error('No report is available to export.');
      download(`checkout-${report.source}-${new Date().toISOString().slice(0, 10)}.json`, report);
    });
    $('#coReset').onclick = () => confirm('Reset the report?',
      'Clear the current results and notes. Export the report first if you need a copy. Controller settings are unchanged.',
      'Reset report', { mode: 'reset', operator: '' });
    $('#coSearch').oninput = event => { query = event.target.value; filterRows(); };
    $('#coKind').onchange = event => { kind = event.target.value; filterRows(); };
    $('#coOutcome').onchange = event => { outcome = event.target.value; filterRows(); };
    document.querySelectorAll('#view [data-outcome]').forEach(node => {
      node.onclick = () => { outcome = outcome === node.dataset.outcome ? '' : node.dataset.outcome; filterRows(); };
    });
    $('#coRows').onclick = event => {
      const node = event.target.closest('[data-check]');
      if (node) detail(data.rows[Number(node.dataset.check) - 1], connection, demo, execute);
    };
    filterRows();
  }

  draw();
}
