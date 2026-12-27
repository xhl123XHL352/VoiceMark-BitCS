/* Posterior weights are diagnostic quantities, not identity probabilities. */
import {esc,bits,score,pct,nfmt,localWave,save} from './ui.js'
const decimal=x=>x===0?'0':x===1?'1':x>=.001?x.toFixed(4):x.toExponential(2)
const code=x=>`<span class="mono">${esc(bits(x))}</span>`
const names={near:'读对仍误认，复核后拒绝',lost:'原本正确，复核后拒绝',remaining:'复核后仍误认',recovered:'读错部分位，复核后仍认对'}
const ruleNames={demo:'示例数差',exact:'完全匹配',radius:'按库选择半径',rank:'再要求各组前两名',ratio:'只加权重比要求',review:'同时复核名次和权重比'}
const events=['clean_false','unknown_false','known_hit','known_wrong','known_reject']
const titles=['原音误认','未登记误认','登记正确','登记错归','登记拒绝']
const intro='当读回编号与标签相差一两位，检查四个分类头是否也支持这个标签。每组都要求标签类别排在前两名内，并把每组的标签权重除以读回类别权重，四个比值连乘须至少为 0.25。这次复核只会保留或拒绝原来的标签。权重比不代表归属概率。'
const format=(x,b)=>`${nfmt(x)}（${pct(x,b,2)}）`
const interval=n=>(n>0?'+':'')+(n*100).toFixed(2)
const tr=(h,values)=>`<tr><th scope="row">${esc(h)}</th>${values.map(v=>`<td>${v}</td>`).join('')}</tr>`
const table=(head,rows,cls)=>`<div class="table-wrap"><table class="${cls}"><thead><tr>${head.map(h=>`<th>${h}</th>`).join('')}</tr></thead><tbody>${rows.join('')}</tbody></table></div>`
export function reviewDetail(t){
 if(!t)return '<p class="small">按库选择半径时已拒绝归属，没有待复核标签。</p>'
 const why=[t.rank_ok?'':'存在一组排名低于前两名',t.ratio_ok?'':'权重比乘积低于 0.25'].filter(Boolean)
 return `<div class="support-detail">
  <p><b>${t.retained?'保留':'拒绝'} ${code(t.proposed)}</b>　四组权重比乘积 ${decimal(t.ratio)}。${why.length?why.join('，')+'。':'四组均满足条件。'}</p>
  ${table(['组','读回类号','标签类号','读回权重','标签权重','标签名次','权重比'],t.heads.map(v=>tr(v.head,
    [v.decoded,v.proposed,decimal(v.weight),decimal(v.alternative),v.rank,decimal(v.ratio)])),'support-heads')}
  <p class="small">分组内部最低位在前。按 16 个类别的权重降序计算名次，同权重并列。显示值已舍入，实际计算保留原始权重。</p>
 </div>`
}
export function liveReview(t){
 return `<details class="support-live"><summary>当前音轨 · 查看分类头复核依据</summary><p class="small">${intro}</p>${reviewDetail(t)}</details>`
}
export function classificationPanel(host,b,lookup){
 if(!b)return
 const panel=document.createElement('section')
 panel.className='panel lab-space support-panel'
 panel.id='supportPanel'
 const a=b.counts.radius,z=b.counts.review,ci=b.intervals.unknown_false
 const pairs=b.correct_unknown_claimed
 const n=b.n
 const examples=Object.entries(b.cases)
 const reason=ci?`未登记误认率的变化为 ${interval(ci.delta)} 个百分点，按说话人配对重抽 ${nfmt(ci.replicates)} 次的 95% 区间为 [${interval(ci.p025)}, ${interval(ci.p975)}]。`:'本组没有说话人编号，仅展示实际计数。'
 panel.innerHTML=`<div class="spread"><h2>读回串离标签很近，应该认领吗？</h2><span class="badge pale">分类头复核 · 追加实验</span></div>
   <p class="focus">在半径 ${b.radius} 的判断之后再复核，未登记误认从 <b>${a.unknown_false}</b> 变为 <b>${z.unknown_false}</b> 条。已登记的正确归属从 <b>${a.known_hit}</b> 变为 <b>${z.known_hit}</b> 条。</p>
   <p>${intro}</p>
   <p class="muted note">每类 ${nfmt(n)} 条，共重新盲读 ${nfmt(n*3)} 份原有 WAV。其中 ${nfmt(b.original_agree)} 份候选与上次相同，${b.gate_changed} 份的过线状态变化。所有下列规则共用本次读数，不新增独立样本。${reason}</p>
   ${table(['规则',...titles,'读对仍误认¹'],Object.entries(ruleNames).map(([key,title])=>tr(title,[...events.map(k=>format(b.counts[key][k],n)),nfmt(pairs[key])])),'support-counts')}
   <p class="small">¹ 未登记编号已完整读对，却仍被认作某个登记标签。这些条目已计入未登记误认。完全匹配和各项复核都保留 0.01 存在门槛。示例数差为同一规则按当前登记库重新计算。</p>
   <details class="audit-details"><summary>保持前两名要求，仅改变权重比下限</summary>
    ${table(['权重比下限',...titles],b.curve.map(v=>tr(v.minimum,events.map(k=>v[k]))),'support-curve')}
    <p class="muted note">本次复核在观察到逐位规则的误认后提出，按新批次测量开始前选定的 0.25 比较。上表为敏感性检查，各列以 ${n} 条为分母。该条件不能保证降低新数据上的误认率。</p></details>
   ${examples.length?`<div class="row support-example">
    <label for="supportCase">试听实例</label>
    <select class="input" id="supportCase">${examples.map(([k,v])=>`<option value="${k}">${names[k]} · ${esc(v.id)}</option>`).join('')}</select>
    <button class="link" id="supportSave">导出复核记录</button>
    </div><div id="supportEvidence"></div>`:''}
   <p class="small">按类别取复验清单中第一条相符的记录。完整权重与各次读数在 data/support-observations.csv。新录音可在「换库核对」中查看分类头复核建议。</p>`
 host.append(panel)
 if(!examples.length)return
 const select=panel.querySelector('#supportCase'),slot=panel.querySelector('#supportEvidence')
 const choose=()=>{
  const r=b.cases[select.value]
  const src=localWave(r.sha256)
  slot.innerHTML=`<div class="support-audio">
    <div><div class="row">写入 ${code(r.truth)}　读回 ${code(r.pred)}　分数 ${score(r.score)}</div>
    <p class="small">本组按位差匹配到 ${esc(lookup(r.radius))}。观测 ${r.row}，上次读回 ${code(r.prior_pred)}。</p></div>
    <div class="row"><audio controls preload="metadata" aria-label="${esc(r.id)}" src="${src}"></audio><a class="link" href="${src}" download="${esc(r.id)}.wav">下载 WAV</a></div></div>
    ${reviewDetail(r.detail)}
    <p class="hash mono">SHA-256　${esc(r.sha256)}</p>`
  panel.querySelector('#supportSave').onclick=()=>save(new Blob([JSON.stringify(r,null,2)],{type:'application/json'}),'VoiceMark-review-'+r.row+'.json')
 }
 select.onchange=choose
 choose()
}
