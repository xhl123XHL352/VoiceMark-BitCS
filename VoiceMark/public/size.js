import {esc,nfmt,pct} from './ui.js'

const names={demo:'示例数差',bit2:'固定两位',adaptive:'按库定半径',bit0:'完全匹配'}
const colors={demo:'#ae591b',bit2:'#4356c1',adaptive:'#00765e',bit0:'#65758e'}
const keys=Object.keys(names)
const axes={all_unknown:'未登记误认率',all_clean:'原音误认率',space:'可接收编号占比',known_hit:'已登记正确率'}
const labels={clean_false:'原音误认',unknown_false:'未登记误认',known_hit:'登记正确',known_wrong:'登记错归',known_reject:'登记拒绝'}
function count(row,method){return method==='bit0'?row.size:row[method+'_space']}
function rate(row,chain,metric,method,info){
 if(metric==='space')return count(row,method)/65536
 return row[chain][method][metric]/(metric.startsWith('all_')?info.negative:info.paired)
}
function plot(info,chain,metric,index,small){
 const rows=info.sizes
 const w=small?370:690,h=small?205:222
 const x=i=>49+(w-65)*i/(rows.length-1)
 const axis=metric==='all_clean' ? Math.max(.1,Math.ceil(10*Math.max(...rows.flatMap(r=>keys.map(m=>rate(r,chain,metric,m,info)))))/10) : 1
 const y=v=>h-33-(h-49)*v/axis
 let body=''
 for(let k=0;k<=4;k++){
  const d=axis*k/4
  body+=`<line x1="49" x2="${w-16}" y1="${y(d)}" y2="${y(d)}" stroke="#e5e9f0"/>
   <text x="42" y="${y(d)+4}" text-anchor="end">${Number((d*100).toFixed(1))}%</text>`
 }
 for(const k of (small?[0,20,40,60,90]:[0,10,20,30,40,50,60,70,80,90]))body+=`<text x="${x(k)}" y="${h-9}" text-anchor="middle">${rows[k].size}</text>`
 body+=`<rect x="49" y="16" width="${x(4.5)-49}" height="${h-49}" fill="#3e54d9" opacity=".06"/>
  <line x1="${x(index)}" x2="${x(index)}" y1="12" y2="${h-33}" stroke="#25354e" stroke-dasharray="3 4"/>`
 for(const method of keys){
   const values=rows.map(v=>rate(v,chain,metric,method,info))
   const line=values.map((v,i)=>x(i).toFixed(2)+','+y(v).toFixed(2)).join(' ')
   const dash=method==='bit2'?'6 3':method==='bit0'?'2 3':'none'
   body+=`<polyline fill="none" stroke="${colors[method]}" stroke-dasharray="${dash}" stroke-linejoin="round" stroke-width="${small?2:2.4}" points="${line}"/>
    <circle cx="${x(index)}" cy="${y(values[index])}" fill="${colors[method]}" r="4" stroke="white" stroke-width="1.5"/>`
 }
 return `<svg class="size-plot" viewBox="0 0 ${w} ${h}" role="img" aria-label="不同登记标签数下的${axes[metric]}，横轴为标签数">${body}</svg>`
}

