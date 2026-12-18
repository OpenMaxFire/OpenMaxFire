import {
  api, S, $, esc, label, icon, button, card, table, pill, modal, closeModal, toast,
  download, fileText, view, message, run,
} from './ui.js';

const captions = {
  convection_tc_25_percent: 'TC at 25% fan',
  convection_tc_100_percent: 'TC at 100% fan',
  ratio_ash_trimpot_mode: 'Ratio / ash trimpot mode',
  disable_auto_restart: 'Disable auto restart',
  lean_burn_threshold_percent: 'Lean burn threshold (%)',
  lean_burn_fan_percent: 'Lean burn fan (%)',
  lean_burn_feed_percent: 'Lean burn feed (%)',
};

function title(name, bank = false) {
  const parts = name.split('.');
  const heading = bank && parts[0].startsWith('fuel_') ? `Fuel ${parts[0].slice(-1).toUpperCase()} · ` : '';
  const key = heading || parts[0].startsWith('fuel_') ? parts.slice(1).join('_') : name;
  return heading + (captions[key] || label(key.replace(/_percent$/, ' (%)')));
}

const display = value => typeof value === 'boolean' ? (value ? 'Yes' : 'No') : String(value);
const count = (n, noun) => `${n} ${noun}${n === 1 ? '' : 's'}`;
const problem = check => check.issues.map(i => message(i.message, 'bad')).join('');
const asyncClick = (id, fn) => { $(id).onclick = () => run(fn); };

function checksum(state) {
  const sum = state.checksum;
  return `<div class="row cfg-meta">
    ${pill(sum.valid ? 'Checksum valid' : 'Check EEPROM', sum.valid ? 'good' : 'bad')}
    <span class="mono">${esc(sum.stored)}</span>
    ${sum.valid ? '' : `<span>Expected ${esc(sum.calculated ?? 'unknown')}</span>`}
    <span class="muted">Format ${esc(state.image_format)} · 256 bytes</span></div>`;
}

async function saveBackup() {
  const data = await api('backup');
  download(`openmaxfire-${data.firmware_version}-backup.json`, data.document);
  toast('Backup downloaded');
}

function changeTable(changes) {
  return table(['Address', 'Setting', 'Before', 'After'], changes.map(row => [
    `<span class="mono">${esc(row.address)}</span>`,
    esc(row.fields.map(f => title(f, true)).join(', ') || 'Unmapped byte'),
    `<span class="mono muted">${esc(row.before)}</span>`,
    `<strong class="mono">${esc(row.after)}</strong>`,
  ]));
}

function receipt(data) {
  const result = data.execution;
  const ok = data.applied || result.outcome === 'no_changes';
  modal(ok ? 'Simulator verified' : 'Change incomplete', `<div class="stack">
    ${message(result.message, ok ? 'good' : 'bad')}
    ${result.observed_checksum ? `<div>Readback checksum <strong class="mono">${esc(result.observed_checksum)}</strong></div>` : ''}
    ${data.applied ? `<div class="row">${button('Save verification', 'download', 'id="cfg-proof"', 'small')}</div>` : ''}
    ${data.applied && data.field_changes.length ? `<details><summary>Verified changes</summary>
      <div class="cfg-diff">${detailTable(data.field_changes, ['Setting','Before','Readback'])}</div></details>` : ''}
    ${result.recovery_required ? message('Some bytes may have changed. Use the original pre-change backup under Backups to check recovery.', 'warn') : ''}
    ${data.backup_document ? `<div class="row between"><span>Saved before this operation</span>
      ${button('Download backup', 'download', 'id="cfg-saved"')}</div>` : ''}
  </div>`);
  if (data.applied) {
    $('#cfg-proof').onclick = () => download(`verified-${data.plan.intent}-${data.firmware_version}.json`, {
      firmware_version:data.firmware_version, simulated:data.simulated, intent:data.plan.intent,
      source_sha256:data.source_sha256, target_sha256:data.plan.target_sha256,
      field_changes:data.field_changes, execution:data.execution,
    });
  }
  if (data.backup_document) {
    $('#cfg-saved').onclick = () => download(`before-${data.plan.intent}-${data.firmware_version}.json`, data.backup_document);
  }
}


function loadedBackup(data) {
  const source = data.loaded_backup;
  if (!source) return '';
  const rows = source.fields.map(f => [esc(title(f.name, true)), esc(withUnit(f.value, f.unit))]);
  return `<div>${checksum(source)}
    ${rows.length ? `<details><summary>All values in the loaded backup</summary>
      <div class="cfg-diff">${table(['Setting', 'Saved'], rows)}</div></details>` : ''}
    <small class="muted cfg-wrap">SHA-256 · ${esc(source.sha256)}</small></div>`;
}

