import {bits,esc,pct,nfmt,score,save,getJSON,localWave,toast} from './ui.js'
import {align,alignment,symbols} from './alignment.js'

const exampleNames={fewer:'主转写编辑减少最多',more:'主转写编辑增加最多',lost:'水印由通过变失败',gained:'水印由失败变通过',duration:'两路截取时长差最大',vctk:'VCTK 长句',unchanged:'保留全文的对照',longest:'复验水印新句最长'}
const names={all:'合并',libri:'LibriSpeech',vctk:'VCTK',clean:'原音提示',marked:'水印提示'}
const signed=(x,m=100)=>(x>0?'+':'')+(x*m).toFixed(m===1?4:2)
const change=(v,k,f=x=>x)=>f(v['base_'+k])+' → '+f(v['aligned_'+k])
const msg=s=>`<p class="small">${s}</p>`
function band(v){
 const scale=v.metric==='cosine'?1:100
 return `${signed(v.delta,scale)}　[${signed(v.low,scale)}, ${signed(v.high,scale)}]`
}
function pairedChart(d,v){
 const panel=(metric,title,den,note)=>{
   const ci=d.bands.find(t=>t.kind==='marked'&&t.metric===metric)
   const draw=(key,label)=>{
     const n=v[key+'_'+metric]
     return `<div class="bar-line"><span>${label}</span>
       <i aria-hidden="true"><b style="width:${Math.min(100,100*n/den)}%"></b></i>
       <strong>${pct(n,den,2)}</strong></div>`
   }
   return `<section><h4>${title}</h4>${draw('base','全文')}${draw('aligned','前缀')}
     <p>${nfmt(v['base_'+metric])} → ${nfmt(v['aligned_'+metric])} / ${nfmt(den)} ${note}</p>
     <p class="small">相差 ${signed(ci.delta)} 个百分点，95% 区间 [${signed(ci.low)}, ${signed(ci.high)}]</p></section>`
 }
 const gate=d.bands.find(t=>t.kind==='marked'&&t.metric==='recovered')
 return `<h4>水印提示 · ${v.speakers} 名说话人，${v.n} 组对照</h4><div class="reference-change">
    ${panel('edits','主转写词错率',v.units,'个目标词')}
    ${panel('recovered','水印整串正确且过线',v.n,'条录音')}
   </div>
   ${gate.low<=0&&gate.high>=0?msg('水印恢复率的配对差值区间包含 0。不能单凭这批录音认定水印恢复有稳定提升。'):''}`
}

