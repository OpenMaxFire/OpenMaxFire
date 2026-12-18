import {api,S,$,esc,label,icon,button,card,table,pill,modal,closeModal,toast,download,view,message,run} from './ui.js';
import {loadQuick,updateQuick,openInputs} from './quick.js';
import {spark,chart} from './chart.js';

const valueText = n=>n==null?'—':typeof n==='boolean'?n?'Yes':'No':typeof n==='number'?n.toLocaleString(undefined,{maximumFractionDigits:3}):String(n);
const time = t=>t?new Date(t).toLocaleString():'Unknown';
const details=(name,data)=>modal(name,'<pre>'+esc(JSON.stringify(data,null,2))+'</pre>');
const sensors=[
  ['board_temperature_c','Board temperature','°C','thermometer','#ec7236'],
  ['exhaust_fan_rpm','Exhaust fan','RPM','fan','#2584bc'],
  ['convection_percent','Room fan','%','wind','#0c9c81'],
  ['thermocouple_points','Exhaust sensor','pts','bolt','#8562c3']
];
let trendIndex=0, period=60;
const sensorList=()=>{
  const s=sensors.slice();
  if(S.unit==='F')s[0]=['board_temperature_f','Board temperature','°F',...sensors[0].slice(3)];
  if(S.connection.format==='04')s[1]=['exhaust_fan_count','Exhaust fan','counts',...sensors[1].slice(3)];
  return s;
};
function showTrend(){
  if(!$('#trend'))return;
  const [key,name,unit,,color]=sensorList()[trendIndex];
  const points=S.history.filter(r=>r.time>=S.history.at(-1).time-period*1000);
  const values=points.map(p=>p[key]).filter(Number.isFinite);
  $('#trend').innerHTML=chart(points,key,unit,color);
  $('#legend').innerHTML=`<span class="row"><span class="dot" style="background:${color}"></span><b>${name} (${unit})</b></span>
     <span class="row tiny muted">${values.length?'Min '+valueText(Math.min(...values))+' &nbsp; Max '+valueText(Math.max(...values)):''}</span>`;
  document.querySelectorAll('.metric').forEach((m,i)=>m.setAttribute('aria-pressed',String(i===trendIndex)));
}

function receipts(){
  const items=S.command||[];
  modal('Control history',items.length?
    table(['Time','Request','Outcome',''],items.map((a,i)=>[esc(a.time),esc(a.name),esc(label(a.result.outcome)),button('Details','file','data-receipt="'+i+'"','small')]))+
    button('Export history','download','id="exportReceipts"'):
    message('Control results from this session will appear here.'));
  if(items.length){
    $('#exportReceipts').onclick=()=>download('control-history.json',items);
    document.querySelectorAll('[data-receipt]').forEach(b=>b.onclick=()=>details('Control result',items[b.dataset.receipt]));
  }
}

const phaseName={
  off:'Off',operating:'Operating',ramping:'Changing heat',cooldown:'Cooling down',
  prefill:'Starting up',started:'Starting up',starting:'Starting up',ignited:'Starting up',
  startup_error:'Start failed',ash_dump:'Emptying ash'
};
const activePhases=new Set(['operating','ramping','prefill','starting','started','ignited']);
const stateName=(v,yes,no)=>v==null?'Unknown':v?yes:no;
const showAsh=ash=>{
  if(ash?.seconds==null)return ash?.display||'No estimate';
  const minutes=Math.floor(ash.seconds/60);
  return minutes<1?'Under 1 min':minutes<60?'~'+minutes+' min':'~'+Math.floor(minutes/60)+' hr '+minutes%60+' min';
};

function statusRows(rows){
  return rows.map(([i,k,v,warn])=>`<div class="signal"><span>${icon(i,16)}${k}</span><b class="${warn?'warn-text':''}">${esc(v)}</b></div>`).join('');
}

