// Firmware service is local to the current workspace. Only the Python service
// may admit a backup, identify an image, build a plan or authorize a write.
import {S, $, api, esc, icon, button, card, pill, message, modal, closeModal, view, run, fileText} from './ui.js';
import {migrationTable} from './builder.js';

const versions = ['2.02', '2.06', '2.70', '2.71'];
const tabs = {
  backup: ['Backup', 'save'], boot: ['Bootloader', 'chip'],
  settings: ['Settings migration', 'sliders'], flash: ['Flash', 'upload']
};
const sourceNames = {
  sim: 'Simulator', pickit: 'J5 · PICkit 3', serial: 'J3 · Settings only',
  loader: 'J3 · Bootloader', disconnected: 'No source'
};
const phaseNames = {
  application: 'Application running', programmer: 'Programmer connected',
  bootloader: 'In bootloader mode', disconnected: 'Choose a connection'
};
const loaders = {stock:'Bixby stock', omf11:'OMF-BL v1.1', omf1:'OMF-BL v1.0'};
const loaderName = key => loaders[key] || 'Unknown';
const omf = key => key==='omf11'||key==='omf1';
const operations = {
  firmware:'Firmware only', bootloader:'Bootloader only',
  image:'Firmware + bootloader', restore:'Restore backup'
};
const usesFirmware = key => key==='firmware'||key==='image';
const canReadProgram = d => d.loader==='omf11' && (d.mode==='loader'||d.simulated);
const format = value => value == null ? 'Unknown' : value.toString(16).toUpperCase().padStart(2, '0');
const routeName = (key,powered) => key === 'j5' ? (powered?'PICkit 3 · Socket':'J5 · PICkit 3') : 'J3 · Serial';
const option = (v, name, selected) => `<option value="${esc(v)}" ${v===selected?'selected':''}>${esc(name)}</option>`;
const tabLink = (id,text) => button(text, 'arrow', `data-service-tab="${id}"`);
const field = (id, label, choices, disabled=false) =>
  `<label class="field">${esc(label)}<select id="${id}" ${disabled?'disabled':''}>${choices}</select></label>`;
const ack = (text,id) => `<label class="row svc-check"><input id="${id}" type="checkbox" required>${esc(text)}</label>`;
export const fixtureRules = 'J3 and J5 may stay attached only on a fixture qualified for both cables. Run J3 traffic and PICkit operations one at a time. The PICkit can hold the PIC in reset. Closing a port does not provide electrical isolation. Disconnect all power and USB before changing wiring.';
export const boardPower = 'Keep the board off mains with all loads disconnected. Use an isolated low-voltage supply. Keep PICkit target power off on a board or externally powered chip.';
const isolated = 'I verified the isolated bench setup with mains and loads disconnected. Only the selected interface will be active.';
const benchNotice = () => message(boardPower+' '+fixtureRules,'warn');
const socketOnly = 'I removed the PIC16F877A from the controller. It is in an isolated programming socket with no other power, controller board, mains or J3 connection.';
const socketPower = 'PICkit 3 supplies 5.0 V during each operation. Keep the chip in the isolated socket with no other power. Unplug PICkit USB before changing connections.';
const stat = (label,text) => `<div><span>${esc(label)}</span><b>${esc(text)}</b></div>`;
const portOptions = (ports,selected) => option('',ports.length?'Select a port':'No ports found',selected) +
  ports.map(p=>option(p.device, p.device+' · '+p.description,selected)).join('');

function unsupported(d) {
  if(d.layout_warning) return message(d.layout_warning,'warn');
  const subject=encodeURIComponent('Bixby firmware '+(d.version || 'identification'));
  return `<section class="message warn">${icon('alert')}<div><b>Unverified firmware ${esc(d.version)}</b>
    <p>Only backup and flashing are available. Please email the model and exact firmware version to
    <a href="mailto:contact@openmaxfire.com?subject=${subject}">contact@openmaxfire.com</a> before replacing it.
    Keep the full backup private. No data is sent automatically.</p></div></section>`;
}