export function sizePanel(el,info,chain){
 if(!el||!info)return
 const radio=Object.entries(axes).map(([key,value])=>`<option value="${key}">${esc(value)}</option>`).join('')
 el.innerHTML=`<details id="bookGrowth">
  <summary>只增加登记标签，同一批录音会怎样？<span class="slight">　${info.sizes.length} 种库大小 · 追加复算</span></summary>
  <p class="muted note">从原有十个标签开始，按固定顺序每次增加一个。保持每条录音、写入内容、分数、读回位串和 0.01 门槛不变。这里沿用百标签实验的实测读数，当前为${chain==='raw'?'原文件':'Opus 转码'}条件。</p>
  <div class="spread size-controls">
    <label class="row">查看<select class="input" id="growthMetric">${radio}</select></label>
    <div class="row compact">${[10,14,15,50,100].map(k=>`<button class="link" data-size="${k}">${k} 项</button>`).join('')}</div>
  </div>
  <div class="size-layout">
   <div>
    <div class="size-chart"></div>
    <div class="size-slide"><label for="growthSlider">标签数</label><input type="range" id="growthSlider" min="10" max="100" value="100" step="1"><output id="growthLabel" for="growthSlider" class="mono"></output></div>
   </div>
   <div class="size-summary" aria-live="polite"></div>
  </div>
  <p class="muted note">图中误认率各以 ${nfmt(info.negative)} 条固定原音或未登记录音为分母。已登记正确率使用初始十项内的 ${info.paired} 条录音。编号占比枚举全部 65,536 种读回位串，与录音分布无关。覆盖上限固定为 3%，到 15 项时每个标签的容错从 2 位降到 1 位。</p>
  <h3>保持三路输入一一配对</h3>
  <p class="muted note">为保证真值始终在库中，只取已登记编号属于最初十项的 ${info.paired} 组，各包含原音、未登记和已登记三路。这些录音来自 ${info.speakers} 名说话人。下表每项分母均为 ${info.paired}，只反映此子集与这一添加顺序。</p>
  <div class="table-wrap size-counts"></div>
 </details>`
 const slider=el.querySelector('#growthSlider'),select=el.querySelector('#growthMetric')
 const refresh=()=>{
    const size=+slider.value,index=size-10,metric=select.value
    const r=info.sizes[index]
    el.querySelector('#growthLabel').textContent=size+' 项'
    const chart=el.querySelector('.size-chart')
    chart.innerHTML=plot(info,chain,metric,index,chart.clientWidth<520)
    el.querySelectorAll('[data-size]').forEach(btn=>btn.setAttribute('aria-pressed',String(size===Number(btn.dataset.size))))
    el.querySelector('.size-summary').innerHTML=`<b>${size} 个标签 · ${axes[metric]}</b><small>自动选择最多错 ${r.radius} 位</small>
     ${keys.map(m=>{
        const n=metric==='space'?count(r,m):r[chain][m][metric]
        const total=metric==='space'?65536:metric.startsWith('all_')?info.negative:info.paired
        return `<div class="size-key"><span><i style="background:${colors[m]}"></i>${names[m]}</span><strong>${pct(n,total,2)}</strong><small>${nfmt(n)} / ${nfmt(total)}</small></div>`
     }).join('')}`
    const wide=el.querySelector('.size-counts')
    wide.innerHTML=`<table><thead><tr><th>规则 · ${size} 项</th>${Object.values(labels).map(k=>`<th>${k}</th>`).join('')}</tr></thead>
     <tbody>${keys.map(m=>`<tr class="${m==='adaptive'?'selected':''}"><td>${names[m]}</td>${Object.keys(labels).map(k=>`<td>${r[chain][m][k]}</td>`).join('')}</tr>`).join('')}</tbody></table>`
 }
 const plotBox=el.querySelector('.size-chart')
 const pick=event=>{
   const svg=plotBox.querySelector('svg')
   const pt=svg.createSVGPoint()
   pt.x=event.clientX;pt.y=event.clientY
   const px=pt.matrixTransform(svg.getScreenCTM().inverse()).x
   slider.value=Math.min(100,Math.max(10,10+Math.round(90*(px-49)/(svg.viewBox.baseVal.width-65))))
   refresh()
 }
 plotBox.onclick=pick
 plotBox.onpointermove=e=>{if(e.pointerType==='mouse'&&e.buttons===1)pick(e)}
 let last=0
 new ResizeObserver(([v])=>{
   if(v.contentRect.width>0&&last!==v.contentRect.width){
      last=v.contentRect.width
      refresh()
   }
 }).observe(plotBox)
 slider.oninput=select.onchange=refresh
 el.querySelectorAll('[data-size]').forEach(b=>b.onclick=()=>{slider.value=b.dataset.size;refresh()})
 el.querySelector('details').ontoggle=()=>{if(el.querySelector('details').open)refresh()}
 refresh()
}
