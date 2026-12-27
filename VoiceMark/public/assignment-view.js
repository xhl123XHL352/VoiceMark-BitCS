import {bits,esc,nfmt,getJSON,save,diff,badge} from './ui.js'
import {countAssignments} from './assignments.js'

export const assignmentPanel=stats=>`<details class="archive-path" id="assignmentPanel">
 <summary>为什么 ${nfmt(stats.n)} 条录音只有 ${nfmt(stats.unique_ids)} 个不同的写入值？</summary>
 <div class="assignment-body" aria-live="polite"></div></details>`

export function activateAssignments(el,stats,table,select){
 if(!el)return
 const panel=el.querySelector('.assignment-body')
 let busy=false
 el.ontoggle=async()=>{
  if(!el.open||busy||panel.dataset.ready)return
  busy=true
  panel.textContent='正在根据原始录音、水印音摘要和写入值逐条复算…'
  try{
   const rows=await getJSON('/api/assignments'),report=countAssignments(rows,stats)
   if(!el.isConnected)return
   const {frequencies,shared,inputs,clean,marked,recordings,acrossSpeakers}=report
   const hashNote=[inputs,clean,marked].every(n=>n===rows.length)?
    `核对 ${nfmt(rows.length)} 对记录的 SHA-256，源文件之间、标准化原音之间、水印音之间均无重复。`:
    `不同的源文件摘要有 ${nfmt(inputs)} 个，标准化原音和水印 WAV 的摘要分别有 ${nfmt(clean)}、${nfmt(marked)} 个。`
   panel.innerHTML=`<p>${hashNote}</p>
   <p>${Object.entries(frequencies).map(([n,c])=>nfmt(c)+' 个编号使用 '+n+' 次').join('，')}。共有 ${shared.length} 个编号重复使用，涉及 ${recordings} 条录音。其中 ${acrossSpeakers} 个编号分配给了不同说话人。</p>
   <p class="muted note">直接检测按句比较写入值与读回值，沿用原清单的随机编号。即便 16 位读回无误，也可能对应多条录音。这里的编号不代表每人唯一的标签。来源归属实验另用固定登记库。</p>
   ${shared.length?`<div class="row presets"><label>查看重复的写入值
   <select id="sharedId">${shared.map(x=>`<option value="${x.truth}">${bits(x.truth)} · ${x.items.length} 次</option>`).join('')}</select></label>
   <button class="link" id="findShared">筛出这些水印音</button>
   <button class="link" id="saveShared">导出复算明细 JSON</button></div>
   <div id="sharedDetails"></div>`:''}`
   if(shared.length){
    const picker=el.querySelector('#sharedId'),target=el.querySelector('#sharedDetails')
    const status=r=>{
     const positions=diff(r.truth,r.pred)
     return positions.length?badge('第 '+positions.join('、')+' 位有误','hot'):badge('全部读对')
    }
    const render=()=>{
     const group=shared[picker.selectedIndex]
     target.innerHTML=table(['行号','录音 ID','说话人','写入值','实际读回','源文件摘要前 12 位'],group.items.map(r=>`<tr>
      <td>#${r.row}</td><td>${esc(r.id)}</td><td>${esc(r.speaker)}</td><td class="mono">${bits(r.truth)}</td>
      <td><span class="mono">${bits(r.pred)}</span>　${status(r)}</td><td class="mono" title="${r.source_sha256}">${r.source_sha256.slice(0,12)}</td></tr>`))
     target.dataset.code=group.truth
    }
    picker.onchange=render;render()
    el.querySelector('#findShared').onclick=()=>select(picker.value)
    el.querySelector('#saveShared').onclick=()=>save(new Blob([JSON.stringify({report,rows},null,2)],{type:'application/json'}),'direct-assignments.json')
   }
   panel.dataset.ready='1'
  }catch(e){panel.textContent=e.message+' 收起后可再次展开重试。'}
  finally{busy=false}
 }
}
