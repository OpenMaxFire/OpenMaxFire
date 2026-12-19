// File contents live only on this page. The Python workspace validates every
// input and binds an export to the exact choices from the last preview.
import {$,api,button,card,download,esc,icon,message,pill,run,table,view} from './ui.js';

const loaders={stock:'Bixby stock',omf1:'OMF-BL v1.0',omf11:'OMF-BL v1.1'};
const kinds={full:'Full image',program:'Program only',partial:'Partial file',unknown:'Unknown file'};
const regions={
  reset:'Reset vector',application:'Application body',integrity:'Loader header / integrity',
  startup:'Relocated startup',resident:'Resident loader',user_ids:'User IDs',
  configuration:'Configuration',eeprom:'EEPROM'
};
const operations={
  bootloader:'Bootloader only',firmware:'Firmware only',both:'Firmware + bootloader',restore:'Restore backup'
};
const versions=['2.02','2.06','2.70','2.71'];
const loaderName=k=>k==='omf1-h1'?'OMF-BL v1.0 · H1':loaders[k]||'Unknown';
const format=value=>value==null?'Unknown':value.toString(16).toUpperCase().padStart(2,'0');
const count=n=>n.toLocaleString('en-US');
const field=(title,value)=>`<div><dt>${esc(title)}</dt><dd>${esc(value)}</dd></div>`;
const file=(id,title)=>`<label class="field">${esc(title)}
  <input type="file" id="${id}" accept=".hex,.ihx,.offline,.original"></label>`;
const choice=(id,title,entries)=>`<label class="field">${esc(title)}<select id="${id}">
  ${Object.entries(entries).map(([key,name])=>`<option value="${key}">${esc(name)}</option>`).join('')}
  </select></label>`;
const receipt=(title,path)=>`<div class="img-path"><b>${esc(title)}</b><code>${esc(path)}</code></div>`;

async function contents(input){
  const item=input.files[0];
  if(!item || !item.size || item.size>512*1024)throw new Error('Choose a nonempty Intel HEX file up to 512 KiB.');
  // File.text() can strip a BOM, changing the preserved bytes and their hash.
  const bytes=new Uint8Array(await item.arrayBuffer());
  if(bytes.some(b=>b>127))throw new Error('Choose an ASCII Intel HEX file. Keep the original file unchanged.');
  return new TextDecoder().decode(bytes);
}

function details(s){
  const rows=[
    ['File SHA-256',s.sha256],['Application SHA-256',s.application_sha256],
    ['Resident SHA-256',s.resident_sha256],['EEPROM SHA-256',s.eeprom_sha256],
    ['Reset vector',s.reset],['Relocated startup',s.startup],
    [s.loader==='stock'?'Stock header':'Integrity record',s.integrity],
    ['Configuration',s.configuration],['User IDs',s.user_ids],['Device ID',s.device_id],
    ['EEPROM checksum',s.checksum],['Application patch',s.patch],['Source type',s.provenance]
  ];
  return `<details><summary>Hashes and memory details</summary>
    ${rows.filter(([,v])=>v!=null).map(([k,v])=>receipt(k,Array.isArray(v)?v.join(' '):v)).join('')}
    </details>`;
}

function summary(s){
  return `<div class="stack img-file"><div class="row between"><div class="row">
    ${pill(kinds[s.kind])}${s.fixture?pill('Offline fixture','warn'):''}
    </div><span class="tiny muted">${count(s.program_words)} / 8,192 program words</span></div>
    <dl class="img-facts">${field('Firmware',s.version||'Unknown')}${field('Bootloader',loaderName(s.loader))}
      ${field('EEPROM format',format(s.format))}
      ${field('Checksum',!s.checksum?'Unavailable':s.checksum_valid?'Valid':'Invalid')}</dl>
    ${s.loader_valid?pill('Loader and reset verified','good'):''}
    ${s.blockers.map(reason=>message(reason,'warn')).join('')}
    ${details(s)}</div>`;
}

function changes(report){
  const rows=Object.entries(report.changes).map(([key,r])=>{
    const addresses=r.ranges.length>3?
      `<details><summary>${count(r.ranges.length)} ranges</summary><div class="img-addresses">${esc(r.ranges.join(', '))}</div></details>`:
      esc(r.ranges.join(', '))||'—';
    return [esc(regions[key]||key),r.changed?`<b>${count(r.changed)}</b>`:'0',count(r.total),addresses];
  });
  return `<div class="img-changes">
    ${table(['Region','Changed','Total','PIC word addresses · hex'],rows)}
    <p class="tiny muted">Counts are words except for EEPROM, which counts bytes.</p>
  </div>`;
}

// Both the connected service and the file builder show the decoded values
// supplied by the planner. Null denotes an absent field, zero is a value.
export function migrationTable(rows){
  const value=v=>v==null?'<span class="muted" title="Unavailable">—</span>':esc(v);
  return `<div class="migration-values">${table(['Field','Before','After'],
    rows.map(row=>[esc(row.field),value(row.before),value(row.after)]))}</div>`;
}

