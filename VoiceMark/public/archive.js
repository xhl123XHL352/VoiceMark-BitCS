import {esc,getJSON,nfmt,badge,bits,score,toast,save} from './ui.js'

const section={suite:'模型对照',direct_clean:'直接检测 · 原音',direct_marked:'直接检测 · 水印音'}
const source=x=>x.section==='suite'?'predictions.csv':'scale_snapshot.csv'
const reading=(status,pred)=>status==='signal_only'?'未安排检测':status==='no_payload'?'未返回载荷':esc(bits(pred))
const num=v=>v===''?'—':score(Number(v))
const secs=v=>v===''?'—':Number(v).toFixed(4)+' s'
const match=v=>v==='True'?'相同':v==='False'?'不同':'未提供'
const note='旧值取自原 ZIP 的表格，仅用于核对。文件摘要与表中相同，说明字节与该摘要相符。两次结果不同也不能单独证明原记录有误。'
const fail=(el,e)=>{if(el.isConnected)el.textContent=e.message}

function positives(items){
 if(!items?.length)return ''
 const titles={direct_marked:'直接写入 · 两种语料',libri32:'直接写入 · LibriSpeech 32',vctk12:'直接写入 · VCTK 12',f5_8:'F5 · 原文','sentences/f5_8':'F5 · 调句式',cosy8:'CosyVoice · 原文','sentences/cosy8':'CosyVoice · 调句式',mask8:'MaskGCT · 原文'}
 return `<details class="archive-path" id="oldPositive">
   <summary>同一组输入，两张表的正确位数如何变化？</summary>
   <p class="muted note">只比较有 16 位真值的 VoiceMark 录音。分别从两张表的读回位串计算，未写入的对照不计入。每一行独立解读，语料、句式和提示可能重叠。</p>
   <div class="table-wrap"><table><thead><tr><th>实验</th><th>旧表逐位正确</th><th>本版逐位正确</th><th>旧表整串正确</th><th>本版整串正确</th><th>位串不同</th><th>输出摘要相同</th></tr></thead>
   <tbody>${items.map(g=>`<tr><td>${esc(titles[g.group]||g.group)}</td><td>${nfmt(g.archive_correct)} / ${nfmt(g.bits)}</td><td>${nfmt(g.rerun_correct)} / ${nfmt(g.bits)}</td>
   <td>${nfmt(g.archive_exact)} / ${nfmt(g.n)}</td><td>${nfmt(g.rerun_exact)} / ${nfmt(g.n)}</td><td>${g.changed_prediction}</td><td>${g.same_wave} / ${g.n}</td></tr>`).join('')}</tbody></table></div>
   <p class="muted note">整串全对只描述编号。是否读出了目标句，请看「克隆对照」中的转写与音色。输出摘要不同时，两次检测的 WAV 本身已有差异。</p>
  </details>`
}
function hardware(d){
 if(!d)return ''
 const unverified=!d.transfer_hash_matches.length&&d.worker_text_occurs_in.length===1&&d.worker_text_occurs_in[0]===d.guard
 return `<details class="archive-path" id="oldDevice"><summary>旧包的显卡型号能核实吗？</summary>
   <p class="muted note">旧表登记 ${esc(d.old_label)}，协议设备为 ${esc(d.device_type)}。两份相同的 gpu_check.json 带有 ${d.pair_ids.length} 对 CPU 与 GPU 记录，配对的输入文件摘要一致。两份文件只算同一个来源。</p>
   <p class="muted note">原包 ${esc(d.sync)} 第 ${d.literal_line} 行直接写入型号。${esc(d.guard)} 第 ${d.device_call_line} 行会读取实际设备。${unverified?'检查原包 '+nfmt(d.files)+' 个文件，仅在脚本本身找到对应的 GPU worker 输出前缀。没有文件与所列传输包摘要相同。现有材料无法独立确认旧设备型号，也不能据此判定旧实验未运行。':''}</p>
   <p class="small">本次 LibriSpeech 直接写入由 ${esc(d.new_libri_device)} 执行，PyTorch ${esc(d.new_libri_torch)}。可查 records/trials/libri/protocol.json。CPU 复验和各基线分别记录设备。</p>
   <dl class="kv"><dt>旧包交叉核对</dt><dd class="mono hash">${esc(d.pair_ids.join('、'))}</dd>
   <dt>原传输包声明摘要</dt><dd class="mono hash">${esc(d.transfer_sha256)}</dd>
   <dt>本版运行协议摘要</dt><dd class="mono hash">${esc(d.new_libri_protocol_sha256)}</dd></dl>
  </details>`
}
function maskPanel(summary){
 if(!summary)return ''
 return `<details class="archive-path" id="oldMask"><summary>MaskGCT · 更换提示音与线程后，能否读到旧表中的候选？</summary>
 <p class="small">取自旧包的提示与输出摘要、候选值、文本和种子。以下各组各含 8 份原音对照和 8 份水印提示。与主实验复用同一批输入。可到「克隆对照」选择 MaskGCT 试听。</p>
 <div class="table-wrap"><table><thead><tr><th>写入 / 合成</th><th>水印提示相同</th><th>目标句相同</th><th>种子相同</th><th>设置字段相同</th><th>输出摘要相同</th><th>4 线程位串相同</th><th>5 线程位串相同</th></tr></thead>
 <tbody>${summary.groups.map(v=>`<tr>
   <td>${v.writer==='demo'?'留存提示':Number(v.writer)+' 线程'} / ${Number(v.synthesis)} 线程</td><td>${v.marked_prompts} / 8</td>
   ${['same_text','same_seed','same_settings','same_wave','same_pred4','same_pred5'].map(k=>`<td>${v[k]} / ${v.n}</td>`).join('')}</tr>`).join('')}</tbody></table></div>
  <p class="muted note">相同均指与旧包对应字段逐条比较。设置字段取合成协议中除输入清单外的所有键，不能证明运行环境、线程调度或设备相同。对应数据见 validation/archive/mask-replay.csv。</p>
 </details>`
}

