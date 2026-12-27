// Count payload reuse independently of enrollment or model decisions.
export function countAssignments(rows,stats){
 if(!Array.isArray(rows)||!rows.length||rows.length!==stats.n)throw Error('直接写入清单的条数不一致。')
 const ids=new Set(),lines=new Set(),groups=new Map(),inputs=new Set(),clean=new Set(),marked=new Set()
 const hash=v=>typeof v==='string'&&/^[0-9a-f]{64}$/.test(v)
 for(const r of rows){
  if(!r||!r.id||!r.speaker||!r.corpus||ids.has(r.id)||![r.row,r.clean_row].every(k=>Number.isSafeInteger(k)&&k>0&&!lines.has(k))||r.row===r.clean_row)throw Error('录音编号或行号重复、缺失。')
  if(![r.source_sha256,r.clean_sha256,r.sha256].every(hash)||![r.pred,r.truth].every(v=>typeof v==='string'&&/^[01]{16}$/.test(v)))throw Error('位串或录音摘要异常。')
  ids.add(r.id);lines.add(r.row);lines.add(r.clean_row)
  inputs.add(r.source_sha256);clean.add(r.clean_sha256);marked.add(r.sha256)
  if(!groups.has(r.truth))groups.set(r.truth,[])
  groups.get(r.truth).push(r)
 }
 if(groups.size!==stats.unique_ids)throw Error('写入值的复算数量与总表不一致。')
 const frequencies={},shared=[]
 for(const [truth,items] of groups){
  frequencies[items.length]=(frequencies[items.length]||0)+1
  if(items.length<2)continue
  const distinct=k=>new Set(items.map(r=>r[k])).size
  shared.push({truth,items,speakers:new Set(items.map(r=>r.corpus+'/'+r.speaker)).size,inputs:distinct('source_sha256'),clean:distinct('clean_sha256'),marked:distinct('sha256')})
 }
 shared.sort((a,b)=>b.items.length-a.items.length||a.items[0].row-b.items[0].row)
 return {rows:rows.length,unique:groups.size,inputs:inputs.size,clean:clean.size,marked:marked.size,frequencies,
         shared,recordings:shared.reduce((n,r)=>n+r.items.length,0),acrossSpeakers:shared.filter(r=>r.speakers>1).length}
}