async function review(page, action, params) {
  const session = S.connection.session_id;
  const data = await api(action, params);
  if (S.page !== page || S.connection.session_id !== session) return;
  if (!data.preflight.valid) {
    modal('Change blocked', `<div class="stack">${problem(data.preflight)}${loadedBackup(data)}</div>`);
    return;
  }
  const plan = data.plan;
  const names = {update: 'Review changes', restore: 'Review restore', recover: 'Review recovery',
    repair_checksum: 'Recheck checksum'};
  const canApply = data.simulated && !S.connection.read_only && plan.operations.length > 0;
  const repair = plan.intent === 'repair_checksum';
  const discarded = working?.session === session && working.draft.size && action !== 'edit';
  modal(names[plan.intent], `<div class="stack">
    ${loadedBackup(data)}
    ${data.bank ? `<b>${data.bank === 'both' ? 'Fuel A and Fuel B' : 'Fuel ' + esc(data.bank)} · calculated adjustments</b>` : ''}
    <div class="row between">${pill(count(plan.changes.length, 'changed byte'))}
      <span class="mono">${esc(plan.source_checksum)} → ${esc(plan.target_checksum)}</span></div>
    ${data.field_changes.length ? `<div class="cfg-diff">${detailTable(data.field_changes)}</div>` : ''}
    ${plan.changes.length ? `<details ${data.field_changes.length ? '' : 'open'}>
      <summary>Raw bytes including checksum</summary><div class="cfg-diff">${changeTable(plan.changes)}</div>
      </details>` : message(repair ? 'The stored and calculated checksums match.' : 'The image already matches.', 'good')}
    ${!data.simulated || S.connection.read_only ? message('Preview only on a read-only connection.', 'warn') : ''}
    ${canApply && discarded ? message('Applying this change clears pending fuel edits.', 'warn') : ''}
    ${canApply && repair ? `${message('A new checksum can hide corrupted settings. Check the values against a known backup first.', 'warn')}
      <label class="cfg-check"><input id="cfg-confirm" type="checkbox">I independently verified the stored settings</label>` : ''}
    ${canApply ? `<span class="muted">A backup is saved before changing the simulator. All 256 bytes are checked afterward.</span>
      <div class="row cfg-end">${button('Cancel', '', 'id="cfg-cancel"')}
      ${button('Apply to simulator', 'check', 'id="cfg-apply"', 'primary')}</div>` : ''}
  </div>`);
  if (!canApply) return;
  if (repair) {
    $('#cfg-apply').disabled = true;
    $('#cfg-confirm').onchange = e => { $('#cfg-apply').disabled = !e.target.checked; };
  }
  $('#cfg-cancel').onclick = closeModal;
  asyncClick('#cfg-apply', async () => {
    closeModal();
    if (S.connection.session_id !== session) throw new Error('The session changed. Review again.');
    const result = await api(action, {...params, apply:true, source_sha256:data.source_sha256});
    if (!result.preflight.valid) {
      modal('Change blocked', problem(result.preflight));
      return;
    }
    if (result.applied && working?.session === session) {
      if (action === 'edit') {
        for (const name of Object.keys(params.edits)) working.draft.delete(name);
      } else working.draft.clear();
      working.hash = result.plan.target_sha256;
    }
    try {
      if (S.page === page && S.connection.session_id === session) await renderSettings(page);
    } finally {
      receipt(result);
    }
  });
}


let working = null;
const levelFields = ['fan', 'feed', 'ash_increment'];
const levelCaptions = ['Exhaust fan', 'Fuel feed', 'Ash per feed'];
const levelName = (bank, group, level) => `fuel_${bank.toLowerCase()}.${group}.level_${level}`;
const withUnit = (value, unit) => display(value) + (unit ? (unit === '%' ? '' : ' ') + unit : '');

function detailTable(fields, heads = ['Setting', 'Current', 'Proposed']) {
  return table(heads, fields.map(f => [
    esc(title(f.name, true)), esc(withUnit(f.before, f.unit)), `<b>${esc(withUnit(f.after, f.unit))}</b>`,
  ]));
}

function printSheet(titleText, markup) {
  const output = document.createElement('article');
  output.id = 'cfg-print-area';
  output.innerHTML = `<h1>OpenMaxFire · ${esc(titleText)}</h1>
    <p>${S.connection.simulated ? 'Simulator' : 'Read-only controller'} · Firmware ${esc(S.connection.profile)}
    · ${esc(new Date().toLocaleString())}</p>${markup}`;
  $('#cfg-print-area')?.remove();
  document.body.appendChild(output);
  output.querySelectorAll('button').forEach(b => b.remove());
  output.querySelectorAll('details').forEach(detail => { detail.open = true; });
  window.addEventListener('afterprint', () => output.remove(), {once:true});
  window.print();
}

function printSettings(state) {
  const details = state.fields.map(f => [
    esc(title(f.name, true)), esc(withUnit(f.value, f.unit)), esc(f.address), esc(f.raw),
  ]);
  printSheet('Settings readback',
    `<p>Controller format ${esc(state.data_format)} · Stored format ${esc(state.image_format)}
      · Stored checksum ${esc(state.checksum.stored)} · Calculated checksum ${esc(state.checksum.calculated || 'Unknown')}</p>
      ${problem(state.validation)}<p>Use the complete JSON backup for restoration. This sheet lists named fields.</p>` +
      table(['Field', 'Setting', 'Address', 'Raw bytes'], details));
}