export async function summary(el,proof,filter){
 try{
  const a=await getJSON('/api/archive')
  if(!el.isConnected)return
  const groups=Object.entries(a.groups).filter(([k])=>section[k])
  const rows=groups.map(([k,x])=>`<tr><td>${section[k]}</td><td>${nfmt(x.rows)}</td>
    <td>${nfmt(x.same_prediction)}</td><td>${nfmt(x.different_prediction)}</td><td>${nfmt(x.no_reading)}</td>
    <td>${nfmt(x.declared_sha256_same)} / ${nfmt(x.rows-x.declared_sha256_unknown)}</td>
    <td>${nfmt(x.replayed_gate_changed)} / ${nfmt(x.replayed_voice_reads)}</td>
    <td>${nfmt(x.replayed_label_changed)} / ${nfmt(x.replayed_voice_reads)}</td></tr>`)
  el.innerHTML=`<h3 class="lab-space">往期表格与本次复测</h3>
   <p class="muted note">${a.partial?'开发预览，部分对照尚未完成。':''}按录音和处理条件对应 ${nfmt(a.records)} 条记录。这里的「读回一致」包含两次均未返回载荷。仅重编码的行没有读数，单独列出。</p>
   <div class="table-wrap"><table><thead><tr><th>实验范围</th><th>条数</th><th>读回一致</th><th>读回不同</th><th>仅音频</th><th>WAV 摘要相同</th><th>过线改变</th><th>十标签归属改变</th></tr></thead><tbody>${rows.join('')}</tbody></table></div>
   <p class="muted note">后两列只对同样使用 VoiceMark 检测的记录复算，把旧表读数和新读数都代入本版的门槛与十标签改进规则。${note}</p>
   <div class="row presets">
    <button id="archiveChanges" class="outline">看全部 ${nfmt(a.differences)} 条读回差异</button>
    <span class="small">定位原表行</span>
    ${a.spots.map(s=>`<button class="link" data-archive-row="${Number(s.observation)}" title="${esc(source(s))} · ${esc(s.id)}">${s.section==='suite'?'对照':'直接'} ${Number(s.source_row)}</button>`).join('')}
   </div>
   ${positives(a.positive_groups)}
   ${maskPanel(a.mask_replay)}
   ${hardware(a.archive_device)}
   <details class="archive-path"><summary>原包与观测表摘要</summary>
    <dl class="kv"><dt>原项目 ZIP</dt><dd class="mono hash">${esc(a.original_zip_sha256)}</dd><dt>新观测表 JSONL</dt><dd class="mono hash">${esc(a.observations_sha256)}</dd></dl>
    <p class="small">全部字段可在 validation/archive/checks.csv 核对。原表行号从 1 开始，含表头。原项目压缩包由小组另行保存。</p>
   </details>`
  el.querySelector('#archiveChanges').onclick=filter
  for(const btn of el.querySelectorAll('[data-archive-row]'))btn.onclick=async()=>{
    try{
     const row=Number(btn.dataset.archiveRow)
     const r=await getJSON('/api/rows?limit=1&start='+(row-1))
     if(r.rows[0]?.row!==row)throw Error('原表记录关联不一致')
     proof(r.rows[0],true)
    }catch(e){toast(e.message)}
  }
 }catch(e){fail(el,e)}
}