function inputs(s){
  const p=s.physical_inputs||{}, a=S.status.alarm_summary;
  const fuel=stateName(p.fuel_a_corn,'Fuel A','Fuel B');
  const call=stateName(s.thermostat_demand,'Calling for heat','Satisfied');
  const switches=S.connection.simulated && S.status.demo;
  const lines=[
    ...switches ? [] : [['flame','Fuel switch',fuel],['thermometer','Thermostat',call]],
    ['door','Firebox door',stateName(p.firebox_door_open,'Open','Closed'),p.firebox_door_open],
    ['drawer','Ash drawer',stateName(p.ash_drawer_open,'Open','Closed'),p.ash_drawer_open],
    ['clock','Next ash dump',showAsh(S.status.ash_estimate)]
  ];
  const stale=S.failed || !s.fresh;
  const risk=stale?'':a?.tone==='good'?'good':a?.active?'warn':'';
  const title=stale?'Readings out of date':a?.title||'View fault history';
  const select=(name,i,text,values,selected)=>`<label class="signal">
    <span>${icon(i,16)}${text}</span>
    <select aria-label="Simulated ${text.toLowerCase()}" data-switch="${name}" ${stale||S.paused?'disabled':''}>
      ${values.map(([key,name])=>`<option value="${key}" ${key===selected?'selected':''}>${name}</option>`).join('')}
    </select></label>`;
  const controls=switches?
    select('fuel','flame','Fuel switch',[['A','Fuel A'],['B','Fuel B']],S.status.demo.fuel)+
    select('thermostat_demand','thermometer','Thermostat',[['on','Calling for heat'],['off','Satisfied']],S.status.demo.thermostat_demand?'on':'off'):'';
  return controls+statusRows(lines)+
    `<button class="fault-link ${risk}" data-page="faults">${icon(risk==='good'?'shield':'alert',17)}${esc(title)}${icon('right',16)}</button>`;
}

function cycle(s){
  const t=s.telemetry;
  const sec=n=>n==null?'—':valueText(n)+' s';
  return statusRows([
    ['bolt','Igniters',s.igniter_state?.label||'Unknown'],
    ['flame','Feed on',sec(t.feed_on_seconds)],['clock','Feed off',sec(t.feed_off_seconds)],
    ['history','Full feed cycle',sec(t.feed_cycle_seconds)],
    ['drawer','Ash counter',t.ash_level==null?'—':valueText(t.ash_level)+(t.ash_target!=null?' / '+valueText(t.ash_target):'')]
  ])+`<div class="row between cycle-links">${button('Flue monitor','wind','data-page="flue"','small')}${button('View readings','right','data-page="telemetry"','small ghost')}</div>`;
}