function verification(state) {
  return `<details class="cfg-service">
    <summary>Checksums, controller identity &amp; data format</summary>
    <div class="stack">
      ${table(['Check', 'Controller', 'Readback'], [
        ['Checksum', esc(state.checksum.stored), esc(state.checksum.calculated ?? 'Unknown') + ' (calculated)'],
        ['Data format', esc(state.data_format), esc(state.image_format) + ' (saved)'],
      ])}
      ${table(['Identity', 'Value'], [['Firmware', esc(state.firmware_version)],
        ...state.fields.filter(f => ['model_name','serial_number','production_date'].includes(f.name))
        .map(f => [esc(title(f.name)), esc(f.value || '—')])])}
      <div class="row">${button('Recheck checksum', 'refresh', 'id="cfg-checksum"','small')}
        <span class="tiny muted">Recalculate locally and review any difference.</span></div>
    </div>
  </details>`;
}

function editor(state) {
  const requested = S.settingsFocus || {};
  S.settingsFocus = null;
  const session = S.connection.session_id;
  if (working?.session !== session || working.hash !== state.sha256) {
    if (working?.session === session && working.draft.size)
      toast('Controller settings changed. The earlier draft was cleared.', 'warn');
    working = {session, hash:state.sha256, draft:new Map(), bank:'A', level:null, advanced:false};
  }
  const fields = new Map(state.fields.map(f => [f.name, f]));
  const focus = fields.get(requested.field);
  const desiredBank = focus?.bank || requested.bank || working.bank;
  let bank = ['A', 'B', 'other'].includes(desiredBank) ? desiredBank : 'A';
  const suggested = Number(focus?.name.split('.level_')[1]) || requested.level || working.level ||
    S.status?.snapshot.target_heat_level;
  let level = Number.isInteger(suggested) && suggested >= 1 && suggested <= 8 ? suggested : 1;
  const draft = working.draft;
  const fuel = S.status?.snapshot.physical_inputs?.fuel_a_corn;
  const activeBank = S.failed || S.paused || !S.status?.snapshot.fresh || fuel == null ? null : fuel ? 'A' : 'B';
  view(`<div class="stack cfg">
    <div class="row between cfg-tools">
      <div class="tabs" id="cfg-tabs">${[['A','Fuel A'],['B','Fuel B'],['other','Identity']].map(([key, text]) =>
        `<button data-bank="${key}">${text}</button>`).join('')}</div>
      <div class="row">
        ${button('Readback','refresh','id="cfg-read"','small')}
        ${button('Print', 'file', 'id="cfg-print"', 'small')}
        ${button('Save backup', 'download', 'id="cfg-backup"','small')}
      </div>
    </div>
    ${problem(state.validation)}
    ${state.simulated ? '' : message('Read-only connection. You can preview edits without changing the stove.')}
    <div id="cfg-level-card"></div>
    <div class="row between cfg-tools">
      <label class="cfg-search">${icon('search', 16)}
        <input type="search" id="cfg-search" aria-label="Filter settings" placeholder="Filter name or address">
      </label>
      <label class="cfg-check"><input type="checkbox" id="cfg-raw" ${working.advanced ? 'checked' : ''}>Show raw values</label>
    </div>
    <div id="cfg-fields" class="stack"></div>
    <div class="card cfg-readback">${checksum(state)}${verification(state)}</div>
    <div id="cfg-footer" class="row between cfg-footer" hidden>
      <div id="cfg-count" aria-live="polite"></div>
      <select id="cfg-scope" aria-label="Pending changes to review" hidden></select>
      <div class="row">${button('Discard', '', 'id="cfg-reset"', 'ghost')}
        ${button('Review changes', 'edit', 'id="cfg-review"', 'primary')}</div>
    </div>
  </div>`);
  asyncClick('#cfg-backup', saveBackup);
  $('#cfg-print').onclick = () => printSettings(state);
  asyncClick('#cfg-read', async () => {
    await renderSettings('settings');
    toast('Readback complete. Pending edits are kept if the stored settings still match.');
  });
  asyncClick('#cfg-checksum', () => review('settings', 'settings', {checksum_review:true,source_sha256:state.sha256}));

  function input(f, quick = false) {
    const value = draft.has(f.name) ? draft.get(f.name) : f.value;
    const attr = `data-${quick ? 'adjustment' : 'setting'}="${esc(f.name)}" aria-label="${esc(title(f.name, true))}${quick ? ' quick adjustment' : ''}"
      title="${esc(f.description)}" ${f.editable ? '' : 'disabled'}`;
    if (f.kind === 'bit') {
      return `<select ${attr}><option value="false" ${value ? '' : 'selected'}>No</option>
        <option value="true" ${value ? 'selected' : ''}>Yes</option></select>`;
    }
    return `<input ${attr} type="number" step="1" min="${esc(f.minimum)}" max="${esc(f.maximum)}" value="${esc(value)}">`;
  }

  function renderLevel() {
    const area = $('#cfg-level-card');
    working.bank = bank;
    working.level = level;
    const controls = levelFields.map(group => fields.get(levelName(bank, group, level)));
    if (bank === 'other' || controls.some(f => !f)) {
      area.hidden = true;
      area.replaceChildren();
      return;
    }
    area.hidden = false;
    const selected = activeBank && bank === activeBank;
    const status = !activeBank ? 'Switch unknown' : selected ? 'Selected on stove' : `Stove set to Fuel ${activeBank}`;
    const content = `<div class="stack">
      <div class="cfg-steps" aria-label="Choose a heat level to edit">${Array.from({length:8}, (_,i) =>
        `<button data-heat-edit="${i+1}" aria-label="Edit level ${i+1}" aria-pressed="${level === i+1}">${i+1}</button>`
      ).join('')}</div>
      <div class="cfg-quick">${controls.map((f,i) => `<div>
        <div class="row between"><strong>${levelCaptions[i]}</strong><span class="muted tiny">${esc(f.unit)}</span></div>
        <div class="cfg-adjust" data-adjust="${esc(f.name)}">
          ${button('', 'minus', `data-step="-1" aria-label="Decrease ${levelCaptions[i]}"`, 'square')}
          ${input(f,true)}
          ${button('', 'plus', `data-step="1" aria-label="Increase ${levelCaptions[i]}"`, 'square')}
        </div>
        <span class="tiny muted">Stored ${esc(withUnit(f.value, f.unit))}</span>
      </div>`).join('')}</div>
      <div class="row between">
        <span class="muted tiny">Editing this table leaves the fuel switch and operating heat unchanged.</span>
        ${state.calibration_choices ? button('Fuel presets', 'sliders', 'data-page="calibration"', 'small') : ''}
      </div>
    </div>`;
    area.innerHTML = card(`Fuel ${bank} · Level ${level}${state.simulated ? ' · Simulator' : ''}`, content,
      pill(status, selected ? 'good' : ''));
  }

  function renderFields() {
    renderLevel();
    const advanced = $('#cfg-raw').checked;
    working.advanced = advanced;
    const query = $('#cfg-search').value.trim().toLowerCase();
    const matches = f => `${title(f.name)} ${f.name} ${f.address}`.toLowerCase().includes(query);
    const shown = state.fields.filter(f => (f.bank || 'other') === bank && matches(f));
    for (const tab of $('#cfg-tabs').children) {
      const active = tab.dataset.bank === bank;
      tab.classList.toggle('active', active);
      tab.setAttribute('aria-pressed', String(active));
    }
    let html = '';
    if (bank === 'other' && shown.length) {
      html = card('Controller identity', table(['Field', 'Value', ...(advanced ? ['Address', 'Raw bytes'] : [])], shown.map(f => [
        esc(title(f.name)), esc(f.value || '—'),
        ...(advanced ? [esc(f.address), `<span class="mono cfg-wrap">${esc(f.raw)}</span>`] : []),
      ])), pill('Read only'));
    } else {
      const levels = levelFields.map(group => shown.filter(f => f.name.includes(`.${group}.level_`))).filter(row => row.length);
      if (levels.length) {
        const headings = Array.from({length: 8}, (_, n) => `L${n + 1}`);
        const rows = levels.map(group => [
          `<strong title="${esc(group[0].description)}">${esc(levelCaptions[levelFields.indexOf(group[0].name.split('.')[1])])}</strong>
            <small>${esc(group[0].unit)}</small>`,
          ...headings.map((_, i) => {
            const f = group.find(f => f.name.endsWith(`level_${i + 1}`));
            return f ? input(f) + (advanced ? `<small class="mono">${esc(f.address)} · ${esc(f.raw)}</small>` : '') : '—';
          }),
        ]);
        html += card('All heat levels', `<div class="cfg-matrix">${table(['Setting', ...headings], rows)}</div>
          <details class="cfg-details"><summary>How these adjustments work</summary>
          ${levels.map(row => `<p class="muted">${esc(row[0].description)}</p>`).join('')}</details>`,
          `<span class="muted tiny">${advanced ? 'Address · raw hex' : 'Edit one or more levels'}</span>`);
      }
      const scalars = shown.filter(f => !f.name.includes('.level_'));
      const sections = [
        ['Startup', /^startup|^igniter/], ['Ash dump', /^ash_dump/],
        ['Convection & thermostat', /^convection|^thermostat/], ['Lean burn & options', /^lean|^ratio|^disable/],
      ];
      html += `<div class="grid2">${sections.map(([heading, pattern]) => {
        const rows = scalars.filter(f => pattern.test(f.name.split('.')[1]));
        if (!rows.length) return '';
        const controls = rows.map(f => `<div class="cfg-setting">
          <div><strong>${esc(f.unit === 'raw' ? title(f.name).replace(' (%)', '') : title(f.name))}${f.unit && (f.unit !== '%' || !title(f.name).includes('%')) ? ' (' + esc(f.unit) + ')' : ''}</strong>
          <small class="muted">${esc(f.description)}</small>
          <small class="muted">${advanced ? `<span class="mono">${esc(f.address)} · ${esc(f.raw)}</span> · ` : ''}
          ${!f.editable ? 'Read only' : f.kind === 'bit' ? '' : `${esc(f.minimum)} to ${esc(f.maximum)}`}</small></div>
          ${input(f)}</div>`).join('');
        const hint = rows.find(f => f.constraint)?.constraint;
        return card(heading, controls + (hint ? `<p class="tiny muted">${esc(hint)}</p>` : ''));
      }).join('')}</div>`;
    }
    $('#cfg-fields').innerHTML = shown.length ? html : message('No matching settings in this tab.');
    updateCount();
  }

  function updateCount() {
    const invalid = [...draft].filter(([name, value]) => {
      const f = fields.get(name);
      return f.kind !== 'bit' && (value === '' || !Number.isInteger(Number(value)) ||
        Number(value) < f.minimum || Number(value) > f.maximum);
    });
    const amounts = ['A', 'B'].map(b => [...draft.keys()].filter(name => fields.get(name).bank === b).length);
    $('#cfg-count').textContent = invalid.length ? `Check ${title(invalid[0][0], true)}` :
      `${count(draft.size, 'pending change')} · Fuel A (${amounts[0]}) · Fuel B (${amounts[1]})`;
    const scope = $('#cfg-scope');
    const selected = draft.size > 1 && draft.has(scope.value) ? scope.value : '';
    scope.hidden = draft.size < 2;
    scope.innerHTML = '<option value="">All pending changes</option>' + [...draft.keys()].map(name =>
      `<option value="${esc(name)}">${esc(title(name, true))} only</option>`).join('');
    scope.value = selected;
    $('#cfg-review').disabled = !draft.size || invalid.some(([key]) => !selected || selected === key);
    $('#cfg-review').lastChild.textContent = selected ? 'Review one change' : 'Review changes';
    $('#cfg-footer').hidden = !draft.size;
    for (const el of document.querySelectorAll('.cfg [data-setting], .cfg [data-adjustment]')) {
      const name = el.dataset.setting || el.dataset.adjustment;
      el.classList.toggle('cfg-dirty', draft.has(name));
      el.setAttribute('aria-invalid', String(invalid.some(([key]) => name === key)));
      if (el.dataset.adjustment) {
        const f = fields.get(name);
        const value = Number(el.value);
        for (const button of el.parentElement.querySelectorAll('[data-step]')) {
          const next = value + Number(button.dataset.step);
          button.disabled = !f.editable || !el.value || next < f.minimum || next > f.maximum;
        }
      }
    }
  }

  function changed(event) {
    const el = event.target;
    const f = fields.get(el.dataset.setting || el.dataset.adjustment);
    if (!f) return;
    const value = f.kind === 'bit' ? el.value === 'true' : el.value;
    if (value !== '' && (f.kind === 'bit' ? value : Number(value)) === f.value) draft.delete(f.name);
    else draft.set(f.name, value);
    const other = el.dataset.setting ? 'adjustment' : 'setting';
    const duplicate = $(`[data-${other}="${f.name}"]`);
    if (duplicate) duplicate.value = el.value;
    updateCount();
  }
  $('#cfg-fields').oninput = changed;
  $('#cfg-level-card').oninput = changed;
  $('#cfg-level-card').onclick = event => {
    const tab = event.target.closest('[data-heat-edit]');
    if (tab) { level = Number(tab.dataset.heatEdit); renderLevel(); updateCount(); return; }
    const step = event.target.closest('[data-step]');
    if (!step || step.disabled) return;
    const el = $('input', step.parentElement);
    el.value = Number(el.value) + Number(step.dataset.step);
    changed({target:el});
  };
  $('#cfg-raw').onchange = renderFields;
  $('#cfg-scope').onchange = updateCount;
  $('#cfg-tabs').onclick = event => {
    const tab = event.target.closest('[data-bank]');
    if (!tab) return;
    bank = tab.dataset.bank;
    $('#cfg-search').value = '';
    renderFields();
  };
  $('#cfg-search').oninput = renderFields;
  $('#cfg-reset').onclick = () => { draft.clear(); renderFields(); };
  asyncClick('#cfg-review', () => {
    const selected = $('#cfg-scope').value;
    const pending = selected ? [[selected, draft.get(selected)]] : [...draft];
    const edits = Object.fromEntries(pending.map(([k, v]) => [k, typeof v === 'boolean' ? v : Number(v)]));
    return review('settings', 'edit', {edits, source_sha256: state.sha256});
  });
  renderFields();
  if (focus) {
    const target = $(`[data-adjustment="${focus.name}"]`) || $(`[data-setting="${focus.name}"]`);
    target?.focus();
  }
}


