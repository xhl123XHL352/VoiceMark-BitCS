/* Distinguish a detector's candidate payload from positive evidence of a watermark. */
import {esc,bits,nfmt,score,pct,badge,localWave,getJSON,save} from './ui.js'

const ratio=(x,y)=>nfmt(x)+' / '+nfmt(y)
const code=x=>`<span class="mono">${esc(bits(x))}</span>`
const arm=(k,n)=>({w3:'写入 3',w4:'写入 4',demo:'旧提示'}[k])+' · 合成 '+n
const table=(headers,rows,css='')=>`<div class="table-wrap"><table class="${css}">
 <thead><tr>${headers.map(h=>`<th>${h}</th>`).join('')}</tr></thead>
 <tbody>${rows.map(row=>`<tr>${row.map(x=>`<td>${x}</td>`).join('')}</tr>`).join('')}</tbody></table></div>`
function player(title,h,candidate,s,truth=null){
 const src=localWave(h)
 return `<section class="as-track">
   <div class="spread"><b>${esc(title)}</b><a class="link" href="${esc(src)}" download="${esc(h)}.wav">下载 WAV</a></div>
   <audio aria-label="${esc(title)}" controls preload="metadata" src="${esc(src)}"></audio>
   <div class="row small">候选 ${code(candidate)} ${badge('分数 '+score(s),s===0?'pale':'')}</div>
   ${truth?`<div class="row small">写入 ${code(truth)}</div>`:''}
   <div class="hash mono" title="文件的 SHA-256">${esc(h)}</div>
 </section>`
}
function paired(p,prior){
 const total=p.groups.find(v=>v.corpus==='dev'&&v.role==='clean')
 const history=prior.filter(v=>['655','656'].includes(v.source_row))
 const old=history.length===2&&history[0].archive_declared_pred===history[1].archive_declared_pred?history[0].archive_declared_pred:null
 const repeated=p.examples.filter(x=>x.role==='clean')
 return `<details class="archive-path" id="asPairs"><summary>不同的录音也会给出同一串候选吗？</summary>
  <p>${total.speakers} 人的 ${total.n} 条原音中，${total.zero} 条没有一帧过线，读到 ${total.distinct} 种候选。跨说话人的 ${nfmt(total.cross_total)} 对原音中，有 <b>${nfmt(total.cross_same)} 对</b>候选相同（${pct(total.cross_same,total.cross_total,3)}）。</p>
  <p class="muted note">两组按录音配对。水印组随机抽取 ${total.n} 个互不相同的 16 位编号，每句写入一个。相同候选对按不同录音的无序组合计数，多个组合可能共用同一录音。合计已包含两个子集。</p>
  ${table(['语料','处理','录音数','分数为 0','候选种数','同串对 / 全部对','跨人同串对 / 跨人对','整串正确'],p.groups.map(v=>[
    v.corpus==='dev'?'两组合计':esc(v.corpus),v.role==='clean'?'原音':'写入',v.n,v.zero,v.distinct,
    ratio(v.same_pairs,v.all_pairs),ratio(v.cross_same,v.cross_total),v.exact==null?'无真值':ratio(v.exact,v.n)
   ]),'as-counts')}
   ${old?`<p>旧表第 655、656 行的候选 ${code(old)} 在这批原音中出现了 <b>${p.counts[old]||0} 次</b>。两批语料与处理条件不同，不能据此推断那两行的产生过程。</p>`:''}
   ${repeated.length===2?`<h3 class="lab-space">跨说话人实例 · ${code(repeated[0].pred)}</h3>
    <p class="muted note">从原音中按候选出现次数降序、位串升序，选首组跨说话人且文件摘要不同的例子。下表同时给出各自重新写入的对照。</p>
    <div class="as-grid">${p.examples.map(r=>player(r.id+' · '+(r.role==='clean'?'原音':'写入'),r.sha256,r.pred,r.score,r.truth)).join('')}</div>`:''}
   <p class="muted note">完整条件与逐条记录见 data/audioseal-counts.csv、audioseal-pairs.csv、audioseal-candidates.csv。</p>
  </details>`
}
function sameCandidate(groups){
 const pair=['655','656'].map(k=>groups.find(o=>o.v?.source_row===k))
 if(pair.some(o=>!o))return []
 const [left,right]=pair
 const out=[]
 for(const name of ['w3','w4'])for(const t of [4,5]){
  const find=o=>o.records.find(x=>x.arm===name&&x.threads===t)
  const a=find(left),b=find(right)
  if(!a||!b)throw Error('缺少第 655 或 656 行的配对合成记录。')
  const both=a.pred===left.v.archive_declared_pred&&b.pred===right.v.archive_declared_pred
  out.push({name,t,a,b,both})
 }
 return out
}
function pairView(rows){
 const pairs=sameCandidate(rows)
 if(!pairs.length)return ''
 const prior=rows.find(o=>o.v.source_row==='655').v.archive_declared_pred
 const waves=rows.reduce((n,o)=>n+o.records.filter(r=>r.sha256===o.v.archive_declared_wav_sha256).length,0)
 const n=rows.reduce((n,o)=>n+o.records.length,0)
 return `<details class="archive-path" id="asTwo"><summary>第 655、656 行 · 并排试听两条不同录音</summary>
  <p>旧表在两行都读到 ${code(prior)}。本次 4 组配对中有 ${pairs.filter(x=>x.both).length} 组在两行都读回旧值。点击条件切换音频，比较候选、分数和两份文件的 SHA-256。</p>
  ${table(['点击试听','第 655 行','第 656 行','均与旧候选相同','两份新文件相同'],pairs.map(({name,t,a,b,both},i)=>[
   `<button class="link" data-apair="${i}" aria-pressed="false">${arm(name,t)}</button>`,code(a.pred),code(b.pred),both?'是':'否',a.sha256===b.sha256?'是':'否'
  ]),'as-two')}
  <div class="as-grid" id="asSide" aria-live="polite"></div>
  <p class="muted note">汇总 8 句所有条件（含旧演示提示）。与旧表对应候选相同 ${ratio(rows.reduce((n,o)=>n+o.hits,0),n)}，与原输出摘要相同 ${ratio(waves,n)}。这些次数包含对同一句的重复合成。</p>
 </details>`
}
function bindPair(node,g,history){
 const slot=node.querySelector('#asSide')
 if(!slot)return
 const pairs=sameCandidate(history.map(v=>({v,records:g.cases[v.id]})))
 const buttons=Array.from(node.querySelectorAll('[data-apair]'))
 const use=i=>{
  const {a,b}=pairs[i]
  buttons.forEach((x,j)=>x.setAttribute('aria-pressed',String(i===j)))
  slot.innerHTML=[a,b].map((r,k)=>player('第 '+(655+k)+' 行 · '+r.id,r.sha256,r.pred,r.score,r.truth)).join('')
 }
 buttons.forEach((b,i)=>b.onclick=()=>use(i))
 use(Math.max(0,pairs.findIndex(r=>r.both)))
}
function controls(g,history){
 const old=new Map(history.map(v=>[v.id,v]))
 const cases=Object.entries(g.cases).sort(([a],[b])=>old.size?Number(old.get(a)?.source_row)-Number(old.get(b)?.source_row):a.localeCompare(b))
 const n=cases.length
 const rows=cases.map(([id,records])=>{
  const v=old.get(id)
  if(v&&(+v.observation!==records[0].source_row||!records.some(r=>r.primary&&r.sha256===v.new_sha256)))throw Error('提示音复验和旧表未能对齐。')
  return {id,records,v,hits:v?records.filter(r=>r.pred===v.archive_declared_pred).length:null}
 })
 const diff=rows.filter(o=>o.hits===0).map(o=>o.v.source_row)
 const retained=rows.filter(o=>o.records.some(r=>r.arm==='demo')).length
 const focus=rows.find(o=>o.hits===0)||rows[0]
 return `<details class="archive-path" id="asCosy"><summary>CosyVoice · 固定文本与种子，更换 AudioSeal 提示或合成线程</summary>
  <p>对 ${n} 句分别用 3 或 4 线程写入，再用 4 或 5 线程合成。另有 ${retained} 份提示可从原演示中提取并核对摘要。共 ${g.rows} 份合成音，含主实验的 ${n} 份。所有文件再用同一检测器读取。</p>
  ${table(['CPU 线程','条数','与旧提示摘要相同','提示整串正确','合成分数为 0','合成整串正确','与主实验同串'],g.summary.map(v=>[
   arm(v.arm,v.threads),v.n,v.matched_prompts,v.prompt_correct,v.zero,v.correct,v.agree]),'as-summary')}
  <p class="muted note">写入 3、合成 4 是本次主实验条件。下表一次只改一项，检查提示和输出的 SHA-256 是否相同，再看读回位串。不同提示与并行计算都可能影响结果。</p>
  ${table(['条件 A','条件 B','配对数','同一提示','相同输出文件','相同候选'],g.cross.map(v=>[
    arm(v.a,v.t),arm(v.b,v.u),v.n,v.identical_prompt,v.identical_wave,v.identical_pred]),'as-cross')}
  ${old.size?`<p>${diff.length?'第 '+diff.join('、')+' 行在本次所有对应条件中都没有读回旧串。':'每句至少有一组条件读回旧串。'} 复现位串也不能证明两份输出逐字节相同。行号计入表头。</p>`:''}
  ${pairView(rows)}
  <div class="row">
   <label for="asId">逐句核查</label>
   <select class="input" id="asId">${rows.map(({id,records,v,hits})=>`<option value="${esc(id)}" ${id===focus.id?'selected':''}>${v?'第 '+Number(v.source_row)+' 行 · ':''}${esc(id)}${v?'　同串 '+ratio(hits,records.length):''}</option>`).join('')}</select>
   <button class="link" id="asSave">导出这句的复验数据</button>
  </div>
  <div id="asCurrent" aria-live="polite"></div>
  <p class="muted note">逐句表与控制变量比较见 data/audioseal-cosy.csv、audioseal-sensitivity.csv。旧表由 validation/archive 提供。</p>
 </details>`
}
function interactive(node,g,history){
 bindPair(node,g,history)
 const select=node.querySelector('#asId')
 const current=node.querySelector('#asCurrent')
 const draw=()=>{
   const id=select.value
   const old=history.find(v=>v.id===id)
   const rows=g.cases[id].slice().sort((a,b)=>a.arm.localeCompare(b.arm)||a.threads-b.threads)
   const first=rows[0]
   current.innerHTML=`<p class="small">目标句 <span lang="en">${esc(first.target)}</span></p>
    <div class="row small">写入 ${code(first.truth)}<span>种子 ${first.seed}</span>
    ${old?`<span>旧表候选 ${code(old.archive_declared_pred)}</span><span>旧分数 ${old.archive_declared_score===''?'未列出':score(Number(old.archive_declared_score))}</span>`:''}</div>
    ${table(['点击试听','与旧提示相同','合成候选','分数','与旧候选相同','与旧输出相同'],rows.map((v,i)=>[
     `<button class="link" data-acond="${i}" aria-pressed="false">${arm(v.arm,v.threads)}</button>`,v.prompt_matches_archive?'是':'否',code(v.pred),score(v.score),
     old?(v.pred===old.archive_declared_pred?'是':'否'):'—',old?.archive_declared_wav_sha256?(v.sha256===old.archive_declared_wav_sha256?'是':'否'):'—'
    ]),'as-cases')}
    <div class="as-grid" id="asListen"></div>`
   const buttons=Array.from(current.querySelectorAll('[data-acond]'))
   const choose=i=>{
    const v=rows[i]
    buttons.forEach((b,k)=>b.setAttribute('aria-pressed',String(i===k)))
    current.querySelector('#asListen').innerHTML=player('提示音',v.prompt,v.prompt_pred,v.prompt_score,v.truth)+player('合成音',v.sha256,v.pred,v.score)
   }
   buttons.forEach((btn,i)=>btn.onclick=()=>choose(i))
   choose(0)
   node.querySelector('#asSave').onclick=()=>save(new Blob([JSON.stringify({id,old_table:old??null,measured:rows},null,2)],{type:'application/json'}),'AudioSeal-'+id+'.json')
 }
 select.onchange=draw
 draw()
}
export async function showRepeats(node,stats,withArchive){
 const history=withArchive?(await getJSON('/api/archive')).audioseal_history||[]:[]
 if(!node.isConnected)return
 node.innerHTML=`<h3 class="lab-space">AudioSeal 的重复候选</h3>
   <p class="muted note">该检测器把水印概率大于 0.5 的帧占比作为分数，另行输出 16 位候选。即使分数为 0 也会输出位串。候选相同不足以证明有水印或文件被复制。</p>
   ${stats.paired?paired(stats.paired,history):''}${stats.cosy?controls(stats.cosy,history):''}`
 if(stats.cosy)interactive(node,stats.cosy,history)
}
