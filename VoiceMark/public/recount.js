// Recompute from the catalog's raw scores and bits, without using its stored assignments.
import {esc,getJSON,save,nfmt,icon,bits,toast} from './ui.js'

const kinds=['clean','unknown','registered']
const events=['clean_false','unknown_false','known_hit','known_wrong','known_reject']
const valid=v=>typeof v==='string'&&/^[01]{16}$/.test(v)
const digest=v=>typeof v==='string'&&/^[0-9a-f]{64}$/.test(v)
function need(x,reason){if(!x)throw Error(reason)}
function hamming(x,y){
 let sum=0
 for(let i=0;i<16;++i)if(x[i]!==y[i])++sum
 return sum
}
function geometry(codes){
 let min=16
 for(let i=0;i<codes.length;++i)for(let j=0;j<i;++j)min=Math.min(min,hamming(codes[i],codes[j]))
 let radius=0,ball=1,layer=1
 for(let k=1;2*k<min;++k){
  layer=layer*(17-k)/k
  if((ball+layer)*codes.length>.03*65536)break
  ball+=layer;radius=k
 }
 return {minimum:min,radius,coverage:codes.length*ball}
}
function choose(codes,pred,score,radius){
 let g=Infinity,b=Infinity,gi=null,bi=null,gt=0,bt=0
 for(const label of codes){
  let d=0
  for(let p=0;p<16;p+=4)d+=Math.abs(parseInt(label.slice(p,p+4),2)-parseInt(pred.slice(p,p+4),2))
  if(d<g){g=d;gt=1;gi=label}else if(d===g)++gt
  const bit=hamming(label,pred)
  if(bit<b){b=bit;bt=1;bi=label}else if(bit===b)++bt
 }
 const first=score>=.01&&g<10?gi:null
 const hit=r=>score>=.01&&bt===1&&b<=r?bi:null
 const other=codes.length===10?
   {score50:score>=.5?first:null,no_ties:gt===1?first:null,group3:g<=3?first:null}:
   {adaptive:hit(radius)}
 return {group_distance:g,group_ties:gt,bit_distance:b,bit_ties:bt,
         votes:{demo:first,...other,nearest:hit(16),bit0:hit(0),bit1:hit(1),bit2:hit(2)}}
}
export function recount({corpus,chain,codes,readings}){
 const wide=corpus==='vctk100',rules=wide?['demo','nearest','bit0','bit1','bit2','adaptive']:
   ['demo','score50','no_ties','group3','nearest','bit0','bit1','bit2']
 const data=corpus==='dev'?['dev-clean','dev-other']:[corpus]
 need(codes.length===(wide?100:10)&&codes.every(valid)&&new Set(codes).size===codes.length,'登记编号无效或重复')
 need(readings.length&&['raw','opus','f5'].includes(chain),'缺少实测数据')
 const settings=geometry(codes),pairs=new Map(),seen=new Set(),rows=[]
 const counts=Object.fromEntries(rules.map(k=>[k,Object.fromEntries(events.map(name=>[name,0]))]))
 for(const r of readings){
  const key=r.corpus+'/'+r.id
  need(!seen.has(r.row)&&Number.isSafeInteger(r.row)&&r.row>=1&&r.id&&data.includes(r.corpus)&&kinds.includes(r.kind),'记录重复或条件不匹配')
  seen.add(r.row)
  need(digest(r.sha256)&&digest(r.source_sha256)&&valid(r.pred)&&Number.isFinite(r.score)&&r.score>=0&&r.score<=1,'读数或文件摘要无效')
  need(r.kind==='clean'?r.truth===null:valid(r.truth)&&codes.includes(r.truth)===(r.kind==='registered'),'真值与登记状态不符')
  if(!pairs.has(key))pairs.set(key,{file:r.source_sha256,speaker:r.speaker,have:new Set()})
  const pair=pairs.get(key)
  need(pair.file===r.source_sha256&&pair.speaker===r.speaker&&!pair.have.has(r.kind),'三路原始录音不一致或条件重复')
  pair.have.add(r.kind)
  const choice=choose(codes,r.pred,r.score,settings.radius)
  rows.push({...r,...choice})
  for(const rule of rules){
   const v=choice.votes[rule],group=counts[rule]
   if(r.kind==='registered')group[!v?'known_reject':v===r.truth?'known_hit':'known_wrong']++
   else if(v)group[r.kind==='unknown'?'unknown_false':'clean_false']++
  }
 }
 need([...pairs.values()].every(pair=>pair.have.size===3)&&data.every(k=>rows.some(x=>x.corpus===k)),'缺少配对录音')
 const speakers=new Set([...pairs.values()].map(p=>p.speaker).filter(s=>s!=null))
 return {corpus,chain,codes,settings,n:pairs.size,speakers:speakers.size||null,counts,rows}
}

export function compare(result,b){
 const discrepancies=[]
 for(const k of ['n','speakers'])if((b[k]??null)!==result[k])discrepancies.push(k)
 for(const [rule,total] of Object.entries(result.counts)){
  for(const name of events)if(total[name]!==b.counts[rule]?.[name])discrepancies.push(rule+'.'+name)
 }
 return discrepancies
}

