// The overview offers the same named settings and guarded change plan as the full editor.
import {S,$,api,esc,button,icon,modal,closeModal,toast,download,run,message} from './ui.js';

const bankFor = () => {
  const value = S.status?.snapshot.physical_inputs?.fuel_a_corn;
  return value == null ? null : value ? 'A' : 'B';
};
const levelFor = () => S.status?.snapshot.target_heat_level ?? null;
const options = [
  ['fan','Exhaust fan','fan','Air for the fire'],
  ['feed','Fuel feed','flame','Fuel delivered to the fire'],
  ['ash_increment','Ash per feed','drawer','Count added each feed']
];
let image, selection, context, prior;
const frozen = () => S.failed || !S.status?.snapshot.fresh || S.paused;

export async function loadQuick(){
  image=null;
  selection={bank:null,level:null};
  context=null;
  if (prior?.session!==S.connection.session_id) prior=null;
  const panel=$('#quickTune');
  if (!panel) return;
  if (S.connection.simulated) await readFuel();
  else {
    panel.innerHTML=`<p>Read the stove’s saved settings to view each heat level. This may take a moment.</p>${button('Read fuel settings','refresh','id="quickRead"')}`;
    $('#quickRead').onclick=()=>run(readFuel);
  }
}
async function readFuel(){
  const panel=$('#quickTune');
  if(!panel)return;
  panel.innerHTML='<p class="muted">Reading fuel settings…</p>';
  image=null;
  try{
    const result=await api('settings');
    if(!panel.isConnected)return;
    image=result;
    context=null;
    updateQuick();
  }catch(error){
    panel.innerHTML=message(error.message,'warn')+button('Try again','refresh','id="quickRetry"');
    $('#quickRetry').onclick=()=>run(readFuel);
  }
}
function valueFor(field){
  return field.value+(field.unit==='%'?'%':'');
}
function prefixed(bank,key,level){return 'fuel_'+bank.toLowerCase()+'.'+key+'.level_'+level;}

export function updateQuick(){
  const panel=$('#quickTune');
  if(!panel || !image || image.connection.session_id!==S.connection.session_id)return;
  const current=bankFor(), target=levelFor();
  const bank=selection.bank||current||'A', level=selection.level||target||1;
  const stamp=[bank,level,current,target,frozen(),image.sha256].join('/');
  if(stamp===context)return;
  context=stamp;
  const raw=image.image_format==='04';
  const fields=options.map(([key])=>image.fields.find(f=>f.name===prefixed(bank,key,level)));
  if(fields.some(f=>!f)){
    panel.innerHTML=message('The saved fuel settings could not be read for this model. Open Fuel settings to check the configuration.','warn');
    return;
  }
  const adjustable=image.simulated && !frozen() && fields.every(f=>f.editable);
  const selected=bank===current && level===target;
  panel.innerHTML=`<div class="quick-scope">
    <b class="edit-scope">Adjust</b>
    <div class="tabs" aria-label="Fuel settings to view">${['A','B'].map(b=>`<button type="button" class="${b===bank?'active':''}" data-fuel="${b}" aria-pressed="${bank===b}">Fuel ${b}${b===current?'<span class="dot green" title="Active fuel"></span>':''}</button>`).join('')}</div>
    <select id="quickLevel" aria-label="Heat level to adjust">${Array.from({length:8},(_,i)=>`<option value="${i+1}" ${level===i+1?'selected':''}>Level ${i+1}${target===i+1?' · Selected':''}</option>`).join('')}</select>
    ${!selected&&current&&target?button('Follow stove','refresh','id="quickFollow"','small ghost'):''}
  </div>
  <div class="quick-grid">
  ${fields.map((field,i)=>`<div class="quick-value"><div class="quick-name">${icon(options[i][2],17)}${options[i][1]}</div>
    <div class="stepper">${button('','minus',`data-tune="${i}" data-step="-1" aria-label="Decrease ${options[i][1].toLowerCase()}" ${adjustable && field.value>field.minimum?'':'disabled'}`,'square')}
    <output id="tune-${i}">${esc(valueFor(field))}</output>
    ${button('','plus',`data-tune="${i}" data-step="1" aria-label="Increase ${options[i][1].toLowerCase()}" ${adjustable && field.value<field.maximum?'':'disabled'}`,'square')}</div>
    <span class="muted tiny">${raw?'Stored value':options[i][3]}</span></div>`).join('')}
  </div>
  <div class="row between quick-footer">
    <span class="muted tiny" id="quickNote">${!image.simulated?'Read only':frozen()?'Resume polling to adjust settings.':!adjustable?'Review the configuration before editing.':selected?'Adjustments follow the active fuel and selected heat.':'Editing these settings won’t switch fuel or heat.'}</span>
    <div class="row">${prior?button('Last backup','download','id="quickSave"','small ghost'):''}${button('All settings','right','id="moreFuel"','small')}</div>
  </div>`;
  panel.querySelectorAll('[data-fuel]').forEach(b=>b.onclick=()=>{
    selection.bank=b.dataset.fuel===bankFor()?null:b.dataset.fuel;
    updateQuick();
  });
  $('#quickLevel').onchange=e=>{selection.level=+e.target.value===levelFor()?null:+e.target.value;updateQuick();};
  if($('#quickFollow'))$('#quickFollow').onclick=()=>{selection={bank:null,level:null};updateQuick();};
  if($('#quickSave'))$('#quickSave').onclick=()=>download('before-fuel-change.json',prior.document);
  $('#moreFuel').onclick=()=>run(()=>{
    S.settingsFocus={bank,level,field:fields[0].name};
    return S.navigate('settings');
  });
  panel.querySelectorAll('[data-tune]').forEach(b=>b.onclick=()=>run(async()=>{
    if(!adjustable || frozen() || context!==stamp || !S.connection.simulated)return;
    const i=+b.dataset.tune, delta=+b.dataset.step;
    tune(bank,level,fields,i,delta);
  }));
}

