import {api,S,$,esc,label,icon,button,card,table,pill,modal,download,view,message,run} from './ui.js';
import {chart} from './chart.js';

const valueText = n=>n==null?'—':typeof n==='boolean'?n?'Yes':'No':typeof n==='number'?n.toLocaleString(undefined,{maximumFractionDigits:3}):String(n);
const time = t=>t?new Date(t).toLocaleString():'Unknown';
const hex = n=>n==null?'—':n.toString(16).toUpperCase().padStart(2,'0');
const details=(name,data)=>modal(name,'<pre>'+esc(JSON.stringify(data,null,2))+'</pre>');
const exportBtn = (id='save')=>button('Export JSON','download','id="'+id+'"','small');
const withUnit=(v,unit='')=>v==null?'—':valueText(v)+(unit?' '+unit:'');
const switchText=(on,yes='Open',no='Closed')=>on==null?'—':on?yes:no;
const measurements=rows=>'<dl class="ins-values">'+rows.map(([k,v])=>
  '<div><dt>'+esc(k)+'</dt><dd>'+esc(v??'—')+'</dd></div>').join('')+'</dl>';
const lamps=(mask,caption)=>`<div class="ins-lamps" role="img" aria-label="${esc(caption)} ${mask==null?'unknown':Array.from({length:8},(_,i)=>mask&(1<<i)?i+1:null).filter(Boolean).join(', ')||'all off'}">
  ${Array.from({length:8},(_,i)=>`<span class="${mask==null?'unknown':mask&(1<<i)?'lit':''}">${i+1}</span>`).join('')}</div>`;

function switches(s){
  const p=s.physical_inputs,t=s.telemetry;
  return measurements([
    ['Firebox door',switchText(p?.firebox_door_open)],
    ['Ash drawer',switchText(p?.ash_drawer_open)],
    ...(s.data_format==='04'?[]:[
      ['Door timer',withUnit(t.fire_door_timer_seconds,'s')],
      ['Drawer timer',withUnit(t.ash_drawer_timer_seconds,'s')]
    ])
  ]);
}
function instrumentPanel(){
  const {snapshot:s,ash_estimate:ash,panel_led_mask:demoLamps}=S.status;
  const t=s.telemetry,p=s.physical_inputs,early=s.data_format==='04';
  const mask=early?s.alarms.indicator_active_mask:t.display_led_raw??demoLamps;
  const temp=S.unit==='F'?t.board_temperature_f:t.board_temperature_c;
  const pressed=['on','off','up','down'].filter(k=>s.panel_buttons?.[k]);
  const trim=(raw,pct)=>pct==null?withUnit(raw,'counts'):withUnit(pct,'%')+' · '+valueText(raw);
  const eta=ash.display?ash.display+(ash.seconds==null?'':' hh:mm'):({
    missing_configuration:'Run diagnostics',
    invalid_configuration:'Check settings',
    inactive_or_unknown_state:'Inactive',
    incomplete_sweep:'Waiting for data',
    hours_overflow:'Over 255 hours'
  })[ash.reason]??'—';
  return `<div class="ins-grid">
    <section><h3>${icon('flame')} Panel lights${early?' · held':''}</h3>
      ${lamps(mask,early?'Retained indicators':'Panel lights')}
      ${measurements([
        ['State',s.operating_state?.label],
        ['Heat now / selected',valueText(s.current_heat_level)+' / '+valueText(s.target_heat_level)],
        ['Thermostat',switchText(s.thermostat_demand,'Calling for heat','Idle')],
        ['Fuel switch',switchText(p?.fuel_a_corn,'Fuel A','Fuel B')],
        ['Pressed buttons',s.panel_buttons?pressed.map(label).join(', ')||'None':'—']
      ])}
    </section>
    <section><h3>${icon('wind')} Air &amp; ignition</h3>${measurements([
      ['Control board',withUnit(temp,'°'+S.unit)],
      ['Exhaust probe',withUnit(t.thermocouple_points,'points')],
      ['Exhaust fan',early?withUnit(t.exhaust_fan_count,'counts'):withUnit(t.exhaust_fan_rpm,'rpm')],
      ...(!early?[
        ['Fan target',withUnit(t.exhaust_target_rpm,'rpm')],
        ['Fan phase',valueText(t.bixcheck_exhaust_phase)]
      ]:[]),
      ['Convection fan',withUnit(t.convection_percent,'%')],
      ['Igniter',early?withUnit(t.format04_igniter_status_raw,'raw'):s.igniter_state?.label],
      ...(!early?[['Igniter current',withUnit(t.igniter_current_raw,'raw')]]:[])
    ])}</section>
    <section><h3>${icon('clock')} Fuel &amp; ash</h3>${measurements([
      ['Feed on',early?withUnit(t.format04_feed_on_raw,'counts'):withUnit(t.feed_on_seconds,'s')],
      ['Feed off',early?withUnit(t.format04_feed_off_raw,'counts'):withUnit(t.feed_off_seconds,'s')],
      ...(!early?[
        ['Feed cycle',withUnit(t.feed_cycle_seconds,'s')],
        ['Table cycle',withUnit(t.feed_cycle_table_seconds,'s')],
        ['Calibrated cycle',withUnit(t.feed_cycle_calibration_seconds,'s')]
      ]:[]),
      ['Ash counter',valueText(t.ash_level)],
      ...(!early?[['Dump target',valueText(t.ash_target)],['Next dump · est.',eta]]:[])
    ])}</section>
    <section><h3>${icon('sliders')} Switches &amp; trims</h3>${switches(s)}
      ${measurements([
        ['Feeder wheel sensor',switchText(p?.feeder_wheel_sensor,'On','Off')],
        ['Burn drive limit',switchText(p?.burn_drive_limit,'On','Off')],
        ['Fan dial',trim(t.fan_pot_raw,t.fan_trim_percent)],
        ['Feed dial',trim(t.feed_pot_raw,t.feed_trim_percent)]
      ])}
    </section>
  </div>
  <div class="row ins-note">
    ${pill(S.status.alarm_summary.title,S.status.alarm_summary.tone)}
    ${early?'':`<span class="tiny muted">Status in hex &nbsp; I²C ${hex(t.iic_status_raw)} &nbsp; Alarm ${hex(s.alarms.raw)} &nbsp; Flags ${hex(t.flag_status_raw)}</span>`}
    ${button('Fault history','alert','data-page="faults"','small ghost')}
  </div>`;
}

