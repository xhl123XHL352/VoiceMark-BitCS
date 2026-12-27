import {$,bits,esc,getJSON,link,modal,nfmt,pct,save,score} from './ui.js'

import {liveReview} from './support.js'
let library,custom
const format=rows=>rows.map(r=>r.name+'  '+r.bits).join('\n')
function unpack(text){
 const rows=text.split(/\r?\n/).map(s=>s.trim()).filter(Boolean)
 return rows.map((line,i)=>{
  const m=line.match(/^(.+?)\s+([01]{16})$/u)
  if(!m)throw Error('第 '+(i+1)+' 行需为名称、空格和 16 位二进制编号。')
  return {name:m[1],bits:m[2]}
 })
}
function render(response,titles,selected){
 const s=response.settings
 const reasons={low:'分数过低',far:'距离过远',tie:'最近者并列',accepted:'通过'}
 return `<div class="registry-readout">
  <div class="result-grid">
   <div><span>登记标签</span><strong>${s.n}</strong><small>${s.minimum==null?'单一标签':'最近一对相差 '+s.minimum+' 位'}</small></div>
   <div><span>允许位错</span><strong>${s.radius} 位</strong><small>存在门槛 ${s.threshold}</small></div>
   <div><span>可接收编号</span><strong>${pct(s.strings,s.denominator,2)}</strong><small>${nfmt(s.strings)} / ${nfmt(s.denominator)}</small></div>
  </div>
  <div class="table-wrap"><table><thead><tr><th>音轨</th><th>存在分数</th><th>数差规则</th><th>按库选择半径</th><th>完全匹配</th><th>最近位差</th><th>按库判断依据</th><th>追加复核建议</th></tr></thead>
  <tbody>${response.results.map((v,i)=>`<tr class="${i===selected?'selected':''}"><td>${esc(titles[i])}</td>
   <td>${score(v.score)}</td><td>${esc(v.labels.demo||'拒绝')}</td>
   <td>${esc(v.labels.adaptive||'拒绝')}</td><td>${esc(v.labels.bit0||'拒绝')}</td><td>${v.bit_distance} 位</td><td>${reasons[v.reason]}</td><td>${v.review?(v.review.retained?'保留':'拒绝'):'已拒绝'}</td></tr>`).join('')}</tbody></table></div>
  <p class="small reg-summary">当前音轨读出 <b class="mono">${bits(response.results[selected].pred)}</b>。先限定每个标签的接收范围互不重叠，再选使总覆盖不超过 3% 的最大半径。覆盖比例按所有可能的 16 位串计算，实际录音的误认率还会受到模型输出分布影响。要求分数过线且位串完全相同时，任何一位读错都会失去原标签。</p>
  ${liveReview(response.results[selected].review)}
 </div>`
}

export async function registryView(res,index,display,defaults){
 const readings=res.tracks.map(t=>({pred:t.prediction,score:t.score}))
 const weights=res.tracks.map(t=>t.symbols.map(s=>s.values))
 const titles=res.tracks.map(t=>display[t.kind]||t.kind)
 const proof=res.tracks.map(t=>t.sha256)
 const base=Object.entries(defaults).map(([name,bits])=>({name,bits}))
 modal('换一个登记库核对',`<div class="prose">
  <p>沿用本次请求的音频读数，更换候选标签。当前结果卡和已保存实验保持原样。只有本机接收这次计算。</p>
  <div class="row reg-options">
   <label for="registryMode">候选来源</label>
   <select class="input" id="registryMode"><option value="wide">100 个标签</option><option value="default">默认 10 个标签</option><option value="custom">自定义登记库</option></select>
  </div>
  <div id="registryForm" hidden>
   <label for="registryItems">每行填写名称、空格和 16 位编号。可直接修改下方清单。</label>
   <textarea class="input mono" rows="6" id="registryItems" maxlength="12000" spellcheck="false"></textarea>
   <button id="applyRegistry" class="outline">按此清单重算</button>
  </div>
  <p class="warnbox" role="alert" id="registryError" hidden></p>
  <div id="registryOutput" aria-live="polite">正在读取登记标签…</div>
  <div class="row" id="regActions" hidden>
    <button class="outline" id="registryExport">导出核对记录</button>
    <button class="link" id="registryCopy">将当前清单载入编辑框</button>
  </div>
  <p class="small reg-summary">支持 1 至 100 项，名称与位串不能重复。自定义内容只在本页保留，刷新后清空。标签是编号的解释，不能证明谁在说话。</p></div>`)
 const input=$('#registryItems'),sel=$('#registryMode'),notice=$('#registryError'),output=$('#registryOutput'),actions=$('#regActions')
 let token=0,cache
 const showError=e=>{output.textContent='';actions.hidden=true;notice.hidden=false;notice.textContent=e.message}
 const execute=async()=>{
  const id=++token
  notice.hidden=true;actions.hidden=true
  output.textContent='正在核对…'
  try{
   if(sel.value==='wide')library=library||await getJSON('/api/registry')
   if(id!==token||!output.isConnected)return
   const labels=sel.value==='custom'?unpack(input.value):sel.value==='default'?base:library.labels
   const info=await getJSON('/api/registry',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({labels,readings,weights})})
   if(id!==token||!output.isConnected)return
   if(sel.value==='custom')custom=input.value
   cache={source_request:res.id,track_sha256:proof,labels,weights,...info}
   output.innerHTML=render(info,titles,index)
   actions.hidden=false
  }catch(e){if(id===token)showError(e)}
 }
 const edit=value=>{sel.value='custom';$('#registryForm').hidden=false;input.value=value}
 sel.onchange=()=>{
  if(sel.value==='custom'){
   edit(custom||format(base))
  }else $('#registryForm').hidden=true
  execute()
 }
 input.oninput=()=>{token++;notice.hidden=true;actions.hidden=true;output.textContent='清单已修改，请重算。'}
 $('#applyRegistry').onclick=execute
 $('#registryExport').onclick=()=>save(new Blob([JSON.stringify(cache,null,2)],{type:'application/json'}),'VoiceMark-registry-'+res.id+'.json')
 $('#registryCopy').onclick=()=>{edit(format(cache.labels));input.focus()}
 await execute()
}