function tune(bank,level,fields,index,delta){
  const sha=image.sha256, session=S.connection.session_id;
  const values=fields.map(f=>f.value);
  values[index]+=delta;
  modal('Adjust fuel '+bank+' · Level '+level,`<div class="stack">
    <p>Changes apply to this fuel and heat level only. A backup is saved automatically.</p>
    ${fields.map((field,i)=>`<div class="row between tune-line">
      <div><b>${options[i][1]}</b><div class="tiny muted">Saved ${esc(valueFor(field))}</div></div>
      <div class="stepper">${button('','minus',`data-edit="${i}" data-step="-1" aria-label="Decrease ${options[i][1]}"`,'square')}
      <label><input type="number" aria-label="${options[i][1]}" id="tuneEdit${i}" value="${values[i]}" step="1" required min="${field.minimum}" max="${field.maximum}">${field.unit==='%'?'%':''}</label>
      ${button('','plus',`data-edit="${i}" data-step="1" aria-label="Increase ${options[i][1]}"`,'square')}</div></div>`).join('')}
    <div class="tiny muted" id="tuneSummary" aria-live="polite"></div>
    <div class="row between">${button('Cancel','','id="cancelTune"')}${button('Save to simulator','check','id="applyTune"','primary')}</div></div>`);
  const save=$('#applyTune');
  const edits=()=>Object.fromEntries(fields.flatMap((field,i)=>values[i]===field.value?[]:[[field.name,values[i]]]));
  function check(){
    let valid=true;
    fields.forEach((field,i)=>{
      const input=$('#tuneEdit'+i);
      values[i]=input.valueAsNumber;
      valid=valid && input.validity.valid;
      document.querySelectorAll('[data-edit="'+i+'"]').forEach(b=>{
        b.disabled=+b.dataset.step<0 ? values[i]<=field.minimum : values[i]>=field.maximum;
      });
    });
    const n=Object.keys(edits()).length;
    save.disabled=!valid||!n;
    $('#tuneSummary').textContent=valid ? (n===1?'1 change':n+' changes'):'Enter whole numbers within the allowed range.';
  }
  $('#cancelTune').onclick=closeModal;
  fields.forEach((_,i)=>$('#tuneEdit'+i).oninput=check);
  document.querySelectorAll('[data-edit]').forEach(b=>b.onclick=()=>{
    const input=$('#tuneEdit'+b.dataset.edit);
    if(+b.dataset.step<0)input.stepDown();else input.stepUp();
    check();
  });
  save.onclick=()=>run(async()=>{
    check();
    if(save.disabled)return;
    if(frozen() || !S.connection.simulated || S.connection.session_id!==session)
      throw new Error('Check the stove connection and open this setting again.');
    const params={source_sha256:sha, edits:edits()};
    const plan=await api('edit',params);
    if(!plan.preflight.valid || !plan.plan)throw new Error('Cannot apply these settings. Review the values in Fuel settings.');
    const result=await api('edit',{...params,apply:true});
    if (result.backup_document)prior={session,document:result.backup_document};
    if(!result.applied)throw new Error('Could not verify the change. Read the settings again before continuing.');
    closeModal();
    await readFuel();
    await S.poll();S.update();
    toast('Saved fuel '+bank+' settings for level '+level+'.','good');
  });
  check();
}

