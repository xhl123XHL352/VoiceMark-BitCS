import {$,all,esc,icon,bits,score,pct,nfmt,diff,badge,bitrow,modal,toast,getJSON,save,asBlob,localWave,compact,link,bindFns} from './ui.js'
import {player,decodeAudio,microphone} from './audio.js'
import {research} from './research.js'
import {setupLayers,layerMask,chooseLayers,layerResults} from './layers.js'
import {registryView} from './registry.js'

for(const e of all('[data-i]'))e.outerHTML=icon(e.dataset.i)
const panel=player()
import {alignment} from './alignment.js'
setupLayers()
const MODES={layers:['layers','开始分层对照'],pair:['branch','开始三路对照'],embed:['write','写入并检测'],detect:['scan','检测水印'],edit:['sliders','处理并检测'],clone:['mic2','写入、克隆并检测']}
const TITLES={layers:'分层对照',pair:'三路归属对照',embed:'写入水印',detect:'独立检测',edit:'音频处理',clone:'现场克隆'}
const TRACK={reconstructed:'只重建',selected:'自选层',clean:'原音',unknown:'未登记',registered:'已登记',clean_opus:'原音 · Opus',unknown_opus:'未登记 · Opus',registered_opus:'已登记 · Opus',source:'原音',marked:'带水印',tested:'检测输入',before:'处理前',clone:'合成新句'}
const STEP={quantize:'按 8 层量化，计算逐层改变量',reconstruct:'合成并分别检测三路重建音频',reference:'与作者实现核对标准写入和读取',unknown:'写入并读回未登记编号',registered:'写入并读回已登记编号',transcode:'三路分别做 Opus 转码与检测',wait:'等待推理引擎',read:'校验并转换音频',clean:'检测原始波形',embed:'写入 16 位水印',edit:'处理音频',decode:'重新读取波形并解码',verify_clone:'从合成的新句中解码',audit:'独立识别原音和新句，比较音色',load_f5:'校验并加载 F5-TTS',synthesize:'正在合成新句'}
const REASONS={low:'分数低于门槛',far:'超过允许位错',tie:'最近标签并列',accepted:'唯一匹配'}
let config,mode='embed',file,example,decoded,output,selected=0,history=[],busy=false,recording=null,version=0,receiving=false
const labels=()=>Object.entries(config?.labels||{})
const value=()=>$('#bits').value.replace(/\s+/g,'')
function valid(){return /^[01]{16}$/.test(value())}
function expected(){return (mode==='layers'||mode==='pair'||mode==='embed'||mode==='clone'||$('#hasExpected').checked)?value():''}
function alertText(txt=''){
 $('#notice').hidden=!txt;$('#notice').textContent=txt
}
function pauseOther(except){
 for(const a of all('audio'))if(a!==except)a.pause()
}
document.addEventListener('play',e=>{if(e.target instanceof HTMLAudioElement)pauseOther(e.target)},true)
$('#dismiss').onclick=()=>$('#modal').close()
$('#modal').onclose=()=>{if(!$('#modal').open)$('#modalContent').innerHTML=''}
$('#modal').onclick=e=>{const rect=$('#modal').getBoundingClientRect();if(e.clientX<rect.left||e.clientX>rect.right||e.clientY<rect.top||e.clientY>rect.bottom)$('#modal').close()}
function status(){
 const write=mode==='layers'||mode==='pair'||mode==='embed'||mode==='clone'
 const combo=labels().find(v=>v[1]===value())
 $('#labelSelect').value=combo?.[1]||'custom'
 $('#bitsLen').textContent=value().length+' / 16'
 $('#bitsLen').classList.toggle('bad',!valid())
 $('#bitHelp').textContent=!valid()?'请填写 16 位 0 或 1':!write?'只在读出后计算相差位数':combo?'可直接修改编号':'未登记编号，仅核对读回结果'
 $('#bitBlock').hidden=!write&&!$('#hasExpected').checked
 const pairing=mode==='pair',outside=$('#unknown').value.replace(/\s/g,''),validOther=/^[01]{16}$/.test(outside)&&!labels().some(x=>x[1]===outside)
 $('#unknownHelp').textContent=validOther?'该编号在十个登记标签之外。':'请填写一个未登记的 16 位二进制编号。'
 $('#unknownHelp').classList.toggle('bad',!validOther)
 $('#labelCaption').textContent=pairing?'已登记编号':'水印编号'
 $('#labelSelect option[value="custom"]')?.toggleAttribute('disabled',pairing)
 $('#random').hidden=pairing
 $('#bits').readOnly=pairing
 if(pairing)$('#bitHelp').textContent='从上方列表选择一个已登记标签'
 $('#record').disabled=busy||receiving||!config
 $('#loadLayerExample').disabled=$('#loadAcceptance').disabled=busy||!!recording||receiving||!config?.acceptance
 const conf=mode==='clone'&&!config?.clone||pairing&&(!validOther||!combo)
 $('#execute').disabled=!file||busy||!!recording||!config||receiving||(!$('#bitBlock').hidden&&!valid())||conf
 $('#execute').innerHTML=busy?'<span class="spinner"></span>正在运行':`${icon(MODES[mode][0])}<span>${MODES[mode][1]}</span>${icon('right')}`
}
function setBits(x){
 $('#bits').value=bits(x);status()
}
$('#bits').oninput=e=>{
 const x=e.target.value
 if(/^[01\s]{16,}$/.test(x)&&x.replace(/\s/g,'').length===16&&e.target.selectionStart===x.length)
  e.target.value=bits(x.replace(/\s/g,''))
 status()
}
$('#labelSelect').onchange=e=>{
 if(e.target.value==='custom'){
  $('#bits').value=''
  $('#bits').focus()
  status()
 }else setBits(e.target.value)
}
$('#hasExpected').onchange=status
function randomOutside(){
 let s
 do{s=crypto.getRandomValues(new Uint16Array(1))[0].toString(2).padStart(16,'0')}while(labels().some(v=>v[1]===s))
 return s
}
$('#random').onclick=()=>setBits(randomOutside())
$('#pairRandom').onclick=()=>{$('#unknown').value=bits(randomOutside());status()}
$('#unknown').oninput=status
$('#copy').onclick=async()=>{
 try{await navigator.clipboard.writeText(value());toast('已复制编号')}
 catch{$('#bits').select();toast('可用 Ctrl+C 复制编号')}
}
function idle(){
 $('#tracks').hidden=true
 $('#results').innerHTML=`<div class="spread"><h2>解码结果</h2>${badge('等待运行','pale')}</div>
 <div class="empty-seq" aria-hidden="true">${bitrow(null)}</div>
 <p class="muted">${mode==='layers'?'选择写入层。只重建、标准写入和自选写入共用同一组潜变量。可逐个试听，并核对标准路径与作者实现的差异。':mode==='pair'?'使用同一句原音，分别写入库外和库内编号，三份音频独立检测。试听每路结果，对照两种匹配规则的正确归属、误认与拒绝。':mode==='clone'?'选择带有准确转写的授权录音。系统会先写入水印，再用带水印的声音合成新句，检测水印能否保留。':mode==='edit'?'比较处理前后两次解码，可用带水印的文件测试转码、滤波与噪声的影响。':mode==='detect'?'独立检测不会写入任何信息。可以从任意来源上传音频，查看水印信号和候选编号。':'运行后可逐位对照写入和读回的编号，并切换原音和带水印版本试听。'}</p>
 <div class="result-hint">${[['level','水印存在分数','全句逐帧均值'],['fingerprint','16 位解码','保留前导零'],['target','来源匹配','10 个登记标签']].map(([i,h,p])=>`<div><span class="symbol">${icon(i)}</span><div><strong>${h}</strong><small>${p}</small></div></div>`).join('')}</div>`
}
function reset(){
 output=null;idle()
 if(file&&decoded){
  panel.set('wave')
  panel.show({...decoded,blob:file,name:file.name,title:example?(example.key==='mandarin'?example.ref:example.label+' · '+example.id):file.name,subtitle:'输入音频'+(example?'   /   '+(example.key==='mandarin'?'FLEURS':example.key==='british'?'VCTK':'LibriSpeech'):''),type:file.name.split('.').pop().toUpperCase()})
 }
}
function choose(m){
 if(busy||recording||!MODES[m])return
 const was=mode
 mode=m;alertText()
 all('[data-act]').forEach(b=>{
  b.classList.toggle('chosen',m===b.dataset.act)
  b.setAttribute('aria-pressed',String(m===b.dataset.act))
 })
 $('#payloadBlock').hidden=!['embed','clone','pair','layers'].includes(m)
 $('#layersBlock').hidden=m!=='layers'
 $('#pairBlock').hidden=m!=='pair'
 if(m==='pair'&&config){
  if(!labels().some(x=>x[1]===value()))setBits(config.labels.VoiceMark)
  if(!$('#unknown').value)$('#unknown').value=bits(randomOutside())
  $('#pairOpusLabel').hidden=!config.effects.opus24
 }
 $('#effectBlock').hidden=m!=='edit'
 $('#blindBlock').hidden=!['detect','edit'].includes(m)
 $('#cloneBlock').hidden=m!=='clone'
 if(was!==m)$('#hasExpected').checked=false
 if(m==='clone'&&config&&!config.clone)alertText('当前版本缺少 F5-TTS 的实验包。请使用完整版本，或到克隆对照中试听。')
 reset();status()
}
all('[data-act]').forEach(b=>b.onclick=()=>choose(b.dataset.act))
async function useFile(input,info=null){
 if(busy||recording)return
 alertText()
 if(!input||input.size===0||input.size>24*1024*1024){alertText('请选择 0 至 24 MiB 之间的非空文件。');return}
 const current=++version
 receiving=true;status()
 let data
 try{data=await decodeAudio(input)}
 catch{
  if(!/\.(aiff?|flac|ogg|wav|mp3)$/i.test(input.name)){
   receiving=false;status()
   alertText('浏览器无法识别该文件，请先转换为 WAV。');return
  }
  data={seconds:null,wave:null,rate:null}
 }
 if(current!==version)return
 receiving=false
 if(data.seconds&&(data.seconds<.49||data.seconds>30.01)){
  status();alertText('音频长度须为 0.5 到 30 秒，未替换当前文件。');return
 }
 file=input;example=info;decoded=data
 $('#refText').value=info?.ref||'';$('#targetText').value=info?.target||''
 all('[data-example]').forEach(b=>b.classList.toggle('active',b.dataset.example===info?.key))
 reset();status()
}
async function loadExample(meta){
 try{
  const res=await fetch(localWave(meta.sha256))
  if(!res.ok)throw Error('未能读取示例，请检查样例包。')
  await useFile(new File([await res.blob()],meta.key+'.wav',{type:'audio/wav'}),meta)
 }catch(e){alertText(e.message)}
}
async function loadAcceptance(action){
 if(busy||recording||receiving||mode!==action||!config?.acceptance)return
 const id=version,meta=config.acceptance
 $('#loadLayerExample').disabled=$('#loadAcceptance').disabled=true
 try{
  const response=await fetch('/api/acceptance.flac')
  if(!response.ok)throw Error('无法读取现场验收样例，请检查项目文件。')
  const data=await response.arrayBuffer()
  const actual=Array.from(new Uint8Array(await crypto.subtle.digest('SHA-256',data)),b=>b.toString(16).padStart(2,'0')).join('')
  if(actual!==meta.sha256)throw Error('验收样例的文件摘要发生变化。')
  if(busy||recording||mode!==action||version!==id)return
  const source=new File([data],meta.id+'.flac',{type:'audio/flac'})
  await useFile(source,{label:'验收录音',key:'acceptance',id:meta.id})
  if(busy||recording||mode!==action||file!==source)return
  if(action==='layers'){
   chooseLayers('01110000')
   setBits('1000010001011100')
   toast('已选前三个声学层。点击运行，比较四路检测结果。')
   return
  }
  $('#unknown').value=bits(meta.unknown)
  $('#pairOpus').checked=false
  setBits(config.labels.VoiceMark)
  toast('已载入输入。点击运行，重新写入和检测三份录音。')
 }catch(e){alertText(e.message)}
 finally{status()}
}
$('#loadAcceptance').onclick=()=>loadAcceptance('pair')
$('#loadLayerExample').onclick=()=>loadAcceptance('layers')
const drop=$('#drop')
drop.onclick=e=>{if(e.target!==$('#file')&&!busy&&!recording)$('#file').click()}
drop.onkeydown=e=>{if(['Enter',' '].includes(e.key)){e.preventDefault();drop.click()}}
$('#file').onchange=e=>{const v=e.target.files[0];if(v)useFile(v);e.target.value=''}
for(const name of ['dragenter','dragover','dragleave','drop']){
 drop.addEventListener(name,e=>{
  e.preventDefault()
  drop.classList.toggle('drag',name==='dragenter'||name==='dragover')
  if(name==='drop'&&e.dataTransfer.files[0])useFile(e.dataTransfer.files[0])
 })
}
for(const name of ['dragover','drop'])window.addEventListener(name,e=>e.preventDefault())
function stopRecording(){
 recording=null
 $('#record').classList.remove('recording')
 $('#record').innerHTML=icon('mic')+'录音'
 status()
}
$('#record').onclick=async()=>{
 if(recording){recording();return}
 if(busy||receiving||!config)return
 pauseOther();alertText()
 // A delayed permission response must not start capture on a different page.
 const cancel=()=>{if(recording===cancel)stopRecording()}
 recording=cancel
 $('#record').innerHTML=icon('stop')+'取消等待'
 status()
 try{
  const stop=await microphone(t=>{$('#record').innerHTML=icon('stop')+'停止 '+t.toFixed(1)+' s'},
     f=>{stopRecording();useFile(f)},e=>{stopRecording();alertText(e.message)},
     mode==='clone'?9.8:29.5,()=>recording!==cancel)
  if(!stop)return
  recording=stop
  $('#record').classList.add('recording')
  $('#record').innerHTML=icon('stop')+'停止 0.0 s'
  status()
 }catch(e){
  if(recording!==cancel)return
  stopRecording();alertText('无法启动麦克风，请在浏览器中允许录音，或直接上传文件。')
 }
}
addEventListener('pagehide',()=>recording?.())
document.addEventListener('visibilitychange',()=>{if(document.hidden)recording?.()})
function exportItem(res){
 const data={...res,tracks:res.tracks.map(compact)}
 save(new Blob([JSON.stringify(data,null,2)],{type:'application/json'}),'VoiceMark-'+res.id+'.json')
}
function liveCheck(res){
 if(res.action!=='clone'||!res.speech)return ''
 const info=res.speech
 const changed=res.clone.formatted.map(k=>k==='ref'?'参考文本':'合成新句')
 const intro=changed.length?'已整理全大写英文的句式（'+changed.join('、')+'）。':'保留输入句式。'
 if(info.status!=='ok')return `<div class="pair-result"><h3>独立语音复核</h3><p class="hint">${esc(intro+info.reason)}</p></div>`
 const zh=info.metric==='CER',a=info.readings.source,b=info.readings.clone
 const label=zh?'字错率':'词错率'
 return `<div class="pair-result" id="liveSpeech"><div class="spread"><h3>独立语音复核</h3>${badge(label+' '+pct(b.edits,b.units,2),b.edits?'hot':'')}</div>
 <p class="small">新句转写　${esc(b.transcript||'（空转写）')}</p>
 ${zh&&b.folded?`<p class="small" id="foldedReading">原字形计错 ${b.edits} / ${b.units}。两边按 OpenCC 单字表统一繁简再比较，计错 ${b.folded.edits} / ${b.folded.units}（${pct(b.folded.edits,b.folded.units,2)}）。<br>统一字形的转写　${esc(b.folded.transcript||'（空转写）')}</p>`:''}
 <p class="small">共 ${b.edits} 次编辑 / ${b.units} 个参考${zh?'字':'词'}。与原音的声纹余弦相似度 <b>${info.cosine.toFixed(4)}</b>。</p>
 ${alignment(res.localText?.target,b.transcript,b.edits,b.units,zh)}
 <details><summary>对照原音与复核方法</summary>
 <p>原音转写　${esc(a.transcript||'（空转写）')}</p>
 <p>对照参考文字，${label} ${pct(a.edits,a.units,2)}。${esc(intro)}</p>
 ${zh&&a.folded?`<p>原音统一繁简后计错 ${a.folded.edits} / ${a.folded.units}。单字表只能粗略处理字形，不会订正同音字。逐字对齐使用原始转写。</p>`:''}
 <p>Whisper ${zh?'base':'base.en'} 独立识别两条 16 kHz 音频，按${zh?'原字形':'英文单词'}计错。CAMPPlus 仅比较两段音频的音色，无法确认身份。转写结果需要配合试听。词或字的插入可使错误率超过 100%。</p>
 </details></div>`
}
function pairExplanation(t){
 const before=t.demo,after=t.improved
 const action=t.outcomes.improved
 const expected=t.condition==='clean'?'没有写入编号。':t.check.exact?'16 位全部读对。':'有 '+t.check.errors.length+' 位读错。'
 if(!t.gate)return expected+'存在分数低于 0.01，两种规则都拒绝归属。'
 const group='分数过线，示例数差为 '+before.distance+(before.distance<10?'，小于 10':'，达到或超过 10')+'。'
 const extra=after.ties>1?'，有 '+after.ties+' 个标签并列':'，最近标签唯一'
 const why='逐位最近相差 '+after.distance+' 位'+extra+(after.distance>after.radius?'，超过半径 '+after.radius:'，在半径 '+after.radius+' 内')+'。'
 const warning=action==='wrong'?'这次改进规则也误认了。':t.condition==='registered'&&action==='reject'?'这次已登记水印被拒绝了。':''
 return expected+group+why+warning
}
function pairedResult(r,index){
 if(r.action!=='pair')return ''
 const outcome=(t,rule)=>{
  const label=t[rule].name||'拒绝'
  const mark=t.outcomes[rule]
  const cls=mark==='wrong'?'fail':mark==='hit'?'':'pale'
  const descr={wrong:'误认',hit:'正确',reject:'拒绝归属'}[mark]
  return badge(mark==='reject'?descr:label+' · '+descr,cls)
 }
 return `<div class="pair-result"><div class="spread"><h3>同一句录音的归属</h3><span class="small">点条件切换试听</span></div>
  <div class="table-wrap"><table class="heads"><thead><tr><th>条件</th><th>分数</th><th>示例规则</th><th>位差 ≤ 2</th></tr></thead><tbody>
  ${r.tracks.map((t,k)=>`<tr class="${index===k?'selected':''}"><td><button class="link" data-paired="${k}">${TRACK[t.kind]}</button></td><td>${score(t.score)}</td><td>${outcome(t,'demo')}</td><td>${outcome(t,'improved')}</td></tr>`).join('')}
  </tbody></table></div>
  <p class="small" id="pairWhy"><b>${TRACK[r.tracks[index].kind]}</b>　${esc(pairExplanation(r.tracks[index]))}</p>
  <p class="hint">原音和未登记编号应拒绝归属。已登记音频只有认回原标签才算正确。单句不代表总体表现。</p>
  </div>`
}
function swap(index){
 const track=output.tracks[index],res=output
 const name=track.kind==='tested'&&res.action==='edit'?'处理后':TRACK[track.kind]
 selected=index
 panel.show({...track,rate:16000,channels:1,type:'WAV',title:name+' · '+res.filename,
              subtitle:TITLES[res.action]+'   /   实时推理',name:'VoiceMark-'+res.id+'-'+track.kind+'.wav',blob:asBlob(track.audio)})
 const buttons=$('#tracks')
 buttons.hidden=res.tracks.length===1
 buttons.innerHTML=res.tracks.map((v,i)=>`<button data-track="${i}" class="${i===index?'active':''}">${v.kind==='tested'&&res.action==='edit'?'处理后':TRACK[v.kind]}</button>`).join('')
 all('[data-track]').forEach(b=>b.onclick=()=>swap(+b.dataset.track))
 const {check,improved:i,demo:o,quality:q}=track
 const items=[
  ['存在分数',score(track.score),track.gate?'通过 0.01 门槛':'低于 0.01 门槛'],
  [check?'正确位数':'读出编号',check?check.correct_bits+'<small> / 16</small>':parseInt(track.prediction,2).toString(16).padStart(4,'0').toUpperCase(),check?(check.exact?'整串一致':'第 '+check.errors.join('、')+' 位有差异'):'常规十六进制显示'],
  ['来源匹配',esc(i.name||'拒绝归属'),i.name?'逐位相差 '+i.distance+' 位':REASONS[i.reason]]
 ]
 const matching=check?(check.verified?badge('整串一致'):check.exact?badge('位串相同，分数未过线','hot'):badge('相差 '+check.errors.length+' 位','hot')):track.gate?badge('检测分数过线','lilac'):badge('未通过分数门槛','pale')
 $('#results').innerHTML=`<div class="spread"><h2>${esc(name)} · 解码结果</h2>${matching}</div>
 <div class="result-grid">${items.map(([h,n,small])=>`<div><span>${h}</span><strong>${n}</strong><small>${esc(small)}</small></div>`).join('')}</div>
 <div class="seq-caption spread"><span>读出位串${track.gate?'':' · 仅供诊断'}</span>${check?`<span>对照 <b class="mono">${bits(check.expected)}</b></span>`:''}</div>
 <div class="sequence">${bitrow(track.prediction,check?.expected)}</div>
 ${q?`<p class="small">与输入对照　SI-SNR <b>${q.si_snr_db.toFixed(2)} dB</b>${q.stoi!=null?'　STOI <b>'+q.stoi.toFixed(3)+'</b>':''}　${q.aligned_samples.toLocaleString()} 个采样</p>`:''}
 ${pairedResult(res,index)}
 ${layerResults(res,index)}
 ${liveCheck(res)}
 <details><summary>查看来源判定与推理依据</summary>
 <p>作者示例按四组数值差相加，最小值为 ${o.distance}，${o.ties} 个最近标签。${o.name?'归属为 '+esc(o.name)+'。':'未认领。'}</p>
 <p>改进规则要求分数过线、逐位差至多 2 位且最近标签唯一。本次最近距离为 ${i.distance} 位，${i.ties} 个最近标签。${i.name?'归属为 '+esc(i.name)+'。':'拒绝归属。'}</p>
 <p>来源只在 10 个登记标签中比较。自定义编号可能完整解码但未登记，也可能碰巧接近某个登记标签。结果不能证明个人身份或版权。</p>
 <p>模型每四位一组，组内最低位在前。常规十六进制显示为 <b class="mono">${parseInt(track.prediction,2).toString(16).padStart(4,'0').toUpperCase()}</b>。下表列出四个分类头的读数。权重为各头的 softmax 值，不能直接解释为来源正确的概率。</p>
 <div class="table-wrap"><table class="heads"><thead><tr><th>组</th><th>读回四位</th><th>类号</th><th>权重</th><th>次选类</th><th>次选权重</th></tr></thead><tbody>
 ${track.symbols.map((s,k)=>`<tr><td>${s.head}</td><td class="mono">${track.prediction.slice(k*4,k*4+4)}</td><td>${s.decoded}</td><td>${pct(s.weight,1,2)}</td><td>${s.alternative}</td><td>${pct(s.alternative_weight,1,2)}</td></tr>`).join('')}</tbody></table></div>
 ${res.write_indices?`<p>写入阶段查表序号为 ${res.write_indices.join('、')}。检测时由音频独立推断各组类号。</p>`:''}
 <p>本次任务耗时 ${res.elapsed.toFixed(2)} 秒。输入为 ${res.source.sample_rate} Hz、${res.source.channels} 声道，取第一声道，转换为 16 kHz PCM16。分数取 ${track.frame_scores.length} 帧的均值。</p>
 <p class="hash mono">输入文件 SHA-256　${esc(res.source.sha256)}</p>
 <p class="hash mono">本轨 WAV SHA-256　${track.sha256}</p></details>
 <div class="row result-actions">${link('blind','独立复检','scan')}${link('edit','处理这段音频','sliders')}${link('json','导出记录','download')}${link('registry','换库核对','branch')}</div>`
 all('[data-rvq]').forEach(b=>b.onclick=()=>swap(+b.dataset.rvq))
 all('[data-paired]').forEach(b=>b.onclick=()=>swap(+b.dataset.paired))
 const transfer=async (m,go)=>{
  const copy=new File([asBlob(track.audio)],name+'-'+res.id+'.wav',{type:'audio/wav'})
  choose(m);$('#hasExpected').checked=false;await useFile(copy)
  if(m==='edit'&&check){$('#hasExpected').checked=true;setBits(check.expected)}
  if(go)await run()
 }
 bindFns($('#results'),{registry:()=>registryView(res,index,TRACK,config.labels).catch(e=>toast(e.message)),json:()=>exportItem(res),blind:()=>transfer('detect',true),edit:()=>transfer('edit',false)})
}