const tabs=[
 ['阻止了未登记误认',(v,f,t)=>v.kind==='unknown'&&f&&!t],
 ['新增的未登记误认',(v,f,t)=>v.kind==='unknown'&&!f&&t],
 ['未登记仍然误认',(v,f,t)=>v.kind==='unknown'&&f&&t],
 ['已登记从正确变成拒绝',(v,f,t)=>v.kind==='registered'&&f===v.truth&&!t],
 ['已登记从错归变成正确',(v,f,t)=>v.kind==='registered'&&f&&f!==v.truth&&t===v.truth],
 ['已登记从拒绝变成正确',(v,f,t)=>v.kind==='registered'&&!f&&t===v.truth],
 ['改后未认对的已登记水印',(v,f,t)=>v.kind==='registered'&&t!==v.truth],
 ['改后原音误认',(v,f,t)=>v.kind==='clean'&&t],
 ['全部未登记录音',v=>v.kind==='unknown'],
 ['全部已登记录音',v=>v.kind==='registered'],
 ['全部无水印录音',v=>v.kind==='clean']
]
function exampleList(parent,result,rule,proof){
 const list=parent.querySelector('#recountItems')
 const groups=tabs.map(([label,ok])=>({label,rows:result.rows.filter(r=>ok(r,r.votes.demo,r.votes[rule]))}))
 const picked=parent.querySelector('#recountCategory')
 picked.innerHTML=groups.map(({label,rows},i)=>`<option value="${i}" ${rows.length?'':'disabled'}>${label} · ${nfmt(rows.length)}</option>`).join('')
 picked.value=String(groups.findIndex(g=>g.rows.length>0))
 const detail=parent.querySelector('#recountDetail')
 function draw(){
  const v=groups[+picked.value].rows[+list.value]
  const show=x=>x?bits(x):'拒绝归属'
  detail.innerHTML=`<div class="recount-bits">
     <div><span>实际写入</span><strong>${v.truth?bits(v.truth):'无水印'}</strong></div>
     <div><span>读回 · 分数 ${v.score.toPrecision(4)}</span><strong>${bits(v.pred)}</strong></div>
     <div><span>数差 ${v.group_distance} · ${v.group_ties} 个最近</span><strong>${show(v.votes.demo)}</strong></div>
     <div><span>位差 ${v.bit_distance} · ${v.bit_ties} 个最近</span><strong>${show(v.votes[rule])}</strong></div>
   </div><button class="link" id="openRecountRow">核对第 ${v.row} 条录音 ${icon('chevron')}</button>`
  detail.querySelector('button').onclick=async()=>{
   try{
    const {rows:[item]}=await getJSON('/api/rows?start='+(v.row-1)+'&limit=1')
    need(item&&['row','id','sha256','pred','truth','score'].every(k=>v[k]===item[k]),'所选录音与复算输入不符')
    if(detail.isConnected)proof(item)
   }catch(e){toast(e.message)}
  }
 }
 picked.onchange=()=>{
  list.innerHTML=groups[+picked.value].rows.map((v,i)=>`<option value="${i}">#${v.row}　${esc(v.id)}</option>`).join('')
  draw()
 }
 list.onchange=draw
 picked.onchange()
}

export function recountPanel(host,corpus,chain,group,names,labels,proof){
 const panel=document.createElement('details')
 const wide=corpus==='vctk100',rule=wide?'adaptive':'bit2'
 panel.className='panel lab-space recount'
 panel.id='recount'
 panel.innerHTML=`<summary>在浏览器里从逐条读数复算归属　<span class="slight">${nfmt(group.n*3)} 条观测</span></summary>
  <p class="muted note">展开时从本机读取登记编号和每条录音的分数、候选位串与写入真值。浏览器先独立算出各条归属，再对照汇总。此处不重新运行语音模型。</p>
  <div id="recountOutput" aria-live="polite"></div>`
 host.querySelector('.picker').after(panel)
 const out=panel.querySelector('#recountOutput')
 let loading=false
 panel.ontoggle=async()=>{
  if(!panel.open||loading)return
  loading=true;out.textContent='正在逐条核对…'
  try{
   const data=await getJSON('/api/readings?'+new URLSearchParams({corpus,chain}))
   if(!panel.isConnected)return
   need(data.corpus===corpus&&data.chain===chain,'读取条件不一致')
   const result=recount(data),diff=compare(result,group)
   result.checked_utc=new Date().toISOString()
   result.mismatch=diff
   const rows=Object.entries(result.counts).map(([key,counts])=>`<tr class="${key===rule?'selected':''}">
      <td>${esc(names[key])}</td>${events.map(name=>`<td>${nfmt(counts[name])}</td>`).join('')}</tr>`)
   const n=rows.length*events.length
   out.innerHTML=`<div class="spread">
    ${diff.length?`<b class="warnbox" id="recountMismatch">与汇总不符　${esc(diff.join('、'))}</b>`:
     `<b class="recount-ok" id="recountOK">${n} 项计数与汇总一致 · ${nfmt(result.n)} 组三路录音</b>`}
    <button id="saveRecount" class="outline">导出输入与逐条判定 ${icon('download')}</button>
    </div><div class="table-wrap"><table><thead><tr><th>复算规则</th>${events.map(k=>`<th>${esc(labels[k])}</th>`).join('')}</tr></thead><tbody>${rows.join('')}</tbody></table></div>
    <p class="muted note">以下固定比较数差示例与${esc(names[rule])}。每项可选任一条核对。同一录音可能满足多个条件，各项不能相加。</p>
    <div class="row compact"><select class="input" id="recountCategory" aria-label="查看归属变化类别"></select><select class="input" id="recountItems" aria-label="选择复算录音"></select></div>
    <div id="recountDetail"></div>`
   out.querySelector('#saveRecount').onclick=()=>save(new Blob([JSON.stringify(result,null,2)],{type:'application/json'}),'VoiceMark-recount-'+corpus+'-'+chain+'.json')
   exampleList(out,result,rule,proof)
  }catch(e){out.textContent='复算未完成。'+e.message}
  finally{loading=false}
 }
}