let calibrationDraft;
function calibrationResults(data) {
  const a = data.fuel_a, b = data.fuel_b;
  const identity = data.quickcal.individualization;
  const impact = data.quickcal.format_impact;
  const extra = Object.entries(impact.unrepresented_nonzero_bits);
  const scratch = data.rehearsal;
  const previewOnly = identity || a.selection.feed_wheel;
  function levels(form) {
    const rows = Array.from({length: 8}, (_, i) => [
      `L${i + 1}`, ...levelFields.map(group => esc(form.values[levelName(form.bank, group, i + 1)])),
    ]);
    return card(`Fuel ${form.bank} · ${form.labels.fuel}`, `${table(['Level', 'Fan %', 'Feed %', 'Ash / feed'], rows)}
      <details class="cfg-details">
        <summary>Raw changes · ${count(form.changes.length, 'byte')}</summary>
        ${form.changes.length ? changeTable(form.changes) : message('Values already match.')}
      </details>`, `<span class="mono muted tiny">${esc(form.checksum)}</span>`);
  }
  const settings = Object.keys(a.values).filter(k => !k.includes('.level_')).map(key => [
    esc(title(key)), esc(display(a.values[key])), esc(display(b.values[key.replace('fuel_a.', 'fuel_b.')])),
  ]);
  return `${a.warnings.map(warning => message(warning, 'warn')).join('')}
    <div class="row between">
      <span class="muted">${previewOnly ? 'Preview only' : 'Compare calculated values with stored settings'} · BixCheck ${esc(a.bixcheck_version)}</span>
      <div class="row">${button('Print', 'file', 'id="cfg-print"', 'small')}
      ${button('Save preview', 'download', 'id="cfg-calc-save"', 'small')}</div>
    </div>
    ${previewOnly ? message('Clear the identity fields and choose the regular wheel to review fuel changes separately.') :
      `<div class="row">${['both','A','B'].map(bank => button(bank === 'both' ? 'Review both fuels' : `Review Fuel ${bank}`,
        'edit', `id="cfg-tune-${bank}"`, bank === 'both' ? 'primary' : '')).join('')}</div>`}
    ${identity ? card('Individualization', `<div class="stack">
      <div class="row">${esc(identity.model_name)} · ${esc(identity.serial_number)} · ${esc(identity.production_date)}</div>
      ${identity.warnings.map(w => message(w, 'warn')).join('')}
      ${scratch ? `<p>Rehearsed Format, Individualize and both fuel calculations on a temporary copy.
        ${impact.full_zero_pass ? 'The copy started with empty memory.' : 'The copy preserved bytes outside the known controls.'}
        The controller and saved settings are unchanged.</p>
        ${problem(scratch.validation)}
        <div>${count(scratch.changed_bytes,'changed byte')} · Checksum ${esc(scratch.checksum)}</div>
        <details><summary>Changes on the temporary copy</summary>${detailTable(scratch.field_changes)}</details>` : ''}
      <details><summary>Identity bytes only</summary>${changeTable(identity.changes)}</details></div>`, pill('Preview only')) : ''}
    <div class="grid2">${levels(a)}${levels(b)}</div>
    ${card('Calculated adjustments', table(['Setting', 'Fuel A', 'Fuel B'], settings))}
    ${card('Format impact', `<div class="stack">
      ${message(impact.full_zero_pass
        ? 'This version of BixCheck clears all EEPROM bytes before initialization. Formatting could erase data outside the controls.'
        : 'The archived format routine skips some EEPROM bytes. A full erase has not been confirmed.', 'warn')}
      <span>Fuel A · ${esc(impact.fuel_controls.A)} controls &nbsp; / &nbsp; Fuel B · ${esc(impact.fuel_controls.B)} controls</span>
      <details><summary>${extra.length} ${extra.length === 1 ? 'address' : 'addresses'} with nonzero data outside these controls</summary>
        ${extra.length ? table(['Address', 'Unrepresented bits'], extra.map(([key, value]) => [esc(key), esc(value)])) : ''}
      </details></div>`, pill('Preview only'))}`;
}

