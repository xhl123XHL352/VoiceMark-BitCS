import {esc,icon,bits,nfmt,getJSON,localWave,save,toast} from './ui.js'

import {readback} from './readback.js'

const digest=/^[a-f0-9]{64}$/i
const roles={source_sha256:'语料输入文件',prompt:'生成所用提示音',control_wave:'无水印提示的对照新句',upper_wave:'全大写轮次的新句'}
const labels={'f5-factor-records.csv':'F5 文字因素','mask-matched.csv':'MaskGCT 线程','audioseal-cosy.csv':'AudioSeal 换句',
  'audioseal-pairs.csv':'AudioSeal 配对','f5-reference-records.jsonl':'长提示复验'}
const bytes=s=>nfmt(s)+' 字节'
const score=v=>v==null?'—':v<.001&&v>0?v.toExponential(7):v.toFixed(7)
const openRow=(row,field='sha256')=>`<button class="link" data-trace-row="${row}" data-field="${esc(field)}">#${row} ${icon('right')}</button>`

export function tracePanel(summary){
 const sample=summary.consistency?.conflicting_reads?.[0]?.[0]
 return `<details class="panel trace-card" id="traceCard">
  <summary>${icon('search')} 从文件反查实验记录<span class="small">本机计算 SHA-256，也可输入观测行号</span></summary>
  <div class="trace-form">
    <input type="file" hidden id="traceFile">
    <button class="outline" id="traceChoose">${icon('upload')} 选择文件或拖到这里</button>
    <label for="traceQuery" class="trace-query"><span class="small">行号或文件摘要</span>
    <input type="text" id="traceQuery" class="input mono" spellcheck="false" autocomplete="off" maxlength="80" placeholder="#16703 或 64 位 SHA-256"></label>
    <button class="outline" id="traceGo">查找</button>
  </div>
  <div class="spread trace-sub"><p class="small">文件留在浏览器，只把摘要发给本机服务。检索实测主表、关联音轨、演示样例和追加复验。</p>
    ${sample?`<button class="link" id="traceExample" data-example-row="${sample}">同一 WAV 出现两次读数 ${icon('right')}</button>`:''}</div>
  <div id="traceStatus" role="status" aria-live="polite"></div>
  <div id="traceResult"></div>
 </details>`
}

export async function fingerprint(file){
 if(!file.size)throw Error('文件是空的。请选择音频文件。')
 if(!crypto.subtle)throw Error('当前地址无法计算摘要，请在本机 127.0.0.1 页面操作或粘贴文件摘要。')
 const raw=await crypto.subtle.digest('SHA-256',await file.arrayBuffer())
 return Array.from(new Uint8Array(raw),b=>b.toString(16).padStart(2,'0')).join('')
}

function compareReadings(rows){
 const vm=rows.filter(t=>t.detector==='VoiceMark'&&t.pred&&t.score!==null)
 if(vm.length<2)return ''
 const changed=Array.from({length:16},(_,i)=>i).filter(i=>vm.some(v=>v.pred[i]!==vm[0].pred[i]))
 const accepted=vm.filter(v=>v.score>=.01).length
 const verdict=changed.length?'候选从左数第 '+changed.map(i=>i+1).join('、')+' 位有差异':'读回的候选一致'
 const gate=accepted===0?'所有分数均低于 0.01，不作来源归属':accepted===vm.length?'所有分数均达到 0.01':accepted+' 次达到 0.01，过线结果也有差异'
 return `<p id="traceRepeat">相同文件在 ${vm.length} 次 VoiceMark 检测中，${verdict}。${gate}。</p>`
}

function render(data,table){
 const {sha256,found,observations,links,extra,samples,verified_bytes:n}=data
 const selected=observations.map(v=>`<tr><td>${openRow(v.row)}</td>
  <td>${esc(v.id)}<small>${esc(v.corpus)} · ${esc(v.kind)}</small></td>
  <td>${esc(v.detector||'未检测')}<small>${esc([v.method,v.engine||v.chain].filter(s=>s!==v.detector).join(' · '))}</small></td>
  <td class="mono">${bits(v.truth)}</td><td class="mono">${v.status==='no_payload'?'未返回':v.status==='signal_only'?'未检测':bits(v.pred)}</td>
  <td class="mono">${score(v.score)}</td></tr>`)
 const detail=(title,cols,html)=>html.length?`<details class="trace-details"><summary>${title} · ${html.length}</summary>${table(cols,html)}</details>`:''
 const prompts=links.map(v=>`<tr><td>${openRow(v.row,v.field)}</td><td>${esc(v.id)}</td><td>${roles[v.field]}</td></tr>`)
 const extras=extra.map(v=>`<tr><td>${labels[v.table]}<small>${esc(v.table)}</small></td><td>${esc(v.id)}</td><td>${esc(v.condition)}</td></tr>`)
 return `<div class="spread trace-summary">
    <h3>${found?'主表 '+selected.length+' 条　关联 '+links.length+' 处　复验 '+extra.length+' 处':'清单中未查到这个文件'}</h3>
    <button class="link" id="saveTrace">导出核对记录 ${icon('download')}</button>
  </div>
  <p class="small hash mono">SHA-256　${sha256}</p>
  ${n?`<div class="trace-audio"><audio controls class="proof-audio" preload="metadata" aria-label="核对过摘要的归档 WAV" src="${localWave(sha256)}"></audio>
      <span class="small">已重新核对归档 WAV · ${bytes(n)}</span>
      <a class="link" download="vm-${sha256.slice(0,12)}.wav" href="${localWave(sha256)}">下载归档 WAV ${icon('download')}</a></div>`:
      found?'<p class="warnbox">索引有匹配项，本机没有可核对的归档 WAV。语料输入文件可能是 FLAC 等其他格式。</p>':
      '<p class="warnbox">这里只比较文件字节。重新编码、修改文件头都可能改变摘要。未命中不能证明文件来源或判断实验真假。</p>'}
  ${samples.length?`<p class="small">演示样例　${samples.map(esc).join('、')}</p>`:''}
  ${compareReadings(observations)}
  ${selected.length?table(['主表行号','录音与条件','检测器','写入编号','读回候选','存在分数'],selected):''}
  ${selected.length>1?'<p class="small">点行号可核对原记录。运行条件和数值误差都可能影响读数，多次使用同一份音频不会增加独立样本量。</p>':''}
  ${readback(data.readback,table)}
  ${detail('关联记录中这个文件的用途',['主表行号','录音','用途'],prompts)}
  ${detail('在追加复验中查到的位置',['表格','录音','复验条件'],extras)}
  ${links.length||extra.length?'<p class="small">关联与复验单列。提示音会被拿去合成另一段声音，不能把新句的检测结果算到提示音上。不同方法的分数不宜直接比较。</p>':''}`
}