function migration(m,operation) {
  if (!usesFirmware(operation) || m?.source_format==null || m?.target_format==null) {
    const summary=operation==='restore'?'Restore settings from the full backup':
      operation==='bootloader'?'Keep the current firmware and settings':'Preserve settings on the controller';
    return `<div class="stack svc-migration"><h3>${summary}</h3>
      ${(m?.warnings||[]).map(w=>message(w,'warn')).join('')}</div>`;
  }
  if (m.origin==='custom-preserve') return `<div class="stack svc-migration"><h3>Keep all 256 settings bytes</h3>
    ${m.warnings.map(w=>message(w,'warn')).join('')}</div>`;
  const status=m.origin==='saved-backup'?'Restore saved settings':!m.safe?'Review required':
    m.changed_bytes?'Convert settings':'Keep existing settings';
  const fields=[['copied_fields','retained','Copied'],['defaulted_fields','reset','Target defaults'],['dropped_fields','dropped','Left out']]
    .filter(([key,group])=>m[key]?.length||m.values?.[group]?.length)
    .map(([key,group,title])=>{
      const rows=m.values?.[group];
      return `<h3>${title}</h3>${rows?.length?migrationTable(rows):`<p>${esc(m[key].join(', '))}</p>`}`;
    }).join('');
  return `<div class="svc-migration stack">
    <div class="row between"><h3>Settings format ${esc(format(m.source_format))} → ${esc(format(m.target_format))}</h3>
    ${pill(status,m.safe?'good':'warn')}</div>
    <div class="svc-counts">${stat('Copied',m.copied)}${stat('Target defaults',m.defaulted)}${stat('Left out',m.dropped)}</div>
    ${m.checksum?`<div class="muted tiny">${esc(m.changed_bytes)} bytes changed · Checksum ${esc(m.checksum)}</div>`:''}
    ${fields?`<details><summary>View settings by field</summary><div class="svc-fields">${fields}</div></details>`:''}
    ${m.warnings?.length ? `<ul>${m.warnings.map(w=>`<li>${esc(w)}</li>`).join('')}</ul>` : ''}
  </div>`;
}

function settingsVerification(result){
  if(!result||result.route==='j5')return '';
  const status=result.settings_verification, bytes=result.settings_bytes_verified;
  if(!status && (result.route!=='j3'||bytes==null))return '';
  const label=status==='verified'?'verified':status==='unavailable'?'unavailable':'unverified';
  const count=bytes==null?'':` · ${bytes} / 256 EEPROM bytes verified`;
  const source=result.simulated?'Simulated J3':'J3';
  return `<div id="svcSettingsResult" role="status">
    ${message(`${source} settings ${label}${count}`,label==='verified'?'good':'warn')}</div>`;
}

function planSummary(p,{simulated,power_5v}) {
  const settings=p.operation==='restore'?'Restore saved settings':
    p.operation==='bootloader'||p.version==='custom'||p.update_format===false?'Keep all settings bytes':
    p.migration?.origin==='saved-backup'?'Restore saved settings':
    p.migration?.changed_bytes?'Update settings format':'Keep current settings';
  const firmware=p.operation==='bootloader'?'Keep firmware':p.version==='custom'?'Custom application':p.version?'MaxFire '+esc(p.version):'Unknown firmware';
  return `<div class="row between"><b>${esc(operations[p.operation])}</b>${pill(simulated?'Simulation':power_5v?'Physical chip':'Physical controller',simulated?'':'warn')}</div>
    ${power_5v?message(socketPower,'warn'):''}
    <div class="svc-line">${esc(routeName(p.route,power_5v))} · ${firmware} · ${esc(loaderName(p.loader))}${p.patch?' · Patch v1':''}</div>
    <div class="muted tiny">${p.operation==='restore'?'Saved controller image':p.source==='file'||p.version==='custom'?'Supplied image':'Bundled image'}${p.port?' · '+esc(p.port):''}
      · ${settings}</div>
    ${p.sha256?`<details><summary>Image checksums</summary>
      ${p.supplied_sha256?`<div>Supplied SHA-256</div><code>${esc(p.supplied_sha256)}</code>`:''}
      <div>Target SHA-256</div><code>${esc(p.sha256)}</code></details>`:''}`;
}

class FirmwareService {
  constructor(data) {
    this.data=data;
    this.tab='backup';
    this.reset();
  }
  reset() {
    this.plan=null;
    this.ports=[];
    this.error='';
    const d=this.data;
    const program=d.backup_kind==='program';
    this.choice={operation:program?'firmware':'image', route:program?'j3':'j5',
      version:versions.includes(d.version)?d.version:'', loader:omf(d.loader)?d.loader:'stock',
      patch:false, updateFormat:!program||d.settings_available, port:'', file:null, settings:null};
  }