function calibration(initial) {
  const choices = initial.choices;
  const defaults = {...initial.quickcal.settings, feed_wheel:initial.fuel_a.selection.feed_wheel};
  function select(key, caption, choice = key) {
    return `<label class="field">${esc(caption)}
      <select name="${esc(key)}">${choices[choice].map((text, i) =>
        `<option value="${i}" ${i === (defaults[key] ?? 0) ? 'selected' : ''}>${esc(text)}</option>`
      ).join('')}</select></label>`;
  }
  view(`<div class="stack cfg">
    ${card('QuickCal', `<form id="cfg-setup" class="stack">
      <span>Choose the stove and fuel for each switch position. Calculate, then review one or both fuel tables.</span>
      <div class="cfg-selects">
        ${select('model', 'Model')  + select('altitude', 'Altitude') + select('fan_curve', 'Fan curve')}
        ${select('fuel_a', 'Fuel A', 'fuel') + select('fuel_b', 'Fuel B', 'fuel') + select('feed_wheel', 'Feed wheel')}
      </div>
      <details class="cfg-details" id="cfg-rehearsal"><summary>Individualize &amp; rehearse initialization</summary>
        <div class="grid2">
          <label class="field">Production date<input name="production_date" type="date" max="9999-12-31"></label>
          <label class="field">Serial number<input name="serial_number" placeholder="Keep current" maxlength="8" autocomplete="off"></label>
        </div>
        <p class="muted tiny">Enter a date to preview the model and serial. In the simulator, the regular wheel also rehearses Format on a disposable copy.</p>
        <div class="row">${button('Use today','','id="cfg-today"','small')} ${button('Clear both fields','','id="cfg-clear"','small')}</div>
      </details>
      <details class="cfg-details"><summary>Recheck settings after a controller update</summary>
        <ol><li>Save a backup of the current settings. Keep the original backup separately.</li>
        <li>Check the controller identity and compare your earlier report under Backups. Each firmware needs its matching BixCheck version.</li>
        <li>Select the model, altitude and fuels again. Review both banks and compare any manual adjustments before applying.</li>
        <li>Read back and export the new settings. Keep a copy for the new firmware.</li></ol>
        <div class="row">${button('Save current backup','download','id="cfg-backup"','small')}
        ${button('Compare a report','file','data-page="backups"','small')}</div>
      </details>
      <div class="row between"><span class="muted cfg-hint">The selections are calculator inputs. Verify the model and fuel before use. Archived values have no live safety verification.</span>
        ${button('Calculate', 'sliders', 'id="cfg-calculate"', 'primary')}</div>
    </form>`, pill(initial.simulated && !S.connection.read_only ? 'Simulator' : 'Preview only'))}
    <div class="stack" id="cfg-results"></div>
  </div>`);
  const form = $('#cfg-setup');
  const saved = calibrationDraft?.session === S.connection.session_id ? calibrationDraft.params : {};
  const stamp = saved.production_date;
  if (stamp) {
    $('#cfg-rehearsal').open = true;
    form.elements.production_date.value = `${stamp.slice(4)}-${stamp.slice(0,2)}-${stamp.slice(2,4)}`;
    form.elements.serial_number.value = saved.serial_number || '';
  }
  const render = data => {
    $('#cfg-results').innerHTML = calibrationResults(data);
    $('#cfg-calc-save').onclick = () => download(`openmaxfire-${data.firmware_version}-preview.json`, data);
    $('#cfg-print').onclick = () => {
      const labels = Object.entries(data.quickcal.settings).map(([key,i]) =>
        [esc(label(key)), esc(choices[key.startsWith('fuel_') ? 'fuel' : key][i])]);
      labels.push(['Feed wheel', esc(choices.feed_wheel[data.fuel_a.selection.feed_wheel])]);
      printSheet('QuickCal', table(['Input','Selection'],labels) + $('#cfg-results').innerHTML);
    };
    if ($('#cfg-tune-both')) for (const bank of ['A','B','both']) {
      asyncClick(`#cfg-tune-${bank}`, () => review('calibration', 'calibration', {
        ...data.quickcal.settings, bank, source_sha256:data.fuel_a.source_sha256,
      }));
    }
  };
  render(initial);
  asyncClick('#cfg-backup', saveBackup);
  const invalidate = () => { $('#cfg-results').innerHTML = message('Calculate to preview your new selections.'); };
  $('#cfg-clear').onclick = () => {
    form.elements.production_date.value = form.elements.serial_number.value = '';
    invalidate();
  };
  $('#cfg-today').onclick = () => {
    const d = new Date();
    d.setMinutes(d.getMinutes() - d.getTimezoneOffset());
    form.elements.production_date.value = d.toISOString().slice(0,10);
    invalidate();
  };
  form.oninput = e => {
    if (e.target.name === 'model') form.elements.fan_curve.value = e.target.value;
    invalidate();
  };

  async function calculate() {
    const params = {};
    for (const [key, value] of new FormData(form)) {
      if (key === 'production_date') {
        if (value) {
          const [year, month, day] = value.split('-');
          params[key] = month + day + year;
        }
      } else if (key === 'serial_number') {
        if (value) params[key] = value;
      } else params[key] = Number(value);
    }
    for (const element of form.elements) element.disabled = true;
    try {
      const result = await api('calibration', params);
      if (form.isConnected) {
        calibrationDraft = {session:S.connection.session_id, params};
        render(result);
      }
    } finally {
      for (const element of form.elements) element.disabled = false;
    }
  }
  form.onsubmit = event => { event.preventDefault(); run(calculate); };
  asyncClick('#cfg-calculate', calculate);
}

