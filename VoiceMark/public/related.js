import {getJSON,save,esc,bits,score,icon} from './ui.js'

const kinds={clean:'原音',unknown:'未登记',registered:'已登记'}
const names={raw:'原文件',opus:'Opus 转码',f5:'F5 新句'}
const state=(v,outcome)=>outcome==='hit'?'正确':outcome==='reject'?'拒绝':v.kind==='registered'?'错归':'误认'
function check(ok){if(!ok)throw Error('配对不完整，或原始录音、写入编号、克隆提示与记录不符。')}
export function linkSet(rows,selected,chains){
 const entries=rows.filter(v=>v.id===selected.id&&v.corpus===selected.corpus&&
   (v.bucket==='open'||v.bucket==='registry'||v.family==='f5trio'))
 const order=Object.keys(names).filter(k=>chains.includes(k))
 check(order.includes('raw')&&order.length===chains.length&&entries.length===order.length*3)
 check(entries.every(v=>v.source_sha256===selected.source_sha256&&v.speaker===selected.speaker))
 check(entries.some(v=>v.row===selected.row&&v.sha256===selected.sha256))
 const links=[]
 for(const kind of Object.keys(kinds)){
  const original=entries.find(v=>v.kind===kind&&v.chain==='raw')
  check(original)
  for(const chain of order){
   const v=entries.find(t=>t.kind===kind&&t.chain===chain)
   check(v&&v.truth===original.truth)
   if(chain==='f5')check(v.prompt_row===original.row&&v.prompt===original.sha256)
   links.push(v)
  }
 }
 const targets=links.filter(v=>v.chain==='f5')
 check(targets.every(v=>v.seed===targets[0].seed&&v.target===targets[0].target))
 return {order,links}
}

export function related(panel,selected,chains,view){
 if(!panel)return
 let busy=false
 panel.ontoggle=async()=>{
  if(!panel.open||busy)return
  busy=true
  const root=panel.querySelector('.related-view')
  try{
   const args=new URLSearchParams({corpus:selected.corpus,q:selected.id,limit:100})
   const data=await getJSON('/api/rows?'+args)
   if(!panel.isConnected)return
   check(data.total===data.rows.length)
   const {links,order}=linkSet(data.rows,selected,chains)
   const cell=v=>{
    const current=v.row===selected.row
    const exact=v.truth==null?'未写入':v.pred===v.truth?'16 位全对':v.errors+' 位错'
    return `<button type="button" class="trace-cell" aria-label="${kinds[v.kind]} · ${names[v.chain]} · 观测 ${v.row} · ${exact} · ${state(v,v.previous)}改为${state(v,v.result)}" data-related="${v.row}" ${current?'aria-current="true" disabled':''}>
      <small>#${v.row}　${exact}</small>
      <b class="mono">${esc(bits(v.pred))}</b>
      <span class="slight">分数 ${score(v.score)}</span>
      <span class="trace-votes">${state(v,v.previous)} → ${state(v,v.result)}</span>
    </button>`
   }
   const row=(kind,i)=>{
    const list=links.slice(i*order.length,(i+1)*order.length)
    const first=list[0]
    return `<tr><td>${kinds[kind]}<small class="mono">${esc(first.truth?bits(first.truth):'未写入')}</small></td>${list.map(v=>'<td data-condition="'+names[v.chain]+'">'+cell(v)+'</td>').join('')}</tr>`
   }
   const close=links.filter(v=>v.kind==='unknown'&&v.truth===v.pred&&v.new)
   root.innerHTML=`<p class="muted note">同一输入的三种写入条件。单元格显示读回编号、存在分数和归属变化，箭头从示例规则指向改进规则。点击其他格子可切换详情。</p>
     <div class="table-wrap"><table><thead><tr><th>提示与真值</th>${order.map(k=>`<th>${names[k]}</th>`).join('')}</tr></thead>
     <tbody>${Object.keys(kinds).map(row).join('')}</tbody></table></div>
     ${close.length?`<p class="warnbox">${close.map(v=>names[v.chain]).join('、')}中，未登记编号全部读对，改进规则仍认给了已登记标签。这里要区分读回错误与登记库容错范围造成的误认。</p>`:''}
     ${order.includes('f5')?'<p class="muted note">每路直接检测的 WAV 同时作该路 F5 提示。三份新句使用相同目标句和种子。F5 列只检测新句。</p>':''}
     <button id="exportRelated" class="link">导出本组 ${links.length} 条观测 ${icon('download')}</button>`
   root.querySelectorAll('[data-related]').forEach(btn=>btn.onclick=()=>view(links.find(v=>v.row===Number(btn.dataset.related))))
   root.querySelector('#exportRelated').onclick=()=>save(new Blob([JSON.stringify({corpus:selected.corpus,id:selected.id,source_sha256:selected.source_sha256,rows:links},null,2)],{type:'application/json'}),'VoiceMark-paired-'+selected.id+'.json')
  }catch(e){root.textContent=e.message;busy=false}
 }
}