  async action(name,params={}) {
    const previous=this.data, current=$('#serviceWorkspace'), dialog=$('#modal');
    this.plan=null;
    this.error='';
    current.inert=true;
    current.setAttribute('aria-busy','true');
    const label=name==='flash'?'Programming and checking the result. Keep the app open.':
      name==='backup' && params.kind==='program'?'Reading the firmware and bootloader twice. Allow about 40 seconds.':'Waiting for the service utility…';
    $('#svcProgress').textContent=label;
    if(dialog.open) closeModal();
    try {
      this.data=await api('service-'+name,params);
      if(name==='plan') this.plan=this.data.plan;
      if(name==='open' || name==='flash' || name==='backup'){
        this.tab='backup';
        this.reset();
      }
    } catch(err) {
      // A failed read or transfer may have retired the old connection and
      // consumed the backup. Never restore a stale preview from the server.
      this.error=err.message;
      try {
        const info=await api('info');
        if(info.connection.session_id!==previous.connection.session_id && info.connection.connected) {
          // Another tab may now own a real serial session. Only refresh its
          // service identity after the operator explicitly selects Refresh.
          S.serviceChanged();
          view(message(err.message,'bad')+button('Refresh service','refresh','data-page="service"'));
          return;
        }
        this.data=await api('service-info');
      } catch {
        view(message(err.message,'bad')+button('Refresh service','refresh','data-page="service"'));
        return;
      }
    }
    const changed=previous.connection.session_id!==this.data.connection.session_id;
    if(changed && this.error){
      const detail=this.error;
      this.reset();
      this.tab='backup';
      this.error=detail;
    }
    if(changed || previous.connection.restricted!==this.data.connection.restricted || name==='flash') {
      S.serviceChanged();
    }
    this.draw();
    if(this.error) $('#svcError').scrollIntoView({block:'nearest'});
    else if(this.plan) $('#svcReview').scrollIntoView({block:'nearest'});
  }

  draw() {
    const d=this.data;
    if(d.unsupported && !['backup','flash'].includes(this.tab)) this.tab='backup';
    const patch=d.patch ? 'v'+d.patch : d.patch===0?'No marker':'Unknown';
    // Display notices once and drop obsolete preview guidance as soon as a field changes.
    let notice=d.plan && !this.plan?'':d.message;
    if(d.layout_warning) notice=notice.replace(d.layout_warning,'').trim();
    if(d.unsupported && notice?.includes('contact@openmaxfire.com'))
      notice=notice.split('Unverified firmware.')[0].trim();
    const panel=this.tab==='backup'?this.backup():this.tab==='boot'?this.bootloader():this.updateForm();
    view(`<div class="stack svc" id="serviceWorkspace">
      <section class="svc-overview">
        <div class="row between"><div class="row">${icon('chip',23)}<h2>${esc(d.power_5v?'PICkit 3 · Socket':sourceNames[d.mode])}</h2>
          ${d.power_5v?pill('5.0 V enabled','warn'):''}
          <span class="svc-phase">${esc(phaseNames[d.phase])}</span></div>
          ${button('Select source','plug','id="svcSelect"','small')}</div>
        <div class="svc-facts">${stat('Firmware',d.version||'Unknown')}${stat('Bootloader',loaderName(d.loader))}
          ${stat('Patch',patch)}${stat('Settings format',format(d.format))}</div>
      </section>
      ${d.unsupported?unsupported(d):''}
      <div class="row between">
        <div class="tabs svc-tabs" role="group" aria-label="Firmware service">
          ${Object.entries(tabs).filter(([id])=>!d.unsupported||['backup','flash'].includes(id))
            .map(([id,[title,i]])=>`<button data-service-tab="${id}" class="${id===this.tab?'active':''}"
              aria-pressed="${id===this.tab}">${icon(i,15)}${title}</button>`).join('')}
        </div>
        ${pill(d.verification_pending?'Readback required':d.can_flash?
          (d.backup_kind==='program'?'Program backup verified':'Full backup verified'):'Backup required',d.can_flash?'good':'warn')}
      </div>
      <div id="svcProgress" role="status"></div>
      ${this.error?`<div id="svcError" role="alert">${message(this.error,'bad')}</div>`:notice && notice!==this.plan?.blocker?`<div role="status">${message(notice)}</div>`:''}
      ${settingsVerification(d.result)}
      ${panel}
      <div class="muted tiny">Files stay on this computer. Find the activity log under <code>logs/activity.jsonl</code> in your workspace.</div>
    </div>`);
    const root=$('#serviceWorkspace');
    root.onclick=e=>{
      const target=e.target.closest('button');
      if(!target || target.disabled)return;
      run(()=>this.click(target));
    };
    if($('#svcChoices')) this.bindChoices();
  }

