import {S,$,api,esc,icon,button,view,modal,closeModal,run,toast,message} from './ui.js';
import {renderDashboard, updateDashboard} from './monitor.js';
import {renderTelemetry, updateTelemetry, renderFaults, renderDiagnostics, renderFlue, updateFlue} from './instruments.js';
import {help, enableAudio} from './help.js';
import {renderLogs, renderReplay, refreshLog} from './logs.js';
import {renderSettings} from './settings.js';
import {renderCheckout} from './checkout.js';

const pages = {
  overview:['Overview','home',renderDashboard],
  settings:['Fuel settings','sliders',renderSettings],
  calibration:['Fuel presets','settings',renderSettings],
  telemetry:['Telemetry','pulse',renderTelemetry],
  flue:['Flue monitor','wind',renderFlue],
  faults:['Fault history','alert',renderFaults],
  logs:['Data logging','database',renderLogs],
  replay:['Replay','history',renderReplay],
  diagnostics:['Diagnostics','gauge',renderDiagnostics],
  checkout:['Checkout','clipboard',renderCheckout],
  backups:['Backups & reports','file',renderSettings]
};
const sections={overview:'My stove',telemetry:'Monitor',diagnostics:'Service'};
const timeText=t=>new Date(t).toLocaleTimeString([], {hour:'2-digit',minute:'2-digit',second:'2-digit',hour12:false});
const nav=$('#navigation');
nav.innerHTML=Object.entries(pages).map(([id,[title,i]])=>
  (sections[id]?`<h3>${sections[id]}</h3>`:'')+
  `<button data-page="${id}">${icon(i)}${title}<span id="badge-${id}"></span></button>`).join('');
$('#railBottom').innerHTML=`<button id="help">${icon('help')}Help & shortcuts</button>
  <div class="local">${icon('terminal',16)} Local session</div>`;

function header(){
  const c=S.connection, connected=c.connected;
  $('#top').innerHTML=`<div class="row"><button id="menu" aria-label="Toggle navigation">${icon('menu',22)}</button>
    <h1>${pages[S.page][0]}</h1></div>
    <div class="row tools">
    <button id="record" data-page="logs" title="Open the telemetry recorder"></button>
    <div id="freshness"></div>
    ${button('',S.paused?'play':'pause',`id="pause" aria-label="${S.paused?'Resume':'Pause'} polling" title="${S.paused?'Resume':'Pause'} polling" ${!connected?'disabled':''}`,'square')}
    <button class="btn" id="source"><span class="dot ${connected && !S.failed?'green':''}"></span>${connected?c.simulated?'Simulator':'Serial · read only':'Disconnected'}${icon('down',15)}</button></div>`;
  $('#menu').onclick=()=>document.body.classList.toggle('expanded');
  $('#source').onclick=()=>run(connectionDialog);
  $('#pause').onclick=()=>run(togglePause);
  document.title=pages[S.page][0]+' · OpenMaxFire';
  nav.querySelectorAll('button').forEach(b=>b.setAttribute('aria-current',b.dataset.page===S.page?'page':'false'));
  freshness();
}