function countRows(d,table){
 const rows=d.groups.map(v=>{
  const wm=v.kind==='marked'
  return `<tr><td>${names[v.corpus]} · ${names[v.kind]}</td><td>${v.speakers} / ${v.n}</td>
    <td>${v.shortened}</td><td>${nfmt(v.units)}</td><td>${change(v,'edits',x=>pct(x,v.units,2))}</td>
    <td>${change(v,'alt_edits',x=>pct(x,v.units,2))}</td><td>${change(v,'no_edits')}</td>
    <td>${change(v,'speaker_hit')}</td><td>${change(v,'cosine',x=>x.toFixed(4))}</td>
    <td>${wm?change(v,'correct',x=>pct(x,16*v.n,2)):'—'}</td>
    <td>${wm?change(v,'recovered'):'—'}</td><td>${change(v,'above')}</td></tr>`
 })
 const merged=d.groups.find(v=>v.corpus==='all'&&v.kind==='marked')
 const clipped=d.overview.find(v=>v.corpus==='libri'&&v.kind==='marked'&&v.pair_clipped)
 const other=d.overview.find(v=>v.corpus==='libri'&&v.kind==='marked'&&!v.pair_clipped)
 const measures={edits:'主转写词错率',alt_edits:'对照词错率',cosine:'音色余弦均值',speaker_hit:'同人检索命中',above:'存在分数过线',exact:'整串正确',recovered:'整串正确且过线'}
 const arm=kind=>d.bands.filter(v=>v.kind===kind)
 const old=arm('clean')
 const sum=k=>d.groups.filter(t=>t.corpus==='all').reduce((n,v)=>n+v[k],0)
 return `${clipped&&other?`<p>在 LibriSpeech 的水印提示中，F5 截短过参考音频的 ${clipped.n} 组，主转写词错率为 <b>${pct(clipped.edits,clipped.units,2)}</b>。其余 ${nfmt(other.n)} 组为 <b>${pct(other.edits,other.units,2)}</b>。录音长度和内容不同，不能把两组的差别直接归因于裁剪。</p>`:''}
  <h3>同一段提示音，改变所配参考文字的长度</h3>
  <p>从主清单取出发生自动裁剪的全部 ${d.pairs} 组，原音和水印两路各重做一次。先按原实验的文件摘要还原 F5 实际听到的片段。仅转写这段提示，再从参考原文中选出与转写编辑距离最小的开头部分。并列取较长者，转写为空则保留全文。</p>
  ${msg('箭头左为原实验的全文，右为按提示音估计的前缀。两次使用相同提示音、目标新句、随机种子和合成步数。参考文字会影响模型条件与估算语速，合成时长也可能变化。')}
  ${pairedChart(d,merged)}
  ${table(['语料与提示','人 / 条','参考文字缩短','目标词','base.en 词错率','base 词错率','主转写零错','同人检索命中','音色余弦均值','逐位正确率','整串正确且过线','分数过线'],rows)}
  ${msg('合并行已包含各语料。水印组有 '+merged.fewer+' 条词错数下降、'+merged.more+' 条增加。整串正确且过线的结果中，新增 '+merged.gained+' 条，失去 '+merged.lost+' 条。原音组没有写入真值，分数过线不能直接代表归属。')}
  <details class="reference-times">
    <summary>新句的时长与波形峰值也改变了吗？</summary>
    ${table(['提示','平均时长 / 秒','最长 / 秒','超过 30 秒','出现满幅点','时长增加 / 减少','生成段数改变'],
       d.groups.filter(v=>v.corpus==='all').map(v=>`<tr><td>${names[v.kind]}</td>
       <td>${change(v,'duration',n=>n.toFixed(3))}</td><td>${change(v,'max',n=>n.toFixed(3))}</td><td>${change(v,'long')}</td>
       <td>${change(v,'peak_files')}</td><td>${v.longer} / ${v.shorter}</td><td>${v.changed_batches}</td></tr>`))}
    ${msg('满幅统计按保存到 PCM16 前的浮点采样计算，至少一个采样点绝对值达到 1 就计入一条。长句的批量检测和转写读取整份音频，保留超过工作台 30 秒上传上限的 '+sum('aligned_long')+' 条复验音频。')}
  </details>
  <details class="reference-repeat">
    <summary>两次输出完全相同的 WAV 有多少？</summary>
    <p>按两次输出的 SHA-256 逐份核对，保留参考全文的 ${sum('unchanged')} 份中有 ${sum('same_unchanged')} 份音频完全相同。缩短参考文字的 ${sum('shortened')} 份中有 ${sum('same_changed')} 份完全相同。</p>
    ${msg('只看上述 '+sum('equal_audio')+' 份相同音频，候选编号或过线判断有 '+sum('different_read_on_same')+' 份发生变化，两套转写中任一文本有变化的共 '+sum('different_asr_on_same')+' 份。计数按同一输入的两次运行核对，不把不同录音之间相同的编号视作同一音频。')}
  </details>
  <details class="reference-bands">
    <summary>核对合并组的差值和 95% 区间</summary>
    ${table(['指标','原音提示','水印提示'],arm('marked').map(v=>{
      const a=old.find(q=>q.metric===v.metric)
      return `<tr><td>${measures[v.metric]}</td><td>${a?band(a):'—'}</td><td>${band(v)}</td></tr>`
    }))}
    ${msg('前缀减去全文。除余弦均值外，差值单位为百分点。按说话人配对重抽 '+nfmt(d.bands[0].replicates)+' 次。词错率用所有编辑数除以参考词总数。区间只反映此批提示，参考转写可能估错边界。')}
  </details>
  ${msg('这是看到错误后追加的复验，未替换主表或扩大主实验分母。两种识别器只接收新句的录音与语种。'+d.different_lengths+' 组的原音和水印提示被保留的时长不同，因此只在同一路内作前后对照。')}`
}

export function referenceBoard(d,table){
 if(!d)return ''
 const picks=Object.entries(d.examples)
 return `<details class="audit-details" id="referenceBoard">
   <summary>长提示被裁短后，参考文字还匹配吗？<span class="small">${d.pairs} 组配对复验 · ${d.observations} 份新合成</span></summary>
   ${countRows(d,table)}
   <div class="row presets">${picks.map(([k,id])=>`<button class="link" data-reference="${esc(id)}">${exampleNames[k]}</button>`).join('')}</div>
   <div class="reference-controls">
    <label>提示录音<select id="referenceId" class="input">${d.ids.map((id,i)=>`<option value="${esc(id)}">${i+1}　${esc(id)}</option>`).join('')}</select></label>
    <label>条件<select id="referenceKind" class="input"><option value="marked">水印提示</option><option value="clean">原音提示</option></select></label>
    <button class="link" id="saveReference" disabled>导出两路对照</button>
   </div>
   <div id="referenceDetails"></div>
 </details>`
}

