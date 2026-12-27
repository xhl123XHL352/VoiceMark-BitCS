import {$,all,esc,icon,bits,score,pct,nfmt,diff,badge,bitrow,modal,toast,getJSON,save,localWave,link,bindFns} from './ui.js'
import {alignment} from './alignment.js'
import {assignmentPanel,activateAssignments} from './assignment-view.js'
import {mandarinBoard,activateMandarin} from './mandarin.js'
import {referenceBoard,activateReference} from './reference.js'
import {tracePanel,activateTrace} from './trace.js'
import {classificationPanel} from './support.js'
import {sizePanel} from './size.js'
import * as archived from './archive.js'
import {related} from './related.js'
import {recountPanel} from './recount.js'
import {showRepeats} from './repeats.js'
import {factorBoard,activateFactor} from './factor.js'
import {decodeAudio,preview} from './audio.js'
export function research(options){
 const state={};let config,examples
 async function show(key){
  const host=document.getElementById(key)
  if(host.dataset.loaded&&!(key==='records'&&state.openScale))return
   if(key==='records')state.openScale=false
  try{
   if(!config)config=await getJSON('/api/stats')
   if(!config.direct){
    host.innerHTML='<div class="heading"><h1>实验数据未载入</h1></div><div class="panel prose">当前可以在工作台执行实时推理。完整实验视图需使用本地实测数据包。</div>'
    return
   }
   if(key==='clone'){examples=examples||await getJSON('/api/cases');cloneView(host)}
   if(key==='attribution')attribution(host)
   if(key==='records')await records(host)
   host.dataset.loaded='1'
  }catch(e){host.textContent=e.message}
 }

 const heading=(title,lead,extra='')=>`<div class="heading lab-head"><div><h1>${esc(title)}</h1><p>${esc(lead)}</p></div>${extra}</div>`
 const opt=(arr,v)=>Object.entries(arr).map(([k,s])=>`<option value="${esc(k)}" ${k===v?'selected':''}>${esc(s)}</option>`).join('')
 const toggle=(arr,v,field)=>`<div class="seg light">${Object.entries(arr).map(([k,t])=>`<button class="${v===k?'active':''}" aria-pressed="${v===k}" data-${field}="${k}">${esc(t)}</button>`).join('')}</div>`
 const col=(t,value,foot,cls='')=>`<div class="metric ${cls}"><span>${esc(t)}</span><b>${value}</b><small>${esc(foot)}</small></div>`
 const metrics=(values)=>`<div class="metrics" style="--items:${values.length}">${values.join('')}</div>`
 const fraction=(r)=>r.total?`${r.correct} / ${r.total}`:'—'
 const den=(r)=>r.positives?`${r.exact} / ${r.positives}`:'—'
 const fm=n=>n==null?'—':Number(n).toFixed(3)
 const AM={Original:'原音提示',VoiceMark:'VoiceMark',SpeechTokenizer:'SpeechTokenizer',AudioSeal:'AudioSeal',EnCodec:'EnCodec',WavMark:'WavMark',Timbre:'Timbre'}
 const classes={direct:'直接检测',open:'来源归属',suite:'模型对照',mechanism:'分层干预',expanded:'F5 扩展验证',registry:'百标签登记实验'}
 const corpora={vctk100:'VCTK · 100 个标签',dev:'英文验证 · 合并','dev-clean':'英文验证 · dev-clean','dev-other':'英文验证 · dev-other',mandarin:'普通话 · FLEURS',open:'开发集复验 · test-other',libri:'LibriSpeech',vctk:'VCTK',libri32:'LibriSpeech 32',vctk12:'VCTK 12',edits8:'八人编辑',quality_libri32:'音质 · 英文',quality_vctk12:'音质 · VCTK',f5_8:'F5-TTS',mask8:'MaskGCT',cosy8:'CosyVoice',f5_controls:'F5 其他方法',cosy_controls:'Cosy 其他方法',mask_controls:'Mask 其他方法','sentences/cosy8':'改句式 · CosyVoice','sentences/f5_8':'改句式 · F5'}
 const levels={none:'不写入',semantic:'仅语义层',early1:'第 1 声学层',late1:'第 7 声学层',early3:'前 3 声学层',late3:'后 3 声学层',early5:'前 5 声学层',late5:'后 5 声学层',all:'全部 7 个声学层'}
 const types={...levels,marked:'带水印',clean:'无水印原音',unknown:'未登记编号',registered:'已登记编号',original:'原音',codec_reconstruction:'无水印重建',wm_identity:'写入水印',identity:'保持原样',resample:'重采样',boost:'音量 ×1.2',duck:'音量 ×0.8',low:'低通',high:'高通',band:'带通',white:'白噪声',mp3:'MP3',encodec:'EnCodec',sentence:'改句式'}
 const ranking=['demo','score50','no_ties','group3','nearest','bit0','bit1','bit2']
 const names={demo:'作者示例',score50:'分数 ≥ 0.5',no_ties:'拒绝数差并列',group3:'数差 ≤ 3',nearest:'逐位唯一最近',bit0:'逐位完全一致',bit1:'逐位差 ≤ 1',bit2:'逐位差 ≤ 2'}
 const cellRate=(r)=>r?.rate==null?'—':pct(r.rate,1,2)
 const bitstatus=(r)=>r.status==='signal_only'?badge('仅音频','pale'):r.status==='no_payload'?badge('未返回载荷','fail'):r.truth===null?badge('无写入值','pale'):
  r.errors===0&&r.method==='VoiceMark'&&r.score!=null&&r.score<.01?badge('整串正确 · 未过线','hot'):badge(r.errors===0?'整串正确':r.errors+' 位错',r.errors?'hot':'')
 const binding=pick=>pick?Object.entries(config.labels).find(z=>z[1]===pick)?.[0]||config.registry?.labels.find(v=>v.bits===pick)?.name||pick:'拒绝归属'
 const param=x=>new URLSearchParams(x).toString()
 const table=(head,rows,cls='')=>`<div class="table-wrap"><table class="${cls}"><thead><tr>${head.map(s=>`<th>${s}</th>`).join('')}</tr></thead><tbody>${rows.join('')}</tbody></table></div>`
 const msg=t=>`<p class="muted note">${t}</p>`
 const styleName=kind=>kind==='original'?'原句式':'改句式'
 const isExperiment=r=>r.bucket==='open'||r.bucket==='registry'||r.family==='f5trio'
 const how=r=>r.bucket==='expanded'?'F5 · '+({clean:'原音提示',marked:'水印提示',unknown:'未登记提示',registered:'已登记提示'}[r.kind]||r.kind):['open','registry'].includes(r.bucket)?types[r.kind]+(r.chain==='opus'?' · Opus':' · 原文件'):r.family==='clone'?r.engine+' · '+styleName(r.kind):types[r.kind]||r.kind
 function dataButton(r,text='查看记录'){
  return `<button class="link entry" data-row="${r.row}">${esc(text)}${icon('chevron')}</button>`
 }
 function englishCheck(r,pre=''){
  const second=r[pre+'alt_asr']
  if(second==null)return ''
  const target=r[pre+'target'],first=r[pre+'asr'],same=r[pre+'alt_same']
  const cnt=pre?r.upper_units:r.asr_units??r.words
  const errs=pre?r.upper_edits:r.asr_edits??r.edits
  const card=(name,s,e)=>`<section>
     <div class="spread"><b>${name}</b><strong>${pct(e,cnt,2)}</strong></div>
     <small>${nfmt(e)} 次编辑 / ${nfmt(cnt)} 个参考词</small>
     <p class="raw-transcript" lang="en">${esc(s||'（空转写）')}</p>
     ${alignment(target,s,e,cnt)}
    </section>`
  return `<div class="second-detail" data-round="${pre?'upper':'main'}">
    <div class="spread"><h3>同一段英文，对照两份转写</h3>
    ${badge(same?'规范化后相同':'规范化后不同',same?'pale':'hot')}</div>
    <p class="small">合成音频 ${r[pre+'alt_duration'].toFixed(3)} 秒。两套 Whisper 权重均按英语识别，未输入目标句。</p>
    <div class="asr-pair">${card('base.en · 主结果',first,errs)}${card('base · 对照',second,r[pre+'alt_edits'])}</div>
    ${msg('词错率由替换、删除和插入次数合计除以参考词数得到。插入较多时可以超过 100%。两份转写都可能有错，建议结合录音判断。')}
   </div>`
 }
 function qualityProof(r){
  if(!r.asr_metric)return ''
  const zh=r.asr_metric==='CER',word=zh?'字':'词'
  return `<div class="cut"></div><h3>语句与音色复核</h3>
   ${r.bucket==='expanded'?'':'<p>参考原文　'+esc(r.asr_ref)+'</p>'}
   ${englishCheck(r)||`<p>自动转写　${esc(r.asr||'（空转写）')}</p>
   ${msg((zh?'Whisper base':'Whisper base.en')+' 无提示识别。'+r.asr_edits+' 次编辑 / '+r.asr_units+' 个参考'+word+'，'+word+'错率 '+pct(r.asr_edits,r.asr_units,2)+'。'+(zh?'统一常用繁简字形后为 '+pct(r.asr_folded,r.asr_units,2)+'。':''))}
   ${alignment(r.asr_ref,r.asr,r.asr_edits,r.asr_units,zh)}`}
   ${r.camp_cosine!=null?msg('CAMPPlus 与配对原音的余弦相似度为 '+fm(r.camp_cosine)+'。'):''}
   ${r.camp_size?msg('排除本条原音，在该库 '+r.camp_size+' 名说话人中检索。最接近 '+esc(r.camp_nearest??'并列')+'，'+(r.camp_hit?'匹配正确':'未命中')+'。'):msg('数据未标说话人身份，不计算身份命中率。')}
   ${msg('这是一份自动检查。识别错误可能来自合成、语料或识别器。全部样本都保留在水印实验中。')}`
 }
 function hasWave(h){
  const inventory=options.health?.()?.local_waves
  return !Array.isArray(inventory)||inventory.includes(h)
 }
 function proofClip(h,name){
  return hasWave(h)?`<audio aria-label="${esc(name)}" controls class="proof-audio" preload="metadata" src="${localWave(h)}"></audio>`:
    `<div class="warnbox clip-absent">${esc(name)}未随当前安装包提供。仍可查看记录和文件摘要，试听或复检请还原 05 包。</div>`
 }
 function firstFormat(r){
  if(!r.upper_wave)return ''
  const inputs=bits(r.upper_pred)
  return `<details class="audit-details" id="originalFormat" ${['format','fewer','more','lost','upper_disagree'].includes(state.r?.show)?'open':''}>
   <summary>试听首轮全大写对照<span class="small">词错率 ${pct(r.upper_edits,r.upper_units,2)} → ${pct(r.asr_edits,r.asr_units,2)}</span></summary>
   ${msg('上方为第二轮新句。下方使用同一提示音、目标词及种子，两段文本保留语料中的全大写写法。')}
   <p>首轮参考　${esc(r.upper_ref_text)}</p><p>首轮目标　${esc(r.upper_target)}</p>
   ${proofClip(r.upper_wave,'全大写对照音频')}
   ${hasWave(r.upper_wave)?`<div class="row"><a class="link" download="${esc(r.id)}-uppercase-${r.kind}.wav" href="${localWave(r.upper_wave)}">下载全大写版本</a>${link('checkUpper','单独复检首轮音频','scan')}</div>`:''}
   ${englishCheck(r,'upper_')||`<p>自动转写　${esc(r.upper_asr||'（空转写）')}</p>
   ${alignment(r.upper_target,r.upper_asr,r.upper_edits,r.upper_units)}`}
   ${msg('首轮 '+r.upper_edits+' 次编辑 / '+r.upper_units+' 个参考词。同人检索'+(r.upper_speaker_hit?'命中':'未命中')+'，音色余弦相似度 '+fm(r.upper_cosine)+'。')}
   <div class="seq-caption">首轮读回　${inputs}　分数 ${score(r.upper_score)}</div>
   <div class="sequence">${bitrow(r.upper_pred,r.truth)}</div>
   ${msg('首轮示例规则给出「'+esc(binding(r.upper_old))+'」，改进规则给出「'+esc(binding(r.upper_new))+'」。')}
   <dl class="kv"><dt>首轮 WAV 摘要</dt><dd class="hash mono">${esc(r.upper_wave)}</dd><dt>合成 UTC</dt><dd>${esc(r.upper_time)}</dd></dl>
  </details>`
 }
 function proof(r,history=false,groupOpen=false){
  const check=r.truth&&r.pred?diff(r.truth,r.pred):null
  const detect=['VoiceMark','Original','SpeechTokenizer'].includes(r.method)&&r.status!=='signal_only'
  const tags=[classes[r.bucket],corpora[r.corpus]||r.corpus,r.engine,r.method==='Original'?'原音对照':r.method,how(r)]
  const verdict=isExperiment(r)?`<div class="split pair"><div><span>示例规则</span><strong>${esc(binding(r.old))}</strong><small>数差 ${r.group_distance}　并列 ${r.group_ties}</small></div><div><span>改进规则</span><strong>${esc(binding(r.new))}</strong><small>位差 ${r.bit_distance}　并列 ${r.bit_ties}</small></div></div>`:''
  const wc=r.bucket==='expanded'?`<div class="cut"></div><h3>提示与合成配对</h3>
    <p>提示 #${r.prompt_row}　读回 <b class="mono">${bits(r.prompt_pred)}</b>　分数 ${score(r.prompt_score)}</p>
    <p>${esc(r.ref_text)}</p>${proofClip(r.prompt,'提示音')}
    <div class="row">${link('seePrompt','查提示记录','book')}${hasWave(r.prompt)?`<a class="link" download="${esc(r.id)}-prompt.wav" href="${localWave(r.prompt)}">下载提示 WAV</a>`:''}</div>
    <h3>目标新句</h3><p>${esc(r.target)}</p>
    ${msg('F5-TTS 实际使用的提示音为 '+r.used_seconds.toFixed(2)+' 秒，'+(r.clipped_prompt?'触发了超长裁剪，':'')+'目标分 '+r.batches+' 段生成，输出 '+r.duration.toFixed(2)+' 秒。只检测新句。')}
    ${r.control_row?`<h3>同一目标句的无水印对照</h3>
    <p>和上方新句使用相同种子，提示换成未写入的原音。对照记录 #${r.control_row}。</p>
    ${proofClip(r.control_wave,'无水印提示的合成音')}
    <div class="row">${link('seeControl','查看对照新句的记录','book')}${hasWave(r.control_wave)?`<a class="link" download="${esc(r.id)}-control.wav" href="${localWave(r.control_wave)}">下载对照新句</a>`:''}</div>
    <p class="small">当前水印新句 · 编号过线且全对${r.recovered?' ✓':' ×'}　转写零编辑${r.asr_edits===0?' ✓':' ×'}　同人检索${r.camp_hit==null?' 未提供身份':r.camp_hit?' ✓':' ×'}</p>`:''}
    ${r.generated_samples?msg('保存为 PCM16 之前，浮点波形峰值 '+r.float_peak.toFixed(5)+'，其中绝对值达到或超过 1 的采样点为 '+nfmt(r.fullscale_samples)+' / '+nfmt(r.generated_samples)+'（'+pct(r.fullscale_samples,r.generated_samples,5)+'）。'):''}
    ${r.flags?msg('读回注意项 '+esc(r.flags)):''}`:r.family==='clone'?`<h3>目标新句</h3><p>${esc(r.target)}</p>${englishCheck(r)||(r.asr!=null?`<h3>Whisper base.en 转写</h3><p>${esc(r.asr||'（空转写）')}</p>`:'')}`:''
  const view=r.status==='signal_only'?msg('只进行了编码器重建，无检测读数。'):r.status==='no_payload'?msg('检测器没有返回编号。此条计入整串失败，逐位和来源指标留空。'):
    `<div class="seq-caption">读出位串${r.truth?'　对照 '+bits(r.truth):'　没有写入真值'}</div><div class="sequence">${bitrow(r.pred,r.truth)}</div>
    ${check?msg(check.length?'从左至右从 1 计数，错在第 '+check.join('、')+' 位。':'全部 '+r.truth.length+' 位读回一致。'):''}`
  modal('记录 #'+r.row+'　'+r.id,`<div class="prose">
   <p class="muted">${[...new Set(tags.filter(Boolean))].map(esc).join('　/　')}</p>
   <div class="spread">${bitstatus(r)}<b class="mono">${r.score!=null?'分数 '+score(r.score):''}</b></div>
   ${view}${verdict}
   ${r.method==='VoiceMark'&&r.errors===0&&r.score!=null&&r.score<.01?`<div class="warnbox low-score">
    16 位与写入值一致，但存在分数 ${r.score.toFixed(7)} 低于 0.01。这条记录计入整串正确，未计入「整串正确且过线」。</div>`:''}
   ${r.bucket==='registry'?msg('本条使用固定的 100 标签登记库。改进规则按库大小允许错 '+config.registry.settings.radius+' 位。工作台默认显示 10 标签，复检后可用「换库核对」选择 100 个标签查看。'):''}
   ${proofClip(r.sha256,'本条音频')}
   <div id="absent" class="warnbox" hidden>未能读取原始 WAV，请确认实测音频包已解压到 records。</div>
   <div class="row">
    ${detect&&hasWave(r.sha256)?link('detect','用当前模型复检','scan'):''}
    ${r.bucket==='open'&&hasWave(r.sha256)?link('rerun','从原音重做三路对照','branch'):''}
    ${hasWave(r.sha256)?`<a class="outline" download="${esc(r.id)}-${r.row}.wav" href="${localWave(r.sha256)}">${icon('download')}下载音频</a>`:''}${link('json','导出此条','book')}
   </div>
   ${options.health?.()?.archive&&['suite','direct'].includes(r.bucket)?`<details class="archive-path" id="historyCheck" ${history||state.r?.show==='archive'?'open':''}><summary>核对原表记录</summary><div>正在对照…</div></details>`:''}
   ${isExperiment(r)?`<details id="sameSource" class="audit-details" ${groupOpen?'open':''}>
    <summary>对照同一输入的所有录音</summary><div class="related-view">正在核对配对关系…</div></details>`:''}
   ${wc}${qualityProof(r)}${firstFormat(r)}
   <dl class="kv">${Object.entries({'说话人':r.speaker,'LibriSpeech 提示子集':r.libri_split,'目标文字子集':r.sentence_split,'记录时间 UTC':r.time,[r.bucket==='expanded'?'合成用时':'整句处理用时']:r.item_seconds!=null?r.item_seconds.toFixed(3)+' s':null,'SI-SNR':r.si_snr_db!=null?r.si_snr_db.toFixed(3)+' dB':null,'PESQ':r.pesq==null?null:fm(r.pesq),'STOI':r.stoi==null?null:fm(r.stoi),'百选一期望错误':r.far==null?null:pct(r.far),'单独读回用时':r.read_seconds==null?null:r.read_seconds.toFixed(3)+' s','克隆随机种子':r.seed,'音频文件':r.file,'WAV SHA-256':r.sha256,'输入摘要':r.source_sha256,'提示音摘要':r.prompt}).filter(([k,v])=>v!=null).map(([k,v])=>`<dt>${k}</dt><dd class="hash mono">${esc(v)}</dd>`).join('')}</dl>
   ${msg((r.bucket==='expanded'?'扩展记录的合成与读回分别计时。':'单句计时可能覆盖多个输出条件，不能按表格行逐次相加。')+'不同设备复检时，分数或末位可能略有变化。')}
  </div>`)
  if(isExperiment(r))related($('#sameSource'),r,Object.keys(r.bucket==='registry'?config.registry.groups:config.open[r.corpus]),v=>proof(v,false,true))
  archived.attach($('#historyCheck'),r)
  const warning=$('#absent')
  $('#modalContent').querySelectorAll('.proof-audio').forEach(audio=>{
   audio.onerror=()=>{if(warning)warning.hidden=false}
  })
  bindFns($('#modalContent'),{detect:()=>options.reloadAudio(r.sha256,r.id,r.truth).catch(e=>toast(e.message)),
   checkUpper:()=>options.reloadAudio(r.upper_wave,r.id+'-uppercase',r.truth).catch(e=>toast(e.message)),
   seeControl:async()=>{try{
    const res=await getJSON('/api/rows?start='+(r.control_row-1)+'&limit=1')
    const control=res.rows[0]
    if(!control||control.sha256!==r.control_wave||control.id!==r.id||control.target!==r.target||control.seed!==r.seed)throw Error('对照新句与原记录不符')
    proof(control)
   }catch(e){toast(e.message)}},
   seePrompt:async()=>{try{
    const res=await getJSON('/api/rows?start='+(r.prompt_row-1)+'&limit=1')
    const prev=res.rows[0]
    if(!prev||prev.sha256!==r.prompt)throw Error('提示摘要不符')
    proof(prev)
   }catch(e){toast(e.message)}},
   rerun:()=>options.rerun(r).catch(e=>toast(e.message)),
   json:()=>save(new Blob([JSON.stringify(r,null,2)],{type:'application/json'}),'VoiceMark-'+r.row+'.json')})
 }
 function bindRecords(host,list){
  const pool=new Map(list.filter(Boolean).map(r=>[r.row,r]))
  host.querySelectorAll('[data-row]').forEach(b=>b.onclick=()=>{const r=pool.get(+b.dataset.row);if(r)proof(r)})
 }
 function empty(host,title){
  host.innerHTML=heading(title,'需要完成对应实验')+'<div class="panel">缺少该组完整记录。请检查实验数据包。</div>'
 }
 async function tracks(host,arr){
  const audio=new Audio()
  const tiles=Array.from(host.querySelectorAll('.sound-tile'))
  let last=null,serial=0
  const clear=()=>{
   audio.pause()
   for(const b of tiles){b.classList.remove('playing');b.querySelector('.play').innerHTML=icon('play')}
  }
  audio.onended=clear
  audio.onerror=()=>{clear();toast('未找到此条原始音频。')}
  const onChange=()=>{clear();audio.removeAttribute('src')}
  if(state.stop)state.stop()
  const stopForModal=e=>{if(e.target instanceof HTMLAudioElement)clear()}
  window.addEventListener('hashchange',onChange)
  document.addEventListener('play',stopForModal,true)
  state.stop=()=>{onChange();window.removeEventListener('hashchange',onChange);document.removeEventListener('play',stopForModal,true)}
  for(const [i,b] of tiles.entries()){
   const v=arr[i]
   const rec=b.querySelector('.play'),can=b.querySelector('canvas')
   rec.onclick=async()=>{
    const was=last===i&&!audio.paused
    clear()
    if(was)return
    document.querySelectorAll('audio').forEach(a=>a.pause())
    audio.src=localWave(v.sha256);last=i
    const t=++serial
    try{
     await audio.play()
     if(t===serial){b.classList.add('playing');rec.innerHTML=icon('pause')}
    }catch{toast('无法播放，请检查本地实测音频包。')}
   }
   try{
    const res=await fetch(localWave(v.sha256))
    if(!res.ok)throw Error()
    const read=await decodeAudio(await res.blob())
    if(!b.isConnected)continue
    b.querySelector('.duration').textContent=read.seconds.toFixed(2)+' s'
    const draw=()=>{if(can.isConnected)preview(can,read)}
    draw()
    new ResizeObserver(draw).observe(can)
    can.onclick=()=>rec.click()
   }catch{b.querySelector('.duration').textContent='缺少音频';rec.disabled=true}
  }
 }
 function threadPanel(m){
  const report=config.thread_checks
  const rows=report?.cases?.[m.id]
  if(!rows?.length)return ''
  const stats=report.settings
  const name=t=>t==='demo'?'留存提示':t+' 线程'
  const flag=b=>b===m.truth?'全对':'错 '+diff(m.truth,b).join('、')
  const paired=(v,field)=>stats.find(r=>r.experiment===v.experiment&&r.reader===field)
  return `<article class="panel lab-space" id="threadReview">
    <div class="spread"><h2>同一句，改变线程设置</h2>${badge('追加复验','lilac')}</div>
    ${msg('保留上方主实验。以下各组逐一固定说话人、目标句和随机种子。改变写入或合成使用的 CPU 线程数，再在不改 WAV 的条件下用 4 与 5 线程各读一次。留存提示只取自原材料中的水印音，克隆和检测均重新执行。')}
    ${table(['提示来源','合成','提示与主组相同','合成与主组相同','4 线程读回','5 线程读回','本组整串正确（4 / 5 线程）','配对文件'],rows.map((v,i)=>{
      const a=paired(v,4),b=paired(v,5)
      const out=k=>`<span class="mono">${bits(v[k])}</span><br>${badge(flag(v[k]),m.truth===v[k]?'':'hot')}`
      return `<tr><td>${name(v.writer)}${i===0?' · 主组':''}</td><td>${v.synthesis} 线程</td>
      <td>${v.same_prompt_as_main?'是':'否'}</td><td>${v.same_wave_as_main?'是':'否'}</td>
      <td>${out('pred4')}</td><td>${out('pred5')}</td>
      <td>${a.exact}/${a.n}　·　${b.exact}/${b.n}</td>
      <td><button class="link" data-thread="${i}">试听与复检${icon('chevron')}</button></td></tr>`
    }))}
    ${msg('文件是否相同按 SHA-256 判断。表中的整串正确按每组 8 条带水印样本独立统计。含无水印对照共 '+report.files+' 份合成记录，其中沿用主实验 '+(report.files-report.added_syntheses)+' 份。固定同一文件时两次读取位串一致 '+report.same_read+' 份，过线状态一致 '+report.same_gate+' 份。')}
   </article>`
 }
 function threadDetail(r){
  const key=r.writer==='demo'?'留存提示':r.writer+' 线程写入'
  const audio=(h,title)=>`<h3>${title}</h3><audio class="proof-audio" preload="metadata" controls src="${localWave(h)}"></audio>
    <div class="row"><a class="link" href="${localWave(h)}" download="${r.id}-${r.experiment}-${h.slice(0,8)}.wav">下载 WAV</a></div>
    <p class="hash mono small">${h}</p>`
  modal('MaskGCT 复验　'+r.id,`<div class="prose"><p>${key}　·　${r.synthesis} 线程合成　·　种子 ${r.seed}</p>
    ${audio(r.prompt,'水印提示')}
    ${msg('写入 '+bits(r.truth)+'　提示读出 '+bits(r.prompt_pred))}
    ${audio(r.sha256,'克隆新句')}
    ${[4,5].map(t=>`<div class="spread seq-caption"><span>${t} 线程读回</span><span class="mono">分数 ${score(r['score'+t])}</span></div><div class="sequence">${bitrow(r['pred'+t],r.truth)}</div>`).join('')}
    <div class="row">${link('checkThread','在工作台复检克隆音','scan')}${link('threadJson','导出本条记录','book')}</div></div>`)
  bindFns($('#modalContent'),{checkThread:()=>options.reloadAudio(r.sha256,r.id,r.truth).catch(e=>toast(e.message)),
     threadJson:()=>save(new Blob([JSON.stringify(r,null,2)],{type:'application/json'}),'VoiceMark-'+r.experiment+'-'+r.id+'.json')})
 }
 function stylePair(model){
  if(!model?.original?.VoiceMark||!model?.sentence?.VoiceMark)return ''
  const left=model.original.VoiceMark,right=model.sentence.VoiceMark
  const fragment=(r,title)=>`<div class="prose">
    <div class="spread"><b>${title}</b>${bitstatus(r)}</div>
    <audio controls preload="metadata" class="proof-audio" src="${localWave(r.sha256)}"></audio>
    <p class="small">${r.asr==null?'尚未转写':esc(r.asr||'（空转写）')}</p>
    ${r.asr!=null?msg('词错率 '+pct(r.edits,r.words,2)+'　音色相似度 '+fm(r.cosine)+'　八人检索'+(r.top1?'命中':'未命中')):''}
    <div class="row"><a class="link" download="${esc(r.id)}-${r.kind}.wav" href="${localWave(r.sha256)}">下载本句</a></div>
   </div>`
  return `<details class="audit-details" id="stylePair">
     <summary>同一段带水印提示的两种句式<span class="small">${pct(left.edits,left.words,2)} → ${pct(right.edits,right.words,2)}</span></summary>
     ${msg('以下是同一条录音的两次独立合成。提示音、目标词和种子相同，参考与目标文本一起调整。上方指标是整组 8 条的结果。')}
     <div class="split">${fragment(left,'语料原文 · 全大写')}${fragment(right,'句首大写 · 补句号')}</div>
    </details>`
 }
 function cloneView(host){
  if(!examples.length){empty(host,'克隆对照');return}
  state.c=state.c||{engine:Object.keys(examples[0].models)[0],index:0,style:'original'}
  const c=state.c
  const m=examples[c.index]
  if(!m.models[c.engine])c.engine=Object.keys(m.models)[0]
  if(!m.models[c.engine][c.style])c.style='original'
  const bank=m.models[c.engine][c.style],dry=bank.Original,marked=bank.VoiceMark
  const list=[m.clean,m.marked,dry,marked]
  if(!dry||!marked){empty(host,'克隆对照');return}
  const stats=config.suite.clones.find(r=>r.method==='VoiceMark'&&r.engine===c.engine&&r.style===c.style)
  const rows=config.suite.clones.filter(r=>r.style===c.style&&r.engine===c.engine)
  const title=['原始提示','带水印提示','普通克隆','水印提示克隆']
  const missing=c.engine==='MaskGCT'
  const txt=marked.target
  const err=diff(m.truth,marked.pred)
  host.innerHTML=heading('克隆前后，编号还在吗？','同一条提示音、同一目标新句、同一随机种子。只改变提示音是否带有水印。',config.scale?link('bigPairs','查看 F5 扩展验证','right'):badge('实测回放','lilac'))+
   `<div class="panel picker spread">
    ${toggle(Object.fromEntries(Object.keys(m.models).map(x=>[x,x])),c.engine,'engine')}
    <div class="row compact">
     <select class="input" id="styleSelect" aria-label="文字格式">${opt(missing?{original:'原句式'}:{original:'原文 · 全大写',sentence:'调整句式 · 补句号'},c.style)}</select>
     <select class="input" id="person" aria-label="选择录音">${opt(Object.fromEntries(examples.map((e,i)=>[i,e.id])),String(c.index))}</select>
    </div>
   </div>`+
   metrics([col('克隆后逐位准确率',cellRate(stats),fraction(stats)+' 位'),
            col('整串正确',den(stats),'带水印提示生成的克隆'),
            col('百选一期望错误',pct(stats.far,1,2),'真值与 99 个干扰项'),
            col('目标句词错率',pct(stats.wer,1,1),stats.edits!=null?stats.edits+' 次编辑 / '+stats.words+' 个词':'尚未转写')])+
   `<div class="split lab-space">
     <article class="panel clone-play"><div class="spread"><h2>同一条提示的四段声音</h2><span class="small mono">${c.index+1} / ${examples.length}</span></div>
      <div class="sound-grid">${list.map((r,i)=>`<div class="sound-tile">
       <div class="spread"><strong>${title[i]}</strong><span class="duration mono"></span></div>
       <div class="mini"><button class="play" aria-label="播放${title[i]}">${icon('play')}</button><canvas aria-label="${title[i]}波形"></canvas></div>
       <div class="spread">${bitstatus(r)}${dataButton(r,'详情')}</div>
      </div>`).join('')}</div>
      <p class="small">${missing?'MaskGCT 仅有原句式实验。':'改句式只改变大小写和末尾标点，提示音不变。'} 对照组没有写入真值，检测出的候选编号不计准确率。</p>
     </article>
     <article class="panel clone-read">
      <div class="spread"><h2>逐位对照</h2>${bitstatus(marked)}</div>
      ${[m.truth,m.marked.pred,marked.pred].map((b,i)=>`<div class="seq-caption spread"><span>${['写入编号','克隆前读回','克隆后读回'][i]}</span><span>${i?16-diff(m.truth,b).length+' / 16':''}</span></div><div class="sequence">${bitrow(b,i?m.truth:null)}</div>`).join('')}
      ${msg(err.length?'克隆后发生位错的位置为 '+err.join('、')+'，从左至右自 1 计数。':'克隆后 16 位均与写入编号一致。')}
      <div class="row" style="margin-top:14px">${dataButton(marked,'查看证据与复检')}</div>
     </article>
    </div>
    <div class="panel lab-space"><div class="spread"><h2>新句内容与来源对照</h2>${badge(c.engine,'pale')}</div>
     <div class="speech-lines">${[['参考原文',marked.ref_text],['合成目标',txt],['普通克隆转写',dry.asr],['水印克隆转写',marked.asr]].map(([k,t])=>`<div><span>${k}</span><p>${esc(t==null?'未转写':t||'（空转写）')}</p></div>`).join('')}</div>
     ${msg('自动转写使用 Whisper base.en。词错率统计替换、删除与插入的总数，插入较多时可能超过 100%。逐位准确率只比较解码的编号。')}
     ${alignment(txt,marked.asr,marked.edits,marked.words)}
     ${stylePair(m.models[c.engine])}
    </div>
    <div class="panel lab-space"><h2>${esc(c.engine)} 的配对结果</h2>
      ${table(['提示方法','逐位正确','准确率','整串正确','未返回载荷','分数过线','词错率','音色最近者正确'],rows.map(r=>`<tr>
       <td>${esc(AM[r.method])}${r.method==='Timbre'?' · 10 位':''}</td><td>${fraction(r)}</td><td>${cellRate(r)}</td>
       <td>${den(r)}</td><td>${r.missing}</td><td>${r.scores&&['VoiceMark','Original'].includes(r.method)?r.over+' / '+r.scores:'—'}</td>
       <td>${pct(r.wer)}</td><td>${r.top1!=null?r.top1+' / '+r.n:'—'}</td></tr>`))}
      ${msg('前两行对原音和带水印提示进行比较。跨方法仅在原句式提供。未返回载荷按整串失败计，逐位分母仅含可解码项。“音色最近者正确”指 CAMPPlus 在 8 人参考库内找到同一说话人。')}
    </div>${missing?threadPanel(m):''}`
  host.querySelectorAll('[data-thread]').forEach(b=>b.onclick=()=>threadDetail(config.thread_checks.cases[m.id][+b.dataset.thread]))
  const jumpPairs=host.querySelector('[data-use="bigPairs"]')
  if(jumpPairs)jumpPairs.onclick=()=>{
   state.r={bucket:'expanded',q:'',show:'',panel:'scale',start:0,filter:{}}
   state.openScale=true
   location.hash='records'
  }
  host.querySelectorAll('[data-engine]').forEach(b=>b.onclick=()=>{c.engine=b.dataset.engine;cloneView(host)})
  $('#person').onchange=e=>{c.index=+e.target.value;cloneView(host)}
  $('#styleSelect').onchange=e=>{c.style=e.target.value;cloneView(host)}
  bindRecords(host,list)
  tracks(host,list)
 }


 const labels={clean_false:'原音误认',unknown_false:'未登记误认',known_hit:'登记正确',known_wrong:'登记错归',known_reject:'登记拒绝'}
 const casesTitle={unknown_fixed:'阻止未登记误认',clean_fixed:'阻止原音误认',known_lost:'从正确变成拒绝',known_gained:'新认回正确标签',near_unknown:'读对了仍误认',new_mistake:'新出现的误认'}
 const signed=x=>(x>0?'+':'')+(100*x).toFixed(2)
 const shown=(a,n)=>`${a} / ${n}　${pct(a,n,2)}`
 const keyTitle={raw:'原文件',opus:'Opus 转码',f5:'F5 换句克隆'}
 function supplementary(b){
  if(!b.thresholds||!b.equal_size)return ''
  const eq=b.equal_size
  const values=(title,r)=>`<tr><td>${title}</td>${Object.keys(labels).map(k=>`<td>${r[k]}</td>`).join('')}</tr>`
  const ranges=Object.fromEntries(Object.keys(labels).map(k=>[k,eq.low[k]===eq.high[k]?eq.low[k]:eq.low[k]+' – '+eq.high[k]]))
  return `<div class="panel lab-space" id="controlsPanel">
    <div class="spread"><h2>误认减少，是因为收紧范围还是改了距离？</h2>${badge('补充分析','pale')}</div>
    ${msg('在上面的主实验之后，将两种距离规则都限制为每个标签只接受 '+config.equal_size.capacity+' 个候选位串，总量均为 '+nfmt(config.equal_size.total)+' 个。仍用同一批真实读数，存在门槛保持 0.01。以下为每类 '+b.n+' 条的实际计数。')}
    ${table(['规则',...Object.values(labels)],[
     values('位差 ≤ 2',b.counts.bit2),values('等容量数差 · 种子 '+eq.seed,eq.first),
     values('等容量数差 · '+eq.rotations+' 次范围',ranges)
    ])}
    ${msg('等容量数差仅保留唯一最近的标签，按四组数值差从小到大选取候选位串。最后一层距离相等时用固定散列顺序补足数量。变更 '+eq.rotations+' 次边界顺序，逐列展示最小值与最大值。范围反映边界选择的影响，不代表置信区间。')}
    <details class="audit-details" id="gateStudy"><summary>只改变存在分数的门槛<span class="small">使用原始读数重新判断</span></summary>
     <div class="gate-row">
      <label for="gateValue">分数 ≥ <output for="gateValue" class="mono" id="gateNumber"></output></label>
      <input type="range" id="gateValue" min="0" max="${b.thresholds.length-1}" value="${b.thresholds.findIndex(t=>t.t===.01)}" step="1">
      <button class="link" id="defaultGate">恢复 0.01</button>
     </div>
     <div id="thresholdResults" aria-live="polite"></div>
     ${msg('仅在此处对示例数差规则与逐位规则调整门槛，主实验与工作台的默认值均保持不变。提高门槛可以拒绝更多录音，也可能错过水印编号读对的样本。')}
    </details>
   </div>`
 }
 function gateControls(b){
  const input=$('#gateValue')
  if(!input)return
  const update=()=>{
   const v=b.thresholds[+input.value]
   $('#gateNumber').value=String(v.t)
   input.setAttribute('aria-valuetext',String(v.t))
   $('#thresholdResults').innerHTML=table(['匹配条件',...Object.values(labels)],['demo','bit2'].map(k=>
    `<tr><td>${k==='demo'?'示例数差 < 10':'位差 ≤ 2'}</td>${Object.keys(labels).map(key=>`<td>${v[k][key]} <span class="slight">· ${pct(v[k][key],b.n,1)}</span></td>`).join('')}</tr>`))
  }
  input.addEventListener('input',update)
  $('#defaultGate').onclick=()=>{input.value=b.thresholds.findIndex(t=>t.t===.01);update()}
  update()
 }
 function wideAttribution(host,a,groups){
  const report=config.registry,info=report.settings
  if(!report.groups[a.chain])a.chain='raw'
  const b=report.groups[a.chain]
  const base=b.counts.demo,choice=b.counts.adaptive
  const examples={corrected:'未登记误认被阻止',smaller:'半径收紧后拒绝',cost:'已登记正确变拒绝',near:'未登记读对仍误认',new_error:'新出现的误认',hit:'已登记正确认回'}
  const named={demo:'示例数差移植',nearest:'逐位唯一最近',bit0:'位差为 0',bit1:'位差 ≤ 1',bit2:'位差 ≤ 2',adaptive:'按库大小定半径'}
  function countsList(stats){return Object.keys(labels).map(k=>`<td>${nfmt(stats[k])} <span class="slight">· ${pct(stats[k],b.n,1)}</span></td>`).join('')}
  const compare=(from,k)=>{
   const v=b.ci[from][k]
   return `<td>${signed(v.delta)} <span class="slight">[${signed(v.p025)}, ${signed(v.p975)}]</span></td>`
  }
  host.innerHTML=heading('登记库扩到 100 个标签后','用同一批真实读数比较不同规则。本组沿用 VCTK 原始语料，重新写入、转码和检测。',link('browseBook','查阅百标签样本','book'))+
   `<div class="panel spread picker">
    <div class="row compact"><select class="input" aria-label="归属数据集" id="corpusSelect">${opt(groups,a.group)}</select>
    ${toggle({raw:'原文件',opus:'Opus 转码'},a.chain,'chain')}</div>
    <button type="button" id="backTen" class="link">回到十标签主实验</button>
   </div>
   ${metrics([
    col('未登记误认',base.unknown_false+' → '+choice.unknown_false,'数差规则 → 按库定半径'),
    col('已登记正确',base.known_hit+' → '+choice.known_hit,'每种条件 '+nfmt(b.n)+' 条'),
    col('已登记拒绝',base.known_reject+' → '+choice.known_reject,'拒绝也有代价'),
    col('本组允许位错',info.radius+' 位','门槛 '+info.threshold+' · 最近者须唯一')
   ])}
   <div class="panel lab-space">
    <h2>放大登记库，为什么要重看允许的位错数？</h2>
    <div class="copy-grid">
     <div><h3>语料与编号</h3><p>选取 ${b.speakers} 名说话人，每人 10 句。每句做无水印、未登记、已登记三路。100 个标签各用于 10 条已登记录音。标签表示模拟来源，不代表人的身份。</p></div>
     <div><h3>固定两位容错</h3><p>最小位差仍为 ${info.minimum}。允许错 2 位时，十标签库接收 ${nfmt(config.domain.acceptance.bit2)} 种编号。百标签库会接收 ${nfmt(report.bit2_space)} 种，占全部编号的 ${pct(report.bit2_space,info.denominator,2)}。</p></div>
     <div><h3>压缩接收范围</h3><p>本实验预先将覆盖上限设为 ${pct(info.budget,1,0)}，选择让各标签邻域互不重叠的最大可用半径。现在可接收 ${nfmt(info.strings)} 种编号。这个上限不保证实际误认率。</p></div>
    </div>
    ${table(['规则',...Object.values(labels)],Object.keys(named).map(k=>`<tr class="${k==='adaptive'?'selected':''}"><td>${named[k]}</td>${countsList(b.counts[k])}</tr>`),'registry-rules')}
    ${msg('各项分母均为 '+nfmt(b.n)+'。本登记库的自适应半径与固定位差 ≤ 1 一致。未登记的真实编号本身落在 1 位范围内的有 '+b.true_within1+' 条，2 位范围内有 '+b.true_within2+' 条。有 '+b.true_collision+' 条正确读回未登记编号后仍被误认。')}
    <h3>同一批读数的配对变化</h3>
    ${table(['事件','按库选半径相对示例数差 · 百分点','按库选半径相对固定两位 · 百分点'],Object.keys(labels).map(k=>`<tr><td>${labels[k]}</td>${compare('demo',k)}${compare('bit2',k)}</tr>`))}
    ${msg('方括号为按说话人配对重抽 5,000 次的 95% 区间。选择语料与十标签实验不同，不能把两组误认率之差仅归因于标签数量。这里的百标签为固定字典，论文百候选口径则针对每条水印组织不同的含真值候选库。')}
   </div>
   <div class="panel lab-space growth" id="growth"></div>
   <article class="panel lab-space"><h2>哪些录音改变了归属</h2>
    ${msg('逐类列出清单中首条符合条件的记录。下列箭头比较示例数差与按库定半径。')}
    <div class="case-grid">${Object.entries(b.examples).map(([k,r])=>`<article><strong>${examples[k]}</strong><span class="small mono">${esc(r.id)}</span>
       <p>${esc(binding(r.old))}<i>${icon('right')}</i>${esc(binding(r.new))}</p>${dataButton(r,'试听与核验')}</article>`).join('')}</div>
    <details class="details"><summary>固定编号和抽样方案</summary>
      ${msg(esc(report.design.corpus))}${msg(esc(report.design.labels))}${msg(esc(report.design.threat))}
      <a class="link" href="/api/registry" target="_blank" rel="noopener">打开登记库 JSON ${icon('right')}</a>
    </details>
   </article>`
  const update=()=>attribution(host)
  $('#corpusSelect').onchange=e=>{a.group=e.target.value;update()}
  recountPanel(host,a.group,a.chain,b,named,labels,proof)
  sizePanel($('#growth'),config.book_size,a.chain)
  classificationPanel(host,config.support?.groups?.vctk100?.[a.chain],binding)
  $('#backTen').onclick=()=>{a.group='dev';update()}
  host.querySelectorAll('[data-chain]').forEach(el=>el.onclick=()=>{a.chain=el.dataset.chain;update()})
  bindFns(host,{browseBook:()=>{
    state.r={bucket:'registry',q:'',show:'',panel:'repeat',start:0,filter:{chain:a.chain}}
    state.openScale=true
    state.jumpRecords=true
    location.hash='records'
  }})
  bindRecords(host,Object.values(b.examples))
 }
 function attribution(host){
  const groups=Object.fromEntries(['dev','dev-clean','dev-other','mandarin','open'].filter(k=>config.open[k]).map(k=>[k,corpora[k]]))
  if(!Object.keys(groups).length){empty(host,'归属实验');return}
  const a=state.a=state.a||{group:Object.keys(groups)[0],chain:'raw',rule:'bit2'}
  if(config.registry)groups.vctk100=corpora.vctk100
  if(a.group==='vctk100')return wideAttribution(host,a,groups)
  const banks=config.open[a.group]
  if(!banks[a.chain])a.chain='raw'
  const b=banks[a.chain], n=b.n, count=b.counts, domain=config.domain
  const paired=b.ci.unknown_false
  const base=count.demo, target=count[a.rule]
  const head=Object.keys(labels)
  const contrast=Object.entries(casesTitle).filter(([k,t])=>b.examples[k])
  const individual=b.speakers?n+' 条录音来自 '+b.speakers+' 名说话人':n+' 条普通话录音按文本去重，未提供说话人编号'
  const explain=a.group==='open'?'这批说话人曾用于前期分析，作为开发集复验。':a.group==='mandarin'?'普通话用于观察跨语言表现。':'这批说话人与开发集和直接检测清单隔离。'
  const graph=(name,val,color)=>`<div class="strip ${color}" aria-label="${name}"><div class="rail" aria-hidden="true"><i style="width:${100*val/n}%"></i></div><span><b>${nfmt(val)}</b>　${pct(val,n,2)}</span></div>`
  const rows=head.map(k=>{
   const prev=base[k],now=target[k],change=(now-prev)/n,ci=b.ci[k]
   const up=now===prev?'':(now>prev)===(k==='known_hit')?'good':'loss'
   return `<div class="outcome"><strong>${labels[k]}</strong><div class="strips" aria-label="上行为示例规则，下行为对照规则">${graph('示例',prev,'base')}${graph('对照',now,'alt')}</div>
    <div class="delta ${up}">${signed(change)} <small>百分点</small>${ci&&a.rule==='bit2'?`<span title="按说话人配对重抽的 95% 区间">[${signed(ci.p025)}, ${signed(ci.p975)}]</span>`:''}</div></div>`
  }).join('')
  const arm=config.design.ablation[a.rule]
  const summary=`未登记误认从 ${base.unknown_false} 变为 ${target.unknown_false} 条，已登记的正确归属从 ${base.known_hit} 变为 ${target.known_hit} 条，被拒绝的已登记样本从 ${base.known_reject} 变为 ${target.known_reject} 条。`
  host.innerHTML=heading('什么时候应当拒绝归属？','同一句语音做三次测试，分别使用原音、未登记水印和已登记水印。更换匹配规则时共用解码结果。',link('localPair','用自己的录音做对照','mic'))+
    `<div class="panel picker spread">
      <div class="row compact">
       <select class="input" aria-label="归属数据集" id="corpusSelect">${opt(groups,a.group)}</select>
       ${toggle(Object.fromEntries(Object.keys(banks).map(k=>[k,keyTitle[k]])),a.chain,'chain')}
      </div>
      <div class="row compact"><label class="small" for="strategy">对照规则</label>
      <select id="strategy" class="input">${opt(Object.fromEntries(ranking.slice(1).map(k=>[k,names[k]])),a.rule)}</select></div>
    </div>
    <div class="at-grid lab-space">
     <article class="panel">
      <div class="spread plot-caption"><h2>每类 ${n} 条</h2><div class="row legend"><span>作者示例</span><span>${names[a.rule]}</span></div></div>
      <div class="outcomes">${rows}</div>
      ${msg(a.rule==='bit2'&&b.speakers?'右侧为改进规则相对示例的变化和 95% 区间。按说话人配对重抽 '+b.ci.unknown_false.replicates+' 次。':'变化值为对照规则减去作者示例，单位为百分点。每种条件的分母相同。')}
     </article>
     <article class="panel context-card">
      <div class="context-title"><span>${icon('branch')}</span><h2>${names[a.rule]}</h2></div>
      <p class="focus">${summary}</p>
      <div class="cut"></div>
      <h3>这次改变了什么</h3><p>${esc(arm)}。${a.rule==='bit2'?'最小位差为 '+domain.minimum+'，允许错 '+domain.radius+' 位时，十个邻域互不重叠。':''}</p>
      <h3>哪些样本进入判断</h3>
      <p>${individual}。${explain}原音、未登记、已登记的分数达到 0.01 的分别有 ${b.gate.clean}、${b.gate.unknown}、${b.gate.registered} 条。</p>
      ${a.chain==='opus'?msg('分别将三种录音经 libopus 24 kb/s 单声道 VOIP 编码，解码回 16 kHz。'):''}
      ${a.chain==='f5'?msg('分别把三份提示音交给 F5-TTS。使用同一目标句、随机种子和 32 步采样。只从新合成的语音检测。此栏的原音指原音提示生成的新句。'):''}
     </article>
    </div>
    ${a.rule==='bit2'&&paired?`<div class="panel lab-space"><h2>同一录音换规则后发生了什么</h2>
      <p>未登记误认次数下降的说话人有 <b>${paired.people_down} / ${b.speakers}</b> 名，增加的有 ${paired.people_up} 名，持平的有 ${b.speakers-paired.people_up-paired.people_down} 名。</p>
      ${table(['事件','原来有、现在没有','原来没有、现在有','净变化（条）'],head.map(k=>{const m=b.ci[k],d=m.no_to_yes-m.yes_to_no;return `<tr><td>${labels[k]}</td><td>${m.yes_to_no}</td><td>${m.no_to_yes}</td><td>${d>0?'+':''}${d}</td></tr>`}))}
      ${msg('每列按同一批样本逐条配对。第一、二列分别计数，净变化为第二列减去第一列。已登记正确数的下降和拒绝数的上升都是实际代价。')}</div>`:''}
    <div class="panel lab-space">
     <div class="spread"><h2>逐条听证据</h2>${badge('固定对比示例与位差 ≤ 2','pale')}</div>
     ${msg('每类展示清单中首条符合条件的录音。已登记的“正确、错归、拒绝”之和等于该组录音数。')}
     <div class="case-grid">${contrast.map(([k,nm])=>{
      const r=b.examples[k]
      return `<article><strong>${nm}</strong><span class="small mono">${esc(r.id)}</span><p>${esc(binding(r.old))}<i>${icon('right')}</i>${esc(binding(r.new))}</p>${dataButton(r,'播放与复检')}</article>`
     }).join('')}</div>
     ${msg('未登记编号有 '+b.near_unknown+' 条本身就落在某个标签的 2 位范围内。其中 '+b.exact_near+' 条逐位读对，仍有 '+b.collision_false+' 条被错认。允许容错也可能接受靠得太近的外部编号。')}
    </div>
    <div class="panel lab-space">
     <h2>八种规则如何取舍</h2>
     ${msg('选择表中任一对照规则查看上图。录音列按条计数。最后一列枚举所有 16 位字符串，假定分数已经过线，列出能被接收的编号个数。')}
     ${table(['规则',...Object.values(labels),'可接收 / '+nfmt(domain.denominator)],ranking.map(k=>`<tr class="${a.rule===k?'selected':''}"><td>${k==='demo'?names[k]:`<button class="link" data-rule="${k}">${names[k]}</button>`}</td>${head.map(j=>`<td>${count[k][j]}</td>`).join('')}<td>${nfmt(domain.acceptance[k])}</td></tr>`))}
     <div class="copy-grid">
      <div><h3>误认从哪里来</h3><p>示例先检查 0.01 分数门槛，把位串拆成四组四位数，四组绝对差相加。最小数差小于 10 就给出标签，并列取第一个。数值接近时，逐位可能相差很大，例如 0111 和 1000 数差为 1，位差为 4。</p></div>
      <div><h3>逐步排除影响</h3><p>提高分数门槛和拒绝数差并列分别只改一处。数差 ≤ 3 的对照使接收总数接近位差 ≤ 2。逐位唯一最近一行放开距离限制，最后三行逐步允许更多位错。接收范围不能当作录音误认率。</p></div>
      <div><h3>结论适用范围</h3><p>百选一实验预先把真值放进候选库。这里另外测了库外编号和无水印原音，只对十个固定标签讨论拒绝归属。规则不恢复丢失的位，也无法修复克隆导致的解码失败。</p></div>
     </div>
     <details class="details"><summary>核对十个固定编号与实验设置</summary><div class="copy-grid">${Object.entries(config.labels).map(([label,word])=>`<div><b>${esc(label)}</b><p class="mono">${bits(word)}</p></div>`).join('')}</div>
      ${msg(esc(config.design.selection))}${msg(esc(config.design.stats))}
      <a class="link" href="/api/protocol" target="_blank" rel="noopener">查看完整实验设置 ${icon('right')}</a>
     </details>
    </div>${supplementary(b)}`
  recountPanel(host,a.group,a.chain,b,names,labels,proof)
  gateControls(b)
  classificationPanel(host,config.support?.groups?.[a.group]?.[a.chain],binding)
  bindFns(host,{localPair:options.pair})
  if(config.registry){
   const extra=document.createElement('button')
   extra.id='wideExperiment';extra.className='link';extra.type='button';extra.textContent='查看 100 标签追加实验'
   extra.onclick=()=>{a.group='vctk100';attribution(host);scrollTo(0,0)}
   $('#controlsPanel').prepend(extra)
  }
  $('#corpusSelect').onchange=e=>{a.group=e.target.value;attribution(host)}
  $('#strategy').onchange=e=>{a.rule=e.target.value;attribution(host)}
  host.querySelectorAll('[data-chain]').forEach(el=>el.onclick=()=>{a.chain=el.dataset.chain;attribution(host)})
  host.querySelectorAll('[data-rule]').forEach(el=>el.onclick=()=>{a.rule=el.dataset.rule;attribution(host);$('#strategy').scrollIntoView({block:'start'})})
  bindRecords(host,Object.values(b.examples))
 }


 const tabLabels={direct:'直接检测',edit:'编辑与音质',layers:'模型分层',spectra:'五路频谱',repeat:'交叉复验'}
 const measures={...types,resample:'32 kHz 往返',low:'低通 5 kHz',high:'高通 500 Hz',band:'带通 300–8000 Hz',mp3:'MP3 128 kb/s',encodec:'EnCodec 6 kb/s',white:'白噪声 σ 0.001'}
 const family={source:'直接与重建',clone:'克隆',edit:'编辑',quality:'音质补充',f5pair:'F5 双路',f5trio:'F5 三路',registry100:'固定百标签'}
 const rowNames={...types,...corpora,...family,...keyTitle,...AM}
 function contentBoard(){
  const report=config.content
  if(!report)return ''
  const groups=report.groups
  const labels={source:'未处理原音',clean:'原音提示',marked:'水印提示',unknown:'未登记提示',registered:'已登记提示'}
  const display=r=>`<tr><td>${corpora[r.corpus]}</td><td>${labels[r.kind]}</td><td>${nfmt(r.n)}</td>
    <td>${r.metric}　${pct(r.rate,1,2)}</td><td>${nfmt(r.edits)} / ${nfmt(r.units)}</td>
    <td>${r.folded_cer==null?'—':pct(r.folded_cer,1,2)}</td><td>${r.exact} / ${r.n}</td>
    <td>${r.empty}</td><td>${fm(r.cosine)}</td><td>${r.top1==null?'—':r.top1+' / '+r.n+' · '+r.speakers+' 人'}</td></tr>`
  return `<details class="audit-details" id="auditSpeech">
   <summary>新句说了什么，音色与原音有多近？<span class="small">${nfmt(report.count)} 条独立识别</span></summary>
   ${msg('Whisper 仅接收录音与语种。英文用 base.en 报告词错率 WER，普通话用 base 报告字错率 CER。整体编辑数除以整体参考词数或字数，保留插入、重复和空转写。附列使用 OpenCC 单字表统一常见繁简字形后的 CER。')}
   ${table(['语料','音频','条数','识别错误率','编辑 / 参考单位','繁简合并','全句零错','空转写','原音相似度','同人命中 · 库规模'],groups.map(display))}
   ${msg('未处理原音用于观察识别器在该语料上的表现。其余各组转写 F5 新句，并与各自的目标文本比较。音色相似度用 CAMPPlus 与同条未处理原音比较。检索时排除当前原音，按同库每人其余录音的向量均值寻找最近者。普通话没有身份标签，不做同人检索。')}
   ${msg('识别错误率受文本规范、语料和识别模型影响。它与信号中水印的逐位准确率分开计算。音色相似度也不能代替听众评分。')}
   <div class="row presets"><button class="link" data-expand="asr">新句有转写差异</button><button class="link" data-expand="camp">音色检索未命中</button></div></details>`
 }
 function formatBoard(){
  const d=config.format_check
  if(!d)return ''
  const pair=(g,k)=>g['upper_'+k]==null?'—':g['upper_'+k]+' → '+g['sentence_'+k]
  const delta=(n)=>(n>0?'+':'')+(100*n).toFixed(2)
  const strat=g=>(g.corpus==='dev'?'两组合并':g.corpus)+' · '+types[g.kind]
  const span=(g,k)=>g[k+'_low']==null?'—':'['+delta(g[k+'_low'])+', '+delta(g[k+'_high'])+']'
  const rows=d.groups
  return `<details class="audit-details" id="formatSpeech">
   <summary>同一批英文提示，改变文字格式后读得准吗？<span class="small">${nfmt(d.comparisons)} 对新句</span></summary>
   ${msg('首轮沿用 LibriSpeech 的全大写转写。发现大量错读后，第二轮同时把参考和目标文本改为句首大写，补齐句末标点。固定目标词、预处理后的提示音、模型、32 步采样和随机种子。两轮共用同一批样本。下方的分项对照单独检查大小写和目标句号的影响。')}
   <h3>首轮全大写 → 第二轮句式调整</h3>
   ${table(['语料与提示','配对数','词错率 WER','转写零错','同人检索命中','音色余弦均值','词错数增加'],rows.map(g=>`<tr><td>${strat(g)}</td><td>${nfmt(g.n)}</td>
       <td><b>${pct(g.upper_wer,1,2)} → ${pct(g.sentence_wer,1,2)}</b></td><td>${pair(g,'exact_text')}</td><td>${pair(g,'speaker')}</td>
       <td>${fm(g.upper_cosine)} → ${fm(g.sentence_cosine)}</td><td>${g.edits_up}</td></tr>`))}
   ${msg('词错率按编辑总数除以参考词总数。识别多出的词也计错，所以可能超过 100%。两组合并行已经包含下方分组。')}
   <div class="row presets"><button class="link" data-expand="format">试听两轮同一句话</button><button class="link" data-expand="fewer">词错数减少</button><button class="link" data-expand="more">词错数增加</button></div>
   <h3>同一对音频上的水印与归属</h3>
   ${table(['语料与提示','分数过线','编号通过','语音和编号均通过','示例误认','改进误认','改进正确归属','改进拒绝'],rows.map(g=>`<tr><td>${strat(g)}</td>${['gate','recovered','joint','demo_wrong','wrong','hit','reject'].map(k=>`<td>${pair(g,k)}</td>`).join('')}</tr>`))}
   ${msg('编号通过要求 16 位全对且分数 ≥ 0.01。语音通过要求转写零错且同人检索命中。未写入的条件没有编号真值，表中用横线标记。')}
   <button class="link" data-expand="lost">首轮读回、调整后未通过的编号</button>
   <h3>配对变化的 95% 区间</h3>
   ${table(['语料与提示','说话人数','WER 差','语音通过率差','编号通过率差','同时通过率差'],rows.map(g=>`<tr><td>${strat(g)}</td><td>${g.speakers}</td>${['wer','proxy','recovered','joint'].map(k=>`<td>${span(g,k)}</td>`).join('')}</tr>`))}
   ${msg('单位为百分点，第二轮减首轮。按说话人配对有放回重抽 5,000 次，保留说话人的全部语句。属于看到异常后的补充分析，自动转写和声纹检索均可能出错。')}
  </details>`
 }
 function pairedBoard(){
  const report=config.content?.paired
  if(!report)return ''
  const rows=report.groups
  const title=s=>s.corpus==='all'?'直接检测合并':corpora[s.corpus]
  const checks=rows.map(s=>`<tr><td>${title(s)}</td><td>${types[s.kind]}</td><td>${nfmt(s.n)}</td>
     <td>${nfmt(s.verified)}</td><td>${nfmt(s.proxy)}</td><td><b>${nfmt(s.joint)}</b> · ${pct(s.joint,s.n,1)}</td>
     <td>${nfmt(s.hit_without_proxy)}</td><td>${nfmt(s.miss_in_proxy)}</td><td>${nfmt(s.neither)}</td></tr>`)
  const links=`<div class="row presets"><button class="link" data-expand="joint">两项都通过</button><button class="link" data-expand="recovered_only">仅编号通过</button><button class="link" data-expand="speech_only">仅语音通过</button></div>`
  return `<details class="audit-details" id="pairedSpeech">
    <summary>读回编号的同时，新句和音色也匹配吗？<span class="small">${nfmt(report.comparisons)} 个带水印条件</span></summary>
    ${msg('按每条新句逐项核对。编号通过要求存在分数 ≥ 0.01 且 16 位全部正确。英文语音通过要求规范化转写与目标一致，且 CAMPPlus 在排除本句原音的检索中命中同一人。普通话没有说话人编号，仅检查转写，按原字形计算。')}
    ${table(['语料','提示','总数','编号通过','语音通过','同时通过','仅编号','仅语音','均未通过'],checks)}
    ${msg('同时通过比例使用该行全部带水印提示为分母。自动检查可能受识别器或检索库影响，不能用作人类主观听感或真实身份的证明。合并行汇总相应明细，勿重复相加。')}
    ${links}
    <h3>相同新句与随机种子，改用无水印提示</h3>
    ${msg('用同一原始录音、同一目标句和种子配对。下表按「无水印提示生成 → 带水印提示生成」排列，比较转写错误率、通过语音核对的条数，以及新句与同一原音的平均余弦相似度变化。两种水印提示共用同一份无水印对照。')}
    ${table(['语料','提示','WER 或 CER','通过语音核对','整句从对到错','整句从错到对','相似度变化'],rows.map(s=>`<tr><td>${title(s)}</td><td>${types[s.kind]}</td><td>${pct(s.control_edits,s.units,2)} → ${pct(s.edits,s.units,2)}</td><td>${s.control_proxy} → ${s.proxy}</td><td>${s.text_lost}</td><td>${s.text_gained}</td><td>${s.mean_cosine_delta>=0?'+':''}${s.mean_cosine_delta.toFixed(4)}</td></tr>`))}
    ${msg('从对到错、从错到对只按转写是否零编辑次数判断。可打开任一带水印新句，直接试听同一目标句的无水印对照。')}
   </details>`
 }
 function secondBoard(){
  const data=config.second_asr
  if(!data)return ''
  const title=g=>g.arm==='suite'?corpora[g.corpus]+' · 八人':g.arm.startsWith('upper-')?g.corpus+' · 全大写':g.corpus.startsWith('dev-')?g.corpus+' · 改句式':corpora[g.corpus]
  const heading=['清单','提示音','录音 / 参考词','base.en 词错率','base 词错率','转写相同','零编辑','超过 100%','试听新句']
  const row=g=>`<tr>
    <td>${esc(title(g))}</td><td>${esc(g.kind==='clean'?'无水印':types[g.kind])}</td>
    <td>${nfmt(g.n)} / ${nfmt(g.units)}</td>
    <td>${pct(g.main_edits,g.units,2)}<small>${nfmt(g.main_edits)} 次编辑</small></td>
    <td>${pct(g.second_edits,g.units,2)}<small>${nfmt(g.second_edits)} 次编辑</small></td>
    <td>${nfmt(g.same)}</td><td>${nfmt(g.main_exact)} / ${nfmt(g.second_exact)}</td>
    <td>${nfmt(g.main_above)} / ${nfmt(g.second_above)}</td>
    <td><button class="link" data-second-row="${g.example}" data-second-wave="${g.example_wave}">#${g.example} ${icon('chevron')}</button></td></tr>`
  return `<details id="secondASR" class="details">
    <summary>换一套识别权重，转写还一样吗？　<span class="slight">${nfmt(data.observations)} 段英文克隆音</span></summary>
    ${msg('同一段音频分别用 Whisper 英语专用版 base.en 和多语种版 base 转写，均指定英语。事后对照沿用原来的样本与分词方法，保留主结果。两套权重来自同一模型家族，均不能替代人工听评。')}
    ${msg('词错率按总编辑次数除以总参考词数计算。其余三列为录音条数。「转写相同」比较规范化后的完整词序列。「零编辑」与「超过 100%」按 base.en / base 排列。')}
    <div class="row"><button class="outline" data-second-filter="asr_disagree">查看转写不同的录音</button>
     ${data.groups.some(g=>g.arm.startsWith('upper-'))?'<button class="outline" data-second-filter="upper_disagree">查看首轮全大写分歧</button>':''}</div>
    ${table(heading,data.groups.map(row),'asr-table')}
    ${msg('每行举例选主结果编辑次数最多的一段，并列取最小行号。点击行号核对两份转写、逐词对齐和对应录音。普通话未做这项对照。')}
   </details>`
 }
 function targetBoard(){
  const entries=config.target_balance
  if(!entries?.length)return ''
  const columns=['清单','提示','合成条数','不同目标 ID','不同目标文字','多次使用的句子','按录音等权','按目标句等权','变化（百分点）']
  const cells=entries.map((t,i)=>`<tr>
    <td>${esc(corpora[t.corpus])}</td><td>${esc(types[t.kind])}</td><td>${nfmt(t.n)}</td>
    <td>${nfmt(t.target_ids)}</td><td>${nfmt(t.distinct)}</td>
    <td>${nfmt(t.repeated)} <button class="link" data-target-row="${i}" title="${esc(t.example)}">最多 ${t.most} 次</button></td>
    <td>${pct(t.recovered,t.n,2)}</td><td>${pct(t.per_text,1,2)}</td>
    <td>${t.difference_pp>0?'+':''}${t.difference_pp.toFixed(2)}</td></tr>`)
  return `<details id="targetBalance" class="details">
    <summary>目标句会重复使用，改成每句等权后结果怎样？</summary>
    ${msg('有些录音使用相同的目标文字。这里仅看带水印的提示，成功要求读对全部 16 位且分数达到 0.01。先让每条录音等权，再将相同目标文字的成功率取平均，让每个不同的目标句等权。')}
    ${table(columns,cells,'target-balance')}
    ${msg('目标 ID 指提供目标文字的语料条目，不同条目可能使用同一段文字。按各条件实际提交合成的文本逐字分组，保留大小写与标点。点「最多 … 次」可查看最常用的一句，并列时取清单首句。检索框内的等号表示精确匹配。')}
    ${msg('这是事后检查，复用全部实测结果，不增加样本。完整分组和行号见 data/f5-target-usage.csv。')}
   </details>`
 }
 function peakPanel(scale){
  const info=scale.level_check
  if(!info)return ''
  const groups=info.groups
  const strata=info.strata.filter(t=>t.kind!=='clean')
  const total=groups.reduce((n,g)=>n+g.flagged,0)
  const head=['清单','有满幅点的输出','满幅点占比','单条最高占比','有提示被裁剪','分段生成','读回提示']
  const rows=groups.map(t=>`<tr><td>${corpora[t.corpus]}</td>
   <td>${nfmt(t.flagged)} / ${nfmt(t.outputs)}</td><td>${pct(t.fullscale_samples,t.samples,5)}</td>
   <td>${pct(t.largest_fraction,1,3)}</td><td>${nfmt(t.shortened_prompts)}</td>
   <td>${nfmt(t.batches_gt_one)}</td><td>${nfmt(t.read_flags)}</td></tr>`)
  return `<details id="levelCheck" class="details">
    <summary>核对波形峰值和提示裁剪　<span class="slight">${nfmt(total)} / ${nfmt(scale.count)} 份输出有满幅采样点</span></summary>
    ${msg('F5 返回浮点波形时，先记录绝对值达到或超过 1 的采样点数，再按统一设置保存 PCM16。满幅点意味着可能发生削波。原始浮点数组未保存。所有文件都保留在主结果中，检测时统一读取保存后的音频。')}
    ${table(head,rows)}
    ${msg('提示裁剪与分段生成来自合成器日志，按输出条目计数。读回提示包括短于 0.5 秒、超过 30 秒或能量很低的生成音。')}
    <div class="row presets"><button class="link" data-expand="fullscale">查看有满幅点的输出</button></div>
    <h3>按同一输入的全部输出分组</h3>
    ${msg('只要同一输入的一路生成音有满幅点，整组归入「有」。下表列出所有带水印的提示条件。分组发生在实测之后，读回率差异不能直接归因于削波。')}
    ${table(['清单','提示','同组满幅点','整串读对','逐位正确','通过分数门槛'],strata.map(t=>`<tr>
       <td>${corpora[t.corpus]}</td><td>${types[t.kind]}</td><td>${t.group==='any'?'有':'无'}</td><td>${t.n?t.exact+' / '+t.n:'—'}</td>
       <td>${pct(t.bit_correct,t.bit_total,2)}</td><td>${t.n?t.above+' / '+t.n:'—'}</td></tr>`))}
   </details>`
 }
 function splitBoard(scope){
  const x=config.libri_split, rows=x?.summary?.filter(t=>t.bucket===scope)
  if(!rows?.length)return ''
  const only=x.design.find(v=>v.split==='test-other'),primary=x.design.find(v=>v.split==='test-clean')
  return `<details class="archive-path" id="libriDesign"><summary>LibriSpeech 提示来自哪些子集？</summary>
   <p class="muted note">实验计划曾将整份清单简写为 test-clean。按实跑清单拆分如下。点击子集名称可检查原音和水印两路。${scope==='expanded'?'此处统计的是两路提示生成的新句。':'此处统计直接写入。'}</p>
   ${table(['提示子集','说话人','录音对','逐位正确','整串正确','整串且过线','原音路过线','水印路过线'],rows.map(t=>`<tr>
    <td><button class="link" data-split="${t.split}" data-scope="${scope}">${t.split}</button></td><td>${t.speakers}</td>
    <td>${nfmt(t.n)}</td><td>${fraction(t)}</td><td>${t.exact} / ${t.n}</td><td>${t.recovered} / ${t.n}</td>
    <td>${t.clean_over} / ${t.n}</td><td>${t.marked_over} / ${t.n}</td></tr>`))}
   <p class="muted note">test-other 仅有 ${esc(only.speakers.join('、'))} 一人的 ${only.n} 句，不能据此比较子集难度。F5 还会借用其他录音的文字作为目标新句。其中 ${primary.text_other} 份 test-clean 提示搭配 test-other 目标文字，${only.text_clean} 份 test-other 提示搭配 test-clean 目标文字。分组以实际提示音为准。</p>
   <p class="small hash">lab/libri.jsonl　SHA-256　${esc(x.manifest)}</p></details>`
 }
 function board(key){
  const suit=config.suite,stats=config.direct.all
  if(key==='scale'&&config.scale){
   const scale=config.scale, combined=scale.direct.all, tableTop=Object.entries(scale.direct)
   const below=tableTop.reduce((count,[name,v])=>name==='all'?count:count+v.exact-v.exact_and_gate,0)
   const trio=Object.entries(scale.transfer)
   const controls=`<div class="row presets"><button class="link" data-expand="all">全部扩展记录</button>${tableTop.length?'<button class="link" data-expand="miss">双路整串失败</button>':''}${trio.length?'<button class="link" data-expand="false">三路改进后仍误认</button>':''}</div>`
   const intro=combined?`${metrics([
     col('克隆逐位正确',pct(combined.rate,1,2),fraction(combined)+' 位'),
     col('克隆整串正确',pct(combined.whole,1,2),den(combined)+' 条'),
     col('整串正确且过线',pct(combined.exact_and_gate,combined.n,2),combined.exact_and_gate+' / '+combined.n+' 条'),
     col('原音提示克隆过线',pct(combined.clean_over,combined.n,2),combined.clean_over+' / '+combined.n+' 条')
    ])}`:''
   const pairs=tableTop.length?`<h3>固定目标句，逐对比较</h3>
    ${table(['提示清单','人数','写入后整串','克隆后整串','克隆逐位','克隆百选一期望错误','整串变化及 95% 区间（百分点）'],tableTop.map(([name,v])=>`<tr>
     <td>${name==='all'?'合并':corpora[name]}</td><td>${v.speakers}</td><td>${v.prompt_exact} / ${v.n}</td><td>${den(v)}</td><td>${fraction(v)}</td>
     <td>${pct(v.far,1,2)}</td><td>${signed(v.delta)} [${signed(v.delta_low)}, ${signed(v.delta_high)}]</td></tr>`))}
    ${below?`<p class="small">有 ${below} 条新句的读回编号与写入值完全相同，存在分数却低于 0.01。
     <button class="link" data-expand="below_gate">查看读对但未过线的录音</button></p>`:''}
    ${combined?msg('按说话人配对重抽 '+nfmt(combined.replicates)+' 次。直接写入和克隆后都读对 '+nfmt(combined.exact_both)+' 条。先对后错 '+combined.lost+' 条，先错后对 '+combined.gained+' 条。带水印提示有 '+combined.trimmed+' 条触发 F5 的超长裁剪，'+combined.multi+' 条目标句分段生成。'):''}`:''
   const trios=trio.length?`<h3>三路克隆的解码与来源匹配</h3>
    ${table(['清单','每类条数','未登记整串正确','已登记整串正确','未登记误认','已登记正确','已登记被拒'],trio.map(([name,v])=>{
     const b=config.open[name].f5,t=b.counts
     const change=k=>t.demo[k]+' → '+t.bit2[k]
     return `<tr><td>${corpora[name]}</td><td>${b.n}</td><td>${den(v.unknown)}</td><td>${den(v.registered)}</td><td>${change('unknown_false')}</td><td>${change('known_hit')}</td><td>${change('known_reject')}</td></tr>`
    }))}
    ${msg('箭头左侧为示例规则，右侧为位差 ≤ 2。英文合并行包含 dev-clean 和 dev-other。切到来源归属页选择「F5 换句克隆」，可查五项结果和代价。')}`:''
   return `<div class="summary-block">${intro}${msg('F5-TTS 复用直接检测和来源归属的提示音。下列扩展实验的 LibriSpeech 文本统一采用第二轮句式。VCTK 和普通话使用原文。每一句的不同提示条件共享目标文本和随机种子，均以 32 步生成，只检测新句。每条记录可以对听提示音、克隆音并查到提示来源。')}${pairs}${splitBoard("expanded")}${trios}${formatBoard()}${factorBoard(config.factor)}${contentBoard()}${pairedBoard()}${targetBoard()}${secondBoard()}${mandarinBoard(config.content)}${referenceBoard(config.reference,table)}${peakPanel(scale)}${controls}</div>`
  }
  if(key==='direct'){
   return `<div class="summary-block">${metrics([
    col('读对的位',pct(stats.rate,1,2),nfmt(stats.correct)+' / '+nfmt(stats.total)+' 位'),
    col('整串完全正确',pct(stats.whole,1,2),nfmt(stats.exact)+' / '+nfmt(stats.n)+' 条'),
    col('原音分数过线',pct(stats.clean_over,stats.n,2),nfmt(stats.clean_over)+' / '+nfmt(stats.n)+' 条'),
    col('百选一期望错误',pct(stats.far,1,2),nfmt(stats.far_n)+' 份独立候选库')
   ])}
   ${table(['清单','说话人','输入时长','逐位正确','整串正确','水印过线','原音过线','百选一期望错误'],Object.entries(config.direct).map(([key,r])=>`<tr>
    <td>${key==='all'?'合并':corpora[key]}</td><td>${r.speakers}</td><td>${r.input_hours.toFixed(2)} h</td><td>${fraction(r)}</td><td>${den(r)}</td><td>${r.over} / ${r.n}</td><td>${r.clean_over} / ${r.n}</td><td>${pct(r.far,1,2)}</td></tr>`))}
    ${msg('本表只做直接写入。原音过线指无水印录音的存在分数 ≥ 0.01。百选一在真值和 99 个干扰编号中比较逐位距离，并列时平均分配命中概率，独立于存在分数。')}
    ${assignmentPanel(stats)}
    ${splitBoard('direct')}
    ${msg('小样本单列，'+suit.source.n+' 条中有 '+config.overlap_small_direct+' 条与上表输入相同。每条单独测原音、无水印重建和水印重建。三个克隆器横向对照只取其中的 8 人。F5 扩展另列。')}</div>`
  }
  if(key==='edit'){
   const methods=[...new Set(suit.edits.map(r=>r.method))]
   const fx=[...new Set(suit.edits.map(r=>r.effect))]
   if(!fx.length)return msg('未加载编辑实验记录。')
   return `<div class="lab-space">
     ${table(['条件',...methods.map(m=>m+(m==='Timbre'?' · 10 位':' · 16 位'))],fx.map(effect=>`<tr>
      <td>${measures[effect]}</td>${methods.map(method=>{
       const s=suit.edits.find(r=>r.method===method&&r.effect===effect)
       return `<td title="读对 ${fraction(s)} 位，未返回载荷 ${s.missing} 条">${cellRate(s)}<span class="slight"> · ${den(s)} ${s.missing?' · 缺 '+s.missing:''}</span></td>`
      }).join('')}</tr>`))}
     ${msg('单元格显示逐位准确率、整串正确条数和未返回载荷数。未返回载荷计入整串失败，不进逐位分母。批量实验的参数见表，工作台可另选处理条件。')}
     <h3 class="lab-space">同一批录音的客观音质</h3>
     ${suit.quality.length?table(['对比方法','录音数','宽带 PESQ','STOI','SI-SNR / dB'],suit.quality.map(q=>`<tr><td>${esc(q.method)}</td><td>${q.n}</td><td>${fm(q.pesq)}</td><td>${fm(q.stoi)}</td><td>${fm(q.si)}</td></tr>`)):msg('未加载客观音质记录。')}
     ${msg('相对未处理原音计算，16 kHz，截到较短长度，不做时间平移。仅展示客观指标。盲听包未收集听众评价，暂无主观分数。')}
    </div>`
  }
  if(key==='layers'){
   if(!config.mechanism)return msg('未加载分层实验记录。')
   const log=config.mechanism.log
   return `<div class="lab-space">
    ${msg('在相同的公开权重和分词器上，重新实现写入和读取过程。逐项控制哪些层参与水印注入，其他层保留原有表示。下表只改推理，没有重新训练模型。')}
    ${table(['注入范围','层号（从 1 开始）','分数过线','逐位正确','逐位准确率','整串正确','平均 SI-SNR / dB'],
      Object.entries(config.mechanism.conditions).map(([k,r])=>`<tr><td>${levels[k]}</td>
       <td>${r.active.map(x=>x+1).join(' · ')||'—'}</td><td>${r.over} / ${r.n}</td><td>${fraction(r)}</td>
       <td>${cellRate(r)}</td><td>${den(r)}</td><td>${fm(r.mean_si)}</td></tr>`))}
    ${msg('第 1 层对应语义，第 2 至 8 层对应声学残差。代码和导出记录中的下标从 0 开始。只重建不写入时不设真值。可在「水印工作台 → 分层对照」用新录音选择写入位置。')}
    <div class="notice-card">全声学层的写入与作者实现逐项核对。${log.same_pcm} 条 WAV 逐字节一致，同一输入有 ${log.same_pred} 条解码位串一致。最大波形绝对差 ${log.max_float_delta}，最大帧分数绝对差 ${log.max_frame_delta}。</div></div>`
  }
  if(key==='repeat')return repeatView()
  if(key==='spectra')return `<div id="spectra" class="lab-space"></div>`
 }
 async function spectra(host){
  if(!host)return
  const persons=await getJSON('/api/rows?bucket=suite&family=edit&kind=identity&method=VoiceMark')
  if(!persons.rows.length){host.innerHTML=msg('未加载所需音频清单。');return}
  host.innerHTML=`<div class="spread picker"><p>原音与四种水印输出　<span class="small">16 kHz · 32 ms Hann 窗 · 统一 −90 至 0 dB</span></p><select class="input" id="specID" aria-label="频谱对照录音">${opt(Object.fromEntries(persons.rows.map(r=>[r.id,r.id])),state.specID||'')}</select></div>
   <div id="spectracks"></div>${msg('横轴是整段录音的相对时间，纵轴是频率。频率与色阶固定。检测读数可通过“详情”核对。')}`
  const refresh=async()=>{
   const word=state.specID=$('#specID').value
   const target=$('#spectracks')
   target.innerHTML=msg('正在计算本机频谱…')
   try{
    const out=await getJSON('/api/rows?'+param({bucket:'suite',q:word,limit:100}))
    if(state.specID!==word||!target.isConnected)return
    const list=['Original','VoiceMark','AudioSeal','Timbre','WavMark'].map(m=>out.rows.find(r=>r.id===word&&r.method===m&&(m==='Original'?r.family==='source':r.family==='edit'&&r.kind==='identity')))
    if(!list.every(Boolean))throw Error('录音集合不全，不绘制缺失项。')
    target.innerHTML=list.map(r=>`<div class="spec-line">
      <div><h3>${r.method==='Original'?'原音':esc(r.method)}</h3><span class="small mono"></span></div>
      <audio controls preload="metadata" src="${localWave(r.sha256)}"></audio>
      <canvas aria-label="${esc(r.method)}频谱"></canvas>${dataButton(r,'详情')}</div>`).join('')
    bindRecords(target,list)
    await Promise.all(list.map(async(r,i)=>{
     const part=target.children[i]
     const data=await getJSON('/api/spectrum/'+r.sha256)
     if(!part.isConnected||state.specID!==word)return
     const can=part.querySelector('canvas')
     part.querySelector('.small').textContent=data.seconds.toFixed(2)+' s'
     const paint=()=>{if(can.isConnected)preview(can,data,'spec')}
     paint();new ResizeObserver(paint).observe(can)
    }))
   }catch(e){if(state.specID===word)target.innerHTML=msg(esc(e.message))}
  }
  $('#specID').onchange=refresh
  await refresh()
 }


 async function records(host){
  state.r=state.r||{bucket:'direct',q:'',show:'',panel:'direct',start:0,filter:{}}
  const r=state.r,groups=Object.fromEntries(Object.entries(classes).filter(([k])=>config.groups[k]))
  const total=config.rows,packed=options.health?.()
  host.innerHTML=heading('实验数据检索','从汇总定位到逐条音频，查看输入、读回位串、分数、摘要和失败记录。',badge(nfmt(total)+' 条观测','lilac'))+
   tracePanel(config)+`<div class="panel">
    <div class="spread lab-tabs"><h2>实验总览</h2>${toggle(config.scale?{...tabLabels,scale:'F5 扩展'}:tabLabels,r.panel,'board')}</div>
    <div id="board"></div>
   </div>
   ${packed&&!packed.audio?`<div class="notice-card lab-space">当前目录仅随源码附带 ${nfmt(packed.compact)} 份精选录音。使用「随源码附带音频」筛选可以试听的记录。完整回放请还原 05 包。</div>`:''}
   <div class="panel lab-space library">
    <div class="spread title-line"><h2>逐条记录</h2><a class="outline" id="csv" download="VoiceMark.csv">${icon('download')}导出筛选结果</a></div>
    <div class="row presets">
     <span class="small">案例定位</span>
     <button class="link" id="exampleA">4507 · 直接写入</button>
     <button class="link" id="exampleB">1995 · CosyVoice 改句式</button>
     <button class="link" id="exampleC">WavMark 未返回</button>
     <button class="link" id="exampleD">未登记仍被误认</button>
    </div>
    <div class="row query">
     <select id="scope" class="input" aria-label="实验范围">${opt({...groups,all:'全部观测'},r.bucket)}</select>
     <label class="input search">${icon('search')}<input type="search" placeholder="录音 ID、说话人、位串、SHA-256" value="${esc(r.q)}" id="q" maxlength="512" title="用 wm= 加位串只查写入值。用 = 加完整目标句精确检索 F5 输出。" aria-label="搜索记录"></label>
     <select id="filter" class="input" aria-label="解码结果">${opt({'':'全部结果',...(packed?.archive?{archive:'与原表读回不同'}:{}),available:'随源码附带音频',asr:'主转写与原文有差异',asr_disagree:'两套英文转写不同',upper_disagree:'首轮两套转写不同',camp:'同人检索未命中',below_gate:'F5 双路整串正确但未过线',fullscale:'F5 输出有满幅点',format:'两轮英文文本对照',fewer:'调整后词错数减少',more:'调整后词错数增加',lost:'调整后编号由通过变失败',joint:'F5 编号与语音均通过',recovered_only:'F5 仅编号通过',speech_only:'F5 仅语音通过',error:'整串失败（含未返回）',missing:'未返回载荷',gate:'分数过线',change:'两种归属不同',false:'改进规则仍误认'},r.show)}</select>
     <button id="reset" class="link">清空筛选</button>
    </div>
    <div class="row compact" id="filters"></div>
    <div class="spread" id="counts"></div><div id="list"></div>
    <div class="spread pagination"><span class="muted" id="range" aria-live="polite"></span><div class="row compact">
     <button id="first" class="outline">首页</button>
     <button class="outline" id="previous" aria-label="上一页">${icon('left')}</button>
     <input class="input mono" type="number" id="jump" min="1" aria-label="输入页码并回车">
     <span class="small mono" id="pageNum"></span>
     <button class="outline" id="next" aria-label="下一页">${icon('right')}</button>
     <button id="last" class="outline">末页</button></div>
    </div>
    ${msg('每行是一个实验条件，同一输入可产生多行。保存位串时建议导出记录详情里的 JSON。用电子表格打开 CSV 时将编号列指定为文本以保留前导零。')}
   </div>
   <div class="panel lab-space wording"><h3>清单口径</h3>
    <p>${config.trial_unique.toLocaleString('en-US')} 条不同录音用于直接写入或配对来源评估。模型对照另列 ${config.suite.rows} 条观测，其中 ${config.suite.clone_count} 条为克隆输出，${config.suite.only_wave} 条只有音频，${config.suite.no_payload} 条未返回载荷。音质评估和分层实验均复用输入。</p>
    ${config.scale?`<p>F5 扩展复用已有输入，双路生成 ${nfmt(config.scale.pairs)} 条，三路生成 ${nfmt(config.scale.triples)} 条。各条只含新句。不能把复用录音当作新增说话人。</p>`:''}
    ${config.registry?`<p>固定百标签库另做 ${nfmt(config.registry.records)} 条检测。复用 VCTK 的 1,000 条输入，不增加独立录音数。</p>`:''}
    <p>来源于本机完成的推理。公开权重没有重新训练。试验抽样、结果生成和逐条核验的命令见项目 README。</p></div>`
  activateTrace(host.querySelector('#traceCard'),config,table,proof)
  const limit=12
  let serial=0,timer,facets=0
  const refreshBoard=()=>{
   const el=$('#board');el.innerHTML=board(r.panel)
   if(r.panel==='direct')activateAssignments(el.querySelector('#assignmentPanel'),config.direct.all,table,truth=>{
    go('direct','wm='+truth,'',{kind:'marked'})
    $('#counts').scrollIntoView({block:'center'})
   })
   el.querySelectorAll('[data-split]').forEach(btn=>btn.onclick=()=>{
    go(btn.dataset.scope,'','',{libri_split:btn.dataset.split})
    $('#counts').scrollIntoView({block:'center'})
   })
   el.querySelectorAll('[data-target-row]').forEach(btn=>btn.onclick=()=>{
    const t=config.target_balance[Number(btn.dataset.targetRow)]
    go('expanded','='+t.example,'',{corpus:t.corpus,kind:t.kind})
    $('#counts').scrollIntoView({block:'center'})
   })
   el.querySelectorAll('[data-second-row]').forEach(btn=>btn.onclick=async()=>{
    const index=Number(btn.dataset.secondRow),h=btn.dataset.secondWave
    try{
     const res=await getJSON('/api/rows?'+param({start:index-1,limit:1}))
     const item=res.rows[0]
     if(!item||item.row!==index||![item.sha256,item.upper_wave].includes(h))throw Error('录音摘要与转写清单不一致')
     const upper=h===item.upper_wave
     if(!btn.isConnected)return
     proof(item)
     if(upper)$('#originalFormat').open=true
     const check=$('#modalContent .second-detail[data-round="'+(upper?'upper':'main')+'"]')
     if(!check)throw Error('没有找到该段转写')
     check.scrollIntoView({block:'center'})
    }catch(e){toast(e.message)}
   })
   el.querySelectorAll('[data-second-filter]').forEach(btn=>btn.onclick=()=>{
    const name=btn.dataset.secondFilter
    go(name==='upper_disagree'?'expanded':'all','',name)
    $('#counts').scrollIntoView({block:'center'})
   })
   if(r.panel==='scale')activateReference(el.querySelector('#referenceBoard'),config.reference,hasWave,proof)
   if(r.panel==='scale')activateMandarin(el.querySelector('#mandarinAudit'),config.content,table,hasWave,proof)
   if(r.panel==='scale')activateFactor(el.querySelector('#factorBoard'),config.factor,!!packed?.audio)
   if(r.panel==='scale')el.querySelectorAll('[data-expand]').forEach(btn=>btn.onclick=()=>{const p=btn.dataset.expand;go('expanded','',p==='miss'?'error':['false','asr','camp','below_gate','fullscale','joint','recovered_only','speech_only','format','fewer','more','lost'].includes(p)?p:'',p==='miss'?{family:'f5pair',kind:'marked'}:p==='false'?{family:'f5trio'}:{});$('#counts').scrollIntoView({block:'center'})})
   if(r.panel==='repeat')el.querySelectorAll('[data-inspect]').forEach(btn=>btn.onclick=()=>{
    const uid=btn.dataset.inspect
    if(uid==='p268_327')go('direct',uid)
    else {
     const found=config.consistency.conflicting_reads[0]
     if(found?.length)getJSON('/api/rows?bucket=direct&kind=clean&q='+encodeURIComponent(uid)).then(resp=>go('all',resp.rows[0]?.sha256||uid)).catch(e=>toast(e.message))
     else go('all',uid)
    }
    $('#counts').scrollIntoView({block:'center'})
   })
   if(r.panel==='repeat'){
     const target=el.querySelector('#repeats')
     if(target&&config.audio_controls)showRepeats(target,config.audio_controls,!!packed?.archive).catch(e=>{target.textContent=e.message})
     if(packed?.archive)archived.summary(el.querySelector('#archiveSummary'),proof,()=>{go('all','','archive');$('#counts').scrollIntoView({block:'center'})})
    }
   if(r.panel==='spectra')spectra($('#spectra')).catch(e=>toast(e.message))
  }
  refreshBoard()
  host.querySelectorAll('[data-board]').forEach(b=>b.onclick=()=>{
   r.panel=b.dataset.board
   host.querySelectorAll('[data-board]').forEach(t=>{const on=t===b;t.classList.toggle('active',on);t.setAttribute('aria-pressed',String(on))})
   refreshBoard()
  })
  const update=async(start=0)=>{
   r.start=start
   const token=++serial
   const args={bucket:r.bucket,q:r.q,show:r.show,...r.filter}
   const root=$('#list')
   root.inert=true
   root.setAttribute('aria-busy','true')
   $('#csv').href='/api/rows.csv?'+param(args)
   try{
    const res=await getJSON('/api/rows?'+param({...args,start,limit}))
    if(token!==serial)return
    const last=Math.max(0,Math.ceil(res.total/limit)-1)*limit
    if(r.start>last)return update(last)
    const pages=last/limit+1
    const range=res.total?(nfmt(start+1)+' – '+nfmt(Math.min(start+limit,res.total))+' / '+nfmt(res.total)):'没有匹配的记录'
    $('#counts').innerHTML=`<b>${nfmt(res.total)} 条符合条件</b><span class="small">每页 ${limit} 条</span>`
    $('#pageNum').textContent=' / '+pages
    $('#range').textContent=range
    $('#jump').value=start/limit+1;$('#jump').max=pages
    $('#previous').disabled=$('#first').disabled=!start
    $('#next').disabled=$('#last').disabled=start>=last
    const change=delta=>{update(delta);$('#counts').scrollIntoView({block:'nearest'})}
    $('#first').onclick=()=>change(0)
    $('#last').onclick=()=>change(last)
    $('#previous').onclick=()=>change(Math.max(start-limit,0))
    $('#next').onclick=()=>change(Math.min(start+limit,last))
    $('#jump').onkeydown=e=>{if(e.key==='Enter')change(Math.max(0,Math.min(last,(Math.round(+e.target.value)-1)*limit)))}
    root.innerHTML=res.rows.length?table(['#','录音与实验','方法与条件','写入位串','读出位串','存在分数¹','结果',''],res.rows.map(v=>`<tr>
     <td class="slight">${v.row}</td>
     <td><b class="mono">${esc(v.id)}</b><small>${classes[v.bucket]} · ${esc(corpora[v.corpus]||v.corpus)}</small></td>
     <td>${esc(v.method)}<small>${esc(how(v))}</small></td>
     <td class="mono">${bits(v.truth)}</td>
     <td class="mono">${bits(v.pred)}</td><td>${score(v.score)}</td>
     <td>${bitstatus(v)}${isExperiment(v)?`<small>${esc(binding(v.new))}</small>`:''}</td>
     <td>${dataButton(v,'详情')}</td></tr>`),'records-table')+msg('¹ VoiceMark 使用 0.01 存在门槛。其他模型的分数定义不同，不跨模型比较。'):'<div class="no-results">未匹配到记录，试试清空筛选条件。</div>'
    bindRecords(root,res.rows)
   }catch(e){if(token===serial)root.textContent=e.message}
   finally{
    if(token===serial){
     root.inert=false
     root.setAttribute('aria-busy','false')
    }
   }
  }
  const filters=async()=>{
   const token=++facets
   const opts=await getJSON('/api/facets?bucket='+r.bucket)
   if(token!==facets)return
   const titles={corpus:'清单',libri_split:'LibriSpeech 提示子集',sentence_split:'目标文字子集',chain:'传输条件',family:'实验类型',method:'方法',engine:'克隆器',kind:'条件'}
   $('#filters').innerHTML=Object.entries(opts).filter(([k,v])=>v.length>1||r.filter[k]).map(([k,vs])=>
    `<select class="input" aria-label="${titles[k]}" data-key="${k}">${opt({'':'全部'+titles[k],...Object.fromEntries(vs.map(x=>[x,k==='engine'?x:k==='kind'&&x==='original'?'原音或原句式':rowNames[x]||x]))},r.filter[k]||'')}</select>`).join('')
   $('#filters').querySelectorAll('select').forEach(el=>el.onchange=()=>{
    r.filter[el.dataset.key]=el.value
    update()
   })
  }
  function go(bucket,q='',show='',filter={}){
   clearTimeout(timer)
   Object.assign(r,{bucket,q,show,filter})
   $('#q').value=q;$('#filter').value=show;$('#scope').value=bucket
   filters().catch(e=>toast(e.message));update()
  }
  $('#q').oninput=e=>{r.q=e.target.value;clearTimeout(timer);timer=setTimeout(()=>update(),205)}
  $('#scope').onchange=e=>go(e.target.value,r.q,'')
  $('#filter').onchange=e=>{r.show=e.target.value;if(r.show==='asr_disagree'&&!['suite','expanded','all'].includes(r.bucket))go('all',r.q,r.show);else if(['below_gate','fullscale','joint','recovered_only','speech_only','format','fewer','more','lost','upper_disagree'].includes(r.show)&&r.bucket!=='expanded')go('expanded',r.q,r.show);else if(r.show==='archive'&&!['suite','direct','all'].includes(r.bucket))go('all',r.q,r.show);else if(['change','false'].includes(r.show)&&!['open','expanded','registry','all'].includes(r.bucket))go('open',r.q,r.show);else update()}
  $('#reset').onclick=()=>go('all')
  $('#exampleA').onclick=()=>go('suite','4507-16021-0051','',{kind:'wm_identity'})
  $('#exampleB').onclick=()=>go('suite','1995-1836-0000','',{corpus:'sentences/cosy8',method:'VoiceMark'})
  $('#exampleC').onclick=()=>go('suite','','missing',{method:'WavMark'})
  $('#exampleD').onclick=()=>go('open','','false',{kind:'unknown'})
  await Promise.all([filters(),update(r.start)])
  if(state.jumpRecords){state.jumpRecords=false;$('#counts').scrollIntoView({block:'center'})}
 }

 function repeatView(){
  const results=config.rechecks||{}
  const same=Object.values(results.independent||{})
  const r=results.layers, o=results.open, pairs=Object.values(results.fixed_wav||{})
  if(!r&&!same.length&&!o)return msg('没有加载附加复验数据。')
  const sum=key=>same.reduce((x,y)=>x+y[key],0),frac=(x,n)=>nfmt(x)+' / '+nfmt(n)
  let html='<div class="lab-space">'
  if(same.length){
   html+='<h3>同一环境，换用独立的写入和读取实现</h3>'
   html+=msg('主实验由作者发布的模型计算。附加复验从原始语料重新预处理并写入，逐份文件核对，同时从每段留存 WAV 独立读出。两条路径共享同一个语音编解码器和已校验的预训练张量。')
   html+=metrics([col('重新写入的音频',nfmt(sum('writes')),'不含转码和无水印原音'),
        col('字节完全相同',pct(sum('same_wav'),sum('writes'),2),frac(sum('same_wav'),sum('writes'))+' 份 WAV'),
        col('独立复检位串相同',pct(sum('same_payload'),sum('reads'),2),frac(sum('same_payload'),sum('reads'))+' 条'),
        col('复检过线判定相同',pct(sum('same_gate'),sum('reads'),2),frac(sum('same_gate'),sum('reads'))+' 条')])
   html+=table(['来源','原音一致','重新写入一致','读出位串一致','门槛判定一致','最大分数绝对差'],Object.entries(results.independent).map(([k,v])=>`<tr>
    <td>${esc(corpora[k]||k)}</td><td>${frac(v.same_clean,v.inputs)}</td><td>${frac(v.same_wav,v.writes)}</td>
    <td>${frac(v.same_payload,v.reads)}</td><td>${frac(v.same_gate,v.reads)}</td><td>${v.max_score_delta.toPrecision(4)}</td></tr>`))
  }
  const device=e=>(e.device==='cpu'?'CPU':(e.gpu||e.device))+' · Torch '+e.torch
  if(r){
   html+='<h3 class="lab-space">两套环境的分层实验</h3>'
   html+=table(['运行环境','两种实现写入相同','同一输入读出相同','最大波形绝对差','最大帧分数差'],[r.first,r.second].map(v=>
     `<tr><td>${esc(device(v.device))}</td><td>${frac(v.same_pcm,v.records)}</td><td>${frac(v.same_pred,v.records)}</td><td>${v.max_float_delta}</td><td>${v.max_frame_delta}</td></tr>`))
   html+=msg('上表每行内部都在同一设备上比对两种实现。跨行比较时，设备和 PyTorch 版本同时变化。两套环境各自生成并检测全部 '+r.n+' 个条件，音频文件逐字节相同 '+r.same_file+' 个，位串相同 '+r.same_payload+' 个，过线判定相同 '+r.same_gate+' 个。')
  }
  if(pairs.length){
   const label=x=>x==='cpu'?'CPU':'GPU'
   html+='<h3 class="lab-space">锁定音频文件，只更换读取环境</h3>'
   html+=table(['来源','生成环境','交叉读取','位串相同','门槛判定相同','最大分数差'],pairs.map(v=>
     `<tr><td>${v.source.endsWith('/open')?'十标签复验':'分层干预'}</td><td>${label(v.encoder)}</td><td>${label(v.reader)}</td><td>${frac(v.same_pred,v.count)}</td><td>${frac(v.same_gate,v.count)}</td><td>${v.max_score_delta.toPrecision(4)}</td></tr>`))
   html+=msg('按 SHA-256 确认两次解码读取同一文件。小的分数差可能使接近 0.01 的样本改变是否过线。')
  }
  if(o){
   html+='<h3 class="lab-space">开发集 640 句，重新生成并检测</h3>'
   html+=table(['环境','匹配规则',...Object.values(labels)],[o.first,o.second].flatMap(v=>['demo','bit2'].map(k=>`<tr><td>${esc(device(v.device))}</td><td>${names[k]}</td>${Object.keys(labels).map(col=>`<td>${v.counts[k][col]}</td>`).join('')}</tr>`)))
   html+=msg('三路合计 '+nfmt(o.n)+' 份录音，两套环境的结果有 '+nfmt(o.same_payload)+' 份位串相同，'+nfmt(o.same_demo)+' 份示例归属相同，'+nfmt(o.same_bit2)+' 份改进归属相同。两次复验使用同一批输入，样本数不会因此翻倍。')
  }
  if(config.suite_read){
   const audit=config.suite_read
   html+='<h3 class="lab-space">保留原始 WAV，重新检测四种方法</h3>'
   html+=msg('使用 '+audit.threads+' 线程 CPU 读回 '+audit.rows+' 份录音，位串或未返回状态一致 '+audit.same+' 份。VoiceMark 用工作台的独立实现，其他方法重新加载对应检测器。')
   html+=table(['检测器','读回一致','两次均未返回','原门槛结果相同','最大分数差'],audit.groups.map(v=>`<tr><td>${v.detector}</td><td>${frac(v.same,v.n)}</td><td>${v.both_missing}</td><td>${v.same_gate==null?'—':frac(v.same_gate,v.n)}</td><td>${v.max_delta==null?'—':v.max_delta.toPrecision(4)}</td></tr>`))
   html+=msg('仅 VoiceMark 使用 0.01 门槛。全表见 suite-blind-check.csv。未返回载荷即使两次状态一致，仍按整串失败计算。')
  }
  if(config.consistency){
   const audit=config.consistency
   html+='<h3 class="lab-space">相同文件、相同分数与重复读数</h3>'
   html+=msg('全部 '+nfmt(audit.n)+' 条主观测对应 '+nfmt(audit.files)+' 个不同的 WAV 摘要。有 '+audit.shared_groups+' 组摘要被多次使用，同一检测器读回不一致 '+audit.conflicting_reads.length+' 组。VoiceMark 过线情况不同 '+audit.conflicting_gates.length+' 组。')
   html+=msg('不同文件出现完全相同的浮点分数共 '+audit.exact_score_groups+' 组，包括分数恰为 0 或 1 的 '+audit.zero_or_one+' 组。同一克隆条件与方法下，重复位串有 '+audit.repeated_clone_groups+' 组。详见 same-wave.csv、same-score.csv 与相应逐条记录。')
   if(audit.example_duration)html+=msg('p268_327 的新一轮整句用时为 '+audit.example_duration.seconds.toFixed(4)+' 秒，在本轮 VCTK 中按耗时从长到短排第 '+audit.example_duration.rank+'。本轮计时无法证明旧计时异常的原因。')
   html+='<div class="row presets"><button class="link" data-inspect="2300-131720-0041">同一原音的两种读数</button><button class="link" data-inspect="p268_327">核对 VCTK 用时</button></div>'
  }
  html+='<div id="repeats"></div><div id="archiveSummary"></div>'
  return html+msg('附加复验不重复计入主实验分母。可在 data 目录中核查 implementation.csv、devices-layers.csv 及设备复验表。')+'</div>'
 }


 return {show}
}