function phase(id,start){
 const title=STEP[id]||'启动任务'
 const prev=$('#phase')
 if(prev){prev.textContent=title;$('#spent').textContent=((performance.now()-start)/1000).toFixed(1)+' s';return}
 $('#results').innerHTML=`<div class="spread"><h2>${TITLES[mode]}</h2>${badge('推理中','lilac')}</div><div class="pending"><span class="spinner"></span><div><b id="phase">${title}</b><small>本机实际计算，完成后自动显示原始结果。</small></div><b class="mono" id="spent"></b></div>`
}
async function run(){
 if(!file||busy||recording)return
 const use=expected()
 if(use&&!valid()){alertText('请提供 16 位二进制编号。');return}
 if(mode==='clone'&&(!$('#refText').value.trim()||!$('#targetText').value.trim())){
  alertText('请填写准确的参考音转写和新句。');return
 }
 const form=new FormData()
 form.set('audio',file,'speech')
 if(use)form.set('bits',use)
 if(mode==='layers')form.set('levels',layerMask())
 if(mode==='clone'){
  form.set('ref',$('#refText').value);form.set('target',$('#targetText').value)
  form.set('case_mode',$('#formatClone').checked?'auto':'verbatim');form.set('audit',$('#cloneAudit').value)
 }
 if(mode==='edit')form.set('effect',$('#effect').value)
 if(mode==='pair'){
  form.set('unknown',$('#unknown').value.replace(/\s/g,''))
  if($('#pairOpus').checked&&config.effects.opus24)form.set('effect','opus24')
 }
 alertText();panel.pause();$('#controlSet').disabled=true;busy=true;status()
 reset()
 const t0=performance.now()
 phase('read',t0)
 try{
  const {job}=await getJSON('/api/'+mode+'?async=1',{method:'POST',body:form})
  for(;;){
   await new Promise(r=>setTimeout(r,410))
   const data=await getJSON('/api/jobs/'+job)
   if(data.state==='error')throw Error(data.error)
   if(data.state==='done'){
    output={...data.result,filename:file.name}
    if(mode==='clone')Object.defineProperty(output,'localText',{value:{target:form.get('target')}})
    history.unshift(output);history.length=Math.min(history.length,6)
    $('#historyCount').textContent=history.length
    swap(output.tracks.length-1)
    if(innerWidth<=850)$('#wavepanel').scrollIntoView({behavior:'smooth',block:'start'})
    break
   }
   phase(data.phase,t0)
  }
 }catch(e){idle();alertText(e.message);toast('任务未完成，请检查输入。')}
 finally{busy=false;$('#controlSet').disabled=false;status()}
}
$('#execute').onclick=run
$('#history').onclick=()=>{
 modal('本次记录',`<p class="muted">仅在当前页面保留最近 6 次结果。刷新或关闭后清空。</p>`+
  (history.map((r,i)=>`<div class="history-row spread"><div><strong>${TITLES[r.action]} · ${esc(r.filename)}</strong><p class="small mono">${new Date(r.time).toLocaleTimeString('zh-CN')}　${bits(r.tracks.at(-1).prediction)}</p></div><div class="row"><button data-show="${i}" class="link" ${busy?'disabled':''}>查看</button><button class="link" data-json="${i}">导出</button></div></div>`).join('')||'<p class="empty-state">还没有推理记录。</p>'))
 all('[data-json]').forEach(b=>b.onclick=()=>exportItem(history[+b.dataset.json]))
 all('[data-show]').forEach(b=>b.onclick=async()=>{
  if(busy||recording)return
  const h=history[+b.dataset.show]
  $('#modal').close()
  choose(h.action)
  if(h.action==='layers')chooseLayers(h.intervention.mask)
  const orig=h.tracks[0]
  const restored=new File([asBlob(orig.audio)],h.filename,{type:'audio/wav'})
  await useFile(restored)
  if(file!==restored||mode!==h.action||busy||recording)return
  if(h.payload)setBits(h.payload)
  if(h.action==='edit')$('#effect').value=h.effect
  if(h.action==='pair'){$('#unknown').value=bits(h.unknown);$('#pairOpus').checked=h.effect==='opus24'}
  if(['edit','detect'].includes(h.action)){
   $('#hasExpected').checked=!!orig.check
   if(orig.check)setBits(orig.check.expected)
  }
  output=h
  swap(h.tracks.length-1);status()
 })
}
$('#help').onclick=()=>modal('使用说明',`<div class="prose">
 <h3>1　从一条未见过的录音开始</h3><p>用麦克风或上传 0.5 至 30 秒的语音。支持 WAV、FLAC、MP3、OGG、AIFF，最大 24 MiB。立体声取第一声道。请使用获授权的录音。</p>
 <h3>2　写入、下载、独立检测</h3><p>从十个标签中选择一个，或输入自己的 16 位编号。点击“写入并检测”，切换原音和带水印版本试听。下载 WAV 后重新上传，独立检测无需输入编号。使用“独立复检”也会新发一次只含音频的请求。</p>
 <h3>3　看清三项结果</h3><p>存在分数是模型的逐帧均值，0.01 为示例阈值。读出的 16 位即使在低分时也会显示，但低分不作归属。匹配范围仅限十个登记标签。自定义编号可勾选“对照已知编号”核对。</p>
 <h3>4　验证传播后的表现</h3><p>从结果选择“处理这段音频”测试转码。现场克隆使用 2 至 10 秒的原录音和准确转写，先写入编号，再由本机 F5-TTS 生成新句。避免将生成的声音用于冒充他人。</p>
 <h3>5　三路归属对照</h3><p>选择一个已登记标签，另填一个未登记编号或随机生成。工作台从同一句输入分别生成两条水印录音，再对原音及两种水印分别解码。勾选 Opus 可再得到三条转码结果。逐行点击能试听、下载和独立复检。</p>
 <h3>6　分层对照</h3><p>选用新的录音和 16 位编号，点击第 1 至 8 层中的任意组合，切换写入位置。系统会对照只重建、标准写入、自选层，显示逐层改变量和作者实现核查。第 1 层是语义层，标准写入只改第 2 至 8 层。</p>
 <h3>7　追溯实验记录</h3><p>其余三页展示本版离线实测。可按编号查原始文件，重新检测和导出 CSV。CLI 与复跑命令见根目录 README。</p>
 <p>空格播放或暂停。点击波形可跳转，左右键以 1 秒为单位定位。关闭启动窗口会停止本机服务。</p></div>`)
