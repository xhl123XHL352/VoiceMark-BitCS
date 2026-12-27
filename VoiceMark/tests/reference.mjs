// Verify all retained-prompt comparisons as they are checked by the browser.
// Only measured data are read. Invalid copies remain in memory for rejection tests.
import {readFileSync,createReadStream} from 'node:fs'
import {createInterface} from 'node:readline'
import {fileURLToPath} from 'node:url'
import {join} from 'node:path'
import assert from 'node:assert/strict'
import {checkRecord} from '../public/reference.js'

const dir=process.argv[2]||fileURLToPath(new URL('../data/',import.meta.url))
const {reference:m}=JSON.parse(readFileSync(join(dir,'summary.json'),'utf-8'))
const follow=readFileSync(join(dir,'f5-reference-records.jsonl'),'utf-8').trimEnd().split(/\r?\n/).map(JSON.parse)
assert.equal(follow.length,m.observations)
const samples=new Map(),pairs=new Map(),marked=new Set()
for await(const s of createInterface({input:createReadStream(join(dir,'signals.jsonl')),crlfDelay:Infinity})){
 const r=JSON.parse(s)
 if(r.bucket==='expanded'&&r.family==='f5pair'){
  if(r.clipped_prompt)marked.add(r.id)
  samples.set(r.row,r)
 }
}
assert.equal(marked.size,m.pairs)
for(const r of follow){
 assert.equal(checkRecord(r),true)
 const x=samples.get(r.row)
 assert.ok(marked.has(x.id))
 for(const k of ['id','corpus','kind','speaker','target_id','target','seed','truth','prompt_row'])assert.equal(r[k],x[k])
 for(const [field,key] of Object.entries({prompt_sha256:'prompt',base_sha256:'sha256',base_pred:'pred',base_score:'score',base_asr:'asr',
    base_alt:'alt_asr',base_edits:'asr_edits',base_alt_edits:'alt_edits',prepared_duration:'used_seconds',original_ref:'ref_text',cropped:'clipped_prompt'}))
  assert.equal(r[field],x[key])
 if(!pairs.has(r.id))pairs.set(r.id,[])
 pairs.get(r.id).push(r)
}
assert.deepEqual([...pairs.keys()],m.ids)
assert.deepEqual(new Set(m.ids),marked)
for(const [id,pair] of pairs){
 assert.deepEqual(pair.map(r=>r.kind),['clean','marked'])
 for(const key of ['target','target_id','units','seed','original_ref','speaker'])assert.equal(pair[0][key],pair[1][key],id)
}
assert.equal([...pairs.values()].filter(([a,b])=>a.prepared_duration!==b.prepared_duration).length,m.different_lengths)
for(const row of m.groups){
 const q=follow.filter(v=>v.kind===row.kind&&(row.corpus==='all'||v.corpus===row.corpus))
 const sum=f=>q.reduce((acc,v)=>acc+Number(f(v)),0)
 assert.equal(row.n,q.length)
 assert.equal(row.speakers,new Set(q.map(v=>v.corpus+'/'+v.speaker)).size)
 assert.equal(row.units,sum(v=>v.units))
 assert.equal(row.shortened,sum(v=>v.original_words>v.kept_words))
 assert.equal(row.equal_audio,sum(v=>v.base_sha256===v.aligned_sha256))
 const same=q.filter(v=>v.base_sha256===v.aligned_sha256)
 assert.equal(row.unchanged,sum(v=>v.ref_text===v.original_ref))
 assert.equal(row.same_unchanged,same.filter(v=>v.ref_text===v.original_ref).length)
 assert.equal(row.same_changed,same.length-row.same_unchanged)
 assert.equal(row.different_read_on_same,same.filter(v=>v.base_pred!==v.aligned_pred||v.base_above!==v.aligned_above).length)
 assert.equal(row.different_asr_on_same,same.filter(v=>v.base_alt!==v.aligned_alt||v.base_asr!==v.aligned_asr).length)
 assert.equal(row.changed_batches,sum(v=>v.base_batches!==v.aligned_batches))
 assert.equal(row.longer,sum(v=>v.aligned_duration>v.base_duration))
 assert.equal(row.shorter,sum(v=>v.aligned_duration<v.base_duration))
 assert.equal(row.fewer,sum(v=>v.aligned_edits<v.base_edits))
 assert.equal(row.more,sum(v=>v.aligned_edits>v.base_edits))
 if(row.kind==='marked'){
  assert.equal(row.lost,sum(v=>v.base_recovered&&!v.aligned_recovered))
  assert.equal(row.gained,sum(v=>!v.base_recovered&&v.aligned_recovered))
 }
 for(const key of ['base_','aligned_']){
  assert.equal(row[key+'max'],Math.max(...q.map(v=>v[key+'duration'])))
  assert.equal(row[key+'long'],sum(v=>v[key+'duration']>30))
  assert.equal(row[key+'peak_files'],sum(v=>v[key+'fullscale']>0))
  assert.equal(row[key+'fullscale'],sum(v=>v[key+'fullscale']))
  assert.equal(row[key+'no_edits'],sum(v=>v[key+'edits']===0))
  for(const field of ['above','edits','alt_edits','speaker_hit','correct','exact','recovered']){
   if(row.kind==='clean'&&['correct','exact','recovered'].includes(field))assert.equal(row[key+field],null)
   else assert.equal(row[key+field],sum(v=>v[key+field]))
  }
  for(const field of ['cosine','duration'])assert(Math.abs(row[key+field]-sum(v=>v[key+field])/row.n)<1e-10)
 }
 if(row.corpus==='all')for(const b of m.bands.filter(t=>t.kind===row.kind)){
  const delta=row['aligned_'+b.metric]-row['base_'+b.metric]
  const denom=b.metric==='cosine'?1:b.metric.endsWith('edits')?row.units:row.n
  assert.ok(Math.abs(delta/denom-b.delta)<1e-10&&b.low<=b.high)
 }
}
const r=follow.find(x=>x.kind==='marked'&&x.kept_words<x.original_words)
for(const changes of [{ref_text:r.original_ref},{original_words:0},{kept_words:0},{prefix_cost:r.prefix_cost+1},
    {base_above:!r.base_above},{aligned_exact:!r.aligned_exact},{base_edits:r.base_edits+1},
    {aligned_alt_edits:r.aligned_alt_edits+1},{prepared_sha256:''},{truth:null},{aligned_score:-1}]){
 assert.throws(()=>checkRecord({...r,...changes}),/配对记录复算不符/)
}
console.log('Verified',m.pairs,'retained prompt pairs,',follow.length,'new outputs,',m.bands.length,'paired changes and 11 corruption tests')