export function activateTrace(root,stats,table,show){
 if(!root)return
 const get=q=>root.querySelector(q)
 const input=get('#traceQuery'),file=get('#traceFile'),output=get('#traceResult'),status=get('#traceStatus')
 let serial=0
 const stop=()=>output.querySelector('audio')?.pause()
 async function findRow(number){
  const res=await getJSON('/api/rows?start='+(number-1)+'&limit=1')
  if(res.rows[0]?.row!==number)throw Error('未找到所选主表行号。')
  return res.rows[0]
 }
 async function run(picked=null){
  stop()
  const token=++serial
  status.textContent=picked?'正在计算所选文件的摘要…':'正在核对记录…'
  output.replaceChildren()
  try{
   let k='',about=''
   if(picked){
    // The workbench files are short clips. Avoid loading large resource packs into the browser.
    if(picked.size>64*1024*1024)throw Error('文件超过 64 MiB，请粘贴它的 SHA-256。')
    input.value=''
    k=await fingerprint(picked)
    about=picked.name+' · '+bytes(picked.size)
    if(token!==serial)return
    input.value=k
   }else{
    const text=input.value.trim()
    if(digest.test(text))k=text.toLowerCase()
    else{
     if(!/^#?[0-9]{1,9}$/.test(text))throw Error('请输入主表行号或完整的 64 位 SHA-256。')
     const number=Number(text.replace(/^#/,''))
     if(number<1||number>stats.rows)throw Error('请输入 1 至 '+nfmt(stats.rows)+' 之间的主表行号。')
     const r=await findRow(number)
     if(token!==serial)return
     about='主表 #'+r.row+' · '+r.id
     k=r.sha256
    }
   }
   if(!digest.test(k))throw Error('无效摘要。')
   const data=await getJSON('/api/trace?sha256='+k)
   if(token!==serial||!root.isConnected)return
   if(data.sha256!==k||picked&&data.verified_bytes!==null&&data.verified_bytes!==picked.size)throw Error('文件核对结果不一致。')
   status.textContent=about
   output.innerHTML=render(data,table)
   get('#saveTrace').onclick=()=>save(new Blob([JSON.stringify(data,null,2)],{type:'application/json'}),'trace-'+k.slice(0,12)+'.json')
   for(const button of output.querySelectorAll('[data-trace-row]'))button.onclick=async()=>{
    try{
     const row=await findRow(Number(button.dataset.traceRow))
     if(!button.isConnected||token!==serial||!root.open)return
     if(row[button.dataset.field]!==k)throw Error('原记录与当前文件摘要不同。')
     stop()
     show(row)
    }catch(e){toast(e.message)}
   }
  }catch(e){if(token===serial)status.textContent=e.message}
 }
 get('#traceGo').onclick=()=>run()
 get('#traceChoose').onclick=()=>file.click()
 input.onkeydown=e=>{if(e.key==='Enter'){e.preventDefault();run()}}
 input.oninput=()=>{serial++;stop();status.textContent='';output.replaceChildren()}
 file.onchange=()=>{if(file.files.length)run(file.files[0]);file.value=''}
 const sample=get('#traceExample')
 if(sample)sample.onclick=()=>{input.value='#'+sample.dataset.exampleRow;run()}
 root.ontoggle=()=>{if(!root.open)stop()}
 root.ondragover=e=>{e.preventDefault();root.classList.add('trace-over')}
 root.ondragleave=()=>root.classList.remove('trace-over')
 root.ondrop=e=>{
  e.preventDefault();root.classList.remove('trace-over');root.open=true
  if(e.dataTransfer.files.length===1)run(e.dataTransfer.files[0])
  else {serial++;stop();output.replaceChildren();status.textContent='请一次选择一个文件。'}
 }
}