function comparison(data) {
  const r = data.report;
  const entries = Object.entries(data.differences);
  const diff = entries.map(([key, values]) => [
    esc(title(key, true)), ...values.map(v => esc(key === 'stored_checksum'
      ? v.toString(16).padStart(4, '0').toUpperCase() : display(v))),
  ]);
  return card('Report comparison', `<div class="stack">
    <span class="muted">BixCheck ${esc(r.bixcheck_version)} · ${esc(r.model_name)} · ${esc(r.serial_number)}</span>
    <div class="row">${button('Print comparison', 'file', 'id="cfg-print-compare"', 'small')}
    ${button('Save comparison', 'download', 'id="cfg-save-compare"', 'small')}</div>
    ${entries.length ? table(['Field', 'Report', 'Current'], diff) : message('All reported values match.', 'good')}
    <div class="tiny muted">Compared ${Object.keys(r.reported_values).length} adjustments in report units.
      ${r.omitted_adjustments.length ? `Omitted ${r.omitted_adjustments.length} adjustments. ` : ''}
      The report cannot establish an exact EEPROM match.</div>
  </div>`, pill(count(entries.length, 'difference'), entries.length ? 'warn' : 'good'));
}

function backups(state) {
  const paired = state.data_format !== '04';
  const valid = state.validation.valid;
  const report = !paired ? message('No matching BixCheck report format is known for firmware 2.02.') :
    !valid ? message('Report export requires a valid image.', 'warn') : `<div class="stack">
      <span class="muted">Use a BixCheck ${esc(state.bixcheck_version)} text report for firmware ${esc(state.firmware_version)}. Reports omit some bytes and cannot restore the stove.</span>
      <label class="field">BixCheck text report
        <input type="file" id="cfg-report-file" accept=".txt,text/plain"></label>
      <div class="row between">${button('Compare report', 'file', 'id="cfg-compare" disabled')}
        ${button('Print report', 'file', 'id="cfg-print-report"', 'ghost')}
        ${button('Export report', 'download', 'id="cfg-export"', 'ghost')}</div></div>`;
  view(`<div class="stack cfg">
    ${card('Current EEPROM', `<div class="stack">
      ${checksum(state)}
      ${problem(state.validation)}
      ${verification(state)}
      <span class="muted tiny cfg-wrap">SHA-256 &nbsp; <span class="mono">${esc(state.sha256)}</span></span>
    </div>`, `<div class="row">${button('Print settings','file','id="cfg-print"', 'small')}
      ${button('Save backup', 'download', 'id="cfg-backup"', 'primary')}</div>`)}
    <div class="grid2">
      ${card('Restore or recover', `<div class="stack">
        <span class="muted">Choose the original 256-byte JSON backup for this controller. Review every difference first.</span>
        <label class="field">OpenMaxFire backup<input type="file" id="cfg-source" accept=".json,application/json"></label>
        <label class="cfg-check"><input type="checkbox" id="cfg-recover">
          Recover an interrupted simulator change</label>
        <span id="cfg-explain" class="tiny muted" hidden>Use the backup created before the original change. It includes the intended image used to check a partial update.</span>
        <div>${button('Preview restore', 'history', 'id="cfg-restore" disabled', 'primary')}</div></div>`)}
      ${card('BixCheck report', report)}
    </div>
    <div id="cfg-comparison" aria-live="polite"></div>
    ${!state.simulated ? message('Real connections are read-only. Restore and recovery can only be previewed.') : ''}
  </div>`);
  asyncClick('#cfg-backup', saveBackup);
  $('#cfg-print').onclick = () => printSettings(state);
  asyncClick('#cfg-checksum', () => review('backups', 'settings', {checksum_review:true, source_sha256:state.sha256}));
  $('#cfg-source').onchange = e => { $('#cfg-restore').disabled = !e.target.files.length; };
  $('#cfg-recover').onchange = e => {
    $('#cfg-explain').hidden = !e.target.checked;
    $('#cfg-restore').lastChild.textContent = e.target.checked ? 'Preview recovery' : 'Preview restore';
  };
  asyncClick('#cfg-restore', async () => {
    const recover = $('#cfg-recover').checked;
    const document = await fileText($('#cfg-source').files[0]);
    return review('backups', 'restore', {document, recover, source_sha256: state.sha256});
  });
  if (!paired || !valid) return;
  asyncClick('#cfg-print-report', async () => {
    const data = await api('report');
    printSheet('BixCheck text report', `<pre>${esc(data.text)}</pre>`);
  });
  asyncClick('#cfg-export', async () => {
    const data = await api('report');
    download(`openmaxfire-${data.firmware_version}-report.txt`, data.text);
    toast('Report downloaded');
  });
  $('#cfg-report-file').onchange = e => {
    $('#cfg-compare').disabled = !e.target.files.length;
    $('#cfg-comparison').replaceChildren();
  };
  asyncClick('#cfg-compare', async () => {
    const file = $('#cfg-report-file').files[0];
    const data = await api('report', {text: await fileText(file)});
    if ($('#cfg-report-file')?.files[0] !== file) return;
    $('#cfg-comparison').innerHTML = comparison(data);
    $('#cfg-print-compare').onclick = () => printSheet('Report comparison', comparison(data));
    $('#cfg-save-compare').onclick = () => download(`openmaxfire-${data.firmware_version}-comparison.json`, data);
  });
}

export async function renderSettings(page) {
  if (page === 'calibration' && S.connection.format === '04') {
    view(message('Firmware 2.02 has no paired BixCheck calculator. Its raw fuel values are available under Settings.'));
    return;
  }
  const data = page === 'calibration' ?
    await api('calibration', calibrationDraft?.session === S.connection.session_id ? calibrationDraft.params : {}) :
    await api('settings');
  if (S.page !== page) return;
  if (page === 'calibration') calibration(data);
  else if (page === 'backups') backups(data);
  else editor(data);
}
