// Common components and the only connection from the browser to the Python app.
export const $ = (selector, root = document) => root.querySelector(selector);
export const esc = v => String(v ?? '').replace(/[&<>"']/g, c =>
  ({'&':'&amp;', '<':'&lt;', '>':'&gt;', '"':'&quot;', "'":'&#39;'})[c]);
export const label = v => String(v ?? '').replace(/[_.-]+/g, ' ').replace(/^./, c => c.toUpperCase());
export const S = {
  page:'overview', connection:{connected:false}, busy:false, paused:false,
  log:{state:'idle'}, history:[], status:null, failed:false, unit:'C', interval:2000
};
const paths = {
  home:'M3 3h7v7H3zM14 3h7v7h-7zM3 14h7v7H3zM14 14h7v7h-7z',
  chart:'M3 3v18h18M6 15l4-5 4 3 6-8',
  pulse:'M2 12h5l3-9 4 18 3-9h5',
  thermometer:'M9 13.5V5a3 3 0 0 1 6 0v8.5a5 5 0 1 1-6 0ZM12 9v9m-1-1a1 1 0 1 0 2 0 1 1 0 0 0-2 0',
  fan:'M10 10C0 4 3 17 7 16l3-2m4-4C20 0 7 3 8 7l2 3m4 4c10 6 7-7 3-6l-3 2m-4 4c-6 10 7 7 6 3l-2-3M9 12a3 3 0 1 0 6 0 3 3 0 0 0-6 0',
  wind:'M3 8h10a3 3 0 1 0-3-3M2 12h17a2.4 2.4 0 1 0-2.4-2.4M4 16h10a3 3 0 1 1-3 3',
  bolt:'M14 2 4 14h7l-1 8 10-12h-7Z',
  flame:'M12 2C13 8 4 9 4 15a8 8 0 0 0 16 0c0-3-1-5-3-7 0 2-1 3-2 3 1-4-1-7-3-9ZM12 14q-6 6 0 8 6-2 0-8',
  power:'M12 2v10m-6-7a9 9 0 1 0 12 0',
  plus:'M5 12h14M12 5v14',minus:'M5 12h14',check:'m5 12 4 4L19 6',
  down:'m6 9 6 6 6-6',right:'m9 6 6 6-6 6',arrow:'M4 12h16m-6-6 6 6-6 6',
  x:'m6 6 12 12M6 18 18 6',pause:'M8 5v14M16 5v14',play:'m6 4 13 8-13 8Z',
  refresh:'M20 11A8 8 0 0 0 6 6L3 9m0-6v6h6m-5 4a8 8 0 0 0 14 5l3-3m0 6v-6h-6',
  history:'M3 11a9 9 0 1 1 2 7M3 5v6h6m3-4v5l3 2',
  download:'M12 3v12m-5-5 5 5 5-5M4 15v5h16v-5',
  upload:'M12 15V3m-5 5 5-5 5 5M4 15v5h16v-5',
  save:'M4 3h12l5 5v13H3V3Zm3 0v6h9V3M7 21v-7h10v7',
  file:'M5 2h9l5 5v15H5ZM14 2v6h5M9 12h6m-6 4h6',
  info:'M2 12a10 10 0 1 0 20 0 10 10 0 0 0-20 0ZM12 11v6m0-10v.2',
  alert:'M10.5 4a1.7 1.7 0 0 1 3 0l8 14a1.7 1.7 0 0 1-1.5 2.5H4A1.7 1.7 0 0 1 2.5 18ZM12 9v4m0 3v.2',
  shield:'M12 2 4 5v6c0 5 3 8.5 8 11 5-2.5 8-6 8-11V5ZM8.5 12l2.5 2.5 5-5',
  settings:'M10 3h4l1 2.3 2 .9 2.3-.8 2 3.4-1.8 2V13l1.8 2-2 3.4-2.3-.8-2 .9-1 2.5h-4l-1-2.5-2-.9-2.3.8-2-3.4 1.8-2v-2.2l-1.8-2 2-3.4 2.3.8 2-.9ZM9 12a3 3 0 1 0 6 0 3 3 0 0 0-6 0Z',
  sliders:'M3 7h4m4 0h10M3 17h10m4 0h4M7 5h4v4H7zM13 15h4v4h-4z',
  database:'M4 6c0-5 16-5 16 0s-16 5-16 0ZM4 6v12c0 5 16 5 16 0V6M4 12c0 5 16 5 16 0',
  search:'M3 10a7 7 0 1 0 14 0 7 7 0 0 0-14 0ZM15 15l6 6',
  copy:'M9 9h12v12H9zM5 15H3V3h12v2',
  edit:'m4 15 12-12 5 5L9 20l-6 1Zm9-9 5 5',
  clipboard:'M8 5H4v16h16V5h-4M8 3h8v4H8Z M8 14l3 3 5-6',
  chip:'M5 5h14v14H5zM9 9h6v6H9zM9 2v3m6-3v3M9 19v3m6-3v3M2 9h3m-3 6h3m14-6h3m-3 6h3',
  terminal:'M3 4h18v16H3zM7 9l3 3-3 3m6 0h4',
  plug:'m15 7 4-4m-1 7 4-4m-11-1 9 9M12 6 7 11a4.2 4.2 0 0 0 6 6l5-5M7 17l-5 5',
  gauge:'M4 18a10 10 0 1 1 16 0ZM12 14l5-6M6 13h1M12 6v1M17 13h1',
  menu:'M3 6h18M3 12h18M3 18h18',clock:'M3 12a9 9 0 1 0 18 0 9 9 0 0 0-18 0ZM12 7v5l4 2',
  stop:'M5 5h14v14H5z',door:'M5 21V3h14v18M3 21h18M14 12h1',
  drawer:'M4 6h16l2 12H2ZM3 12h6l1 2h4l1-2h6',help:'M2 12a10 10 0 1 0 20 0 10 10 0 0 0-20 0ZM9 9a3 3 0 1 1 4 3c-1 .5-1 1-1 2m0 3v.1'
};
export function icon(name,size=18) {
  return `<svg class="icon" width="${size}" height="${size}" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-linecap="round" stroke-linejoin="round" stroke-width="1.8" aria-hidden="true"><path d="${paths[name==='reset'?'refresh':name]||paths.info}"/></svg>`;
}
export function button(text,iconName='',attrs='',cls='') {
  return `<button type="button" class="btn ${cls}" ${attrs}>${iconName?icon(iconName,16):''}${esc(text)}</button>`;
}
export const card=(title,body,actions='')=>`<section class="card"><div class="card-head"><h2>${esc(title)}</h2>${actions}</div><div class="card-body">${body}</div></section>`;
export const table=(heads,rows)=>`<div class="table-scroll"><table><thead><tr>${heads.map(h=>'<th scope="col">'+esc(h)+'</th>').join('')}</tr></thead><tbody>${rows.map(r=>'<tr>'+r.map(c=>'<td>'+c+'</td>').join('')+'</tr>').join('')}</tbody></table></div>`;
export const pill=(text,tone='')=>`<span class="pill ${tone}">${esc(text)}</span>`;
export const message=(text,tone='')=>`<div class="message ${tone}">${icon(tone==='bad'||tone==='warn'?'alert':'info')}<span>${esc(text)}</span></div>`;
export const view=html=>{ $('#view').innerHTML=html; };
let toastTimer;
export function toast(text,tone='') {
  const node=$('#toast');
  node.textContent=text;
  node.className='shown '+tone;
  clearTimeout(toastTimer);
  toastTimer=setTimeout(()=>node.className='',tone==='bad'?7500:3800);
}
export function closeModal(){ $('#modal').close(); }
export function modal(title,body) {
  const m=$('#modal');
  m.innerHTML=`<div class="card-head"><h2 id="dialogTitle">${esc(title)}</h2>${button('','x','id="closeModal" aria-label="Close"','ghost square')}</div><div class="dialog-body">${body}<div id="modalError" role="alert"></div></div>`;
  $('#closeModal').onclick=closeModal;
  if (!m.open) m.showModal();
  m.scrollTop=0;
}
export function download(filename, data) {
  const link=document.createElement('a');
  const dataStr=typeof data==='string'?data:JSON.stringify(data,null,2)+'\n';
  const type=filename.endsWith('.json')?'application/json':filename.endsWith('.csv')?'text/csv':'text/plain';
  link.href=URL.createObjectURL(new Blob([dataStr],{type:type+';charset=utf-8'}));
  link.download=filename;
  document.body.appendChild(link); link.click(); link.remove();
  setTimeout(()=>URL.revokeObjectURL(link.href),60000);
}
export async function fileText(file) {
  if(!file) throw new Error('Choose a file first.');
  if(file.size>24*1024*1024) throw new Error('Choose a file under 24 MiB, or use the CLI for larger captures.');
  return file.text();
}
const fragment=location.hash.slice(1);
if(fragment){
  sessionStorage.setItem('omf-token',fragment);
  history.replaceState(null,'',location.pathname);
}
export async function api(action,params={}) {
  const token=sessionStorage.getItem('omf-token');
  if(!token) throw new Error('Reopen the private link printed by openmaxfire gui.');
  if(action!=='info' && S.connection.session_id)
    params={...params,expected_session_id:S.connection.session_id};
  let response;
  try {
    response=await fetch('/api',{method:'POST',headers:{'Content-Type':'application/json','X-OpenMaxFire':token},body:JSON.stringify({action,params})});
  } catch {
    throw new Error('Cannot reach the local application. Check the terminal running openmaxfire gui.');
  }
  const result=await response.json();
  if(S.sound)S.notify?.(result.ok,action);
  // A second tab can change the source. A rejected stale request has no connection details.
  if(!result.ok || (result.data?.connection && result.data.connection.session_id!==S.connection.session_id))
    $('#patchResult')?.replaceChildren();
  if(!result.ok) throw new Error(result.error||'The request failed.');
  const d=result.data;
  if(d.connection) S.connection=d.connection;
  S.features=d.session_features;
  if(d.log) S.log=d.log;
  return d;
}
export async function run(task) {
  // A serial poll may take several seconds. Let one click wait for it.
  if(S.polling && S.busy) await S.polling;
  if(S.busy) return toast('Another action is running. Try again when it finishes.');
  S.busy=true;
  const dialogError=$('#modalError');
  if(dialogError) dialogError.textContent='';
  const timer=setTimeout(()=>document.body.classList.add('loading'),250);
  try { return await task(); }
  catch (err) {
    const detail=err.message||String(err);
    if($('#modal').open && $('#modalError')) $('#modalError').innerHTML=message(detail,'bad');
    else toast(detail,'bad');
    if($('#view').querySelector('[data-loading]')) view(message(detail,'bad'));
  } finally {
    clearTimeout(timer); document.body.classList.remove('loading'); S.busy=false;
  }
}