  async click(target) {
    if(target.dataset.serviceTab){
      this.tab=target.dataset.serviceTab;
      if(this.tab==='settings' && !usesFirmware(this.choice.operation)) this.reset();
      this.draw();
      return;
    }
    if(target.dataset.clear){this.choice[target.dataset.clear]=null;this.plan=null;this.draw();return;}
    switch(target.id){
      case 'svcSelect': return this.selectSource();
      case 'svcBackup': return this.action('backup');
      case 'svcProgramBackup': return this.action('backup',{kind:'program'});
      case 'svcSettingsBackup': return this.action('backup',{kind:'settings'});
      case 'svcEnter': return this.action('enter');
      case 'svcCycle': return this.action('enter',{power_cycle:true});
      case 'svcDetect': return this.data.verification_pending?this.verifyReadback():this.action('detect');
      case 'svcPorts': return this.refreshPorts();
      case 'svcPreview': return this.preview();
      case 'svcConfirm': return this.confirm();
    }
  }

  verifyReadback() {
    modal('Verify with PICkit 3',`<form class="stack" id="svcVerifyForm">
      <p>Stop J3 traffic before the PICkit reads the whole chip and compares it with the planned image. The PIC needs power for this read.</p>
      ${benchNotice()}
      ${ack(isolated+' This is the controller I updated.','svcVerifyAck')}
      <button class="btn primary" type="submit">Read and compare</button></form>`);
    $('#svcVerifyForm').onsubmit=e=>{
      e.preventDefault();
      if($('#svcVerifyAck').checked)run(()=>this.action('detect'));
    };
  }

  backup() {
    const d=this.data;
    if(d.verification_pending)return card('Verify the J3 update',`<div class="stack">
      <p>Keep this session open. Use PICkit 3 to compare every programmed word and the settings against the preview.</p>
      <div>${button('Verify with PICkit 3','shield','id="svcDetect"','primary')}</div>
    </div>`);
    const full=['sim','pickit'].includes(d.mode), program=canReadProgram(d);
    const title=d.power_5v?'Back up the chip':full?'Back up the controller':program?'Back up program memory':d.mode==='serial'?'Back up settings':'Select a backup source';
    const copy=full?'Save the complete chip image, bootloader and all 256 settings bytes. OpenMaxFire checks the saved files before unlocking Flash.':
      d.mode==='serial'?'Save the settings first. With OMF-BL v1.1, select the J3 bootloader on this same port next to back up program memory.':
      program?'OpenMaxFire reads the firmware and bootloader twice and compares both copies. Allow about 40 seconds. This excludes settings, user IDs and chip configuration.':
      d.mode==='loader'?'This loader cannot read program memory over J3. Use J5 with PICkit 3 for a full backup.':
      'Choose Select source, then J5 · Read with PICkit 3 for a full backup.';
    return `<div class="svc-grid">
      ${card(title,`<div class="stack">
        ${d.power_5v?message(socketPower,'warn'):''}
        <p>${copy}</p>
        ${program && d.simulated?'<p class="muted">J3 program backup compares two reads and pairs the simulated settings. Only a full backup includes chip configuration and IDs.</p>':''}
        ${program && d.mode==='loader'?`<p class="muted">${d.settings_available?'Settings available from the running application.':
          'For settings migration, first save settings from the running application on the same port.'} Start the backup during a fresh loader window.</p>`:''}
        <div class="row">
          ${full||d.mode==='serial'?button(full?'Create full backup':'Back up settings','save',`id="svcBackup" ${d.can_backup?'':'disabled'}`,'primary'):''}
          ${program?button('J3 program backup','save',`id="svcProgramBackup" ${d.can_backup?'':'disabled'}`,full?'':'primary'):''}
          ${d.simulated && d.can_backup && !d.unsupported && d.phase==='application'?button('Settings only','file','id="svcSettingsBackup"'):''}
        </div>
        ${d.backup_path?`<div class="svc-path"><h3>Saved on this computer</h3><code>${esc(d.backup_path)}</code></div>`:''}
        ${d.can_flash? `<div class="row">${tabLink('flash','Choose flash mode')}</div>`:''}
      </div>`)}
      ${card('Before an update',`<div class="stack">
        <div><h3>${routeName('j5',d.power_5v)}</h3><p>A full backup unlocks all four flash modes, including bootloader changes and full restores.</p></div>
        ${d.power_5v?'<p>J3 is unavailable in a powered socket session.</p>':
          '<div><h3>J3 · Serial</h3><p>OMF-BL v1.1 can back up program memory and update firmware over J3. Stock and v1.0 require a full J5 backup first.</p></div>'}
        <p class="muted">Make a new backup before every flash.</p>
      </div>`)}
    </div>`;
  }

