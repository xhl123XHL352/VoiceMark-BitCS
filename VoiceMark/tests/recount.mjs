// Use the exact browser code on every published group and verify every changed decision.
import {linkSet} from '../public/related.js'
import {recount,compare} from '../public/recount.js'
import {readFileSync,createReadStream} from 'node:fs'
import {createInterface} from 'node:readline'
import assert from 'node:assert/strict'
import {fileURLToPath} from 'node:url'
import path from 'node:path'
const root=fileURLToPath(new URL('../',import.meta.url))
const dir=process.argv[2]??path.join(root,'data')
const read=p=>JSON.parse(readFileSync(p,'utf8'))
const meta=read(path.join(dir,'summary.json'))
const basic=Object.values(read(path.join(root,'studio/labels.json')))
const wide=read(path.join(root,'samples/registry100.json')).map(v=>v.bits)
const all=[]
for await(const s of createInterface({input:createReadStream(path.join(dir,'signals.jsonl')),crlfDelay:Infinity})){
 const v=JSON.parse(s)
 if(['open','registry'].includes(v.bucket)||v.family==='f5trio')all.push(v)
}
const linked=new Map()
for(const r of all){
 const key=r.corpus+'/'+r.id
 if(!linked.has(key))linked.set(key,[])
 linked.get(key).push(r)
}
for(const [id,rows] of linked){
 const v=rows[0]
 const chains=Object.keys(v.bucket==='registry'?meta.registry.groups:meta.open[v.corpus])
 const {links}=linkSet(rows,v,chains)
 assert.equal(links.length,rows.length,id)
 assert.equal(new Set(links.map(t=>t.row)).size,rows.length,id)
 assert.throws(()=>linkSet(rows.slice(1),v,chains))
 const clone=rows.find(t=>t.chain==='f5')
 if(clone)assert.throws(()=>linkSet(rows.map(t=>t===clone?{...t,prompt_row:t.prompt_row+1}:t),v,chains))
}
console.log('OK',linked.size,'input groups and their processing conditions.')
const checked=new Set()
let groups=0
for(const [corpus,set] of Object.entries({...meta.open,vctk100:meta.registry.groups})){
 for(const [chain,group] of Object.entries(set)){
  const items=all.filter(v=>v.chain===chain&&(v.corpus===corpus||corpus==='dev'&&['dev-clean','dev-other'].includes(v.corpus)))
  const readings=items.map(({row,corpus,id,speaker,kind,source_sha256,sha256,truth,pred,score})=>
    ({row,corpus,id,speaker,kind,source_sha256,sha256,truth,pred,score}))
  const data={corpus,chain,codes:corpus==='vctk100'?wide:basic,readings}
  const r=recount(data)
  assert.deepEqual(compare(r,group),[])
  for(const [i,v] of r.rows.entries()){
   assert.equal(v.votes.demo,items[i].old)
   assert.equal(v.votes[corpus==='vctk100'?'adaptive':'bit2'],items[i].new)
   assert.equal(v.bit_distance,items[i].bit_distance)
   assert.equal(v.group_distance,items[i].group_distance)
   checked.add(v.row)
  }
  assert.equal(r.settings.radius,corpus==='vctk100'?1:2)
  assert.throws(()=>recount({...data,readings:readings.slice(1)}))
  assert.throws(()=>recount({...data,readings:[...readings,readings[0]]}))
  const changed=structuredClone(group)
  changed.counts.demo.unknown_false++
  assert.deepEqual(compare(r,changed),['demo.unknown_false'])
  console.log(corpus,chain,r.n,r.speakers)
  ++groups
 }
}
assert.equal(checked.size,all.length)
if(!process.argv[2]){
 assert.equal(checked.size,16290)
 assert.equal(groups,15)
 assert.equal(linked.size,2570)
}
console.log('OK',groups,'groups,',checked.size,'distinct observations.')