export async function renderDashboard(){
  view(`<div class="dashboard">
    <div class="split main-controls">
      <section class="hero">
        <div class="hero-data"><span class="state" id="phase"></span><h2>Bixby MaxFire</h2>
          <div class="hero-caption">Firmware ${esc(S.connection.profile)}<span>·</span><span id="fuelSwitch"></span></div>
          <div class="current"><div class="hero-label">Current heat</div><strong id="heat"></strong> <span>/ 8</span></div>
          <div class="heat-bars" id="heatBars" aria-hidden="true"></div>
        </div><div class="illustration"><img id="stove" alt="" src="stove.svg"></div>
      </section>
      <section class="card controls" aria-label="Stove controls">
        <div class="row between"><h2>Stove controls</h2>
          <div class="row"><button id="controlHelp" class="bare" title="About these controls" aria-label="About these controls">${icon('help')}</button>
          <button id="receipt" class="bare" title="Control history" aria-label="Control history">${icon('history')}</button></div></div>
        <div class="power-row">${button('Start stove','power','data-control="on"','start')}${button('Stop stove','power','data-control="off"','stop')}</div>
        <div class="row between"><b>Heat level</b><b id="selection" aria-live="polite"></b></div>
        <div class="level-control">
          ${button('','minus','data-control="down" aria-label="Decrease heat"','square')}
          <div class="levels">${Array.from({length:8},(_,i)=>`<button data-level="${i+1}" aria-label="Select heat level ${i+1}">${i+1}</button>`).join('')}</div>
          ${button('','plus','data-control="up" aria-label="Increase heat"','square')}
        </div>
        <div id="controlNote" role="status" class="tiny muted"></div>
      </section>
    </div>
    <div id="ownerAlert" aria-live="polite" hidden></div>
    <div class="split">
      ${card('Fuel & airflow','<div id="quickTune"></div>',button('Fuel presets','sliders','data-page="calibration" id="presetLink"','small ghost'))}
      ${card('Stove status','<div id="signals"></div>',S.connection.simulated?
        button('Switches & trim','sliders','id="testInputs"','small ghost'):button('All readings','right','data-page="telemetry"','small ghost'))}
    </div>
    <div class="row between sensor-heading"><h2>Live readings</h2>
       ${button('All readings','right','data-page="telemetry"','small ghost')}</div>
    <div class="metrics">${sensors.map((_,i)=>`<button class="metric card" data-metric="${i}"></button>`).join('')}</div>
    <div class="split">
      ${card('Sensor trend','<div id="legend"></div><div id="trend"></div>',`<select id="period" aria-label="Trend duration">${[[60,'Last minute'],[300,'Last 5 minutes'],[900,'Last 15 minutes']].map(([n,t])=>`<option value="${n}" ${period===n?'selected':''}>${t}</option>`).join('')}</select>`)}
      ${card('Feed cycle & ash','<div id="cycle"></div>',button('Data logging','database','data-page="logs"','small ghost'))}
    </div>
  </div>`);
  $('#period').value=String(period);
  $('#period').onchange=e=>{period=+e.target.value; showTrend();};
  $('.metrics').onclick=e=>{const m=e.target.closest('[data-metric]');if(m){trendIndex=+m.dataset.metric;showTrend();}};
  $('#receipt').onclick=receipts;
  $('#controlHelp').onclick=()=>S.help();
  if($('#testInputs'))$('#testInputs').onclick=openInputs;
  $('#signals').onchange=e=>{
    const input=e.target;
    if(!input.matches('[data-switch]') || !S.connection.simulated || !S.status.demo)return;
    const name=input.dataset.switch;
    const value=name==='fuel'?input.value:input.value==='on';
    // Keep the displayed choice tied to the last confirmed state until the poll completes.
    input.value=input.querySelector('option[selected]').value;
    run(async()=>{
      if(S.paused||S.failed||!S.status.snapshot.fresh)throw new Error('Resume readings to change the simulator.');
      await api('demo',{[name]:value});
      await S.poll();S.update();
      toast(name==='fuel'?'Using Fuel '+value:value?'Thermostat calling for heat':'Thermostat satisfied','good');
    });
  };
  $('#presetLink').hidden=S.connection.format==='04';
  $('.controls').onclick=e=>{
    const b=e.target.closest('[data-control],[data-level]');
    if(!b||b.disabled)return;
    const params=b.dataset.level?{command:'heat',level:+b.dataset.level}:{command:b.dataset.control};
    const title=params.level?'Heat level '+params.level:b.getAttribute('aria-label')||b.textContent;
    run(()=>useControl(params,title));
  };
  updateDashboard();
  await loadQuick();
}

async function useControl(params,title){
  if(!S.status?.snapshot.fresh||S.failed||S.paused)throw new Error('Resume polling for a fresh reading.');
  const permitted=S.connection.simulated && S.features?.control && !S.connection.read_only;
  if(permitted && !S.review)return applyControl(params,title);
  const {plan}=await api('control',params);
  const presses=plan.operations.length;
  modal(title,`<div class="stack">${message(permitted?'This action affects only the local simulator.':'Serial connections support previews only.')}
    <div>${plan.already_satisfied?'Already selected.':esc(label(plan.verification))}</div>
    <div class="row between"><span>Planned button presses</span>${pill(presses)}</div>
    ${(!permitted||!presses)&&plan.blockers?.length?message(plan.blockers.join(' · ')):''}
    <div class="row between">${button('Export plan','download','id="savePlan"','small')}
    ${permitted&&presses&&!plan.already_satisfied?button('Apply to simulator','check','id="executeControl"','primary'):''}</div></div>`);
  $('#savePlan').onclick=()=>download('control-preview.json',plan);
  if($('#executeControl'))$('#executeControl').onclick=()=>run(()=>applyControl(params,title));
}
async function applyControl(params,title){
  if(!S.status?.snapshot.fresh || S.paused || S.failed || !S.connection.simulated || S.connection.read_only)
    throw new Error('Check the current simulator and resume readings.');
  const {result}=await api('control',{...params,apply:true});
  S.command=[{name:title,time:time(Date.now()),result},...(S.command||[])].slice(0,100);
  closeModal();
  const ok=['verified','already_satisfied'].includes(result.outcome);
  if(!ok)toast(label(result.outcome)+' · '+result.message,'bad');
  await S.poll();S.update();
  if(ok){
    const target=S.status.snapshot.target_heat_level;
    const msg=params.command==='on'?'Stove starting':params.command==='off'?'Stove off':'Heat set to level '+target;
    toast(result.outcome==='already_satisfied'?'Already selected':msg,'good');
  }
}

