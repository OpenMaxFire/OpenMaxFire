import {esc} from './ui.js';

let sequence=0;
const num=n=>Number(n.toFixed(2)).toLocaleString();
const valid=v=>typeof v==='number' && Number.isFinite(v);
const clock=n=>new Date(n).toLocaleTimeString([], {hour12:false,hour:'2-digit',minute:'2-digit',second:'2-digit'});
function extent(values) {
  const low=Math.min(...values), high=Math.max(...values);
  const range=Math.max(2,high-low);
  const power=10**Math.floor(Math.log10(range/3));
  const tick=[1,2,2.5,5,10].map(n=>n*power).find(n=>n>=range/3);
  const base=Math.max(low>=0?0:-Infinity,Math.round((low+high-4*tick)/2/tick)*tick);
  return [base,base+4*tick];
}
function path(points) {
  // A gap in a reading breaks the line instead of turning into a zero.
  let d='', prev=null;
  for(const p of points){
    if(!p){prev=null;continue;}
    if(!prev) d+='M'+p.x+','+p.y;
    else {
      const mid=(p.x+prev.x)/2;
      d+=' C'+mid+','+prev.y+' '+mid+','+p.y+' '+p.x+','+p.y;
    }
    prev=p;
  }
  return d;
}
function plot(points,color,height){
  const id='gradient'+(++sequence);
  const last=points.at(-1);
  const segments=path(points).split('M').filter(Boolean);
  let i=0;
  const fills=segments.map(s=>{
    while(!points[i]&&i<points.length)i++;
    const start=points[i].x;
    while(points[i])i++;
    return 'M'+s+'L'+points[i-1].x+','+height+' L'+start+','+height+'Z';
  }).join(' ');
  return `<svg viewBox="0 0 1000 ${height}" preserveAspectRatio="none" aria-hidden="true">
    <defs><linearGradient id="${id}" x1="0" y1="0" x2="0" y2="1">
    <stop stop-color="${color}" stop-opacity=".21"/><stop offset="1" stop-color="${color}" stop-opacity=".008"/>
    </linearGradient></defs>
    <path d="${fills}" fill="url(#${id})"/>
    <path d="${segments.map(s=>'M'+s).join(' ')}" stroke="${color}" stroke-width="${height>50?2.5:1.7}" vector-effect="non-scaling-stroke" stroke-linecap="round" stroke-linejoin="round" fill="none"/>
    </svg>${last && height>50?`<i style="left:${last.x/10}%;top:${100*last.y/height}%;background:${color}"></i>`:''}`;
}
export function spark(points,key,color) {
  const readings=points.slice(-30).map(p=>p[key]);
  const values=readings.filter(valid);
  if(values.length<2)return '';
  const lo=Math.min(...values),range=Math.max(1,Math.max(...values)-lo);
  const line=readings.map((v,i)=>valid(v)?{x:i*1000/(readings.length-1),y:28-23*(v-lo)/range}:null);
  return '<span class="spark">'+plot(line,color,34)+'</span>';
}
export function chart(points,key,unit,color='#ed793c',timeKey='time') {
  const data=points.filter(p=>valid(p[timeKey]));
  const values=data.map(p=>p[key]).filter(valid);
  if(values.length<2)return '<div class="plot-empty">Two or more readings are needed to show a trend.</div>';
  const [lo,hi]=extent(values), first=data[0][timeKey], end=data.at(-1)[timeKey];
  const fmt=t=>timeKey==='time'?clock(t):timeKey==='index'?'#'+num(t):num(t)+'s';
  const coords=data.map((p,i)=>valid(p[key])?{
    x:1000*(end===first?i/(data.length-1):(p[timeKey]-first)/(end-first)),
    y:160-160*(p[key]-lo)/(hi-lo),
    text:fmt(p[timeKey])+' · '+num(p[key])+' '+unit
  }:null);
  const ticks=[0,1,2,3,4];
  const labels=ticks.map(i=>first+i*(end-first)/4);
  const axis=timeKey==='index'?[...new Set(labels.map(Math.round))]:labels;
  return `<div class="plot" role="img" aria-label="${esc(labelForPlot(key))} from ${esc(fmt(first))} to ${esc(fmt(end))}, min ${num(Math.min(...values))}, max ${num(Math.max(...values))} ${esc(unit)}">
   <div class="plot-area">
    ${ticks.map(i=>`<span class="gridline" style="top:${i*25}%"><span>${num(hi-(hi-lo)*i/4)}</span></span>`).join('')}
    ${plot(coords,color,160)}
    <div class="time-scale">${axis.map(t=>'<span>'+esc(fmt(t))+'</span>').join('')}</div>
    <div class="plot-hover" data-series="${esc(JSON.stringify(coords.filter(Boolean)))}"><output></output></div>
   </div></div>`;
}
function labelForPlot(key){return key.replaceAll('_',' ');}
let hover, series;
document.addEventListener('pointermove', e=>{
  if(!e.target.classList.contains('plot-hover'))return;
  if(hover!==e.target){hover=e.target;series=JSON.parse(hover.dataset.series);}
  const bounds=hover.getBoundingClientRect();
  const x=(e.clientX-bounds.left)*1000/bounds.width;
  const pt=series.reduce((best,p)=>Math.abs(p.x-x)<Math.abs(best.x-x)?p:best);
  const out=hover.firstElementChild;
  out.textContent=pt.text;
  out.style.left=Math.min(80,Math.max(20,pt.x/10))+'%';
  hover.style.setProperty('--cursor',pt.x/10+'%');
});