// Recalculate the word edits for a selected replay in the browser.
export function checkRecord(v){
 const ok=val=>{if(!val)throw Error('配对记录复算不符 #'+v.row)}
 const w=text=>symbols(text,false)
 const words=w(v.original_ref),heard=w(v.prompt_asr)
 ok(words.length===v.original_words&&words.length>0&&v.heard_words===heard.length&&w(v.target).length===v.units)
 ok((v.kind==='clean'&&v.truth===null)||(v.kind==='marked'&&/^[01]{16}$/.test(v.truth)))
 // Each column represents a reference prefix. Resolve equal minima toward longer prefixes.
 let costs=Array.from({length:words.length+1},(_,i)=>i)
 for(const [i,y] of heard.entries()){
  const next=[i+1]
  for(const [j,x] of words.entries())next.push(Math.min(next[j]+1,costs[j+1]+1,costs[j]+Number(x!==y)))
  costs=next
 }
 let keep=words.length
 if(v.cropped&&heard.length)for(let i=keep-1;i>0;i--)if(costs[i]<costs[keep])keep=i
 ok(keep===v.kept_words&&costs[keep]===v.prefix_cost&&costs.at(-1)===v.full_cost)
 const boundaries=Array.from(v.original_ref.matchAll(/[A-Za-z0-9]+(?:['’]+[A-Za-z0-9]+)*/g))
 ok(boundaries.length===words.length)
 const end=boundaries[keep-1]
 ok(v.ref_text===(keep===words.length?v.original_ref:v.original_ref.slice(0,end.index+end[0].length)+'.'))
 for(const k of ['base','aligned']){
   const pred=v[k+'_pred']
   ok(align(v.target,v[k+'_asr']).edits===v[k+'_edits']&&align(v.target,v[k+'_alt']).edits===v[k+'_alt_edits'])
   ok((v[k+'_peak']>=1)===(v[k+'_fullscale']>0)&&v[k+'_fullscale']>=0&&v[k+'_batches']>=1)
   ok(v[k+'_flags'].includes('long')===(v[k+'_duration']>30))
   ok(v[k+'_score']>=0&&v[k+'_score']<=1&&Math.abs(v[k+'_cosine'])<=1.00001&&typeof v[k+'_speaker_hit']==='boolean')
   ok(v[k+'_above']===(v[k+'_score']>=.01)&&/^[01]{16}$/.test(pred))
   if(v.truth){
    ok(pred.split('').filter((c,i)=>c===v.truth[i]).length===v[k+'_correct'])
    ok(v[k+'_exact']===(pred===v.truth))
    ok(v[k+'_recovered']===(v[k+'_above']&&pred===v.truth))
   }else ok(['correct','exact','recovered'].every(field=>v[k+'_'+field]===null))
 }
 for(const k of ['prompt','prepared','base','aligned'])ok(/^[0-9a-f]{64}$/.test(v[k+'_sha256'])&&v[k+'_duration']>0)
 return true
}

function detail(v,hasWave){
 const clip=(k,name)=>{
  const h=v[k+'_sha256']
  const player=hasWave(h)?
    `<audio class="proof-audio" controls preload="metadata" aria-label="${name}" src="${localWave(h)}"></audio>
     <a class="link" download="${esc(v.id)}-${v.kind}-${k}.wav" href="${localWave(h)}">下载 WAV</a>`:
    '<p class="warnbox clip-absent">该音频需要还原 05 包。可先选上方示例试听。</p>'
  return `<div class="spread"><h3>${name}</h3><span class="mono">${v[k+'_duration'].toFixed(3)} s</span></div>
    ${player}<p class="small hash">SHA-256　${h}</p>`
 }
 const transcript=(prefix,edits)=>`<div class="reference-asr"><p>${esc(v[prefix]||'（空转写）')}</p>
    ${msg(v[edits]+' 次编辑 / '+v.units+' 词　'+pct(v[edits],v.units,2))}
    ${alignment(v.target,v[prefix],v[edits],v.units)}</div>`
 const output=(key,label)=>`<section>
    ${clip(key,label)}
    <div class="ref-payload"><b class="mono">${bits(v[key+'_pred'])}</b>
    <span>分数 ${score(v[key+'_score'])} · ${v[key+'_above']?'过线':'未过线'}</span></div>
    ${v.truth?msg('正确 '+v[key+'_correct']+' / 16 位'+(v[key+'_recovered']?'，整串正确且过线':'，未通过整串与分数核对')):msg('原音提示未写入编号')}
    ${msg('分 '+v[key+'_batches']+' 段生成，浮点峰值 '+v[key+'_peak'].toFixed(4)+'，满幅采样点 '+nfmt(v[key+'_fullscale'])+' 个。')}
    ${v[key+'_duration']>30?msg('超过工作台上传时长上限，批量测量使用完整音频。'):''}
    <h4>主转写 · base.en</h4>${transcript(key+'_asr',key+'_edits')}
    <h4>对照转写 · base</h4>${transcript(key+'_alt',key+'_alt_edits')}
    ${msg('音色余弦 '+v[key+'_cosine'].toFixed(4)+'，同人检索'+(v[key+'_speaker_hit']?'命中':'未命中')+'。')}
   </section>`
 return `<div class="spread"><h3>${esc(v.id)} · ${names[v.kind]}</h3>
   <button class="link" id="seeReferenceBase">打开主实验 #${v.row}</button></div>
   <div class="reference-grid">
    <section>${clip('prompt','完整提示音')}<h4>原实验的参考全文 · ${v.original_words} 词</h4><p>${esc(v.original_ref)}</p></section>
    <section>${clip('prepared','两次实际使用的片段')}<h4>复验保留的前缀 · ${v.kept_words} 词</h4>
     <p>${esc(v.ref_text)}</p>
     ${msg('仅识别该片段得到的转写 · '+esc(v.prompt_asr||'空转写'))}
     ${msg('对照全文有 '+v.full_cost+' 次编辑，对照保留部分有 '+v.prefix_cost+' 次编辑。')}</section>
   </div>
   <div class="ref-target"><h4>相同目标句</h4><p>${esc(v.target)}</p>
    ${msg('目标编号 '+esc(v.target_id)+'　种子 '+v.seed+(v.truth?'　水印 '+bits(v.truth):''))}
    ${msg((v.original_ref===v.ref_text?'复验保留了全文':'复验缩短了参考文字')+'。'+(v.base_sha256===v.aligned_sha256?'两次生成的 WAV 摘要相同。':'两次生成的 WAV 摘要不同。'))}</div>
   <div class="reference-grid">${output('base','全文条件生成')+output('aligned','前缀条件生成')}</div>`
}

export function activateReference(host,d,hasWave,proof){
 if(!host)return
 const section=host.querySelector('#referenceDetails')
 const select=host.querySelector('#referenceId'),kind=host.querySelector('#referenceKind'),download=host.querySelector('#saveReference')
 let pair=null,serial=0
 const stop=except=>{for(const player of host.querySelectorAll('audio'))if(player!==except)player.pause()}
 host.addEventListener('play',e=>stop(e.target),true)
 function paint(){
  if(!pair||pair.id!==select.value)return
  stop()
  const current=pair.pair.find(v=>v.kind===kind.value)
  section.innerHTML=detail(current,hasWave)
  section.dataset.row=String(current.row)
  download.disabled=false
  section.querySelector('#seeReferenceBase').onclick=async()=>{
   const ticket=serial
   try{
    const result=await getJSON('/api/rows?start='+(current.row-1)+'&limit=1')
    const item=result.rows[0]
    if(!item||item.sha256!==current.base_sha256||item.prompt!==current.prompt_sha256)throw Error('主实验音轨摘要不一致')
    if(!host.isConnected||ticket!==serial||kind.value!==current.kind||!host.open)return
    stop()
    proof(item)
   }catch(e){toast(e.message)}
  }
 }
 async function load(){
  const id=select.value,token=++serial
  stop()
  pair=null;download.disabled=true;section.removeAttribute('data-row')
  section.textContent='正在检查配对音频与文字…'
  try{
    const result=await getJSON('/api/reference?id='+encodeURIComponent(id))
    if(token!==serial||!host.isConnected)return
    const [a,b]=result.pair
    if(result.id!==id||result.pair.length!==2||a.kind!=='clean'||b.kind!=='marked'||a.id!==id||b.id!==id||
       a.seed!==b.seed||a.target!==b.target||a.original_ref!==b.original_ref)throw Error('配对来源或目标句不一致')
    checkRecord(a);checkRecord(b)
    pair=result;paint()
  }catch(e){if(token===serial)section.textContent=e.message}
 }
 host.ontoggle=()=>{if(!host.open)stop();else if(!pair)load()}
 select.onchange=load;kind.onchange=paint
 download.onclick=()=>{if(pair)save(new Blob([JSON.stringify(pair,null,2)],{type:'application/json'}),'reference-'+pair.id+'.json')}
 for(const b of host.querySelectorAll('[data-reference]'))b.onclick=()=>{
    select.value=b.dataset.reference;kind.value='marked';load()
 }
 select.value=Object.values(d.examples)[0]||d.ids[0]
 if(host.open)load()
}