export function updateDashboard(){
  if(!$('#heat')||!S.status)return;
  const {snapshot:s}=S.status, current=s.current_heat_level,target=s.target_heat_level;
  const phase=s.operating_state?.phase,p=s.physical_inputs||{};
  const active=phase==='operating' && !S.failed && s.fresh;
  const disabled=S.failed || !s.fresh || S.paused;
  const door=p.firebox_door_open || p.ash_drawer_open;
  const blocked=door || s.alarms?.fault_code || s.alarms?.firebox_door_warning;
  const canSelect=activePhases.has(phase)&&Number.isInteger(target)&&!disabled&&!blocked;
  $('#phase').className='state'+(active?' active':'');
  $('#phase').textContent=S.failed?'Last reading':phaseName[phase]||label(phase||'unknown');
  $('#fuelSwitch').textContent=stateName(p.fuel_a_corn,'Fuel A','Fuel B','Unknown');
  const stove='stove.svg'+(active?'#lit':'');
  if($('#stove').getAttribute('src')!==stove)$('#stove').setAttribute('src',stove);
  $('.hero').classList.toggle('burning',active);
  $('#heat').textContent=current??'—';
  $('#heatBars').innerHTML=Array.from({length:8},(_,i)=>`<span class="${i<current?'hot':''}"></span>`).join('');
  $('#selection').textContent=target==null?'Unknown':'Level '+target;
  document.querySelectorAll('[data-level]').forEach(b=>{
    b.setAttribute('aria-pressed',String(+b.dataset.level===target));
    b.disabled=!canSelect;
  });
  $('[data-control="on"]').disabled=disabled || phase!=='off' || !!blocked;
  $('[data-control="off"]').disabled=disabled || ['off','cooldown',undefined].includes(phase);
  $('[data-control="up"]').disabled=!canSelect || target===8;
  $('[data-control="down"]').disabled=!canSelect || target===1;
  const guidance=disabled?'Resume fresh readings to use controls.':S.connection.read_only?'Serial is read-only. Choose a control to preview it.':
    phase==='cooldown'?'Cooling down. Wait until the stove is off to restart.':
    door?'Close the door and drawer to use Start or change heat.':
    blocked?'Check the warning before changing heat.':
    phase==='off'?'Start the stove to adjust the heat.':
    !canSelect?'Heat adjustment is unavailable in this state.':
    !s.thermostat_demand && s.thermostat_demand!=null && current!==target?'Thermostat satisfied. Your selected level is saved.':
    S.review?'Review each command before applying it.':'Choose a level or use − and + to adjust the heat.';
  $('#controlNote').innerHTML=icon('info',15)+esc(guidance);
  if($('#testInputs'))$('#testInputs').disabled=!!disabled || !S.status.demo;
  const alert=$('#ownerAlert'), alarm=S.status.alarm_summary;
  alert.hidden=!!disabled || (!alarm?.active && !door);
  if(!alert.hidden){
    const advice=door ? [p.firebox_door_open?'Firebox door open':'',p.ash_drawer_open?'Ash drawer open':''].filter(Boolean).join(' · ') :
      [alarm.title,alarm.hint].filter(Boolean).join(' — ');
    alert.innerHTML=`<button class="message warn" data-page="faults">${icon('alert',18)}${esc(advice)}${icon('right',16)}</button>`;
  }
  sensorList().forEach(([key,name,unit,i,color],index)=>{
    const value=s.telemetry[key], m=$('[data-metric="'+index+'"]');
    m.style.setProperty('--metric',color);
    m.innerHTML=`<span class="metric-title">${icon(i,18)}${name}</span><span class="metric-row"><strong>${valueText(value)}<small>${esc(unit)}</small></strong>${spark(S.history,key,color)}</span>`;
  });
  const signals=$('#signals'),next=inputs(s);
  // A background poll must never close a select menu or move keyboard focus.
  if(signals.lastView!==next){
    const focused=signals.contains(document.activeElement)?document.activeElement.dataset.switch:null;
    signals.innerHTML=next;signals.lastView=next;
    if(focused)signals.querySelector('[data-switch="'+focused+'"]')?.focus({preventScroll:true});
  }
  $('#cycle').innerHTML=cycle(s);
  showTrend();
  updateQuick();
}