const flueChannels=[
  ['thermocouple_points','Exhaust probe','points'],
  ['exhaust_fan_rpm','Exhaust speed','rpm'],
  ['history_maximum_raw','History maximum','raw'],
  ['lowtemp_timer_raw','Low temperature timer','raw'],
  ['warning_raw','Warning flag',''],
  ['detected_raw','Detection flag',''],
  ['shutdown_raw','Shutdown flag','']
];
export function renderFlue(){
  if(!S.status)return;
  if(!S.status.flue.supported){
    view(card('Flue monitor',`<div class="stack">
      ${message('This firmware uses an earlier display layout without the BixCheck 5 flue monitor. Use the retained panel lights in Fault history and check the exhaust probe in Telemetry.')}
      <div class="row">${button('Fault history','alert','data-page="faults"')}${button('Telemetry','pulse','data-page="telemetry"')}</div></div>`));
    return;
  }
  const select=`<select aria-label="Flue trend" id="flueMetric">${flueChannels.map(([k,n,u])=>`<option value="${k}">${n}${u?' · '+u:''}</option>`).join('')}</select>`;
  view(`<div class="stack">
    ${card('Blocked flue monitor','<div id="flueSignals" class="stack"></div>',exportBtn('flueSave'))}
    ${card('Recent readings','<div id="flueTrend"></div>',select)}
    ${card('Controller history',`<div class="stack"><div id="flueWindows" class="grid2"></div>
      <p class="muted tiny">These are the eight slots in each controller table, in address order. Some slots can also carry event data. Missing or expired readings show a dash.</p></div>`)}
    ${card('Flue values','<div id="flueValues"></div>',button('All readings','pulse','data-page="telemetry"','small'))}
  </div>`);
  $('#flueMetric').onchange=updateFlue;
  $('#flueSave').onclick=()=>download('flue-'+S.connection.profile+'.json',{
    profile:S.status.snapshot.profile_key,observed_utc:S.status.snapshot.observed_utc,
    ...S.status.flue,log_fields:S.status.snapshot.flue_log_fields,
    diagnostic_bytes:S.status.snapshot.diagnostic_bytes
  });
  updateFlue();
}
function flueWindow(title,start,slots){
  return `<div><h3>${title}</h3><div class="ins-slots">${slots.map((value,i)=>
    `<div><span class="tiny muted mono">DW${hex(start+i)}</span><b>${valueText(value)}</b></div>`).join('')}</div></div>`;
}
export function updateFlue(){
  if(!$('#flueSignals')||!S.status)return;
  const {flue:f,snapshot:s,alarm_summary:a}=S.status,t=s.telemetry,log=s.flue_log_fields;
  const flagRows=f.fields.filter(row=>row.flag).map(row=>`<div><span>${esc(row.label)}</span>
    ${row.stale?pill('Stale','warn'):row.value===1?pill('Active','bad'):row.value===0?pill('Off','good'):pill(row.value==null?'Unknown':'Raw '+row.value)}
    </div>`).join('');
  const reset=f.fields[12]?.value;
  const tips=f.alerts.length?message(f.alerts.join(' · ')+'. '+a.hint,a.tone):
    '<p class="muted">The controller watches for a rapid drop in exhaust temperature. A warning can also mean low fuel or a lean fire. Always check the stove panel.</p>';
  $('#flueSignals').innerHTML=`<div class="ins-flags">${flagRows}</div>${tips}
    <div class="grid2">${measurements([
      ['Exhaust probe',withUnit(t.thermocouple_points,'points')],
      ['Exhaust fan',withUnit(t.exhaust_fan_rpm,'rpm')],
      ['Flue drop limit',valueText(t.blocked_flue_drop_limit)],
      ['Lean burn drop limit',valueText(t.lean_burn_drop_limit)]
    ])}${measurements([
      ['History index',valueText(f.fields[5]?.value)],
      ['History maximum',withUnit(f.fields[6]?.value,'raw')],
      [f.fields[7]?.label,valueText(f.fields[7]?.value)],
      ...(s.firmware_version==='2.71'?[['Most recent sample',log?.recent_sample_raw==null?'—':valueText(log.recent_sample_raw)+' · DW'+hex(log.recent_sample_address)]]:[]),
      ...(s.firmware_version==='2.06'?[['Warning count',valueText(f.fields[3]?.value)]]:[])
    ])}</div>${reset>0?message('The controller is resetting the history table. Its samples are inactive during the reset.','warn'):''}`;
  const [key,,unit]=flueChannels.find(([k])=>k===$('#flueMetric').value);
  $('#flueTrend').innerHTML=chart(f.samples,key,unit);
  $('#flueWindows').innerHTML=flueWindow('Normal',0x18,f.normal_history)+flueWindow('Warning',0x10,f.warning_history);
  const scroll=$('#flueValues .table-scroll')?.scrollLeft||0;
  $('#flueValues').innerHTML=table(['Field','Byte','Value','Age','Notes'],f.fields.map(r=>[
    esc(r.label),esc(r.address),valueText(r.value),
    r.stale?pill('Stale','warn'):r.age_seconds==null?'—':r.age_seconds.toFixed(2)+' s',
    '<span class="muted tiny">'+esc(r.note)+'</span>'
  ]));
  $('#flueValues .table-scroll').scrollLeft=scroll;
}