function migration(p){
  const m=p.migration;
  const fields=[['Retained','retained'],['Reset to defaults','reset'],['Dropped','dropped']];
  if(!fields.some(([,key])=>m[key]?.length||m.values?.[key]?.length)){
    return message(p.changes.eeprom.changed?'Use settings from the selected backup.':'All 256 EEPROM bytes stay unchanged.');
  }
  return `<div class="stack img-settings">
    <h3>Settings format ${format(p.source.format)} → ${format(p.target.format)}</h3>
    ${fields.map(([name,key])=>{
      const rows=m.values?.[key], labels=m[key]||[];
      return `<details><summary>${esc(name)} · ${rows?.length||labels.length}</summary>
        ${rows?.length?migrationTable(rows):`<p>${esc(labels.join(', '))||'None'}</p>`}</details>`;
    }).join('')}</div>`;
}

function review(p){
  const transition=key=>key==='loader'?loaderName(p.source[key])+' → '+loaderName(p.target[key]):
    p.source[key]+' → '+p.target[key];
  return card('Review changes',`<div class="stack">
    <dl class="img-facts">${field('Firmware',transition('version'))}${field('Bootloader',transition('loader'))}
      ${field('Target settings format',format(p.target.format))}${field('Application CRC-32',p.logical_crc32)}</dl>
    ${changes(p)}${migration(p)}${details(p.target)}
    ${p.warnings.map(w=>message(w,'warn')).join('')}
    <div id="imgExportResult" role="status">${button(p.fixture?'Export offline fixture':'Export full HEX','save','id="imgExport"','primary')}</div>
    </div>`,pill(operations[p.operation]));
}

function comparison(result){
  return `<div class="stack">
    ${message(result.matches?'File contents match.':'Readback did not pass verification.',result.matches?'good':'bad')}
    <div>${count(result.program_words_compared)} program words, ${result.eeprom_bytes_compared} EEPROM bytes, four IDs and configuration compared.</div>
    ${changes(result)}${result.warnings.map(w=>message(w,'warn')).join('')}
    ${details(result.readback)}${receipt('Comparison report folder',result.directory)}
    </div>`;
}

function options(){
  return card('Choose changes',`<div class="stack" id="imgChoices">
    ${choice('imgOperation','Operation',operations)}
    ${choice('imgVersion','Target firmware',Object.fromEntries(versions.map(v=>[v,v])))}
    ${choice('imgLoader','Target bootloader',loaders)}
    ${file('imgRestore','Earlier full backup from this controller')}
    <label class="row"><input id="imgMigrate" type="checkbox" checked>Migrate settings when the format changes</label>
    <p id="imgHint" class="muted tiny"></p>
    <div>${button('Preview changes','search','id="imgPreview"','primary')}</div>
    </div>`);
}