  bootloader() {
    const d=this.data;
    return `<div class="svc-grid">
      ${card('Bootloader mode',`<div class="stack">
        <p>${d.phase==='bootloader'?'The controller is in its update window.':
          'In the simulator, OMF-BL with patch v1 can enter recovery once the stove is off and cool. On a real controller, the cold check is still unverified.'}</p>
        <div class="row">
          ${button('Enter bootloader mode','chip',`id="svcEnter" ${d.can_enter?'':'disabled'}`,'primary')}
          ${d.simulated?button('Simulate power cycle','power',`id="svcCycle" ${d.can_cycle?'':'disabled'}`):''}
        </div>
        ${d.can_flash?tabLink('flash','Choose flash mode'):tabLink('backup','Open backup')}
      </div>`)}
      ${card('Identify software',`<div class="stack">
        <p>Check the running application for a patch marker or identify the loader during its update window. A patch marker alone cannot identify the loader.</p>
        <div class="row">${button('Check identity','search',`id="svcDetect" ${d.mode==='disconnected'?'disabled':''}`)}</div>
      </div>`)}
    </div>`;
  }

  selectSource() {
    modal('Select a service source',`<div class="stack svc-source">
      <p>Changing sources starts a new session. Keep your saved files.</p>
      ${this.data.power_5v?message(socketPower,'warn'):''}
      ${button('J3 · Running application or simulator','plug','id="svcApplication"')}
      ${button('J5 · Read with PICkit 3','chip','id="svcPickit"')}
      ${button('J3 · Bootloader and program backup','search','id="svcLoader"')}
      ${button('Simulate unverified firmware 2.73','shield','id="svcUnknown"','ghost')}
      <div id="svcSourceDetails"></div>
    </div>`);
    $('#svcApplication').onclick=()=>run(S.chooseSource);
    $('#svcUnknown').onclick=()=>run(()=>this.action('open',{mode:'unknown',ack:true}));
    $('#svcPickit').onclick=()=>run(()=>this.hardware('pickit'));
    $('#svcLoader').onclick=()=>run(()=>this.hardware('loader'));
  }

  async hardware(mode) {
    // A late response must not replace a newer selection or reopen a closed dialog.
    const area=document.createElement('div');
    $('#svcSourceDetails').replaceChildren(area);
    const loader=mode==='loader';
    const {ports,pickit}=await api(loader?'ports':'service-dependencies');
    if(!area.isConnected || !$('#modal').open) return;
    if(!loader && !pickit.found){
      area.className='stack';
      area.innerHTML=`${message(pickit.missing?'PICkit 3 requires Microchip MPLAB X IPE '+pickit.version+'.':pickit.message,'warn')}
        <p>${esc(pickit.instructions)}</p>
        <div class="row">
          ${pickit.download_url?`<a class="btn primary" href="${esc(pickit.download_url)}" target="_blank" rel="noopener noreferrer">
            ${icon('download',16)}Download MPLAB X ${esc(pickit.version)}</a>`:''}
          <a href="${esc(pickit.archive_url)}" target="_blank" rel="noopener noreferrer">Microchip archives</a>
        </div>
        <div class="row">${button('Check again','refresh','id="svcCheckPickit"')}</div>`;
      $('#svcCheckPickit').onclick=()=>run(()=>this.hardware('pickit'));
      area.scrollIntoView({block:'nearest'});
      return;
    }
    area.innerHTML=`<form class="stack" id="svcOpenForm" autocomplete="off">
      ${loader?`<div>${field('svcSourcePort','Serial port',portOptions(ports,this.data.port || ''))}
        <p class="muted tiny">OMF-BL v1.1 supports J3 program backup. Save settings from the running application on the same port first if converting formats.</p></div>`:
        `<p>${esc(pickit.message)}</p>
        <label class="row svc-check"><input id="svcPower5V" type="checkbox">Power target from PICkit 3 at 5.0 V</label>
        <p class="muted tiny">Only for a removed PIC in an isolated socket with no other supply. The chip needs power for reads and writes.</p>
        <div id="svcSocketConsent"></div>`}
      <div id="svcBench"><p>${loader?'Wait for the PICkit to finish and release reset. Opening a serial port can toggle control lines. Use an isolated J3 cable with no reset lead.':'Stop J3 traffic before the PICkit read. Reading can interrupt the controller.'}</p>
        ${benchNotice()}</div>
      ${ack(isolated,'svcIsolated')}
      ${loader?ack('The controller is already in bootloader mode.','svcInLoader'):''}
      <button class="btn primary" type="submit" ${loader&&!ports.length?'disabled':''}>${loader?'Identify bootloader':'Read chip'}</button>
    </form>`;
    if(loader) $('#svcSourcePort').required=true;
    else $('#svcPower5V').onchange=e=>{
      $('#svcIsolated').checked=false;
      $('#svcBench').hidden=e.target.checked;
      $('#svcSocketConsent').innerHTML=e.target.checked?message(socketPower,'warn')+ack(socketOnly,'svcSocketOnly'):'';
    };
    $('#svcOpenForm').onsubmit=e=>{
      e.preventDefault();
      const params={mode,ack:$('#svcIsolated').checked};
      if(loader)params.port=$('#svcSourcePort').value;
      else if($('#svcPower5V').checked){
        if(!params.ack || !$('#svcSocketOnly')?.checked)return;
        Object.assign(params,{power_5v:true,socket_only:true});
      }
      run(()=>this.action('open',params));
    };
    area.scrollIntoView({block:'nearest'});
  }