$('#device').onclick=()=>{
 if(!config)return
 const m=config.model,e=m.environment
 modal('本机模型与设备',`<div class="prose"><p>权重文件已通过摘要校验。采用作者公开的权重与语音编解码器，水印写入和读取由本项目重新实现。</p><dl class="kv">${[
 ['推理设备',e.gpu||e.cpu],['Python',e.python],['PyTorch',e.torch],['torchaudio',e.torchaudio],['CUDA 运行时',e.cuda_runtime||'未启用'],['推理实现',m.path],['权重轮次',m.epoch],['漏载训练参数',m.learned_missing],['意外参数',m.unexpected],['版本',m.revision],['现场克隆',config.clone?'已安装 F5-TTS':'未安装扩展包'],['实验记录',nfmt(config.rows)+' 条']].map(([k,v])=>`<dt>${k}</dt><dd>${esc(v)}</dd>`).join('')}</dl>
 ${Object.entries(m.weights).map(([k,v])=>`<p>${esc(k.split('/').at(-1))}</p><p class="hash mono">${esc(v)}</p>`).join('')}</div>`)
}
async function reloadAudio(hash,name,expectedBits,runNow=true){
 if(busy||recording){toast('工作台有任务正在运行，请稍候。');return}
 pauseOther();$('#modal').close()
 const resp=await fetch(localWave(hash))
 if(!resp.ok)throw Error('缺少该条记录的实际音频。')
 const f=new File([await resp.blob()],name+'.wav',{type:'audio/wav'})
 location.hash='studio'
 choose('detect')
 $('#hasExpected').checked=!!expectedBits
 if(expectedBits)setBits(expectedBits)
 await useFile(f)
 if(file!==f)return
 status();if(runNow)await run()
}
async function rerun(r){
 if(busy||recording){toast('请先等待工作台空闲。');return}
 const args=new URLSearchParams({bucket:'open',q:r.id,corpus:r.corpus,chain:'raw'})
 const meta=await getJSON('/api/rows?'+args)
 const find=k=>meta.rows.find(s=>s.id===r.id&&s.kind===k)
 const original=find('clean')
 if(!original||!find('registered')||!find('unknown'))throw Error('缺少配对条件。')
 if(r.chain==='opus'&&!config.effects.opus24)throw Error('请先安装 FFmpeg 或解压扩展实验环境。')
 const resp=await fetch(localWave(original.sha256))
 if(!resp.ok)throw Error('缺少该句的原音，请先解压实测音频包。')
 const clip=new File([await resp.blob()],r.id+'.wav',{type:'audio/wav'})
 if(busy||recording)return
 pauseOther();$('#modal').close()
 choose('pair');location.hash='studio'
 $('#unknown').value=bits(find('unknown').truth)
 $('#pairOpus').checked=r.chain==='opus'
 setBits(find('registered').truth)
 await useFile(clip)
 if(file===clip)await run()
}
const lab=research({reloadAudio,rerun,health:()=>config,pause:()=>pauseOther(),pair:()=>{
 if(busy||recording){toast('请先等待当前任务结束。');return}
 choose('pair');location.hash='studio'
}})
function route(){
 pauseOther()
 const key=['clone','attribution','records'].includes(location.hash.slice(1))?location.hash.slice(1):'studio'
 if(key!=='studio')recording?.()
 all('[data-page]').forEach(s=>s.hidden=s.id!==key)
 all('[data-tab]').forEach(b=>{b.classList.toggle('current',b.dataset.tab===key);if(b.dataset.tab===key)b.setAttribute('aria-current','page');else b.removeAttribute('aria-current')})
 scrollTo(0,0)
 if(key==='studio')panel.paint()
 else lab.show(key)
}
addEventListener('hashchange',route)
addEventListener('keydown',e=>{
 if(e.code==='Space'&&!e.repeat&&!$('#modal').open&&!$('#studio').hidden&&['BODY','MAIN'].includes(e.target.tagName)){
  e.preventDefault();panel.toggle()
 }
})
async function start(){
 idle()
 try{
  config=await getJSON('/api/health')
  $('#device').classList.add('online')
  const gpu=config.model.environment.gpu
  $('#deviceText').textContent=gpu?('GPU · '+(gpu.match(/RTX \d+/)?.[0]||'CUDA')):'CPU · 本机'
  $('#labelSelect').innerHTML=labels().map(([k,v])=>`<option value="${v}">${esc(k)}</option>`).join('')+'<option value="custom">自定义 16 位编号</option>'
  setBits(config.labels.VoiceMark)
  const fx=Object.entries(config.effects).filter(([k])=>k!=='identity')
  $('#effect').innerHTML=fx.map(([k,v])=>`<option value="${k}">${esc(v)}</option>`).join('')
  if(config.effects.opus24)$('#effect').value='opus24'
  $('#examples').innerHTML=config.examples.map(i=>`<button data-example="${i.key}">${esc(i.label)}</button>`).join('')
  all('[data-example]').forEach((b,i)=>b.onclick=()=>loadExample(config.examples[i]))
  await loadExample(config.examples[0])
 }catch(e){
  $('#device').classList.add('broken');$('#deviceText').textContent='服务未连接'
  alertText('无法连接本机服务。请通过“启动工作台.cmd”打开。')
 }
 route()
}
start()

