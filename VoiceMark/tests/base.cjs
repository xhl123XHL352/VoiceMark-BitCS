/* Test a base installation without records/ and without any clone weights. */
const {chromium}=require('playwright'),assert=require('node:assert/strict')
const path=require('node:path'),fs=require('node:fs'),crypto=require('node:crypto')
const [url,out,channel='chrome']=process.argv.slice(2)
assert(/^http:\/\/127\.0\.0\.1:\d+\/$/.test(url)&&out&&['chrome','msedge'].includes(channel))
const sha=b=>crypto.createHash('sha256').update(b).digest('hex')
fs.mkdirSync(out)
const info={channel,errors:[],checks:[],start:new Date().toISOString()}
function ok(label,test){assert.ok(test,label);info.checks.push(label);console.log('OK',label)}
;(async()=>{
 const browser=await chromium.launch({headless:true,channel,args:['--mute-audio','--no-first-run','--disable-background-networking']})
 info.version=browser.version()
 try{
  const ctx=await browser.newContext({viewport:{width:1366,height:850},acceptDownloads:true})
  const page=await ctx.newPage()
  page.setDefaultTimeout(30000)
  page.on('pageerror',e=>info.errors.push(e.message))
  page.on('response',r=>{if(r.status()>=400)info.errors.push(r.url()+' '+r.status())})
  await page.route('**/*',r=>r.request().url().startsWith(url)?r.continue():r.abort())
  const get=async path=>{const r=await ctx.request.get(url+path);assert.equal(r.status(),200);return r.json()}
  const cfg=await get('api/health')
  ok('no recording volume or clone weights',!cfg.audio&&!cfg.clone&&cfg.compact>4&&cfg.local_waves.length===cfg.compact)
  assert.equal(new Set(cfg.local_waves).size,cfg.compact)
  for(let n=0;n<cfg.compact;n+=3){
   await Promise.all(cfg.local_waves.slice(n,n+3).map(async key=>{
    const r=await ctx.request.get(url+'api/audio/'+key+'.wav')
    assert.equal(r.status(),200,key)
    assert.equal(sha(await r.body()),key)
    await r.dispose()
   }))
  }
  info.downloads=cfg.compact
  console.log('validated local WAV hashes',cfg.compact)
  await page.goto(url)
  await page.waitForSelector('#execute:enabled')
  for(const item of cfg.examples){
   await page.click('[data-example="'+item.key+'"]')
   await page.waitForFunction(x=>document.querySelector('#refText').value===x,item.ref)
   const ready=page.waitForEvent('download')
   await page.click('#saveAudio')
   assert.equal(sha(fs.readFileSync(await (await ready).path())),item.sha256)
  }
  ok('four input examples work independently of the experiment files',cfg.examples.length===4)
  await page.click('[data-act=clone]')
  ok('clone is not offered without installed weights',await page.isDisabled('#execute')&&(await page.innerText('#notice')).includes('F5-TTS'))
  await page.click('[data-tab=records]')
  await page.waitForSelector('#list .entry')
  const raw=await get('api/rows?bucket=direct&limit=100')
  const missing=raw.rows.slice(0,12).find(r=>!cfg.local_waves.includes(r.sha256))
  assert.ok(missing)
  await page.click('#list [data-row="'+missing.row+'"]')
  await page.waitForSelector('#modalContent .clip-absent')
  ok('metadata-only record clearly identifies missing WAV',
   (await page.innerText('#modalContent')).includes('05 包')&&await page.locator('#modalContent audio,#modalContent a[download],#modalContent [data-use=detect]').count()===0)
  const ready=page.waitForEvent('download')
  await page.click('#modalContent [data-use=json]')
  assert.equal(JSON.parse(fs.readFileSync(await (await ready).path(),'utf8')).sha256,missing.sha256)
  await page.locator('#modal').screenshot({path:path.join(out,'metadata.png')})
  await page.click('#dismiss')
  await page.selectOption('#filter','available')
  const subset=await get('api/rows?bucket=direct&show=available&limit=1')
  await page.waitForFunction(n=>document.querySelector('#list .entry')?.dataset.row===String(n),subset.rows[0].row)
  await page.click('#list .entry')
  await page.waitForFunction(()=>document.querySelector('#modalContent audio')?.duration>0)
  const example=page.locator('#modalContent audio').first()
  await example.evaluate(a=>a.play())
  await page.waitForFunction(()=>document.querySelector('#modalContent audio')?.currentTime>.1,null,{timeout:15000})
  const seconds=await example.evaluate(a=>{a.pause();return a.currentTime})
  info.played_seconds=seconds
  info.buttons=await page.locator('#modalContent [data-use]').evaluateAll(all=>all.map(t=>t.dataset.use))
  await page.locator('#modal').screenshot({path:path.join(out,'local.png')})
  ok('available recording plays',seconds>0&&await page.isVisible('#modalContent [data-use=detect]'))
  await page.click('#dismiss')
  await page.selectOption('#scope','expanded')
  const firstExpanded=await get('api/rows?bucket=expanded&limit=1')
  await page.waitForFunction(n=>document.querySelector('#scope').value==='expanded'&&
      document.querySelector('#list .entry')?.dataset.row===String(n),firstExpanded.rows[0].row)
  await page.selectOption('#filter','available')
  const selected=await get('api/rows?bucket=expanded&show=available&limit=1')
  await page.waitForFunction(n=>document.querySelector('#list .entry')?.dataset.row===String(n),selected.rows[0].row)
  await page.click('#list .entry')
  await page.waitForFunction(()=>[...document.querySelectorAll('#modalContent audio')].every(a=>a.duration>0))
  ok('selected F5 outputs include their reference WAV',await page.locator('#modalContent audio').count()>=2&&
      await page.locator('#modalContent .clip-absent').count()===0)
  await page.click('#dismiss')
  await page.click('[data-tab=clone]')
  await page.click('[data-use=bigPairs]')
  await page.click('#mandarinAudit > summary')
  await page.waitForSelector('#zhSentence')
  const zh=await get('api/mandarin')
  const targets=new Set(zh.rows.filter(v=>v.asr_edits>v.asr_units).map(v=>v.target_id))
  const paired=zh.rows.filter(v=>targets.has(v.target_id))
  ok('same-text examples for high Mandarin edit counts are packaged',paired.length>0&&paired.every(v=>cfg.local_waves.includes(v.sha256)))
  await page.waitForFunction(()=>document.querySelector('#zhClip audio')?.duration>0)
  const absent=zh.rows.find(v=>v.kind!=='source'&&!cfg.local_waves.includes(v.sha256))
  assert.ok(absent)
  const row=await page.locator('#zhSentence option').evaluateAll((options,target)=>options.find(v=>v.textContent.endsWith('　'+target))?.value,absent.asr_ref)
  assert.ok(row)
  await page.selectOption('#zhSentence',row)
  await page.click('[data-zh-row="'+absent.row+'"]')
  ok('missing Mandarin WAV keeps the exact ASR text',await page.isVisible('#zhClip .clip-absent')&&
      (await page.textContent('#zhClip .zh-text')).includes(absent.asr)&&await page.locator('#zhClip audio').count()===0)
  await page.click('#mandarinAudit > summary')
  const {reference}=await get('api/stats')
  await page.click('#referenceBoard > summary')
  await page.waitForSelector('#referenceDetails[data-row]')
  for(const id of new Set(Object.values(reference.examples))){
   const pair=await get('api/reference?id='+id)
   for(const entry of pair.pair){
    for(const key of ['prompt','prepared','base','aligned']){
     assert.ok(cfg.local_waves.includes(entry[key+'_sha256']),id+' '+entry.kind+' '+key)
    }
   }
  }
  await page.waitForFunction(()=>Array.from(document.querySelectorAll('#referenceDetails audio')).every(el=>el.duration>0))
  ok('long-prompt reference and continuation audio play from compact kit',await page.locator('#referenceDetails audio').count()===4)
  const id=reference.ids.find(id=>!Object.values(reference.examples).includes(id))
  const {pair:[,result]}=await get('api/reference?id='+id)
  await page.selectOption('#referenceId',id)
  await page.waitForSelector('#referenceDetails[data-row="'+result.row+'"]')
  const missingCount=['prompt','prepared','base','aligned'].filter(k=>!cfg.local_waves.includes(result[k+'_sha256'])).length
  ok('unpacked reference metadata never requests a missing recording',missingCount>0&&
     (await page.locator('#referenceDetails .clip-absent').count())===missingCount&&
     (await page.textContent('#referenceDetails')).includes(result.target)&&await page.isEnabled('#saveReference'))
  assert.deepEqual(info.errors,[])
  info.end=new Date().toISOString()
 }finally{fs.writeFileSync(path.join(out,'checks.json'),JSON.stringify(info,null,2));await browser.close()}
})().catch(e=>{console.error(e);process.exitCode=1})