  updateForm() {
    const d=this.data, c=this.choice, settings=this.tab==='settings';
    if(!d.can_flash) return card(settings?'Settings migration':'Flashing locked',`<div class="stack">
      <p>${d.power_5v?'Create a full chip backup in this session.':'Create a full backup, or a J3 program backup with OMF-BL v1.1, in this session.'} A settings file alone cannot unlock Flash.</p>
      <div class="row">${tabLink('backup','Open backup')}</div></div>`);
    const j3=c.route==='j3', program=d.backup_kind==='program', firmware=usesFirmware(c.operation);
    const keepLoader=c.operation==='firmware', restore=c.operation==='restore';
    const choosePort=j3&&!d.simulated&&!program;
    const blocked=restore?!c.file:firmware&&(!c.version || (!c.updateFormat&&c.settings) ||
      (c.version==='custom'&&!c.file) || (choosePort&&!c.port) || (keepLoader&&d.loader==='unknown'));
    const choices=Object.entries(operations).filter(([key])=>!settings||usesFirmware(key));
    const input=(key,label,accept) => c[key]?
      `<div class="row between"><span>${esc(label)}<br><b>${esc(c[key].name)}</b></span>${button('Remove','x',`data-clear="${key}"`,'small')}</div>`:
      `<label class="field">${esc(label)}<input type="file" data-file="${key}" accept="${accept}"></label>`;
    return `<div class="svc-grid">
      ${card(settings?'Choose a settings format':'Choose what to flash',`<div id="svcChoices" class="stack">
        ${settings?'<p>Choose the target firmware. The app compares its settings format with your verified backup and previews any conversion.</p>':''}
        <div class="grid2">
          ${field('svcOperation','Flash mode',choices.map(([key,title])=>option(key,title,c.operation)).join(''),program)}
          ${field('svcRoute','Update through',(d.power_5v?['j5']:['j5','j3']).map(r=>option(r,routeName(r,d.power_5v),c.route)).join(''),d.power_5v||program||!firmware)}
        </div>
        ${program?`<p class="muted tiny">This backup unlocks J3 firmware updates${d.simulated?'':' on '+esc(d.port)}. Use a full backup for other modes.</p>`:''}
        ${choosePort?`<div class="row svc-port">${field('svcPort','J3 serial port',portOptions(this.ports,c.port))}
          ${button('Scan','refresh','id="svcPorts"')}</div>
          <p>Preview reads the PIC through J5. Select the J3 port now and keep serial traffic idle until the PICkit finishes and releases reset.</p>
          ${benchNotice()}`:''}
        ${restore?`<p>Choose an earlier full backup from this controller. This restores the firmware, bootloader and settings while keeping the current chip configuration and IDs.</p>
          ${input('file','Full backup (controller.hex)','.hex')}`:`
          <div>
            ${field('svcLoaderChoice','Bootloader',keepLoader ? option(d.loader,loaderName(d.loader),c.loader) :
                Object.keys(loaders).map(v=>option(v,loaderName(v),c.loader)).join(''),keepLoader)}
            <span class="muted tiny">${keepLoader?'Keep the installed bootloader.':firmware?
              'Install both the selected bootloader and firmware.':'Keep the exact firmware and settings. J5 writes and verifies a rebuilt image.'}</span>
          </div>
          ${firmware?this.applicationForm(input):`<details ${c.file?'open':''}><summary>Use a local bootloader (optional)</summary>
            <div class="stack">${input('file','Recognized bootloader (.hex)','.hex')}
              <span class="muted tiny">Choose the matching bootloader above. Leave empty to use the bundled copy.</span>
            </div></details>`}`}
        ${button(settings&&c.version!=='custom'&&c.updateFormat?'Preview conversion':'Preview update','search',
          `id="svcPreview" ${blocked?'disabled':''}`,'primary')}
        ${keepLoader&&d.loader==='unknown'?message('Identify the installed bootloader before retaining it.','warn'):''}
      </div>`)}
      <div id="svcReview">${this.review()}</div>
    </div>`;
  }

