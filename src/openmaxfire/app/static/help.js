import {S,$,modal,toast,esc} from './ui.js';

const guides={
  overview:['Stove controls',
    'Image builder works offline with Intel HEX files. Choose connection lets you select a serial port or start the simulator. For PICkit 3, open Firmware service.',
    'In the simulator, choose Start or Stop. While running, tap a heat level from 1 to 8 or use − and +. The thermostat can lower the current heat while keeping your selection.',
    'Under Fuel & airflow, adjust one level at a time. Switch fuel or change the simulated thermostat in Stove status.'],
  settings:['Fuel settings','Choose Fuel A or B. Set fan, feed and ash values for each heat level. Review the changes together before applying them.',
    'An automatic backup lets you restore the previous settings. Switching tables leaves the stove’s fuel switch alone.'],
  calibration:['Fuel presets','Choose the setup that matches the stove. Calculate a preset and inspect the differences before applying it to one or both fuels.'],
  telemetry:['All readings','Search for a reading by name. Open individual values to see the details, or save the current snapshot.'],
  flue:['Flue monitor','Compare current readings with normal and warning history. Missing values depend on the firmware and the available samples.'],
  faults:['Fault history','Check current warnings first. A past warning can stay in the history after the condition clears.'],
  logs:['Data logging','Choose a set of readings and start logging. Leave the app open. Stop and save to keep a copy. Pausing readings also pauses new samples.'],
  replay:['Replay','Open a saved recording to step through readings without changing the stove. Use Data logging for a saved table.'],
  diagnostics:['Diagnostics','Run the checks and save the results. Check firmware patch reads the application marker on request. It cannot identify the bootloader or authorize an update.'],
  checkout:['Checkout','Follow the guided checks or choose a single test. Save the report before changing sources. Simulated results cannot confirm hardware performance.'],
  builder:['Image builder',
    'Start with a complete read of the target PIC. Inspecting a file preserves its original bytes and a report in your private workspace. Unknown or partial files can be archived.',
    'Choose an operation, preview changed addresses and review settings before exporting. Use offline fixture mode only for software tests. Never program a fixture or standalone loader.',
    'To compare after programming, open the expected full image and select a separate fresh readback. Matching file contents cannot establish the origin of a file.'],
  service:['Firmware service',
    'Make a fresh backup before each flash. A full J5 backup with PICkit 3 lets you update firmware, replace the bootloader, install both or restore a full backup.',
    'OMF-BL v1.1 can read back program memory over J3 for a firmware update. Save settings from the running application on that same port first if converting formats. Stock and OMF-BL v1.0 need a full J5 backup.',
    'Patch v1 and its software recovery request are simulator experiments. Real boards need the normal bootloader entry window.'],
  backups:['Backups & reports','Save a backup before making changes. Use a report to compare settings, or load a backup to review a restore.']
};
const rates=[1,2,5,10];
S.sound=sessionStorage.getItem('omf-sound')==='true';
S.review=sessionStorage.getItem('omf-review')==='true';
if(sessionStorage.getItem('omf-unit')==='F')S.unit='F';
const savedRate=Number(sessionStorage.getItem('omf-rate'));
if(rates.includes(savedRate))S.interval=savedRate*1000;

let audio;
export function enableAudio(){
  if(!S.sound)return;
  try{
    audio??=new AudioContext();
    if(audio.state==='suspended')audio.resume().catch(()=>{});
  }catch{S.sound=false;toast('This browser does not support sound.');}
}
S.notify=(ok,action)=>{
  if(audio?.state!=='running' || ok && !['status','control','edit','demo'].includes(action))return;
  const t=audio.currentTime, tone=audio.createOscillator(), volume=audio.createGain();
  tone.frequency.value=!ok?240:action==='status'?660:880;
  volume.gain.setValueAtTime(0,t);
  volume.gain.linearRampToValueAtTime(action==='status'&&ok?0.013:0.04,t+0.006);
  const end=t+(ok?0.065:0.18);
  volume.gain.exponentialRampToValueAtTime(0.0001,end);
  tone.connect(volume).connect(audio.destination);tone.start(t);tone.stop(end);
};

export function help(){
  document.body.classList.remove('expanded');
  const [title,...tips]=guides[S.page];
  modal(title+' · Help',`<div id="helpPage" class="stack">
    <ul>${tips.map(t=>`<li>${t}</li>`).join('')}</ul>
    <b>Preferences</b><div class="help-grid">
    <label class="field">Board temperature<select id="unit"><option value="C">Celsius (°C)</option><option value="F">Fahrenheit (°F)</option></select></label>
    <label class="field">Read every<select id="interval">${rates.map(n=>`<option value="${n}">${n} second${n===1?'':'s'}</option>`).join('')}</select></label>
    <label><input type="checkbox" id="review">Review simulator commands first</label>
    <label><input type="checkbox" id="sound">Sound on readings and controls</label></div>
    <details><summary>Keyboard shortcuts</summary>
      <p>On Overview, use 1–8 for heat or + and − for one step in the simulator.</p>
      <p>P pauses or resumes readings. Press ? for help and Esc to dismiss a dialog.</p></details>
    <details><summary>Modification risks and firmware support</summary>
      <p>Modify your stove at your own risk. To the extent permitted by law, OpenMaxFire is not responsible or liable for stove damage, malfunctions, a bricked controller, fire, injury or property damage caused by tampering or modifications.</p>
      <p>Other Bixby firmware versions exist outside this archive.
        To request support, email <a href="mailto:contact@openmaxfire.com">contact@openmaxfire.com</a> or
        <a href="https://github.com/OpenMaxFire/OpenMaxFire/issues/new?template=preservation_lead.yml" target="_blank" rel="noopener noreferrer">open a GitHub issue</a>.
        Include the model and exact version for review. Omit serial numbers and private details.</p></details>
    <details><summary>About OpenMaxFire ${esc(S.version)}</summary>
      <p>For Bixby MaxFire 110 and 115. Normal serial connections are read-only. Firmware service uses separate, explicitly confirmed programming actions. Simulated readings and timing are illustrative. Save files before changing sources.</p>
      <p>Firmware 2.06 corresponds to BixCheck 5.0.21, 2.70 to 5.5.00 and 2.71 to 5.5.01. Version 2.02 has limited support and no matching preset calculator.</p></details>
    </div>`);
  const bind=(key,selector,initial,apply)=>{
    const input=$(selector), prop=input.type==='checkbox'?'checked':'value';
    input[prop]=initial;
    input.onchange=()=>{
      apply(input[prop]);
      sessionStorage.setItem('omf-'+key,String(input[prop]));
      if(S.connection.connected && S.status)S.update();
    };
  };
  bind('unit','#unit',S.unit,v=>{S.unit=v;});
  bind('rate','#interval',S.interval/1000,v=>{S.interval=Number(v)*1000;});
  bind('review','#review',S.review,v=>{S.review=v;});
  bind('sound','#sound',S.sound,v=>{
    S.sound=v;
    if(v){enableAudio();$('#sound').checked=S.sound;if(S.sound)S.notify(true,'control');}
  });
}
