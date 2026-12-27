/* Replay file evidence in the browser. Keep the raw file in the test client. */
const {chromium}=require('playwright'),assert=require('node:assert/strict')
const path=require('node:path'),fs=require('node:fs'),crypto=require('node:crypto')
const [url,out,channel='chrome']=process.argv.slice(2)
assert(/^http:\/\/127\.0\.0\.1:\d+\/$/.test(url)&&out&&['chrome','msedge'].includes(channel))
const sha=b=>crypto.createHash('sha256').update(b).digest('hex')
fs.mkdirSync(out)
const info={channel,start:new Date().toISOString(),checks:[],errors:[],trace:[]}
function ok(label,v){assert.ok(v,label);info.checks.push(label);console.log('OK',label)}
;(async()=>{
 const browser=await chromium.launch({channel,headless:true,args:['--mute-audio','--no-first-run','--disable-background-networking']})
 info.browser=browser.version()
 try{
  const ctx=await browser.newContext({acceptDownloads:true,viewport:{width:1440,height:940}})
  const p=await ctx.newPage()
  p.setDefaultTimeout(16000)
  p.on('pageerror',e=>info.errors.push(e.message))
  p.on('response',r=>{if(r.status()>=400)info.errors.push(r.status()+' '+r.url())})
  await p.route('**/*',r=>{
   const req=r.request(),where=req.url()
   if(where.startsWith('blob:')||where.startsWith('data:'))return r.continue()
   if(!where.startsWith(url)||req.method()!=='GET'||req.postData()){
    info.errors.push(req.method()+' '+where)
    return r.abort()
   }
   if(where.startsWith(url+'api/trace?'))info.trace.push(where.slice(url.length))
   return r.continue()
  })
  const api=async route=>{const res=await ctx.request.get(url+route);assert.equal(res.status(),200);return res}
  const row=async n=>(await (await api('api/rows?start='+(n-1)+'&limit=1')).json()).rows[0]
  const click=q=>p.locator(q).first().click()
  const snap=async filename=>p.locator('#traceCard').screenshot({path:path.join(out,filename+'.png')})
  const get=async h=>{
   const item=await api('api/audio/'+h+'.wav')
   const data=await item.body()
   assert.equal(sha(data),h)
   return data
  }
  const result=async h=>{
   await p.waitForFunction(k=>document.querySelector('#traceResult .hash')?.textContent.includes(k),h)
   return await (await api('api/trace?sha256='+h)).json()
  }
  const enter=async text=>{
   await p.fill('#traceQuery',text)
   await p.locator('#traceQuery').press('Enter')
  }
  async function download(selector){
   const next=p.waitForEvent('download')
   await click(selector)
   return fs.readFileSync(await (await next).path())
  }
  const meta=await (await api('api/stats')).json(),cfg=await (await api('api/health')).json()
  const [index,second]=meta.consistency.conflicting_reads[0]
  const main=await row(index),other=await row(second),key=main.sha256
  assert.equal(key,other.sha256)
  assert.notEqual(main.pred,other.pred)
  assert.equal(main.id,'2300-131720-0041')
  await p.goto(url+'#records')
  await click('#traceCard > summary')
  await click('#traceExample')
  const hit=await result(key)
  const all=hit.observations
  assert.ok(hit.found&&hit.verified_bytes>0)
  assert.deepEqual(all.map(r=>r.row),[index,second])
  assert.equal(hit.links.filter(v=>v.field==='prompt').length>0,true)
  const displayed=await p.locator('#traceResult > .table-wrap tbody tr td:nth-child(5)').allTextContents()
  ok('one WAV with both distinct readings',displayed.map(v=>v.replaceAll(' ','')).join(',')===[main.pred,other.pred].join(','))
  const difference=main.pred.split('').flatMap((v,i)=>other.pred[i]===v?[]:[i+1])
  const note=await p.innerText('#traceRepeat')
  ok('differing candidates stay below the threshold',note.includes(difference.join('、'))&&note.includes('低于 0.01')&&main.score<.01&&other.score<.01)
  info.matched=[index,second]
  await snap('same-wave')
  await p.waitForFunction(()=>document.querySelector('#traceResult audio')?.duration>0)
  assert.deepEqual(JSON.parse(await download('#saveTrace')),hit)
  const wav=await download('#traceResult a[download]')
  ok('the downloaded WAV and lookup use the same SHA-256',sha(wav)===key&&wav.length===hit.verified_bytes)
  await click('#traceResult [data-trace-row="'+second+'"]')
  await p.waitForSelector('#modalContent [data-use=json]')
  assert.equal(JSON.parse(await download('#modalContent [data-use=json]')).sha256,key)
  await click('#dismiss')
  if(hit.readback){
   await click('#traceReadback > summary')
   assert.equal(await p.locator('.readback-frames rect').count(),hit.readback.focus.frames)
   assert.equal(await p.locator('.readback-frames rect title').count(),hit.readback.focus.changed_indices.length)
   assert.equal(await p.locator('.readback-bits mark').count(),difference.length*2)
   const rows=p.locator('#traceReadback .readback-content > .table-wrap').first().locator('tbody tr')
   assert.equal(await rows.count(),6)
   const crossover=p.locator('#traceReadback .readback-cross tbody tr')
   assert.equal(await crossover.count(),8)
   const pred=await rows.locator('td:nth-child(2)').allTextContents()
   assert.deepEqual(pred.map(s=>s.replaceAll(' ','')),Object.values(hit.readback.sample.observed).map(v=>v.pred))
   const mixed=await crossover.locator('td:nth-child(4)').allTextContents()
   assert.deepEqual(mixed.map(s=>s.replaceAll(' ','')),hit.readback.focus.crossover.map(v=>v.pred))
   ok('six actual environments and eight feature combinations',hit.readback.n===99&&hit.readback.utterances===33)
   await p.locator('#traceReadback').screenshot({path:path.join(out,'readback.png')})
   await p.setViewportSize({width:375,height:812})
   assert(await p.evaluate(()=>document.documentElement.scrollWidth<=innerWidth+1))
   await p.setViewportSize({width:1440,height:940})
   await click('#traceReadback > summary')
  }
  await click('#traceResult .trace-details:not(#traceReadback) > summary')
  const link=hit.links[0]
  await click('#traceResult [data-trace-row="'+link.row+'"][data-field="'+link.field+'"]')
  const linked=JSON.parse(await download('#modalContent [data-use=json]'))
  ok('reference use points at the linked observation',linked.row===link.row&&linked[link.field]===key)
  await click('#dismiss')
  await p.setViewportSize({width:375,height:812})
  await snap('same-wave-compact')
  ok('narrow window does not scroll horizontally',await p.evaluate(()=>document.documentElement.scrollWidth<=innerWidth+1))
  await p.setViewportSize({width:1440,height:940})
  await enter('0')
  assert.ok((await p.innerText('#traceStatus')).includes('主表行号'))
  await enter('not-a-row')
  assert.equal(await p.locator('#traceResult audio').count(),0)
  await enter('#'+main.row)
  assert.deepEqual(await result(key),hit)
  const sample=cfg.examples[0],raw=await get(sample.sha256)
  await p.setInputFiles('#traceFile',{name:'核查与下载 01.wav',mimeType:'audio/wav',buffer:raw})
  const local=await result(sample.sha256)
  ok('browser SHA-256 and an included sample agree',local.samples.includes(sample.key)&&local.verified_bytes===raw.length)
  await enter(key.toUpperCase())
  assert.deepEqual(await result(key),hit)
  await p.setInputFiles('#traceFile',{name:'换文件名.wav',mimeType:'audio/wav',buffer:raw})
  await result(sample.sha256)
  await p.locator('#traceCard').evaluate(async(el,bytes)=>{
   const event=new DataTransfer()
   event.items.add(new File([new Uint8Array(bytes)],'只改文件名.wav',{type:'audio/wav'}))
   el.dispatchEvent(new DragEvent('drop',{dataTransfer:event,bubbles:true,cancelable:true}))
  },Array.from(wav))
  assert.deepEqual(await result(key),hit)
  ok('drag and drop finds the same WAV despite a new filename',(await p.innerText('#traceStatus')).includes('只改文件名.wav'))
  const shorter=wav.subarray(0,wav.length-2)
  await p.setInputFiles('#traceFile',{name:'short.wav',mimeType:'audio/wav',buffer:shorter})
  const miss=await result(sha(shorter))
  ok('a truncated in-memory copy has no match and no playback',!miss.found&&miss.verified_bytes===null&&await p.locator('#traceResult audio').count()===0)
  await snap('different-bytes')
  if(meta.reference){
   const id=Object.values(meta.reference.examples)[0]
   const {pair}=await (await api('api/reference?id='+id)).json()
   for(const h of [pair[1].aligned_sha256,pair[1].prepared_sha256]){
    await enter(h)
    const v=await result(h)
    assert.ok(v.extra.some(x=>x.id===id&&x.table==='f5-reference-records.jsonl')&&v.verified_bytes>0)
   }
   ok('clipped prompt and replay output are linked separately',true)
  }
  if(!cfg.audio){
   const record=(await (await api('api/rows?limit=100')).json()).rows.find(r=>!cfg.local_waves.includes(r.sha256))
   await enter(String(record.row))
   const summary=await result(record.sha256)
   ok('base kit distinguishes matching metadata and missing audio',summary.found&&summary.verified_bytes===null&&await p.locator('#traceResult audio').count()===0)
  }
  assert.ok(info.trace.length>=7)
  ok('file lookup sends only a digest to the local service',info.trace.every(v=>/^api\/trace\?sha256=[0-9a-f]{64}$/.test(v))&&!info.errors.length)
  info.end=new Date().toISOString()
 }finally{
  fs.writeFileSync(path.join(out,'trace.json'),JSON.stringify(info,null,2))
  await browser.close()
 }
})().catch(e=>{console.error(e);process.exitCode=1})