export function openInputs(){
  const d=S.status?.demo;
  if(!S.connection.simulated || !d) return;
  const session=S.connection.session_id;
  const toggles=[
    ['fuel','Fuel switch','A','B',d.fuel==='B'],
    ['thermostat_demand','Thermostat','Satisfied','Calling for heat',d.thermostat_demand],
    ['door_open','Firebox door','Closed','Open',d.door_open],
    ['drawer_open','Ash drawer','Closed','Open',d.drawer_open]
  ];
  const knobs=[['fan_trim','Fan trim'],['feed_trim','Feed trim']];
  modal('Simulator inputs',`<div class="stack"><p>Try the switches and knobs you would normally adjust on the stove. These inputs affect only the simulator.</p>
    ${toggles.map(([key,name,no,yes,checked])=>`<div class="row between sim-input"><b>${name}</b>
      <div class="tabs" role="group" aria-label="${name}">${[no,yes].map((v,i)=>`<button data-input="${key}" data-val="${i}" aria-pressed="${!!i===checked}" class="${!!i===checked?'active':''}">${v}</button>`).join('')}</div></div>`).join('')}
    ${knobs.map(([key,name])=>`<label class="row between sim-input">${name}<input aria-label="${name}" id="demo-${key}" type="range" min="0" max="255" value="${d[key]}"><output id="value-${key}"></output></label>`).join('')}
    <div class="row between">${button('Reset inputs','refresh','id="resetInputs"','ghost')}${button('Update simulator','check','id="demoApply"','primary')}</div></div>`);
  const change=(key,bool)=>document.querySelectorAll('[data-input="'+key+'"]').forEach(b=>{
    const active=(!!+b.dataset.val)===bool;
    b.setAttribute('aria-pressed',String(active));b.classList.toggle('active',active);
  });
  document.querySelectorAll('[data-input]').forEach(b=>b.onclick=()=>change(b.dataset.input,!!+b.dataset.val));
  knobs.forEach(([key])=>{
    const input=$('#demo-'+key);
    input.oninput=()=>{
      const v=+input.value, pct=v*60/255-30;
      $('#value-'+key).textContent=S.connection.format==='04'?String(v): (v===128?'Center':(pct>0?'+':'')+pct.toFixed(1)+'%');
    };
    input.oninput();
  });
  $('#resetInputs').onclick=()=>{
    toggles.forEach(([key])=>change(key,key==='fuel'||key==='thermostat_demand'));
    knobs.forEach(([key])=>{const input=$('#demo-'+key);input.value='128';input.oninput();});
  };
  $('#demoApply').onclick=()=>run(async()=>{
    if(frozen()||session!==S.connection.session_id)throw new Error('Resume fresh readings and try again.');
    const params={};
    for(const [key] of toggles){
      const checked=$('[data-input="'+key+'"][aria-pressed=true]').dataset.val==='1';
      params[key]=key==='fuel'?checked?'B':'A':checked;
    }
    for(const [key] of knobs)params[key]=+$('#demo-'+key).value;
    await api('demo',params); closeModal();
    await S.poll();S.update();
    toast('Simulator inputs updated.','good');
  });
}
