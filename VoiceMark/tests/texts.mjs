// Recompute the browser's token alignment on every available ASR result.
import assert from 'node:assert/strict'
import {createReadStream} from 'node:fs'
import {createInterface} from 'node:readline'
import {fileURLToPath} from 'node:url'
import path from 'node:path'
import {align,symbols} from '../public/alignment.js'
const file=process.argv[2]||fileURLToPath(new URL('../data/signals.jsonl',import.meta.url))
const totals={expanded:0,original:0,uppercase:0,small:0,second:0}
function test(name,ref,hyp,edits,units,n,zh,id){
 const result=align(ref,hyp,zh)
 assert(result,id)
 assert.equal(result.edits,edits,id)
 assert.equal(result.units,units,id)
 assert.equal(result.sub+result.del+result.ins,edits,id)
 if(n!=null)assert.equal(result.recognized,n,id)
 for(const [key,text] of [['x',ref],['y',hyp]]){
  assert.deepEqual(result.steps.map(v=>v[key]).filter(v=>v!=null),symbols(text,zh),id)
 }
 totals[name]++
}
for await(const line of createInterface({input:createReadStream(file),crlfDelay:Infinity})){
 const r=JSON.parse(line)
 if(r.asr_metric)test(r.bucket==='expanded'?'expanded':'original',r.asr_ref,r.asr,r.asr_edits,r.asr_units,r.asr_hyp,r.asr_metric==='CER',r.id)
 if(r.alt_asr!=null)test('second',r.target,r.alt_asr,r.alt_edits,r.asr_units??r.words,r.alt_words,false,r.id)
 if(r.upper_alt_asr!=null)test('second',r.upper_target,r.upper_alt_asr,r.upper_alt_edits,r.upper_units,r.upper_alt_words,false,r.id)
 if(r.upper_wave)test('uppercase',r.upper_target,r.upper_asr,r.upper_edits,r.upper_units,r.upper_hyp,false,r.id)
 if(r.bucket==='suite'&&r.asr!=null)test('small',r.target,r.asr,r.edits,r.words,null,false,r.id)
}
console.log(path.basename(file),totals)
if(!process.argv[2])assert.deepEqual(totals,{expanded:11990,original:5530,uppercase:2190,small:80,second:13660})