const displayValue=v=> v && typeof v==='object'?JSON.stringify(v):valueText(v);
export function readingsTable(items){
  if(!items.length)return message('No matching readings.');
  return table(['Reading','Value','Source','Raw hex','Age'],items.map(r=>[
    `<b>${esc(r.label)}</b><div class="muted tiny">${esc(r.key)}</div>`,
    esc(displayValue(r.value))+' '+esc(r.unit),
    `<span class="mono">${esc(r.source||'—')}</span>`,`<span class="mono">${esc(r.raw??'—')}</span>`,
    r.stale?pill('Stale','warn'):r.age_seconds==null?'—':r.age_seconds.toFixed(2)+' s'
  ]));
}
export function renderTelemetry(){
  view(`<div class="stack">
    ${card('Stove monitor','<div id="insPanel"></div>',
      '<div class="row">'+button('Flue monitor','wind','data-page="flue"','small')+button('Diagnostics','pulse','data-page="diagnostics"','small')+'</div>')}
    ${card('Controller readings',`
    <div class="row between filters"><label class="search">${icon('search')}<input type="search" id="query" placeholder="Filter by reading or register" aria-label="Filter readings"></label>
     <div class="row"><select id="group" aria-label="Reading type"><option value="">All readings</option><option value="telemetry.">Telemetry</option><option value="physical_inputs.">Inputs</option><option value="panel_buttons.">Panel</option><option value="alarms.">Alarms</option><option value="flue">Flue</option><option value="diagnostic_bytes.">DW bytes</option><option value="telemetry_bytes.">T bytes</option><option value="controller_registers.">Registers</option></select><span id="total" class="tiny muted"></span></div>
    </div><div id="readings"></div>`,`<div class="row">${button('Raw snapshot','file','id="raw"','small')}${exportBtn()}</div>`)}
    ${card('Read a register',`<form class="row" id="readRegister"><label class="field">Register<input required id="address" placeholder="CR02" maxlength="4" value="CR02"></label>
     <button class="btn primary">Read byte</button><output id="byte" class="mono"></output></form>`)}</div>`);
  $('#save').onclick=()=>download('telemetry-'+S.connection.profile+'.json',S.status);
  $('#raw').onclick=()=>details('Snapshot',S.status);
  $('#query').oninput=updateTelemetry;
  $('#group').onchange=updateTelemetry;
  $('#readRegister').onsubmit=e=>{
    e.preventDefault();
    run(async()=>{
      const match=/^([ACD])R?([0-9A-F]{2})$/.exec($('#address').value.trim().toUpperCase());
      if(!match)throw new Error('Enter a register such as CR02, A40 or DR01.');
      const r=await api('read',{unit:match[1],address:parseInt(match[2],16)});
      $('#byte').textContent=r.register+' = '+r.value+' (0x'+r.hex+')';
    });
  };
  updateTelemetry();
}
export function updateTelemetry(){
  if(!$('#readings')||!S.status)return;
  $('#insPanel').innerHTML=instrumentPanel();
  const term=$('#query').value.toLowerCase();
  const filtered=S.status.readings.filter(r=>r.key.startsWith($('#group').value)&&
    [r.label,r.key,r.source].some(v=>v?.toLowerCase().includes(term)));
  const scroll=$('.table-scroll',$('#readings'))?.scrollLeft||0;
  $('#total').textContent=filtered.length+' fields · age at poll';
  $('#readings').innerHTML=readingsTable(filtered);
  if(scroll&&$('#readings .table-scroll'))$('#readings .table-scroll').scrollLeft=scroll;
}
export function alarmTable(events){
  return events.length?table(['Observed','Indication','Source','Raw byte','Held mask','Continuity'],[...events].reverse().map(e=>[
    esc(time(e.observed_utc)),esc(e.title||'—'),esc(e.source),hex(e.raw),hex(e.indicator_mask),e.after_gap?'After gap':'Observed'
  ])):message('No alarm transitions have been recorded.');
}
export function renderFaults(){
  if(!S.status)return;
  const {snapshot:s,alarm_history:events,alarm_summary:summary,flue}=S.status,a=s.alarms;
  if(!$('#alarmList')){
    view(`<div class="stack">${card('Alarm state','<div id="alarmState" class="stack"></div>',button('View raw flags','file','id="flags"','small'))}
    <div class="grid2">
      ${card('Door & drawer','<div id="alarmInputs"></div><p class="tiny muted ins-note">Switches show the most recent position. A warning may remain after the switch closes.</p>')}
      ${card('Controller indications','<div id="alarmIndicators"></div>',button('Flue monitor','wind','data-page="flue"','small'))}
    </div>
    ${card('Observed changes','<p class="muted">This session includes changes and clear readings. Multiple rows can describe a single event. A gap means the controller was unobserved.</p><div id="alarmList"></div>',exportBtn())}</div>`);
    $('#flags').onclick=()=>details('Alarm evidence',S.status.snapshot.alarms);
    $('#save').onclick=()=>download('alarm-history.json',{
      connection:S.connection,alarms:S.status.snapshot.alarms,summary:S.status.alarm_summary,
      switches:S.status.snapshot.physical_inputs,flue_alerts:S.status.flue.alerts,events:S.status.alarm_history
    });
  }
  $('#alarmState').innerHTML=`<div class="row">${pill(summary.title,summary.tone)}<span>${esc(summary.hint)}</span></div>
    ${a.fault_evidence?'<span class="tiny muted">'+esc(a.fault_evidence)+'</span>':''}`;
  $('#alarmInputs').innerHTML=switches(s);
  $('#alarmIndicators').innerHTML=s.data_format==='04'
    ?lamps(a.indicator_active_mask,'Held lights')+measurements([
      ['Held lights',a.indicator_active_mask==null?'—':a.indicator_lights.join(', ')||'None'],
      ['Hold time',withUnit(a.indicator_hold_seconds,'s')],
      ['Latest flash byte',hex(a.indicator_instantaneous_raw)]
    ])
    :measurements([
      ['Door warning',switchText(a.firebox_door_warning,'Active','Off')],
      ['Alarm byte',hex(a.raw)],
      ['Flue signals',flue.alerts.join(', ')||(flue.fields.filter(r=>r.flag).every(r=>r.value===0)?'Off':'Unknown')]
    ])+'<p class="tiny muted ins-note">Only the door warning is confirmed for this alarm byte. Use the switch to check the drawer.</p>';
  const scroll=$('#alarmList .table-scroll')?.scrollLeft||0;
  $('#alarmList').innerHTML=alarmTable(events);
  if(scroll&&$('#alarmList .table-scroll'))$('#alarmList .table-scroll').scrollLeft=scroll;
}

