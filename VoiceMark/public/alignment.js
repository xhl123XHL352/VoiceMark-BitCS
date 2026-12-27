import {esc} from './ui.js'

// Match the published WER / CER token rules. Trace a single minimum-cost
// alignment with stable tie breaking. Other alignments may have the same cost.
export function symbols(text,zh){
 const t=String(text??'')
 if(zh)return Array.from(t.normalize('NFKC').toUpperCase()).filter(c=>/[\p{L}\p{N}]/u.test(c))
 return t.replace(/['’]/g,'').toUpperCase().match(/[A-Z0-9]+/g)||[]
}
export function align(reference,transcript,zh=false){
 const a=symbols(reference,zh),b=symbols(transcript,zh)
 const n=a.length,m=b.length
 if((n+1)*(m+1)>1500000||Math.max(n,m)>12000)return null
 const d=Array.from({length:n+1},()=>new Uint16Array(m+1))
 for(let i=0;i<=n;i++)d[i][0]=i
 for(let j=0;j<=m;j++)d[0][j]=j
 for(let i=1;i<=n;i++)for(let j=1;j<=m;j++)
  d[i][j]=Math.min(d[i-1][j]+1,d[i][j-1]+1,d[i-1][j-1]+Number(a[i-1]!==b[j-1]))
 let i=n,j=m
 const steps=[],counts={sub:0,del:0,ins:0,ok:0}
 while(i||j){
  const same=i&&j&&a[i-1]===b[j-1]
  let type,x=null,y=null
  if(i&&j&&d[i][j]===d[i-1][j-1]+(same?0:1)){
   type=same?'ok':'sub';x=a[--i];y=b[--j]
  }else if(i&&d[i][j]===d[i-1][j]+1){type='del';x=a[--i]}
  else{type='ins';y=b[--j]}
  counts[type]++
  steps.push({type,x,y})
 }
 return {steps:steps.reverse(),...counts,units:n,recognized:m,edits:d[n][m]}
}

export function alignment(reference,transcript,edits,units,zh=false){
 if(reference==null||transcript==null||edits==null||units==null)return ''
 const a=align(reference,transcript,zh)
 if(!a||a.edits!==edits||a.units!==units)return '<p class="hint">本机未能按同一计数方式展开对齐。请以原始转写与编辑记录为准。</p>'
 const title={sub:'替换',del:'漏读',ins:'插入',ok:'相同'}
 const chips=a.steps.map(v=>`<span class="unit ${v.type}" title="${title[v.type]}"><span>${esc(v.x??'∅')}</span><span>${esc(v.y??'∅')}</span></span>`)
 return `<details class="alignment" data-edits="${a.edits}">
  <summary>查看逐${zh?'字':'词'}对齐 · 替换 ${a.sub}　删除 ${a.del}　插入 ${a.ins}</summary>
  <p class="hint">上行为规范化参考，下面为识别结果。∅ 表示该位置没有对应内容。若多种对齐的总编辑数相同，优先保留相同项或替换。</p>
  <div class="align-strip">${chips.join('')}</div></details>`
}
