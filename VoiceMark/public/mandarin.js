import {align,alignment} from './alignment.js'
import {esc,pct,nfmt,save,getJSON,localWave,toast} from './ui.js'

const labels={source:'实录原音',clean:'原音提示',unknown:'未登记提示',registered:'已登记提示'}
const kinds=Object.keys(labels)
const fail=key=>{throw new Error('普通话逐字核对失败，检查 '+key)}
const fold=(s,map)=>Array.from(s,c=>map[c]??c).join('')
function editCounts(a){
 const {sub,del,ins,ok,edits}=a
 return {sub,del,ins,ok,edits}
}

// Each FLEURS sentence has its own native recording. Pair by the target ID,
// not by the speaker prompt. The raw and OpenCC passes both keep insertions.
export function recountMandarin(input,reports){
 const {rows,variants,table_sha256}=input
 if(table_sha256!=='6b5a0a799bea2bb22c001f635eaa3fc2904310f0c08addbff275477a80ecf09a')fail('单字表版本')
 const byRow=new Map(),byTarget=new Map(),seen=new Set(),byPrompt=new Map()
 const out=rows.map(r=>{
  if(!kinds.includes(r.kind)||!Number.isInteger(r.row)||r.row<1||byRow.has(r.row)||!/^([a-f0-9]{64})$/.test(r.sha256))fail('行号或音频摘要')
  const {kind,id,target_id:target,asr_ref:ref,asr:hyp}=r
  const key=kind+' '+id
  if(seen.has(key))fail(key)
  seen.add(key)
  if(kind==='source'){
   if(id!==target)fail('原音 '+id)
  }else{
   const prompt=byPrompt.get(id)??{target,roles:new Set()}
   if(target===id||prompt.target!==target)fail('提示与目标 '+id)
   prompt.roles.add(kind)
   byPrompt.set(id,prompt)
  }
  const raw=align(ref,hyp,true),norm=align(fold(ref,variants),fold(hyp,variants),true)
  if(!raw||!norm||!raw.units||raw.units!==r.asr_units||raw.recognized!==r.asr_hyp||raw.edits!==r.asr_edits||
     norm.units!==raw.units||norm.edits!==r.asr_folded)fail('#'+r.row+' 参考或转写')
  const item={...r,raw:editCounts(raw),folded:editCounts(norm)}
  byRow.set(r.row,item)
  if(!byTarget.has(target))byTarget.set(target,[])
  byTarget.get(target).push(item)
  return item
 })
 for(const [id,v] of byPrompt)if(v.roles.size!==3||!seen.has('source '+id))fail('三路配对 '+id)
 const expected=reports.filter(r=>r.corpus==='mandarin')
 if(!out.length||new Set(out.map(r=>r.kind)).size!==expected.length)fail('分组')
 const totals=expected.map(g=>{
  const list=out.filter(v=>v.kind===g.kind)
  const sum=fn=>list.reduce((n,r)=>n+fn(r),0)
  const units=sum(r=>r.asr_units),edits=sum(r=>r.raw.edits),simplified=sum(r=>r.folded.edits)
  const exact=sum(r=>+(r.raw.edits===0)),empty=sum(r=>+(r.asr_hyp===0))
  if(!units||g.n!==list.length||g.units!==units||g.edits!==edits||g.folded_edits!==simplified||
     g.exact!==exact||g.empty!==empty)fail('统计表 '+g.kind)
  return {kind:g.kind,n:list.length,units,edits,folded_edits:simplified,exact,empty,
    folded_exact:sum(r=>+(r.folded.edits===0)),insertions:sum(r=>r.raw.ins),
    over:sum(r=>+(r.raw.edits>r.asr_units)),over_edits:sum(r=>r.raw.edits>r.asr_units?r.raw.edits:0)}
 })
 const targets=[]
 for(const [id,list] of byTarget){
  const source=list.find(v=>v.kind==='source')
  if(!source||!list.every(v=>v.asr_ref===source.asr_ref))fail('同文录音 '+id)
  if(list.length===1)continue
  const prompts=[...new Set(list.filter(v=>v!==source).map(v=>v.id))]
  const rank=v=>v===source?-1:3*prompts.indexOf(v.id)+kinds.indexOf(v.kind)
  list.sort((a,b)=>rank(a)-rank(b))
  const worst=list.slice(1).sort((a,b)=>b.raw.edits-a.raw.edits||a.row-b.row)[0]
  targets.push({id,text:source.asr_ref,prompts,rows:list.map(v=>v.row),worst:worst.row,
                over:list.slice(1).filter(v=>v.raw.edits>v.asr_units).length})
 }
 targets.sort((a,b)=>byRow.get(b.worst).raw.edits-byRow.get(a.worst).raw.edits||a.worst-b.worst)
 return {table_sha256,variants,totals,targets,observations:out}
}