function freshness(){
  if(!$('#freshness')) return;
  const time = S.status?.snapshot.observed_utc;
  $('#freshness').textContent= !S.connection.connected?'':S.failed?'Read failed':S.paused?'Polling paused':time?'Updated '+timeText(time):'Reading…';
  $('#record').textContent=S.log.state==='recording'?'● REC':S.log.state==='paused'?'Log paused':'';
  const alarms = S.status?.snapshot.alarms;
  const active=S.status?.alarm_summary?.active || alarms && (alarms.fault_code || alarms.indicator_active_mask || alarms.firebox_door_warning || alarms.ash_drawer_warning || alarms.feeder_wheel_warning);
  $('#badge-faults').textContent=active?'!':'';
  $('#badge-flue').textContent=S.status?.flue?.alerts?.length?'!':'';
}
function updateActive(){
  freshness();
  if(S.status && $('#noReading')){
    Promise.resolve(pages[S.page][2]()).catch(e=>toast(e.message,'bad'));
    return;
  }
  if(S.page==='overview') updateDashboard();
  if(S.page==='telemetry') updateTelemetry();
  if(S.page==='faults') renderFaults();
  if(S.page==='flue') updateFlue();
  if(S.page==='logs') refreshLog();
}
async function poll(){
  if(!S.connection.connected) return;
  try {
    const d=await api('status'), s=d.snapshot;
    S.status=d;
    S.history.push({...s.telemetry,current_heat_level:s.current_heat_level,time:Date.parse(s.observed_utc)});
    if(S.history.length>1800) S.history.shift();
    S.failed=false;
    $('#banner').innerHTML=s.fresh?'':message('Some data is stale. Check the readings before continuing.','warn');
    freshness();
    return d;
  } catch(e){
    S.failed=true; S.paused=true;
    $('#banner').innerHTML=message(e.message+' Polling stopped. Values shown are from the last successful read. Reconnect or reload if the source changed.','bad');
    header(); updateActive(); throw e;
  }
}
async function togglePause(){
  if(!S.connection.connected)return;
  S.paused=!S.paused;
  if(!S.paused) await poll();
  header();updateActive();
}
function schedule(){
  setTimeout(async()=>{
    if(!S.paused && !S.busy && S.connection.connected && (!document.hidden || S.log.state==='recording')){
      S.polling=run(async()=>{await poll();updateActive();});
      await S.polling;
      S.polling=null;
    }
    schedule();
  },S.interval);
}

async function navigate(page) {
  if(!Object.hasOwn(pages,page))return;
  document.body.classList.remove('expanded');
  S.page=page;
  sessionStorage.setItem('omf-page',page);
  header();
  $('#heading').innerHTML='';
  window.scrollTo(0,0);
  if(!S.connection.connected && !['logs','replay','checkout'].includes(page)){
    view(`<section class="empty">${icon('plug',36)}<h2>No controller connected</h2>
    <p>Open a simulator, select a read-only serial connection or explore recorded traffic.</p>
    <div class="row">${button('Choose source','plug','id="choose"','primary')}${button('Open replay','history','data-page="replay"')}</div></section>`);
    $('#choose').onclick=()=>run(connectionDialog);
    return;
  }
  if(!S.status && ['overview','telemetry','faults','flue'].includes(page)){
    view('<div class="empty" id="noReading">No readings available. Resume polling or choose a new source.</div>');
    return;
  }
  view('<div class="empty" data-loading>Reading '+pages[page][0].toLowerCase()+'…</div>');
  await pages[page][2](page);
}
document.addEventListener('click',e=>{
  const b=e.target.closest('[data-page]');
  if(b){if($('#modal').open)closeModal();run(()=>navigate(b.dataset.page));}
});
$('#shade').onclick=()=>document.body.classList.remove('expanded');

