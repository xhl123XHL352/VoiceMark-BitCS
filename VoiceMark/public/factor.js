/* Eight measured conditions per English speaker. No audio is synthesized in this panel. */
import {esc,bits,pct,score,nfmt,badge,localWave,save} from './ui.js'
import {alignment} from './alignment.js'

const header={reference_case:'参考句改为句首大写',target_case:'目标句改为句首大写',target_period:'目标句末尾加句号'}
const sign=n=>(n>0?'+':'')+(100*n).toFixed(2)
const frac=(v,n)=>nfmt(v)+' / '+nfmt(n)
const key=k=>`<span class="mono">${esc(k)}</span>`
const cap=x=>x==='0'?'全大写':'句首大写'
const label=c=>cap(c[0])+' · '+cap(c[1])+' · '+(c[2]==='1'?'有句号':'无句号')
const fmt=(names,rows,cls)=>`<div class="table-wrap"><table class="${cls}">
 <thead><tr>${names.map(h=>`<th>${h}</th>`).join('')}</tr></thead>
 <tbody>${rows.map(r=>`<tr>${r.map(x=>`<td>${x}</td>`).join('')}</tr>`).join('')}</tbody></table></div>`
export function factorBoard(g){
 if(!g)return ''
 const end=g.groups.filter(x=>x.comparisons>0)
 return `<details class="audit-details" id="factorBoard">
  <summary>拆开文字调整，哪一项会改变转写结果？<span class="small">${g.speakers} 人 × 8 种条件</span></summary>
  <p class="muted note">每人取英文清单中的第一条已登记提示。固定音频、目标词与种子。查看 3 项改动分别开启或关闭时的输出。F5 会给缺少句末标点的参考文本补句号，所以参考句统一带句号。所有新句都重新合成、检测和转写。</p>
  ${fmt(['只改一项','配对','WER 变化 · 百分点','95% 区间','平均错词数减少的人','增加的人'],g.factors.map(r=>[
    header[r.factor],r.pairs,`<b>${sign(r.delta_wer)}</b>`,`[${sign(r.low)}, ${sign(r.high)}]`,frac(r.people_down,r.speakers),frac(r.people_up,r.speakers)]),'factor-impact')}
  <p class="muted note">每项按开启减关闭计算，负数表示词错率降低。每人有 4 对，只把说话人作为重抽单位，抽样 5,000 次。词错率按总编辑数除以参考词数，识别出的多余词也计错。大写形式与标点还可能影响时长和分段。</p>
  <h3>八种条件的实测结果</h3>
  <p class="small">编号三位依次表示参考句大小写、目标句大小写和目标句点。1 表示改为句首大写或加句号。点击编号切换下方播放器。</p>
  ${fmt(['条件','参考句','目标句','句点','词错率','转写零错','同人命中','编号通过','同时通过','平均时长'],g.groups.map(r=>[
    `<button class="link" data-design="${esc(r.condition)}">${key(r.condition)}</button>`,cap(r.condition[0]),cap(r.condition[1]),r.condition[2]==='1'?'有':'无',
    pct(r.wer,1,2),frac(r.exact_text,r.n),frac(r.same_speaker,r.n),frac(r.recovered,r.n),frac(r.joint,r.n),r.mean_seconds.toFixed(2)+' s'
   ]),'factor-groups')}
  <p class="muted note">语音需满足转写零错且同人检索命中。编号需过线且整串全对。每个条件用同一批人，不能合并计入主实验。${end.length?'两端条件与两轮扩展中对应 WAV 的摘要相同数分别为 '+end.map(v=>v.condition+' 组 '+frac(v.identical,v.comparisons)).join('、')+'。':''}</p>
  <div class="row lab-space"><label for="factorId">试听实测新句</label><select id="factorId" class="input"></select>
   <button class="link" id="factorExport">下载八种条件 JSON</button></div>
  <div class="row factor-edit">${Object.values(header).map((v,i)=>`<label><input type="checkbox" data-factor="${i}" checked>${v}</label>`).join('')}</div>
  <div class="as-grid" id="factorTracks"></div>
  <details class="archive-path factor-back"><summary>查看另外两项固定时的 12 组配对差异</summary>
   ${fmt(['仅调整','关闭 → 开启','配对数','WER 变化 · 百分点','错误减少','错误增加'],g.pairs.map(r=>[
    header[r.factor],key(r.first)+' → '+key(r.second),r.pairs,sign(r.delta_wer),r.improved,r.worse]),'factor-contrasts')}
  </details>
  <p class="muted note">此项是观察到失败后的追加诊断。Whisper 自动转写可能出错。参考与目标文本、所有音频摘要和编辑数见 data/f5-factor-records.csv。</p>
 </details>`
}
function audio(r,name,available){
 const src=localWave(r.sha256)
 return `<article class="as-track">
  <div class="spread"><b>${esc(name)} · ${key(r.condition)}</b>${available?`<a class="link" href="${esc(src)}" download="${esc(r.id)}-${esc(r.condition)}.wav">下载 WAV</a>`:''}</div>
  <p class="small">${esc(label(r.condition))}</p>
  ${available?`<audio controls preload="metadata" src="${esc(src)}" aria-label="${esc(name)} ${esc(r.condition)}"></audio>`:'<p class="small">此录音需还原 05 包，请选择标记「随附」的例子试听。</p>'}
  <p class="small"><b>参考</b>　<span lang="en">${esc(r.ref_text)}</span></p>
  <p class="small"><b>目标</b>　<span lang="en">${esc(r.target)}</span></p>
  <p class="small"><b>转写</b>　<span lang="en">${esc(r.asr||'（空）')}</span></p>
  ${alignment(r.target,r.asr,r.edits,r.units)}
  <div class="row small">${badge('WER '+pct(r.edits,r.units,1),r.edits?'hot':'')}${badge(r.same_speaker?'同人命中':'未命中',r.same_speaker?'':'pale')}${badge(r.recovered?'编号通过':'编号未通过',r.recovered?'':'pale')}</div>
  <p class="small">写入　${key(bits(r.truth))}<br>读回　${key(bits(r.pred))}　分数 ${score(r.score)}</p>
  <div class="hash mono" title="文件的 SHA-256">${esc(r.sha256)}</div>
 </article>`
}
export function activateFactor(node,g,full){
 if(!node||!g)return
 const list=node.querySelector('#factorId')
 const toggles=Array.from(node.querySelectorAll('[data-factor]'))
 const buttons=Array.from(node.querySelectorAll('[data-design]'))
 for(const [id,v] of Object.entries(g.cases)){
  const label=v[0].corpus+' · '+id+(g.examples.includes(id)?'　随附':'')
  list.add(new Option(label,id))
 }
 const draw=()=>{
  const id=list.value,rows=g.cases[id],condition=toggles.map(b=>Number(b.checked)).join('')
  const original=rows.find(v=>v.condition==='000'),selected=rows.find(v=>v.condition===condition)
  const yes=full||g.examples.includes(id)
  for(const b of buttons)b.setAttribute('aria-pressed',String(b.dataset.design===condition))
  node.querySelector('#factorTracks').innerHTML=audio(original,'固定参照',yes)+audio(selected,'当前选择',yes)
 }
 node.querySelector('#factorExport').onclick=()=>save(new Blob([JSON.stringify(g.cases[list.value],null,2)],{type:'application/json'}),'F5-factor-'+list.value+'.json')
 list.onchange=draw
 for(const t of toggles)t.onchange=draw
 for(const b of buttons)b.onclick=()=>{
   toggles.forEach((t,i)=>t.checked=b.dataset.design[i]==='1')
   draw()
 }
 draw()
}