export async function renderDiagnostics(){
  view(`<div class="stack">${card('Controller diagnostics',`<p>Read the controller identity, sensors and full 256-byte settings image. Check the link, checksum and format without changing settings.</p>
    <div class="row">${button('Run diagnostics','pulse','id="diagnose"','primary')}${button('Connection details','chip','id="info"')}${button('Check firmware patch','search','id="checkPatch"')}</div>
    <div id="patchResult" role="status"></div>`)}
    <div id="diagnosis"></div></div>`);
  $('#info').onclick=()=>run(async()=>{const {history,...info}=await api('info');details('Connection details',info);});
  $('#checkPatch').onclick=()=>run(async()=>{
    const result=$('#patchResult');
    result.textContent='Checking the firmware patch…';
    try{
      const d=await api('check-patch');
      result.innerHTML=message(d.message,['detected','absent'].includes(d.status)?'info':'warn');
    }catch(e){result.innerHTML=message('Patch check failed. '+e.message,'bad');}
  });
  $('#diagnose').onclick=()=>run(async()=>{
    const panel=$('#diagnosis');
    panel.innerHTML=message('Reading the controller. A complete image can take a while over serial.');
    try{
      const d=await api('diagnostics'), ash=d.ash_estimate,fields=d.configuration.fields;
      const identity=fields?measurements([
        ['Model',fields.model_name],['Serial number',fields.serial_number],
        ['Production date',fields.production_date],['Firmware',d.snapshot.firmware_version]
      ]):message('Settings could not be validated. Controller identity details are unavailable.','warn');
      panel.innerHTML=`<div class="stack">${card('Diagnostics report',
        '<div class="row between">'+pill(d.connection.simulated?'Simulator':'Serial read only')+'<span class="muted">'+esc(time(d.snapshot.observed_utc))+'</span></div>'+
        identity+table(['Check','Result','Evidence'],d.checks.map(ch=>[esc(ch.title),pill(label(ch.outcome),ch.outcome==='pass'?'good':ch.outcome==='fail'?'bad':'warn'),esc(ch.message)]))+
        '<p><b>Estimated ash dump</b> &nbsp;'+esc(ash?.display??label(ash?.reason??'Unavailable'))+(ash?.seconds!=null?' (hh:mm)':'')+'</p>'+
        '<div class="tiny muted mono">Backup SHA-256 '+esc(d.backup_sha256)+'</div>',
        '<div class="row">'+button('Full report','file','id="allChecks"','small')+exportBtn()+'</div>')}
        ${card('Sensor evidence',readingsTable(d.readings))}</div>`;
      $('#allChecks').onclick=()=>details('Diagnostics report',d);
      $('#save').onclick=()=>download('diagnostics-'+d.connection.profile+'.json',d);
    }catch(e){panel.innerHTML=message(e.message,'bad');}
  });
}