async function connectionDialog(){
  const c=S.connection;
  modal('Connection',`<div class="stack">
    <div class="row between"><b>${!c.connected?'Disconnected':esc(c.simulated?'Simulator':c.port)+' · '+esc(c.profile)+' / '+esc(c.format)}</b>
    ${c.connected?button('Disconnect','plug','id="disconnect"','small'):''}</div>
    <div class="tabs" id="sourceTabs"><button data-mode="sim">Simulator</button><button data-mode="live">Serial · read only</button></div>
    <form id="connectForm" class="stack"><div id="sourceOptions"></div>
    <div class="muted">Changing sources starts a new session. Export logs and reports first.</div>
    <button type="submit" class="btn primary" id="doConnect"></button></form></div>`);
  const form=$('#connectForm');
  async function options(mode){
    $('#sourceTabs').querySelectorAll('button').forEach(b=>b.classList.toggle('active',b.dataset.mode===mode));
    const sim=mode==='sim';
    form.dataset.mode=mode;
    const submit=$('#doConnect');submit.disabled=true;
    submit.textContent=sim?'Start simulator':'Connect read-only';
    const area=$('#sourceOptions');
    if(sim){
      area.innerHTML=`<label class="field">Firmware profile<select name="profile">${S.profiles.map(p=>
        `<option value="${esc(p.firmware_version)}" ${p.firmware_version===c.profile?'selected':''}>MaxFire ${esc(p.firmware_version)} · Format ${esc(p.data_format)}</option>`).join('')}</select></label>
        <p class="muted">Simulated sensors and controls use an in-memory controller. No serial port is opened.</p>`;
      submit.disabled=false;
    } else {
      area.innerHTML='Looking for serial ports…';
      const {ports}=await api('ports');
      area.innerHTML=`<div class="stack"><div class="row between"><b>Serial port</b>${button('Scan again','refresh','id="scan"','small')}</div>
        ${ports.length?`<select aria-label="Serial port" name="port">${ports.map(p=>`<option value="${esc(p.device)}">${esc(p.device)} · ${esc(p.description)}</option>`).join('')}</select>`:message('No serial ports detected. Connect a verified adapter, then scan again.')}
        <label class="field">Baud rate<select name="baudrate"><option value="">Auto detect</option><option>9600</option><option>19200</option></select></label>
        ${message('Opening a serial port may toggle control lines and reset a controller. Use only a verified isolated J3 setup with no reset lead.','warn')}
        <label class="row"><input required type="checkbox" name="ack">I have checked the connection and accept read-only access.</label></div>`;
      $('#scan').onclick=()=>run(()=>options('live'));
      submit.disabled=!ports.length;
    }
  }
  $('#sourceTabs').onclick=e=>{if(e.target.dataset.mode)run(()=>options(e.target.dataset.mode));};
  if($('#disconnect'))$('#disconnect').onclick=()=>run(()=>switchSource('disconnect'));
  form.onsubmit=e=>{
    e.preventDefault();
    const data=new FormData(form);
    const params=form.dataset.mode==='sim'?{profile:data.get('profile')}:
      {port:data.get('port'),baudrate:Number(data.get('baudrate'))||null,ack_live:data.has('ack')};
    run(()=>switchSource('connect',params));
  };
  await options(c.connected&&!c.simulated?'live':'sim');
}

async function switchSource(action, params) {
  let d;
  try { d=await api(action,params); }
  catch(err){
    const info=await api('info');
    if(!info.connection.connected){
      closeModal();
      await start(info,'overview');
    }
    throw err;
  }
  closeModal();
  await start(d,'overview');
}
async function start(info,page) {
  S.version=info.version||S.version;
  S.settingsFocus=null;
  S.profiles=info.profiles||S.profiles;
  S.paused=!S.connection.connected;
  S.status=null; S.failed=false; S.command=null;
  S.history=(info.history||[]).map(p=>({...p,time:Date.now()+p.elapsed_seconds*1000}));
  S.log=await api('log',{operation:'status'});
  $('#banner').innerHTML='';
  header();
  if(S.connection.connected){
    try {await poll();} catch { /* Preserve the failure banner and source selector. */ }
  }
  await navigate(page);
}
S.help=help;
S.navigate=navigate;
$('#help').onclick=help;
document.addEventListener('pointerdown', enableAudio, {once:true});
document.addEventListener('keydown', e=>{
  if(e.key==='Escape')document.body.classList.remove('expanded');
  if(e.ctrlKey||e.altKey||e.metaKey||e.repeat||$('#modal').open||e.target.closest('input,select,textarea,[contenteditable]'))return;
  if(e.key==='?')help();
  if(e.key.toLowerCase()==='p')run(togglePause);
  if(S.page==='overview' && S.connection.simulated && !S.paused && !S.failed){
    if(/^[1-8]$/.test(e.key))document.querySelector('[data-level="'+e.key+'"]')?.click();
    else if(e.key==='+'||e.key==='-')document.querySelector(e.key==='+'?'[data-control=up]':'[data-control=down]')?.click();
  }
});
document.addEventListener('omf-poll',()=>run(async()=>{await poll();updateActive();}));
S.poll=poll;
S.update=updateActive;
run(async()=>{
  try {
    const info=await api('info');
    const last=sessionStorage.getItem('omf-page');
    await start(info,Object.hasOwn(pages,last)?last:'overview');
  } catch(e) {
    view(message(e.message,'bad')+button('Retry','refresh','id="retry"'));
    $('#retry').onclick=()=>location.reload();
  }
}).then(schedule);
