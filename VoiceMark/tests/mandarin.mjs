// Verify the browser audit independently of the HTTP route, including bad data.
import {readFileSync,createReadStream} from 'node:fs'
import {createHash} from 'node:crypto'
import {createInterface} from 'node:readline'
import {fileURLToPath} from 'node:url'
import {join} from 'node:path'
import assert from 'node:assert/strict'
import {recountMandarin} from '../public/mandarin.js'

const base=process.argv[2]||fileURLToPath(new URL('../data/',import.meta.url))
const {content}=JSON.parse(readFileSync(join(base,'summary.json')))
const dict=readFileSync(new URL('../third_party/OpenCC/TSCharacters.txt',import.meta.url))
const variants=Object.fromEntries(dict.toString('utf8').trimEnd().split(/\r?\n/).map(line=>line.split(/\s+/).slice(0,2)))
const rows=[]
for await(const line of createInterface({input:createReadStream(join(base,'signals.jsonl')),crlfDelay:Infinity})){
 const r=JSON.parse(line)
 if(r.asr_metric!=='CER')continue
 assert.equal(r.corpus,'mandarin')
 const {row,id,sha256,duration,asr_ref,asr,asr_edits,asr_folded,asr_units,asr_hyp}=r
 rows.push({row,id,sha256,duration,asr_ref,asr,asr_edits,asr_folded,asr_units,asr_hyp,
  target_id:r.target_id??id,kind:r.bucket==='expanded'?r.kind:'source'})
}
const payload={rows,variants,table_sha256:createHash('sha256').update(dict).digest('hex')}
const run=input=>recountMandarin(input,content.groups)
const result=run(payload)
assert.equal(rows.length,800)
assert.equal(result.targets.length,new Set(rows.filter(v=>v.kind!=='source').map(v=>v.target_id)).size)
const pool=new Map(rows.map(v=>[v.row,v]))
for(const t of result.targets){
 const [human,...rest]=t.rows.map(v=>pool.get(v))
 assert.equal(human.kind,'source')
 assert.equal(human.id,t.id)
 assert.equal(t.text,human.asr_ref)
 assert.equal(rest.length,3*t.prompts.length)
 assert.equal(Math.max(...rest.map(v=>v.asr_edits)),pool.get(t.worst).asr_edits)
}
for(const item of result.observations){
 const a=item.raw
 assert.equal(a.ok+a.sub+a.del,item.asr_units)
 assert.equal(a.ok+a.sub+a.ins,item.asr_hyp)
}
for(const patch of [{asr:' '},{asr_edits:-1},{asr_folded:-1},{target_id:'missing'},{row:0},{kind:'unknown-condition'}]){
 const modified={...payload,rows:[{...rows[0],...patch},...rows.slice(1)]}
 assert.throws(()=>run(modified),/普通话逐字核对失败/)
}
assert.throws(()=>run({...payload,variants:{}}),/普通话逐字核对失败/)
assert.throws(()=>run({...payload,rows:rows.slice(0,-1)}),/普通话逐字核对失败/)
assert.throws(()=>run({...payload,rows:rows.concat(rows[1])}),/普通话逐字核对失败/)
console.log('Verified',rows.length,'Mandarin recordings,',result.targets.length,'paired targets, 9 corruption tests')