  applicationForm(input) {
    const d=this.data, c=this.choice, j3=c.route==='j3', noSettings=d.backup_kind==='program'&&!d.settings_available;
    return `${field('svcVersion','Target firmware',option('','Choose a version',c.version)+
          versions.map(v=>option(v,v+' · Format '+({'2.02':'04','2.06':'05'}[v]||'07'),c.version)).join('')+
            (j3 && omf(d.loader)?option('custom','Custom application',c.version):''))}
        ${c.version==='custom'?`<div class="stack">
          ${input('file','Custom application (.hex)','.hex')}
          <span class="muted tiny">Use a complete 7,808-word application or full PICkit dump. Only the application will be used.</span>
          ${message('The current settings stay unchanged. You must verify compatibility with this stove and its settings format. Only backup and flashing will be available afterward.','warn')}
        </div>`:`<div>
          <label class="row svc-check"><input type="checkbox" id="svcUpdateFormat" ${c.updateFormat?'checked':''} ${noSettings?'disabled':''}>Update settings format</label>
          <span class="muted tiny">${noSettings?'No paired settings backup. Use a firmware with the same settings format.':
            !c.updateFormat?'Keep all 256 settings bytes. The firmware must accept the current format.':
            j3?'J3 writes the application first, then updates settings if needed.':
            'Convert settings if needed and include them in the PICkit image.'}</span>
          ${!c.updateFormat && c.settings?message('Remove the settings file or enable Update settings format to restore it.','warn'):''}
        </div>
        <div>
          <label class="row svc-check"><input type="checkbox" id="svcPatch" ${c.patch?'checked':''}
            ${d.simulated && omf(c.loader)?'':'disabled'}>Apply OpenMaxFire patch v1</label>
          <span class="muted tiny">Available only with OMF-BL in the simulator.</span>
          ${!d.power_5v&&!j3&&omf(d.loader)?'<p class="tiny muted">For a custom application, select J3 above.</p>':''}
        </div>
        <details ${c.file||c.settings?'open':''}><summary>Use local files (optional)</summary>
          <div class="stack">
            ${input('file','Verified firmware image (.hex)','.hex')}
            <span class="tiny muted">Choose the matching target version above. Leave empty to use the bundled image.</span>
            ${c.updateFormat||c.settings?`${input('settings','Previous settings backup (.json)','.json')}
              <span class="tiny muted">Restore a backup from this controller for the exact target release. ${j3?'J3 requires unchanged identity and reserved bytes.':'The backup replaces all 256 settings bytes.'}</span>`:''}
          </div>
        </details>`}`;
  }

  review() {
    const p=this.plan, settings=this.tab==='settings';
    if(!p)return card('Review before writing',`<div class="stack">
      <p>Preview the target image, settings conversion and any issues. Nothing is written until you confirm.</p>
      <p class="muted">The original files stay in your backup folder.</p></div>`);
    return card(settings?'Settings preview':'Update preview',`<div class="stack">
      ${planSummary(p,this.data)}
      ${migration(p.migration,p.operation)}
      ${p.blocker?message(p.blocker,'bad'):''}
      ${settings?tabLink('flash','Review flash'):
        button(this.data.simulated?'Review simulated flash':'Review physical flash','upload',
          `id="svcConfirm" ${p.allowed?'':'disabled'}`,this.data.simulated?'primary':'danger')}
    </div>`);
  }

  async refreshPorts(){
    this.plan=null;
    this.choice.port='';
    this.ports=[];
    this.draw();
    this.ports=(await api('ports')).ports;
    this.draw();
  }