export function renderBuilder(){
  view(`<div class="stack img-builder" id="imgWorkspace">
    <div class="row between img-intro">
      <div class="row">${icon('chip',20)}<b>PIC16F877A</b> Inspect, build and compare files without a programmer or MPLAB.</div>
      ${button('Clear files','x','id="imgClear"','small')}
    </div>
    <div class="img-grid">
      ${card('Open a backup',`<div class="stack">
        ${file('imgSource','Intel HEX · up to 512 KiB')}
        <label class="row"><input type="checkbox" id="imgFixture">Offline fixture mode for file tests only</label>
        <div id="imgInspection" role="status"></div>
        <div class="muted tiny">Each action saves the input and a report in your private workspace under <code>images</code>. Keep backups private.</div>
        </div>`)}
      <div id="imgPlan">${card('What you can open',`<div class="stack">
        <div><h3>Full controller read</h3><p>Use an export from the target PIC to change firmware, replace the bootloader, restore a backup or check a separate readback.</p></div>
        <div><h3>Partial or unknown file</h3><p>Inspect and save a copy. A standalone loader lacks the rest of the controller image.</p></div>
        <div><h3>Simulation or factory reference</h3><p>Enable offline fixture mode for test exports. Never program a fixture.</p></div>
        </div>`)}
      </div>
    </div>
    <div id="imgReview" aria-live="polite"></div>
    <div id="imgReadback"></div>
    </div>
    <div id="imgError" role="alert"></div>`);

  const root=$('#imgWorkspace'), source=$('#imgSource'), fixture=$('#imgFixture');
  let base=null, plan=null, exported=null;
  $('#imgClear').onclick=renderBuilder;

  function task(action){
    return run(async()=>{
      root.inert=true;
      root.setAttribute('aria-busy','true');
      $('#imgError').replaceChildren();
      try {await action();}
      catch(err){
        $('#imgError').innerHTML=message(err.message,'bad');
        $('#imgError').scrollIntoView({block:'nearest'});
      } finally {
        root.inert=false;
        root.removeAttribute('aria-busy');
      }
    });
  }

  function comparePanel(){
    const expected=exported?.hex||base.source;
    const name=exported?'exported image':'opened backup';
    $('#imgReadback').innerHTML=card('Compare a readback',`<div class="stack">
      <div>Compare against the <b>${name}</b>. Select a separate full read of the same PIC.</div>
      ${receipt('Expected SHA-256',exported?.sha256||base.hash)}
      <div class="row">${file('imgObserved','Readback HEX')}${button('Compare files','shield','id="imgCompare" disabled')}</div>
      <div id="imgCompared" role="status"></div>
      </div>`);
    $('#imgObserved').onchange=()=>{
      $('#imgCompared').replaceChildren();
      $('#imgError').replaceChildren();
      $('#imgCompare').disabled=!$('#imgObserved').files.length;
    };
    $('#imgCompare').onclick=()=>task(async()=>{
      $('#imgCompared').replaceChildren();
      const readback=await contents($('#imgObserved'));
      const result=await api('image-compare',{source:expected,readback,fixture:base.fixture});
      $('#imgCompared').innerHTML=comparison(result);
      $('#imgCompared').scrollIntoView({block:'start'});
    });
  }

  function update(){
    plan=exported=null;
    $('#imgReview').replaceChildren();
    $('#imgError').replaceChildren();
    const operation=$('#imgOperation').value;
    const firmware=['firmware','both'].includes(operation);
    $('#imgVersion').parentElement.hidden=$('#imgMigrate').parentElement.hidden=!firmware;
    $('#imgLoader').parentElement.hidden=!['bootloader','both'].includes(operation);
    $('#imgRestore').parentElement.hidden=operation!=='restore';
    $('#imgPreview').disabled=operation==='restore'&&!$('#imgRestore').files.length;
    $('#imgHint').textContent={
      firmware:'Keep the resident bootloader and review any settings conversion.',
      bootloader:'Keep the application and all settings. A programmer may still rewrite the entire chip.',
      both:'Review both versions and settings before exporting a complete image.',
      restore:'Restore a previous image with matching user IDs and configuration.'
    }[operation];
    comparePanel();
  }

  async function preview(){
    update();
    const operation=$('#imgOperation').value;
    const params={source:base.source,fixture:base.fixture,operation};
    if(['firmware','both'].includes(operation)){
      params.version=$('#imgVersion').value;
      params.migrate=$('#imgMigrate').checked;
    }
    if(['bootloader','both'].includes(operation))params.loader=$('#imgLoader').value;
    if(operation==='restore')params.restore=await contents($('#imgRestore'));
    plan=await api('image-preview',params);
    $('#imgReview').innerHTML=review(plan);
    $('#imgReview').scrollIntoView({block:'start'});
    $('#imgExport').onclick=()=>task(async()=>{
      exported=await api('image-export',{...params,preview_id:plan.preview_id});
      $('#imgExportResult').innerHTML=`<div class="stack">
        ${message(exported.fixture?'Offline fixture saved and reopened. Never program this file.':'Complete image saved and reopened. No hardware was programmed.',exported.fixture?'warn':'good')}
        ${receipt('Saved file',exported.path)}${receipt('File SHA-256',exported.sha256)}
        <div>${button('Download a copy','download','id="imgDownload"')}</div></div>`;
      $('#imgDownload').onclick=()=>download('OpenMaxFire-'+exported.sha256.slice(0,12)+(exported.fixture?'.hex.offline':'.hex'),exported.hex);
      comparePanel();
      $('#imgExportResult').scrollIntoView({block:'nearest'});
    });
  }

  async function inspect(){
    base=plan=exported=null;
    for(const id of ['imgPlan','imgReview','imgReadback','imgInspection'])$('#'+id).replaceChildren();
    if(!source.files.length)return;
    const input={source:await contents(source),fixture:fixture.checked};
    const data=await api('image-inspect',input);
    const s=data.source;
    $('#imgInspection').innerHTML=`<div class="stack">
      ${summary(s)}
      <div id="imgArchive">${button('Preserve original','save','id="imgPreserve"','small')}</div></div>`;
    $('#imgPreserve').onclick=()=>task(async()=>{
      const result=await api('image-preserve',input);
      $('#imgArchive').innerHTML=receipt('Original saved',result.path);
    });
    if(s.blockers.length){
      $('#imgPlan').innerHTML=card('Inspection only','<p>Resolve the issues in this file before exporting or comparing. You can still preserve the original.</p>');
      return;
    }
    base={...input,hash:s.sha256};
    $('#imgPlan').innerHTML=options();
    $('#imgLoader').value='omf11';
    $('#imgVersion').value=s.version;
    $('#imgChoices').onchange=update;
    $('#imgPreview').onclick=()=>task(preview);
    update();
  }

  source.onchange=()=>task(inspect);
  fixture.onchange=()=>{if(source.files.length)task(inspect);};
}
