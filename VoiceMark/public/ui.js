const paths={
 wave:'M2 11v2m4-7v12m4-15v18m4-15v12m4-10v8m4-5v2',
 layers:'m12 3 10 5-10 5L2 8Zm-10 9 10 5 10-5M2 16l10 5 10-5',
 branch:'M6 3v12m0-4c0-4 12 0 12-4M9 18a3 3 0 1 1-6 0 3 3 0 1 1 6 0Zm12-14a3 3 0 1 1-6 0 3 3 0 1 1 6 0Zm-4 10 4 4-4 4m-4-4h8',
 db:'M20 5c0 4-16 4-16 0s16-4 16 0Zm0 0v14c0 4-16 4-16 0V5m0 7c0 4 16 4 16 0',
 help:'M22 12a10 10 0 1 1-20 0 10 10 0 1 1 20 0ZM9 9a3 3 0 1 1 5 2c-1 1-2 1-2 3m0 3h.01',
 history:'M3 11a9 9 0 1 1 2 7M3 5v6h6m3-4v5l3 2',
 write:'m5 14 11-11a2 2 0 0 1 3 0l2 2a2 2 0 0 1 0 3L10 19l-7 2Zm9-9 5 5M14 21h7',
 scan:'M3 8V5a2 2 0 0 1 2-2h3m8 0h3a2 2 0 0 1 2 2v3m0 8v3a2 2 0 0 1-2 2h-3m-8 0H5a2 2 0 0 1-2-2v-3m0-4h18m-14-2v4m5-6v8m5-6v4',
 sliders:'M4 7h8m5 0h3M4 17h3m5 0h8M17 7a2.5 2.5 0 1 1-5 0 2.5 2.5 0 1 1 5 0Zm-5 10a2.5 2.5 0 1 1-5 0 2.5 2.5 0 1 1 5 0Z',
 mic2:'M12 3v13m4-10v7m4-5v3M8 6v10m-4-7v4m9 6q5 2 8-3',
 mic:'M9 5a3 3 0 0 1 6 0v7a3 3 0 1 1-6 0ZM5 10v2a7 7 0 0 0 14 0v-2m-7 9v3m-3 0h6',
 upload:'M4 15v4a1.5 1.5 0 0 0 1.5 1.5h13A1.5 1.5 0 0 0 20 19v-4M12 15V3m-5 5 5-5 5 5',
 download:'M4 16v3a1.5 1.5 0 0 0 1.5 1.5h13A1.5 1.5 0 0 0 20 19v-3M12 3v12m-5-5 5 5 5-5',
 shuffle:'M3 6h3c5 0 7 12 12 12h3m-3-3 3 3-3 3M3 18h3c2 0 3-2 4-3m4-6c1-2 2-3 4-3h3m-3-3 3 3-3 3',
 copy:'M10 8h9a2 2 0 0 1 2 2v9a2 2 0 0 1-2 2h-9a2 2 0 0 1-2-2v-9a2 2 0 0 1 2-2ZM15 5V4a1 1 0 0 0-1-1H4a1 1 0 0 0-1 1v10a1 1 0 0 0 1 1h1',
 right:'M4 12h16m-7-7 7 7-7 7',left:'M20 12H4m7 7-7-7 7-7',
 lock:'M6 10h12a2 2 0 0 1 2 2v7a2 2 0 0 1-2 2H6a2 2 0 0 1-2-2v-7a2 2 0 0 1 2-2Zm2 0V7a4 4 0 0 1 8 0v3m-4 4v3',
 play:'M6 3.5v17L20 12Z',pause:'M6 4h3v16H6zm9 0h3v16h-3z',stop:'M5 5h14v14H5Z',
 close:'M6 6l12 12M18 6 6 18',check:'M4 12l5 5L20 6',
 fingerprint:'M4 9a8 8 0 0 1 16 0m-17 4 1-2m16 2q0 4-2 7M7 12a5 5 0 0 1 10 0q0 6-3 9M7 15q0 2-2 3m5-6a2 2 0 0 1 4 0q0 6-4 9m0-6-2 5',
 level:'M4 19V9m5 10V5m6 14v-7m5 7V7',
 target:'M22 12a10 10 0 1 1-20 0 10 10 0 1 1 20 0ZM17 12a5 5 0 1 1-10 0 5 5 0 1 1 10 0ZM12 12h.01',
 search:'M17 10.5a6.5 6.5 0 1 1-13 0 6.5 6.5 0 1 1 13 0Zm-1.8 4.7 5.3 5.3',
 timer:'M21 13a9 9 0 1 1-18 0 9 9 0 1 1 18 0ZM10 1h4m-2 7v5l3 2',
 info:'M22 12a10 10 0 1 1-20 0 10 10 0 1 1 20 0ZM12 11v6m0-10v.2',
 book:'M5 4h12a2 2 0 0 1 2 2v14H6a2 2 0 0 1-2-2V6a2 2 0 0 1 2-2Zm-1 14a2 2 0 0 1 2-2h13M9 8h6M9 11h4',
 headphones:'M3 15v-3a9 9 0 0 1 18 0v3m-18-2h3a2 2 0 0 1 2 2v4a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2Zm18 0h-3a2 2 0 0 0-2 2v4a2 2 0 0 0 2 2h1a2 2 0 0 0 2-2Z',
 chevron:'M8 5l7 7-7 7'
}
export const $=s=>document.querySelector(s), all=s=>Array.from(document.querySelectorAll(s))
export const icon=(name)=>'<svg class="icon" aria-hidden="true" viewBox="0 0 24 24"><path d="'+(paths[name]||'')+'"'+(['play','pause','stop'].includes(name)?' style="fill:currentColor"':'')+'/></svg>'
export const esc=v=>String(v??'').replace(/[&<>"']/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'})[c])
export const bits=v=>v?.match(/.{1,4}/g)?.join(' ')||'—'
export const score=v=>v==null?'—':v!==0&&v<.0001?v.toExponential(3):v.toFixed(4)
export const pct=(n,d=1,k=1)=>n==null||!d?'—':(100*n/d).toFixed(k)+'%'
export const nfmt=n=>Number(n).toLocaleString('en-US')
export const badge=(text,cls='')=>'<span class="badge '+cls+'">'+esc(text)+'</span>'
export const diff=(a,b)=>a&&b?[...a].flatMap((c,i)=>c!==b[i]?[i+1]:[]):[]
export function bitrow(pred,truth=null){
 const length=pred?.length||truth?.length||16
 const n=length===10?5:4
 return Array.from({length:length/n},(_,j)=>'<div class="bitset" style="grid-template-columns:repeat('+n+', 1fr)">'+Array.from({length:n},(_,i)=>{
   const k=j*n+i
   return '<span title="第 '+(k+1)+' 位" class="'+(!pred?'blank':!truth?'':truth[k]===pred[k]?'hit':'miss')+'">'+esc(pred?.[k]||'–')+'</span>'
 }).join('')+'</div>').join('')
}
export function modal(title,html){
 $('#modalTitle').textContent=title;$('#modalContent').innerHTML=html
 if(!$('#modal').open)$('#modal').showModal()
 $('#modal').scrollTop=0
}
let toastTimer
export function toast(t){
 const e=$('#toast');e.textContent=t;e.hidden=false;clearTimeout(toastTimer);toastTimer=setTimeout(()=>{e.hidden=true},3300)
}
export async function getJSON(path,opts={}){
 const r=await fetch(path,{cache:'no-store',...opts})
 const data=await r.json()
 if(!r.ok) throw Error(data.error||('访问失败 '+r.status))
 return data
}
export function save(blob,name){
 const u=URL.createObjectURL(blob)
 const a=document.createElement('a');a.href=u;a.download=name
 document.body.append(a);a.click();a.remove();setTimeout(()=>URL.revokeObjectURL(u),15000)
}
export function compact(x){
 const {audio,wave,fft,...metrics}=x
 return metrics
}
export function asBlob(data){
 const u=Uint8Array.from(atob(data),c=>c.charCodeAt(0))
 return new Blob([u],{type:'audio/wav'})
}
export const localWave=h=>'/api/audio/'+h+'.wav'
export function formatTime(v){
 const tenths=Math.round((Number.isFinite(v)?v:0)*10)
 return String(Math.floor(tenths/600)).padStart(2,'0')+':'+(tenths%600/10).toFixed(1).padStart(4,'0')
}
export function link(action,txt,iconName='right'){
 return '<button class="outline" data-use="'+esc(action)+'">'+icon(iconName)+esc(txt)+'</button>'
}
export function bindFns(root,funcs){
 root.querySelectorAll('[data-use]').forEach(b=>{b.onclick=()=>funcs[b.dataset.use]?.(b)})
}
