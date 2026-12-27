/* Real, request-specific RVQ interventions. The user sees 1…8, code indices are 0…7. */
import {$,all,esc,score,bits} from './ui.js'
const standard='01111111'
const labels=['输入原音','只重建','标准写入','自选层']
const human=m=>Array.from(m,(v,i)=>v==='1'?i+1:null).filter(Boolean).join('、')||'无'
export function layerMask(){
 return all('#layerSwitch button').map(b=>b.getAttribute('aria-pressed')==='true'?'1':'0').join('')
}
export function chooseLayers(mask){
 const list=all('#layerSwitch button')
 list.forEach((b,i)=>b.setAttribute('aria-pressed',String(mask[i]==='1')))
 const options=Array.from($('#layerPreset').options)
 $('#layerPreset').value=options.some(x=>x.value===mask)?mask:'custom'
 const count=Array.from(mask).filter(v=>v==='1').length
 $('#layerCount').textContent='已选 '+count+' / 8'
 const tip=!count?'当前只重建，会与重建对照重复。':mask===standard?'当前与标准写入相同，用于检查一致性。':
   mask[0]==='1'?'已选择语义层，标准写入会保留这一层。':'第 1 层为语义层，第 2 至 8 层为声学层。'
 $('#layerHint').textContent=tip+' 点击数字可逐层开关。'
}
export function setupLayers(){
 const parent=$('#layerSwitch')
 parent.innerHTML=Array.from({length:8},(_,i)=>`<button type="button" aria-pressed="false" aria-label="第 ${i+1} 层 · ${i?'声学':'语义'}" title="第 ${i+1} 层（代码下标 ${i}）">${i+1}</button>`).join('')
 Array.from(parent.children).forEach((b,i)=>b.onclick=()=>{
  const mask=Array.from(layerMask())
  mask[i]=mask[i]==='0'?'1':'0'
  chooseLayers(mask.join(''))
 })
 $('#layerPreset').onchange=e=>{
  if(e.target.value!=='custom')chooseLayers(e.target.value)
  else{parent.firstChild.focus();$('#layerHint').textContent='点击数字设置写入位置。第 1 层为语义层，第 2 至 8 层为声学层。'}
 }
 chooseLayers('01110000')
}
function ribbon(values,ceiling){
 const n=values.length
 const bars=values.map((v,i)=>`${(i+.5).toFixed(1)},${(28-26*v/ceiling).toFixed(2)}`).join(' ')
 return `<svg class="rvq-curve" aria-hidden="true" viewBox="0 0 ${n} 29" preserveAspectRatio="none"><polyline fill="none" vector-effect="non-scaling-stroke" points="${bars}" /></svg>`
}
export function layerResults(res,index){
 if(res.action!=='layers')return ''
 const t=res.intervention,reference=t.reference
 const same=t.mask===standard?'本次选择与标准写入相同。':!t.mask.includes('1')?'本次选择与只重建相同。':''
 const max=Math.max(1e-12,...t.layers.map(v=>Math.max(...v.update_by_frame)))
 const code=x=>`<span class="mono">${esc(bits(x))}</span>`
 return `<section class="rvq-result">
  <div class="spread"><h3>同一段录音，四路对照</h3><span class="small">自选层号　${human(t.mask)}</span></div>
  <p class="small">标准写入保留第 1 层，对第 2 至 8 层写入。${same}点击下表的音轨切换试听。</p>
  <div class="table-wrap"><table class="heads" id="rvqTable">
   <thead><tr><th>音轨</th><th>读回候选</th><th>分数</th><th>正确位</th><th>SI-SNR</th></tr></thead>
   <tbody>${res.tracks.map((v,i)=>`<tr><td><button class="link" data-rvq="${i}" aria-pressed="${index===i}">${labels[i]}</button></td>
    <td>${code(v.prediction)}</td><td>${score(v.score)}</td><td>${v.check?v.check.correct_bits+' / 16':'—'}</td>
    <td>${v.quality?v.quality.si_snr_db.toFixed(2)+' dB':'—'}</td></tr>`).join('')}</tbody></table></div>
  <p class="small">原音与只重建不新增水印。SI-SNR 均与输入原音比较。仅本次推理改变写入位置，权重保持不变。</p>
  <details id="rvqTrace"><summary>查看 8 层的实际改变量与作者实现核对</summary>
   <p>编码后每层有 ${t.shape[2]} 帧，每帧 ${t.shape[1]} 个通道。写入前，16 位编号分成四组，组内最低位在前，查表序号为 ${res.write_indices.join('、')}。</p>
   <div class="rvq-axes"><span>层号</span><span>标准</span><span>自选</span><span>逐帧改变量</span><span>整体 RMS</span></div>
   ${t.layers.map((v,i)=>`<div class="rvq-line">
     <b>${i+1} · ${i?'声学':'语义'}</b><span>${i?'写入':'保留'}</span><span>${t.mask[i]==='1'?'写入':'保留'}</span>
     ${ribbon(v.update_by_frame,max)}<span class="mono">${v.update_rms.toPrecision(4)}</span></div>`).join('')}
   <p class="small">曲线是每一层尝试写入时，新旧潜变量差的均方根（RMS）。从左到右为时间，每行纵轴为 0 至 ${max.toPrecision(4)}。末列按全部通道和时间帧计算。标为“保留”的层在合成时不加入该改变量。曲线不能直接衡量音质或检出率。</p>
   <p class="rvq-check">标准写入与作者实现的 WAV ${reference.same_wav?'逐字节一致':'摘要不同'}，量化为 PCM 前 ${reference.compared_samples.toLocaleString()} 个采样的最大绝对差为 ${reference.max_abs_delta.toPrecision(3)}。对本项目的标准 WAV，作者检测器读出 ${code(reference.author_prediction)}，与本项目${reference.same_prediction?'一致':'不同'}，分数相差 ${reference.score_delta.toPrecision(3)}。</p>
   <p class="small">导出记录包括输入、标准 WAV、作者写入结果的 SHA-256 和 8 层的逐帧值。数组下标从 0 开始，界面层号从 1 开始。</p>
  </details>
 </section>`
}