export function attach(details,r){
 if(!details)return
 const box=details.querySelector('div')
 let started=false
 const update=async()=>{
   if(started||!details.open)return
   started=true
   try{
    const row=await getJSON('/api/archive?row='+r.row)
    if(!details.isConnected)return
    if(row.id!==r.id||row.new_sha256!==r.sha256||row.new_pred!==(r.pred||''))throw Error('比对记录与本条摘要不符。')
    const v=row.same_prediction_or_status
    const status=v==='True'?badge('读回一致'):v==='False'?badge('读回有差异','hot'):badge('仅音频','pale')
    const line=(name,read,sc,time,miss)=>`<tr><td>${name}</td><td class="mono">${read}</td><td>${num(sc)}</td><td>${secs(time)}</td><td>${esc(miss||'—')}</td></tr>`
    const differences=row.archive_to_new_bit_changes_1based?.split(' ').join('、')
    const extra=row.replayed_archive_gate?`<p class="small">按本版十标签规则重新比较，旧读数${row.replayed_archive_gate==='True'?'过线':'未过线'}，${esc(row.replayed_archive_name||'拒绝归属')}。新读数${row.replayed_new_gate==='True'?'过线':'未过线'}，${esc(row.replayed_new_name||'拒绝归属')}。</p>`:''
    box.innerHTML=`<div class="spread"><p>${source(row)}　第 ${Number(row.source_row)} 行（含表头）</p>${status}</div>
     <div class="table-wrap"><table><thead><tr><th>来源</th><th>读回位串</th><th>分数</th><th>整句用时</th><th>与写入值不符的位置</th></tr></thead>
      <tbody>${line('旧表记录',reading(row.archive_declared_status,row.archive_declared_pred),row.archive_declared_score,row.archive_declared_item_seconds,row.archive_error_positions_1based)}
       ${line('本次实测',reading(row.new_status,row.new_pred),row.new_score,row.new_item_seconds,row.new_error_positions_1based)}
      </tbody></table></div>
     ${differences?`<p class="small">两次读出的位串在第 ${esc(differences)} 位不同。</p>`:''}
     ${extra}
     <p class="small">${row.same_input_sha256?'原始语料摘要'+match(row.same_input_sha256)+'。':''}WAV 对照结果为「${match(row.same_audio_digest_field)}」。位序从左起第 1 位开始数。</p>
     <dl class="kv"><dt>旧表所列 WAV</dt><dd class="mono hash">${esc(row.archive_declared_wav_sha256||'未列出')}</dd><dt>实测 WAV</dt><dd class="mono hash">${esc(r.sha256)}</dd></dl>
     <p class="muted note">${note} 播放器提供本次实测文件。</p>
     <button class="outline export-archive">导出此条对照</button>`
    box.querySelector('button').onclick=()=>save(new Blob([JSON.stringify({source:source(row),...row},null,2)],{type:'application/json'}),'VoiceMark-history-'+r.row+'.json')
   }catch(e){fail(box,e)}
 }
 details.ontoggle=update
 update()
}
