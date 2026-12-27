import {esc,bits} from './ui.js'

const stacks={cpu:'CPU 包 · CPU',compat:'CUDA 包 · CPU',cuda:'CUDA 包 · GPU'}
const reasons={threads:'只改线程数',build:'换运行库',device:'同一安装包换设备',original:'两组原配置'}
const sound={clean:'原音',direct:'直接检测的写入音',suite:'小样本的写入音'}
const role={cpu4:'A',cuda3:'B'}
const pctPosition=k=>k.toFixed(5)
const name=k=>stacks[k.slice(0,-1)]+' · '+k.slice(-1)+' 线程'
const label=k=>role[k]?'['+role[k]+'] '+name(k):name(k)
const value=x=>x===0?'0':x.toExponential(6)
const heads=v=>`<td class="mono">${bits(v.pred)}</td><td>${v.head4} / ${v.next4}</td><td>${pctPosition(v.gap4)}</td>
  <td class="mono">${value(v.score)}</td><td>${v.gate?'达到':'未到'}</td>`
const columns=['候选编号','第 4 组前两名','两者分差','存在分数','0.01 门槛']

function changedFrames(f){
 const n=f.frames,changed=new Map(f.changed_indices.map(t=>[t.frame,t]))
 if(changed.size===0)return ''
 const [a,b]=['cpu4','cuda3'].map(k=>f.main[k].pred)
 const display=bits=>bits.split('').map((c,i)=>(i&&i%4===0?' ':'')+(a[i]!==b[i]?`<mark>${c}</mark>`:c)).join('')
 const bars=Array.from({length:n},(_,i)=>{
   const x=i*5+2,t=changed.get(i+1)
   return t?`<rect x="${x}" y="0" width="4" height="30" fill="#cc570a"><title>第 ${t.frame} 帧　${t.left} → ${t.right}</title></rect>`:
     `<rect x="${x}" y="7" width="3" height="16" fill="#b5c9e8"/>`
 })
 return `<figure class="readback-frames">
   <figcaption>第一层码本下标 · 每格一帧 <span class="small">橙色标出 ${changed.size} 个不同位置</span></figcaption>
   <svg role="img" aria-label="共 ${n} 帧，第 ${Array.from(changed.keys()).join('、')} 帧下标不同" viewBox="0 0 ${n*5+2} 30" preserveAspectRatio="none">${bars.join('')}</svg>
   <div class="spread small"><span>第 1 帧</span><span>第 ${n} 帧</span></div>
   <div class="readback-bits"><span>A　<b class="mono">${display(a)}</b></span><span>B　<b class="mono">${display(b)}</b></span></div>
  </figure>`
}

function crossover(d,table){
 const f=d.focus
 const title='固定原音，交叉使用两套配置的中间结果'
 if(!f)return ''
 const changes=f.changed_indices.map(x=>'第 '+x.frame+' 帧从 '+x.left+' 变到 '+x.right)
 const codes=changes.length?'其中 '+changes.length+' 帧的第一层码本下标不同。'+changes.slice(0,4).join('，')+(changes.length>4?'等。':'。'):'所有帧的第一层码本下标一致。'
 const positions=f.delta.semantic.different_frames
 const matches=positions.length>0&&positions.length<=4&&positions.length===f.changed_indices.length&&positions.every((t,i)=>t===f.changed_indices[i].frame)
 const change=key=>f.crossover.filter(v=>v[key]==='cpu4').filter(a=>{
   const other=f.crossover.find(b=>b[key]==='cuda3'&&['encoder','semantic','reader'].every(p=>p===key||a[p]===b[p]))
   return a.pred!==other.pred
 }).length
 return `<section class="readback-cross"><h4>${title}</h4>
   <p>取上表 A、B 两种配置。两次编码都得到 ${f.frames} 帧。${esc(codes)}编码输出的最大绝对差为 ${value(f.delta.encoder.maximum)}，第一层量化向量的最大绝对差为 ${value(f.delta.semantic.maximum)}。</p>
   ${changedFrames(f)}
   ${matches?`<p class="readback-note">逐帧核对两个环境保存的向量，只有第 ${positions.join('、')} 帧的第一层量化向量不同。下面交换整段量化向量时，其他位置保持不变。</p>`:''}
   <p>读出时先从编码输出中减去第一层量化向量，再交给检测头。把这三项的来源分别设为 A 或 B，共八种组合。每次只换一项，有四对结果可比较。</p>
   <div class="readback-effects">${[['encoder','换编码输出'],['semantic','换量化向量'],['reader','换检测头运行环境']].map(([k,t])=>
    `<div><span>${t}</span><b>${change(k)} / 4 对</b><small>候选编号改变</small></div>`).join('')}</div>
   ${table(['编码输出','量化向量','检测头环境',...columns],f.crossover.map(v=>`<tr><td>${role[v.encoder]}</td><td>${role[v.semantic]}</td><td>${role[v.reader]}</td>${heads(v)}</tr>`))}
   <p class="small">三列均为 A 或均为 B 的两行是正常路径。其余六行只在模型内部交换中间结果。这里研究一份已知候选不一致的原音，没有写入真值，不能由此判断哪条候选正确，也不能推断其他录音都会有相同表现。</p>
  </section>`
}

export function readback(d,table){
 if(!d)return ''
 const x=d.sample
 const builds=[...new Set(Object.values(d.configurations).map(t=>t.torch))]
 const roles=['clean','direct','suite']
 const rows=Object.entries(x.observed).map(([k,v])=>`<tr><td>${esc(label(k))}</td>${heads(v)}</tr>`)
 const intervals=d.groups.filter(r=>r.role==='all').map(row=>{
  const division=roles.map(tag=>d.groups.find(v=>v.left===row.left&&v.right===row.right&&v.role===tag))
  return `<tr><td>${reasons[row.factor]}<small>${esc(name(row.left))} → ${esc(name(row.right))}</small></td>
   <td>${row.n}</td><td>${row.changed}</td><td>${row.gate}</td><td>${row.changed_indices}</td>
   <td>${division.map(v=>v.changed).join(' / ')}</td></tr>`
 })
 return `<details class="trace-details" id="traceReadback">
  <summary>同一份 WAV，换设备或线程重读 <span class="small">六种运行配置</span></summary>
  <div class="readback-content">
   <h4>${esc(x.id)} · ${sound[x.role]}</h4>
   <p>同一份录音、同一套模型权重，不重新写水印。比较两种 PyTorch 安装包（${builds.map(esc).join('、')}），并让同一份支持 CUDA 的程序分别在 CPU 和 GPU 上算。线程数指 CPU 计算线程。</p>
   ${table(['运行环境',...columns],rows)}
   <p class="small">第 4 组给出最高和次高的类别下标，分差为两项分类输出在 softmax 前的差。每组按最低位在前读成四位编号。存在分数是另一组逐帧输出的均值。</p>
   ${crossover(d,table)}
   <h4>两份清单中重叠的 ${d.utterances} 条录音</h4>
   <p>每条保留一份相同的原音和分别写入的两份水印音。每组对照固定这 ${d.n} 份文件，逐份比较。表内数字均为文件数。“第一层不同”指至少一帧的第一层码本下标有变化。</p>
   ${table(['比较项','文件数','候选变化','过线判断变化','第一层不同','候选变化 · 原音 / 直接写入 / 小样本写入'],intervals)}
   <p class="small">各行反复使用同一批文件，不能相加。最后一行同时更换了运行库、设备和线程数。这里核对运行条件对读数的影响，不推断旧项目当时使用的硬件。</p>
  </div>
 </details>`
}