export function mandarinBoard(content){
 if(!content?.groups.some(v=>v.corpus==='mandarin'&&v.kind==='registered'))return ''
 const count=content.groups.filter(v=>v.corpus==='mandarin').reduce((n,v)=>n+v.n,0)
 return `<details class="audit-details" id="mandarinAudit">
  <summary>普通话字错率为什么会超过 100%？<span class="small">复算 ${nfmt(count)} 条转写 · 同句试听</span></summary>
  <p class="small">按原字形和统一繁简两种方式，分别从实际转写重新计算编辑距离。自动识别多出的字符会记为插入。原始转写全部保留。</p>
  <div class="zh-content" aria-live="polite"></div>
 </details>`
}
function summary(report,table){
 const {totals,targets}=report
 const over=targets.reduce((n,t)=>n+t.over,0)
 const generated=totals.filter(v=>v.kind!=='source')
 const n=generated.reduce((n,v)=>n+v.n,0)
 const rows=totals.map(v=>`<tr><td>${labels[v.kind]}</td><td>${v.n}</td><td>${nfmt(v.edits)} / ${nfmt(v.units)}</td>
   <td>${pct(v.edits,v.units,2)}</td><td>${pct(v.folded_edits,v.units,2)}</td><td>${v.exact} → ${v.folded_exact}</td>
   <td>${v.over}</td><td>${nfmt(v.over_edits)} / ${nfmt(v.edits)}　${pct(v.over_edits,v.edits,1)}</td></tr>`)
 return `<div class="spread"><h3>${report.observations.length} 条逐字复算与记录一致</h3><button class="link" id="exportZh">导出全部复算记录</button></div>
  ${table(['来源或提示','条数','原字形编辑 / 参考字','原字形 CER','统一繁简 CER','全句零错 · 统一前后','原字形超过 100%','这些录音的编辑数 / 本组全部编辑'],rows)}
  <p class="small">${n} 条合成音中有 ${over} 条原字形字错率超过 100%，涉及 ${targets.filter(t=>t.over).length} 个目标句。各组字错率用编辑总数除以参考字总数。统一繁简仅用 OpenCC 单字表中首个候选，英文和数字也逐字符计数。</p>
  <label class="zh-label" for="zhSentence">按同一目标句比较，默认按单条最多编辑数排序</label>
  <select class="input" id="zhSentence">${targets.map((v,i)=>`<option value="${i}">${i+1}　${esc(v.text)}</option>`).join('')}</select>
  <div id="zhRows"></div><div id="zhClip"></div>`
}