  bindChoices() {
    const c=this.choice;
    $('#svcChoices').onchange=e=>{
      const input=e.target;
      if(S.busy){this.draw();return;}
      this.plan=null;
      this.error='';
      if(input.dataset.file) c[input.dataset.file]=input.files[0];
      if(input.id==='svcOperation') {
        // A loader file must never be reused as a firmware or restore file.
        c.file=c.settings=null;
        c.operation=input.value;
        if(c.operation!=='firmware') c.route='j5';
        if(!usesFirmware(c.operation)) c.patch=false;
      }
      if(input.id==='svcVersion') {
        if(c.version==='custom'||input.value==='custom')c.file=null;
        if(input.value==='custom') c.settings=null;
        c.version=input.value;
      }
      if(input.id==='svcLoaderChoice') c.loader=input.value;
      if(input.id==='svcPatch') c.patch=input.checked;
      if(input.id==='svcUpdateFormat') c.updateFormat=input.checked;
      if(input.id==='svcPort') c.port=input.value;
      if(input.id==='svcRoute'){
        c.route=input.value;
        if(c.route==='j3') c.operation='firmware';
      }
      if(c.operation==='firmware') c.loader=this.data.loader;
      else if(c.loader==='unknown') c.loader='stock';
      if(c.version==='custom' && c.route!=='j3'){
        c.version='';
        c.file=null;
      }
      if(!omf(c.loader)||c.version==='custom') c.patch=false;
      if(input.id==='svcRoute' && c.route==='j3' && !this.data.simulated) return run(()=>this.refreshPorts());
      this.draw();
      if(input.id) $('#'+input.id)?.focus({preventScroll:true});
    };
  }

  async preview() {
    const c=this.choice;
    const params={operation:c.operation,route:c.route};
    if(c.operation!=='restore') params.loader=c.loader;
    if(usesFirmware(c.operation)) Object.assign(params,{version:c.version,patch:c.patch,
      update_format:c.version!=='custom' && c.updateFormat});
    this.plan=null;
    $('#svcReview').innerHTML=this.review();
    if(c.route==='j3'&&!this.data.simulated&&this.data.mode!=='loader') params.port=c.port;
    if([c.file,c.settings].some(file=>file?.size>524288)) throw new Error('Use files of 512 KiB or less.');
    if(c.file) params.supplied=await fileText(c.file);
    if(usesFirmware(c.operation)&&c.settings) params.settings_backup=await fileText(c.settings);
    await this.action('plan',params);
  }

  confirm() {
    const p=this.plan, simulated=this.data.simulated;
    if(!p?.allowed || !this.data.can_flash || !p.confirm) return;
    modal(simulated?'Confirm simulated flash':'Confirm physical flash',`<form id="svcFlashForm" class="stack">
      ${planSummary(p,this.data)}
      ${message(simulated?'Only the simulator changes. Make a new backup before the next update.':
        'This writes to the chip. A failed or incompatible update can disable the stove or make operation unsafe. Do not disconnect during programming.',simulated?'':'warn')}
      ${!simulated&&!this.data.power_5v?benchNotice():''}
      ${!simulated&&p.route==='j3'?message('Wait for the PICkit to finish and release reset. '+(this.data.backup_kind==='program'?
        'Use the same controller and J3 port. Confirm during the loader window. Keep J3 connected through readback and any settings update.':
        'Confirm during the loader window on this controller. Keep J3 connected through the settings step. Stop J3 traffic before verifying with PICkit 3.')):''}
      ${p.version==='custom'?ack('I verified this application and its compatibility with the existing settings.','svcCustomAck'):''}
      ${simulated?'':ack(this.data.power_5v?socketOnly+' This is the same chip I backed up.':isolated+' This is the same controller I backed up.','svcFlashAck')}
      <label class="field"><span>Type <code>${esc(p.confirm)}</code> to confirm</span>
        <input id="svcPhrase" type="text" autocomplete="off" autocapitalize="off" required spellcheck="false"></label>
      <div class="row between">${button('Cancel','','id="svcCancel"')}
        <button type="submit" id="svcWrite" class="btn ${simulated?'primary':'danger'}" disabled>
          ${simulated?'Flash simulator':this.data.power_5v?'Flash chip':'Flash controller'}</button></div>
    </form>`);
    $('#svcCancel').onclick=closeModal;
    const form=$('#svcFlashForm'), phrase=$('#svcPhrase'), check=$('#svcFlashAck');
    const valid=()=>this.plan===p && phrase.value===p.confirm && (simulated||check.checked)
      && (p.version!=='custom'||$('#svcCustomAck').checked);
    form.oninput=()=>{ $('#svcWrite').disabled=!valid(); };
    form.onsubmit=e=>{
      e.preventDefault();
      if(!valid())return;
      $('#svcWrite').disabled=true;
      run(()=>this.action('flash',{confirm:phrase.value,token:p.token,ack:true}));
    };
  }
}

export async function renderService() {
  new FirmwareService(await api('service-info')).draw();
}