export function activateMandarin(host,content,table,hasWave,openRecord){
 if(!host)return
 const el=host.querySelector('.zh-content')
 let loaded=false
 const player=()=>el.querySelector('audio')
 async function load(){
  if(loaded)return
  loaded=true
  el.textContent='正在逐字复算两套字错率…'
  try{
   const values=await getJSON('/api/mandarin')
   if(!host.isConnected)return
   const report=recountMandarin(values,content.groups)
   const byRow=new Map(report.observations.map(v=>[v.row,v]))
   el.innerHTML=summary(report,table)
   const sentence=el.querySelector('#zhSentence'),rows=el.querySelector('#zhRows'),clip=el.querySelector('#zhClip')
   el.querySelector('#exportZh').onclick=()=>save(new Blob([JSON.stringify(report,null,2)],{type:'application/json'}),'mandarin-cer.json')
   function choose(item){
    player()?.pause()
    for(const b of rows.querySelectorAll('[data-zh-row]')){
     const on=+b.dataset.zhRow===item.row
     b.setAttribute('aria-pressed',String(on))
     b.closest('tr').classList.toggle('zh-active',on)
    }
    const {row,asr_ref:ref,asr:hyp,asr_units:units,raw,folded,sha256:h}=item
    const simple=s=>fold(s,report.variants)
    clip.innerHTML=`<div class="spread"><h3>#${row}　${labels[item.kind]} · ${item.duration.toFixed(3)} 秒</h3>
       <button class="link" id="zhProof">打开完整记录与水印读数</button></div>
      ${hasWave(h)?`<audio aria-label="试听本条普通话" controls class="proof-audio" preload="metadata" src="${localWave(h)}"></audio>`:
        '<div class="warnbox clip-absent">当前样例包没有这段音频，完整试听需要还原 05 包。</div>'}
      <div class="zh-text"><p>Whisper base 转写　${esc(hyp||'（空转写）')}</p></div>
      <p class="small">原字形　${raw.edits} 次编辑 / ${units} 个参考字 · ${pct(raw.edits,units,2)}　识别结果共 ${item.asr_hyp} 个字</p>
      ${alignment(ref,hyp,raw.edits,units,true)}
      <p class="small">统一繁简　${folded.edits} 次编辑 / ${units} 个参考字 · ${pct(folded.edits,units,2)}</p>
      ${alignment(simple(ref),simple(hyp),folded.edits,units,true)}
      <p class="small">转写中的重复片段可能来自识别器或合成结果。先听录音，再判断内容。字符差异不能单独证明声音是否自然。</p>`
    clip.querySelector('#zhProof').onclick=async()=>{
     try{
      const result=await getJSON('/api/rows?start='+(row-1)+'&limit=1')
      const v=result.rows[0]
      if(!v||v.row!==row||v.sha256!==h||v.asr!==hyp||v.asr_ref!==ref)fail('#'+row+' 录音或转写')
      if(!clip.isConnected||clip.dataset.row!==String(row))return
      player()?.pause()
      openRecord(v)
     }catch(e){toast(e.message)}
    }
    clip.dataset.row=String(row)
   }
   function show(){
    const t=report.targets[+sentence.value]
    const body=t.rows.map(number=>{
     const row=byRow.get(number)
     const hits=row.raw.edits>row.asr_units
     const group=row.kind==='source'?'同文实录':'提示 '+(1+t.prompts.indexOf(row.id))
     return `<tr><td><button class="link" data-zh-row="${number}">试听 #${number}</button></td>
       <td>${group}</td><td>${row.kind==='source'?'—':labels[row.kind]}</td>
       <td>${row.asr_hyp} / ${row.asr_units}</td><td>${row.raw.sub} / ${row.raw.del} / ${row.raw.ins}</td>
       <td class="${hits?'zh-over':''}">${pct(row.raw.edits,row.asr_units,2)}</td>
       <td>${pct(row.folded.edits,row.asr_units,2)}</td></tr>`
    })
    rows.innerHTML=`<p class="zh-reference">${esc(t.text)}</p>
     <p class="small">同文实录来自 FLEURS，按目标编号配对，仅核对句子内容。它与克隆提示是两段不同的录音，不假定说话人相同。其余 ${t.prompts.length} 份提示各有三种合成结果。</p>
     ${table(['切换录音','录音组','提示条件','识别字 / 参考字','替换 / 删除 / 插入','原字形 CER','统一繁简 CER'],body)}`
    rows.querySelectorAll('[data-zh-row]').forEach(b=>b.onclick=()=>choose(byRow.get(+b.dataset.zhRow)))
    choose(byRow.get(t.worst))
   }
   sentence.onchange=show
   show()
  }catch(e){
   loaded=false
   el.textContent=e.message+'。关闭后重新展开可重试。'
  }
 }
 host.ontoggle=()=>{if(host.open)load();else player()?.pause()}
 if(host.open)load()
}
