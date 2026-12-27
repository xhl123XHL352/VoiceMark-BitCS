/* Test real data views against the local API. Called with an already running back end. */
const {chromium}=require('playwright'),assert=require('node:assert/strict')
const path=require('node:path'),fs=require('node:fs'),crypto=require('node:crypto')
const [url,folder,channel='chrome',stage='release']=process.argv.slice(2)
if(!url||!/^http:\/\/127\.0\.0\.1:\d+\/$/.test(url)||!folder)throw Error('node tests/research.cjs http://127.0.0.1:7860/ <new-folder> [chrome|msedge]')
const root=path.resolve(folder)
fs.mkdirSync(root)
const sha=v=>crypto.createHash('sha256').update(v).digest('hex')
const report={channel,start:new Date().toISOString(),checks:[],external:[],exceptions:[],requests:[],downloads:[]}
const store=(name,obj)=>fs.writeFileSync(path.join(root,name),JSON.stringify(obj,null,2))
const log=(title,v=true)=>{assert.ok(v,title);report.checks.push(title);console.log('OK',title)}
const microphone=path.join(__dirname,'../samples/libri.wav')
;(async()=>{
 const browser=await chromium.launch({channel,headless:true,args:['--mute-audio','--no-first-run','--disable-background-networking',
   '--use-fake-device-for-media-stream','--use-fake-ui-for-media-stream','--use-file-for-fake-audio-capture='+microphone]})
 report.browser=browser.version()
 const context=await browser.newContext({acceptDownloads:true,viewport:{width:1440,height:940},permissions:['microphone']})
 const p=await context.newPage()
 const click=s=>p.locator(s).first().click()
 const shown=s=>p.waitForSelector(s,{state:'visible',timeout:30000})
 const text=s=>p.locator(s).first().innerText()
 const snap=name=>p.screenshot({path:path.join(root,name+'.png'),fullPage:true})
 const flush=async selector=>{await p.waitForFunction(x=>!document.querySelector(x)?.disabled,selector)}
 const data=async path=>{const r=await context.request.get(url+path);assert.equal(r.status(),200);return await r.json()}
 let priorDownload=0
 const getFile=async selector=>{
   // Avoid issuing a burst of synthetic clicks at the browser's automatic-download limit.
   const remaining=350-(Date.now()-priorDownload)
   if(remaining>0)await p.waitForTimeout(remaining)
   const button=p.locator(selector).first()
   await button.scrollIntoViewIfNeeded()
   const item={selector,started:new Date().toISOString()}
   report.downloads.push(item)
   const [file]=await Promise.all([p.waitForEvent('download',{timeout:30000}),button.click()])
   priorDownload=Date.now()
   item.name=file.suggestedFilename()
   const saved=await file.path()
   assert(saved,selector+' download failed')
   const body=fs.readFileSync(saved)
   item.sha256=sha(body)
   item.bytes=body.length
   return body
 }
 const post=async selector=>{
   const next=p.waitForResponse(r=>r.request().method()==='POST')
   await click(selector)
   const res=await next
   assert.equal(res.status(),202)
   await p.waitForFunction(()=>!!document.querySelector('#results .result-grid')||!document.querySelector('#notice').hidden)
   if(await p.isVisible('#notice'))throw Error(await text('#notice'))
   await flush('#execute')
   const obj=JSON.parse(await getFile('#results [data-use="json"]'))
   const item={action:obj.action,id:obj.id,input:obj.source.sha256,prediction:obj.tracks.map(t=>t.prediction),seconds:obj.elapsed}
   report.requests.push(item)
   store(obj.action+'-'+report.requests.length+'.json',obj)
   return obj
 }
 const pageFit=async (tab,width)=>{
  await p.setViewportSize({width,height:844})
  await click('nav [data-tab="'+tab+'"]')
  await shown('#'+tab+' h1')
  await p.waitForTimeout(240)
  log('layout '+tab+' width '+width,await p.evaluate(()=>document.documentElement.scrollWidth<=innerWidth+1))
 }
 try{
  p.on('pageerror',e=>report.exceptions.push(String(e)))
  p.setDefaultTimeout(160000)
  await p.route('**/*',route=>{
   const loc=route.request().url()
   if(loc.startsWith(url)||loc.startsWith("blob:")||loc.startsWith("data:"))return route.continue()
   report.external.push(loc.split('?')[0]);return route.abort()
  })
  const meta=await data('api/stats')
  if(stage==='release')assert.equal(meta.complete,true)
  const checkRecount=async(corpus,chain,group,download)=>{
   const response=p.waitForResponse(r=>r.url().startsWith(url+'api/readings?'))
   await click('#recount > summary')
   const raw=await (await response).json()
   assert.equal(raw.corpus,corpus);assert.equal(raw.chain,chain)
   assert.equal(raw.readings.length,3*group.n)
   for(const item of raw.readings){
    assert.deepEqual(Object.keys(item).sort(),['corpus','id','kind','pred','row','score','sha256','source_sha256','speaker','truth'])
   }
   await shown('#recountOK')
   assert.equal(await p.locator('#recount tbody tr').count(),Object.keys(group.counts).length)
   const numbers=await p.locator('#recount tbody tr').evaluateAll(rows=>rows.map(row=>Array.from(row.cells).slice(1).map(c=>Number(c.textContent.replaceAll(',','')))))
   assert.deepEqual(numbers,Object.values(group.counts).map(t=>Object.values(t)))
   if(download){
    const output=JSON.parse(await getFile('#saveRecount'))
    assert.deepEqual(output.mismatch,[])
    assert.deepEqual(output.counts,group.counts)
    assert.equal(output.rows.length,group.n*3)
    assert.equal(output.settings.radius,corpus==='vctk100'?1:2)
    for(const [i,row] of raw.readings.entries()){
     for(const k of Object.keys(row))assert.equal(row[k],output.rows[i][k])
    }
    await p.locator('#recount').screenshot({path:path.join(root,'recount-'+corpus+'.png')})
    if(corpus==='dev'){
     assert.equal(await p.locator('#recountItems option').count(),group.ci.unknown_false.yes_to_no)
     await p.selectOption('#recountCategory','1')
     const n=group.ci.unknown_false.no_to_yes
     assert.equal(await p.locator('#recountItems option').count(),n)
     await p.selectOption('#recountItems',String(n-1))
     await click('#openRecountRow')
     const row=JSON.parse(await getFile('#modalContent [data-use=json]'))
     assert.equal(row.old,null);assert(row.new)
     const observed=output.rows.find(t=>t.row===row.row)
     assert.equal(observed.sha256,row.sha256)
     assert.equal(observed.votes.bit2,row.new)
     await click('#dismiss')
    }
   }
   await click('#recount > summary')
  }
  await p.goto(url+'#attribution')
  await shown('#strategy')
  await p.selectOption('#corpusSelect','dev')
  log('pooled speaker count', (await text('.context-card')).includes(meta.open.dev.raw.speakers+' 名'))
  for(const chain of Object.keys(meta.open.dev)){
   await click('[data-chain="'+chain+'"]')
   for(const key of Object.keys(meta.design.ablation).filter(k=>k!=='demo')){
    await p.selectOption('#strategy',key)
    const wanted=Object.values(meta.open.dev[chain].counts[key])
    const actual=await p.locator('.strip.alt span b').allTextContents()
    assert.deepEqual(actual.map(n=>Number(n.replaceAll(',',''))),wanted)
   }
  }
  log('all paired bars match calculated statistics')
  await p.selectOption('#strategy','bit2')
  for(const [corpus,groups] of Object.entries(meta.open)){
   await p.selectOption('#corpusSelect',corpus)
   for(const [chain,group] of Object.entries(groups)){
    await click('[data-chain="'+chain+'"]')
    await checkRecount(corpus,chain,group,corpus==='dev'&&chain==='raw')
   }
  }
  log('independent browser assignments with raw-only input and all new false attributions')
  const near=meta.open['dev-clean'].f5?.examples.near_unknown
  if(near){
   await p.selectOption('#corpusSelect','dev-clean')
   await click('[data-chain="f5"]')
   await click('.case-grid [data-row="'+near.row+'"]')
   await click('#sameSource > summary')
   await shown('#sameSource .trace-cell')
   assert.equal(await p.locator('#sameSource .trace-cell').count(),9)
   assert.equal(await p.locator('#sameSource [aria-current=true]').getAttribute('data-related'),String(near.row))
   assert((await text('#sameSource')).includes('未登记编号全部读对'))
   const linked=JSON.parse(await getFile('#exportRelated'))
   assert.equal(linked.rows.length,9)
   assert.equal(linked.id,near.id)
   for(const item of linked.rows){
    const {rows:[match]}=await data('api/rows?start='+(item.row-1)+'&limit=1')
    assert.deepEqual(match,item)
    assert.equal(item.source_sha256,near.source_sha256)
    if(item.chain==='f5')assert.equal(item.prompt,linked.rows.find(r=>r.row===item.prompt_row).sha256)
   }
   assert(await p.locator('#sameSource .table-wrap').evaluate(el=>el.scrollWidth<=el.clientWidth+1))
   await p.locator('#sameSource').screenshot({path:path.join(root,'all-conditions.png')})
   for(const chain of ['raw','opus','f5']){
    const item=linked.rows.find(r=>r.chain===chain&&r.kind==='registered')
    await click('[data-related="'+item.row+'"]')
    await shown('#sameSource [data-related="'+item.row+'"][aria-current=true]')
    const active=JSON.parse(await getFile('#modalContent [data-use=json]'))
    assert.equal(active.sha256,item.sha256)
    assert.equal(sha(await getFile('#modalContent a.outline[download]')),item.sha256)
   }
   await p.setViewportSize({width:390,height:840})
   assert(await p.locator('#sameSource .table-wrap').evaluate(el=>el.scrollWidth<=el.clientWidth+1))
   await p.locator('#sameSource [aria-current=true]').evaluate(el=>el.scrollIntoView({block:'center'}))
   await p.locator('#modal').screenshot({path:path.join(root,'all-conditions-mobile.png')})
   assert(await p.locator('#modal').evaluate(el=>el.scrollWidth<=el.clientWidth+1))
   await p.setViewportSize({width:1440,height:940})
   await click('#dismiss')
   log('trace all nine conditions to one input, verify prompts, switch and download WAV')
  }
  if(meta.registry){
   await click('#wideExperiment')
   await shown('#backTen')
   for(const tag of ['raw','opus']){
    await click('[data-chain="'+tag+'"]')
    await checkRecount('vctk100',tag,meta.registry.groups[tag],tag==='raw')
    const expected=Object.values(meta.registry.groups[tag].counts.adaptive)
    const values=await p.locator('#attribution table.registry-rules tr.selected').first().evaluate(el=>Array.from(el.cells).slice(1).map(c=>Number(c.innerText.replaceAll(',','').split(' ')[0])))
    assert.deepEqual(values,expected)
    if(meta.book_size){
     await click('#bookGrowth summary')
     for(const n of [10,14,15,50,100]){
      await click('[data-size="'+n+'"]')
      const size=meta.book_size.sizes[n-10]
      assert.equal(await p.inputValue('#growthSlider'),String(n))
      assert((await text('.size-summary')).includes('最多错 '+size.radius+' 位'))
      const wanted=Object.values(size[tag].adaptive).slice(0,5)
      const row=await p.locator('.size-counts tr.selected').evaluate(el=>Array.from(el.cells).slice(1).map(c=>Number(c.innerText)))
      assert.deepEqual(row,wanted)
      assert.equal(await p.locator('.size-plot polyline').count(),4)
      const layout=await p.locator('.size-plot').boundingBox()
      assert(layout.height>175 && layout.width>500)
     }
     for(const kind of ['space','all_clean','known_hit','all_unknown']){
       await p.selectOption('#growthMetric',kind)
       const graph=await p.locator('.size-plot polyline').evaluateAll(lines=>lines.map(line=>line.getAttribute('points')))
       assert(graph.every(s=>s.split(' ').length===91&&!s.includes('NaN')))
     }
     if(tag==='raw')await p.locator('#bookGrowth').screenshot({path:path.join(root,'book-growth.png')})
     log('matched label prefixes '+tag)
    }
   }
   await click('.case-grid [data-row]')
   const probe=JSON.parse(await getFile('#modalContent [data-use=json]'))
   assert.equal(probe.bucket,'registry')
   assert.equal(sha(await getFile('#modalContent a[download]')),probe.sha256)
   await click('#dismiss')
   await snap('hundred')
   log('actual registered 100-label raw and Opus data and listening case')
   await click('#backTen')
  }
  await click('[data-chain="raw"]')
  const block=meta.open.dev.raw
  await click('#gateStudy summary')
  for(const [i,v] of block.thresholds.entries()){
   await p.locator('#gateValue').evaluate((el,i)=>{el.value=String(i);el.dispatchEvent(new Event('input',{bubbles:true}))},i)
   const table=await p.locator('#thresholdResults tbody tr').evaluateAll(rows=>rows.map(r=>Array.from(r.cells).slice(1).map(c=>parseInt(c.innerText,10))))
   assert.deepEqual(table,[Object.values(v.demo),Object.values(v.bit2)])
  }
  await click('#defaultGate')
  log('all threshold comparisons and default',Number(await text('#gateNumber'))===.01)
  const eq=await p.locator('#controlsPanel>div.table-wrap tbody tr').nth(1).locator('td').allInnerTexts()
  log('matched capacity uses the fixed seed',eq.slice(1).join(',')===Object.values(block.equal_size.first).join(','))
  await p.locator('#controlsPanel').screenshot({path:path.join(root,'sensitivity.png')})
  await p.selectOption('#corpusSelect','mandarin')
  log('no imputed speaker count for Mandarin',(await text('.context-card')).includes('未提供说话人'))
  await p.selectOption('#corpusSelect','open')
  log('no extra Opus results for development recordings',await p.locator('[data-chain="opus"]').count()===0)
  if(meta.support){
   let reviewed=0,groups=0
   for(const [set,chains] of Object.entries(meta.support.groups)){
    await p.selectOption('#corpusSelect',set)
    for(const [tag,b] of Object.entries(chains)){
     await click('[data-chain="'+tag+'"]')
     await shown('#supportPanel')
     const read=await p.locator('.support-counts tbody tr').evaluateAll(list=>list.map(el=>Array.from(el.cells).slice(1).map(x=>parseInt(x.textContent.replaceAll(',',''),10))))
     assert.deepEqual(read,Object.entries(b.counts).map(([k,m])=>[...Object.values(m),b.correct_unknown_claimed[k]]))
     assert.equal(await p.locator('.support-curve tbody tr').count(),b.curve.length)
     for(const [name,item] of Object.entries(b.cases)){
      await p.selectOption('#supportCase',name)
      const detail=JSON.parse(await getFile('#supportSave'))
      assert.deepEqual(detail,item)
      const source=await p.locator('#supportEvidence audio').getAttribute('src')
      assert(source.endsWith(item.sha256+'.wav'))
      const response=await context.request.get(new URL(source,url).href)
      assert.equal(response.status(),200)
      assert.equal(sha(await response.body()),item.sha256)
      assert.equal(await p.locator('#supportEvidence .support-heads tbody tr').count(),4)
      reviewed++
     }
     if((set==='dev'||set==='open')&&tag==='raw'){
      if(b.cases.near)await p.selectOption('#supportCase','near')
      await p.locator('#supportPanel').screenshot({path:path.join(root,'review-'+set+'.png')})
      await p.setViewportSize({width:390,height:844})
      assert(await p.evaluate(()=>document.documentElement.scrollWidth<=innerWidth+1))
      await p.setViewportSize({width:1440,height:940})
     }
     groups++
    }
   }
   log('class-weight checks for '+groups+' groups and '+reviewed+' measured examples',groups>0&&reviewed>0)
  }
  await p.selectOption('#corpusSelect','dev')
  await click('[data-chain="opus"]')
  await click('.case-grid [data-row]')
  const id=meta.open.dev.opus.examples.unknown_fixed.id
  log('real fixed example', (await text('#modalTitle')).includes(id))
  const row=JSON.parse(await getFile('#modalContent [data-use="json"]'))
  const sound=await getFile('#modalContent a[download]')
  log('evidence WAV checksum',sha(sound)===row.sha256)
  const triple=await post('#modalContent [data-use="rerun"]')
  assert.equal(triple.action,'pair')
  const prev=await data('api/rows?bucket=open&corpus='+row.corpus+'&q='+encodeURIComponent(row.id))
  log('rerun starts from real clean input',triple.source.sha256===prev.rows.find(r=>r.kind==='clean'&&r.chain==='raw').sha256)
  log('six independently inspected recordings',triple.tracks.length===6&&new Set(triple.tracks.map(t=>t.sha256)).size===6)
  for(let i=0;i<6;i++){
   const t=triple.tracks[i]
   await click('[data-paired="'+i+'"]')
   const downloaded=await getFile('#saveAudio')
   assert.equal(sha(downloaded),t.sha256)
   fs.writeFileSync(path.join(root,'live-'+t.kind+'.wav'),downloaded)
   assert.equal(t.check?.expected||null,prev.rows.find(x=>x.kind===t.condition&&x.chain===t.chain).truth)
   assert.equal(t.symbols.length,4)
   assert.ok(t.frame_scores.length)
  }
  log('all six downloads have the reported WAV contents')
  await p.evaluate(()=>window.scrollTo(0,0));await snap('live-pair')
  await click('#results details>summary')
  log('class indices can be inspected',await p.locator('#results details tbody tr').count()===4)
  await p.fill('#unknown',triple.payload)
  log('registered unknown blocked',await p.isDisabled('#execute'))
  await click('#pairRandom')
  log('valid random unknown accepted',await p.isEnabled('#execute'))
  await click('[data-tab=clone]')
  await shown('#person')
  const cases=await data('api/cases')
  for(const engine of Object.keys(cases[0].models)){
   await click('[data-engine="'+engine+'"]')
   await p.selectOption('#person',String(cases.length-1))
   for(const style of Object.keys(cases.at(-1).models[engine])){
    await p.selectOption('#styleSelect',style)
    const last=cases.at(-1).models[engine][style].VoiceMark
    await p.waitForFunction(()=>document.querySelectorAll('.sound-tile .duration').length===4&&Array.from(document.querySelectorAll('.sound-tile .duration')).every(v=>v.textContent.endsWith(' s')))
    assert.equal(await p.locator('.clone-read .sequence').last().innerText().then(s=>s.replace(/\s/g,'')),last.pred)
    await click('.clone-read [data-row]')
    assert.equal(await p.locator('#modalContent .miss').count(),last.errors)
    await click('#dismiss')
   }
   await click('.sound-tile .play');await shown('.sound-tile.playing')
   await click('.sound-tile.playing .play')
   log('audio, bits and detail '+engine)
   if(engine==='MaskGCT'&&meta.thread_checks){
    const probes=meta.thread_checks.cases[cases.at(-1).id]
    assert.equal(await p.locator('[data-thread]').count(),probes.length)
    for(let i=0;i<probes.length;i++){
     const expected=probes[i]
     await click('[data-thread="'+i+'"]')
     const file=JSON.parse(await getFile('#modalContent [data-use="threadJson"]'))
     assert.deepEqual(file,expected)
     assert.equal(sha(await getFile('#modalContent a[download]:first-of-type')),expected.prompt)
     const actual=await p.locator('#modalContent audio').nth(1).getAttribute('src')
     assert.equal(sha(await (await context.request.get(url+actual.slice(1))).body()),expected.sha256)
     await click('#dismiss')
    }
    await p.locator('#threadReview').screenshot({path:path.join(root,'mask-threads.png')})
    log('all MaskGCT settings match archived audio and current measurements')
   }
  }
  await click('[data-tab=records]')
  await shown('#list .entry')
  await click('#next')
  await p.waitForFunction(()=>+document.querySelector('#jump').value===2)
  log('page two', (await text('#list tr td')).trim()==='13')
  if(stage==='release')assert.equal(meta.libri_split.summary.length,4)
  if(meta.libri_split){
   await click('[data-board=direct]')
   if(stage==='release'){
    await click('#assignmentPanel summary')
    await shown('#sharedId')
    const source=await data('api/assignments')
    const dump=JSON.parse(await getFile('#saveShared'))
    assert.deepEqual(dump.rows,source)
    const metrics=dump.report
    assert.equal(source.length,4600)
    assert.equal(metrics.unique,4448)
    assert.equal(metrics.recordings,301)
    assert.equal(metrics.acrossSpeakers,148)
    assert.deepEqual(metrics.frequencies,{1:4299,2:146,3:3})
    for(const field of ['inputs','clean','marked'])assert.equal(metrics[field],4600)
    assert.equal(await p.locator('#sharedId option').count(),149)
    await p.selectOption('#sharedId',metrics.shared.at(-1).truth)
    assert.equal(await p.locator('#sharedDetails tbody tr').count(),2)
    await p.selectOption('#sharedId','1100101000110011')
    assert.equal(await p.locator('#sharedDetails tbody tr').count(),3)
    await p.locator('#assignmentPanel').screenshot({path:path.join(root,'assignments.png')})
    await p.setViewportSize({width:390,height:844})
    assert.ok(await p.evaluate(()=>document.documentElement.scrollWidth<=window.innerWidth+1))
    await p.locator('#assignmentPanel').screenshot({path:path.join(root,'assignments-narrow.png')})
    await p.setViewportSize({width:1440,height:960})
    await click('#findShared')
    await p.waitForFunction(()=>document.querySelector('#counts b').textContent.startsWith('3 '))
    assert.deepEqual(await p.locator('#list .entry').evaluateAll(a=>a.map(v=>+v.dataset.row)),[1398,4080,5140])
    log('4600 different inputs, 149 repeated payloads and exact truth filter')
    await click('#assignmentPanel summary')
    await click('#reset')
   }
   await click('#libriDesign summary')
   const info=meta.libri_split.summary.filter(v=>v.bucket==='direct')
   assert.equal(info.length,2)
   for(const [i,item] of info.entries()){
    const line=await p.locator('#libriDesign tbody tr').nth(i).innerText()
    assert.ok(line.includes(item.split)&&line.includes(item.exact+' / '+item.n)&&line.includes(item.correct+' / '+item.total))
   }
   await click('[data-split="test-other"]')
   await p.waitForFunction(()=>document.querySelector('#counts b').textContent.startsWith('174 '))
   const subset=(await getFile('#csv')).toString('utf8').trim().split('\n')
   log('87 test-other prompts kept separate from 2513 test-clean prompts',
       subset.length===175&&subset.slice(1).every(line=>line.includes('3528-')&&line.includes('test-other')))
   await click('[data-split="test-clean"]')
   await p.waitForFunction(()=>document.querySelector('[data-key=libri_split]')?.value==='test-clean'&&
     document.querySelector('#counts b').textContent.replace(/,/g,'').startsWith('5026 '))
   await click('#reset')
  }
  await p.fill('#q','no_such_recording_xyz');await shown('.no-results')
  await click('#exampleA')
  await p.waitForFunction(()=>document.querySelector('#counts b').textContent.startsWith('1 '))
  await click('#list .entry')
  const one=JSON.parse(await getFile('#modalContent [data-use="json"]'))
  assert.equal(one.id,'4507-16021-0051')
  const missed=Array.from(one.pred).flatMap((v,i)=>one.truth[i]===v?[]:[i+1])
  log('4507 automatic error positions',(await text('#modalContent')).includes(missed.join('、')))
  await click('#dismiss')
  const csv=(await getFile('#csv')).toString('utf8')
  log('filtered CSV checksum and ID',csv.includes(one.sha256)&&csv.includes(one.id)&&csv.trim().split('\n').length===2)
  if(stage==='release'){
   await click('#exampleB')
   await p.waitForFunction(()=>document.querySelector('#list').innerText.includes('1995-1836-0000'))
   await click('#list .entry')
   const two=JSON.parse(await getFile('#modalContent [data-use="json"]'))
   log('1995 drawn from record',two.run==='sentences/cosy8'&&two.method==='VoiceMark'&&two.id==='1995-1836-0000')
   await click('#dismiss')
   await click('#exampleC')
   await p.waitForFunction(()=>document.querySelector('#list').innerText.includes('未返回载荷'))
   log('all missing payloads visible',Number((await text('#counts b')).split(' ')[0])===meta.suite.no_payload)
   await click('[data-board=edit]')
   log('all ten edits and four quality methods',await p.locator('#board tbody tr').count()===14)
   await click('[data-board=spectra]')
   await p.waitForFunction(()=>document.querySelectorAll('#spectra canvas[width]').length===5)
   const colors=await p.locator('#spectra canvas').evaluateAll(can=>can.map(c=>new Set(c.getContext('2d').getImageData(0,0,c.width,c.height).data).size))
   log('spectra rendered from all five recordings',colors.length===5&&colors.every(n=>n>40))
   await p.selectOption('#specID',{index:1})
   await p.waitForFunction(()=>document.querySelectorAll('#spectra canvas[width]').length===5)
  }
  await click('[data-board=layers]')
  log('nine layer conditions',await p.locator('#board tbody tr').count()===9)
  await click('[data-board=repeat]')
  const hasArchive=(await data('api/health')).archive
  if(stage==='release')assert.equal(hasArchive,true)
  if(hasArchive){
   const summary=await data('api/archive')
   await shown('#archiveChanges')
   assert.equal(await p.locator('[data-archive-row]').count(),summary.spots.length)
   assert.equal(summary.partial,stage!=='release')
   await click('#oldDevice summary')
   const hardware=await text('#oldDevice')
   assert.ok(hardware.includes(summary.archive_device.new_libri_device)&&hardware.includes(summary.archive_device.old_label))
   log('new measurement device distinguished from uncorroborated old label',
        hardware.includes('无法独立确认')&&summary.archive_device.pair_ids.length===4)
   await click('#oldDevice summary')
   if(stage==='release'){
    assert.equal(summary.audioseal_history.length,8)
    assert.equal(meta.audio_controls.cosy.rows,34)
    assert.equal(meta.audio_controls.paired.groups.length,6)
   }
   if(meta.audio_controls?.paired){
    const paired=meta.audio_controls.paired
    await click('#asPairs summary')
    assert.equal(await p.locator('.as-counts tbody tr').count(),6)
    assert.equal(await p.locator('#asPairs audio').count(),paired.examples.length)
    for(const [i,v] of paired.examples.entries()){
     assert((await p.locator('#asPairs audio').nth(i).getAttribute('src')).endsWith(v.sha256+'.wav'))
     const audio=await context.request.get(url+'api/audio/'+v.sha256+'.wav')
     assert.equal(audio.status(),200)
     assert.equal(sha(await audio.body()),v.sha256)
    }
    await p.locator('#asPairs').screenshot({path:path.join(root,'audioseal-pairs.png')})
    await click('#asPairs summary')
    log('independent AudioSeal candidates and retained paired WAVs')
   }
   if(meta.audio_controls?.cosy){
    const cosy=meta.audio_controls.cosy
    await click('#asCosy summary')
    assert.equal(await p.locator('#asId option').count(),8)
    assert.equal(await p.locator('.as-summary tbody tr').count(),6)
    assert.equal(await p.locator('.as-cross tbody tr').count(),5)
    await click('#asTwo summary')
    const pairRows=summary.audioseal_history.filter(v=>['655','656'].includes(v.source_row)).sort((x,y)=>x.source_row-y.source_row)
    assert.equal(pairRows.length,2)
    assert.equal(await p.locator('.as-two tbody tr').count(),4)
    assert.equal(await p.locator('[data-apair][aria-pressed="true"]').getAttribute('data-apair'),'2')
    for(const [i,[arm,threads]] of [['w3',4],['w3',5],['w4',4],['w4',5]].entries()){
     await click('[data-apair="'+i+'"]')
     const files=pairRows.map(x=>cosy.cases[x.id].find(r=>r.arm===arm&&r.threads===threads))
     assert.notEqual(files[0].sha256,files[1].sha256)
     assert.equal(files.every((r,j)=>r.pred===pairRows[j].archive_declared_pred),i>=2)
     assert.equal(await p.locator('.as-two tbody tr').nth(i).locator('td').nth(3).innerText(),i>=2?'是':'否')
     for(const [j,v] of files.entries()){
      assert((await p.locator('#asSide audio').nth(j).getAttribute('src')).endsWith(v.sha256+'.wav'))
      assert((await p.locator('#asSide section').nth(j).innerText()).includes(v.id))
     }
    }
    await p.locator('#asTwo').screenshot({path:path.join(root,'audioseal-pair.png')})
    await p.setViewportSize({width:390,height:844})
    assert(await p.evaluate(()=>document.documentElement.scrollWidth<=innerWidth+1))
    await p.setViewportSize({width:1440,height:940})
    await click('#asTwo summary')
    const seen=new Set()
    let measured=0
    for(const [id,rows] of Object.entries(cosy.cases)){
     await p.selectOption('#asId',id)
     const snap=JSON.parse(await getFile('#asSave'))
     assert.deepEqual(snap.old_table,summary.audioseal_history.find(v=>v.id===id))
     assert.equal(snap.id,id)
     assert.equal(snap.measured.length,rows.length)
     for(const [i,v] of snap.measured.entries()){
      assert.deepEqual(v,rows.find(x=>x.arm===v.arm&&x.threads===v.threads))
      await click('[data-acond="'+i+'"]')
      assert.equal(await p.locator('[data-acond][aria-pressed="true"]').count(),1)
      for(const [j,h] of [v.prompt,v.sha256].entries()){
       assert((await p.locator('#asListen audio').nth(j).getAttribute('src')).endsWith(h+'.wav'))
       if(!seen.has(h)){
        const wave=await context.request.get(url+'api/audio/'+h+'.wav')
        assert.equal(wave.status(),200)
        assert.equal(sha(await wave.body()),h)
        seen.add(h)
       }
      }
      measured++
     }
    }
    assert.equal(measured,34)
    await p.selectOption('#asId','4507-16021-0051')
    await p.locator('#asCosy').screenshot({path:path.join(root,'audioseal-cosy.png')})
    await p.setViewportSize({width:390,height:844})
    assert(await p.evaluate(()=>document.documentElement.scrollWidth<=innerWidth+1))
    await p.setViewportSize({width:1440,height:940})
    await click('#asCosy summary')
    log('AudioSeal original and rebuilt prompts, 34 measured outputs and 8 old-table joins')
   }
   if(summary.positive_groups?.length){
    await click('#oldPositive summary')
    assert.equal(await p.locator('#oldPositive tbody tr').count(),summary.positive_groups.length)
    const direct=summary.positive_groups.find(v=>v.group==='direct_marked')
    assert.equal(direct.n,4600)
    assert.equal(direct.rerun_correct,meta.direct.all.correct)
    for(const [name,model,style] of [['mask8','MaskGCT','original'],['cosy8','CosyVoice','original'],['sentences/cosy8','CosyVoice','sentence']]){
      const row=summary.positive_groups.find(v=>v.group===name)
      if(stage==='release'||row){
        const measured=meta.suite.clones.find(v=>v.engine===model&&v.style===style&&v.method==='VoiceMark')
        assert.equal(row.rerun_correct,measured.correct)
        assert.equal(row.rerun_exact,measured.exact)
      }
    }
    await click('#oldPositive summary')
    log('archived and new bit counts use independent denominators')
   }
   if(stage==='release'){
    assert.equal(summary.mask_replay.rows,80)
    await click('#oldMask summary')
    assert.equal(await p.locator('#oldMask tbody tr').count(),5)
    const demo=summary.mask_replay.groups.find(v=>v.writer==='demo')
    assert.equal(demo.marked_prompts,8)
    await click('#oldMask summary')
   }
   for(const rec of summary.spots.filter(x=>x.section==='suite'&&['4','745'].includes(x.source_row))){
    await click('[data-archive-row="'+rec.observation+'"]')
    const current=JSON.parse(await getFile('#historyCheck .export-archive'))
    assert.equal(current.source,'predictions.csv')
    assert.equal(current.archive_declared_pred,rec.archive_declared_pred)
    const now=JSON.parse(await getFile('#modalContent [data-use=json]'))
    assert.equal(now.sha256,current.new_sha256)
    assert.equal(now.pred,current.new_pred)
    if(rec.source_row==='4')assert.equal(current.archive_error_positions_1based,'2 4')
    if(rec.source_row==='745')assert.equal(current.archive_declared_pred,'1011101110100100')
    await click('#dismiss')
   }
   await click('#archiveChanges')
   await p.waitForFunction(n=>document.querySelector('#filter').value==='archive'&&parseInt(document.querySelector('#counts b').innerText,10)===n,summary.differences)
   await click('#list .entry')
   const changed=JSON.parse(await getFile('#historyCheck .export-archive'))
   assert.equal(changed.same_prediction_or_status,'False')
   await p.locator('#historyCheck').screenshot({path:path.join(root,'declaration.png')})
   await click('#dismiss')
   log('historical declarations stay separate from measurements')
  }
  await click('[data-inspect="2300-131720-0041"]')
  await p.waitForFunction(()=>document.querySelector('#q').value.length===64&&document.querySelector('#list').innerText.includes('2300-131720-0041'))
  const keys=(await data('api/rows?q='+await p.inputValue('#q'))).rows
  log('same raw WAV lookup',keys.length>=2&&new Set(keys.map(x=>x.sha256)).size===1)
  await click('[data-inspect="p268_327"]')
  await p.waitForFunction(()=>document.querySelector('#list').innerText.includes('p268_327'))
  log('timing record accessible',await p.inputValue('#q')==='p268_327')
  if(meta.scale){
   await click('[data-tab=clone]')
   await click('[data-use=bigPairs]')
   await shown('#board [data-expand=all]')
   await p.waitForFunction(()=>document.querySelector('#scope').value==='expanded'&&document.querySelector('#list .entry'))
   const raw=await data('api/rows?bucket=expanded&limit=1')
   assert.equal(raw.total,meta.scale.count)
   await click('#list .entry')
   const firstExpanded=JSON.parse(await getFile('#modalContent [data-use="json"]'))
   assert.equal(firstExpanded.row,raw.rows[0].row)
   await click('#modalContent [data-use="seePrompt"]')
   await p.waitForFunction(n=>document.querySelector('#modalTitle').innerText.includes('#'+n+'　'),firstExpanded.prompt_row)
   const prev=JSON.parse(await getFile('#modalContent [data-use="json"]'))
   assert.equal(prev.sha256,firstExpanded.prompt)
   await click('#dismiss')
   log('F5 extension opens paired prompt by its hash')
   if(meta.format_check){
     const fmt=meta.format_check
     await click('#formatSpeech summary')
     assert.equal(await p.locator('#formatSpeech table').count(),3)
     assert.equal(await p.locator('#formatSpeech tbody tr').count(),3*fmt.groups.length)
     const detail=fmt.groups.filter(v=>v.corpus!=='dev')
     for(const [flag,key] of [['format','n'],['fewer','edits_down'],['more','edits_up'],['lost',null]]){
       const result=await data('api/rows?bucket=expanded&show='+flag+'&limit=1')
       if(key)assert.equal(result.total,detail.reduce((n,v)=>n+v[key],0))
       await click('[data-expand="'+flag+'"]')
       if(result.total===0)continue
       const r=result.rows[0]
       if(flag==='lost')assert(r.upper_pred===r.truth && r.upper_score>=.01 && !r.recovered)
       await p.waitForFunction(n=>document.querySelector('#list').getAttribute('aria-busy')==='false'&&Number(document.querySelector('#list .entry')?.dataset.row)===n,r.row)
       await click('#list .entry')
       await shown('#originalFormat audio')
       assert.equal(sha(await getFile('#originalFormat a[download]')),r.upper_wave)
       assert.equal(sha(await getFile('#modalContent a.outline[download]')),r.sha256)
       const pair=JSON.parse(await getFile('#modalContent [data-use=json]'))
       assert.equal(pair.upper_asr,r.upper_asr)
       assert.equal(pair.upper_target,r.upper_target)
       await click('#dismiss')
     }
     await p.locator('#formatSpeech').screenshot({path:path.join(root,'f5-text.png')})
     await click('#formatSpeech summary')
     log('all-caps and sentence-case counts, paired texts, WAV digests and regressions')
   }
   if(stage==='release')assert.equal(meta.factor.observations,584)
   if(meta.factor){
    const fact=meta.factor
    await click('#factorBoard > summary')
    assert.equal(await p.locator('#factorId option').count(),73)
    assert.equal(await p.locator('.factor-impact tbody tr').count(),3)
    assert.equal(await p.locator('.factor-groups tbody tr').count(),8)
    assert.equal(await p.locator('.factor-contrasts tbody tr').count(),12)
    if(stage==='release')assert.equal(fact.groups.reduce((n,v)=>n+v.comparisons,0),146)
    for(const uid of fact.examples){
     await p.selectOption('#factorId',uid)
     const raw=JSON.parse(await getFile('#factorExport'))
     assert.deepEqual(raw,fact.cases[uid])
     for(const item of raw){
      await click('[data-design="'+item.condition+'"]')
      const state=await p.locator('[data-factor]').evaluateAll(xs=>xs.map(x=>Number(x.checked)).join(''))
      assert.equal(state,item.condition)
      const clip=p.locator('#factorTracks article').last()
      assert.equal(await clip.locator('audio').getAttribute('src'),'/api/audio/'+item.sha256+'.wav')
      assert.equal(Number(await clip.locator('.alignment').getAttribute('data-edits')),item.edits)
      const reply=await context.request.get(url+'api/audio/'+item.sha256+'.wav')
      assert.equal(reply.status(),200)
      assert.equal(sha(await reply.body()),item.sha256)
     }
    }
    await click('[data-factor="1"]')
    assert.equal(await p.locator('[data-design="101"]').getAttribute('aria-pressed'),'true')
    await p.locator('#factorBoard').screenshot({path:path.join(root,'factor.png')})
    await p.setViewportSize({width:390,height:844})
    assert(await p.evaluate(()=>document.documentElement.scrollWidth<=innerWidth+1))
    await p.setViewportSize({width:1440,height:940})
    await click('#factorBoard > summary')
    log('three isolated F5 factors, sixteen audio checks and full example export')
   }
   if(meta.content?.paired){
     await click('#pairedSpeech summary')
     const groups=meta.content.paired.groups
     assert.equal(await p.locator('#pairedSpeech table').first().locator('tbody tr').count(),groups.length)
     for(const [flag,field] of [['joint','joint'],['recovered_only','hit_without_proxy'],['speech_only','miss_in_proxy']]){
       const need=groups.filter(r=>!['all','dev'].includes(r.corpus)).reduce((n,v)=>n+v[field],0)
       const response=await data('api/rows?bucket=expanded&show='+flag+'&limit=1')
       assert.equal(response.total,need)
       await click('[data-expand="'+flag+'"]')
       if(!need)continue
       await p.waitForFunction(n=>Number(document.querySelector('#list .entry')?.dataset.row)===n,response.rows[0].row)
       await click('#list .entry')
       const v=JSON.parse(await getFile('#modalContent [data-use=json]'))
       assert(v.control_row&&v.truth)
       await click('#modalContent [data-use=seeControl]')
       await p.waitForFunction(n=>document.querySelector('#modalTitle').innerText.includes('#'+n+'　'),v.control_row)
       const u=JSON.parse(await getFile('#modalContent [data-use=json]'))
       assert.equal(u.sha256,v.control_wave)
       assert.equal(u.seed,v.seed);assert.equal(u.target,v.target)
       assert.equal(sha(await getFile('#modalContent a[download]')),v.control_wave)
       await click('#dismiss')
     }
     log('joint counts, matching control audio and target sentences')
     await click('#pairedSpeech summary')
   }
   if(stage==='release')assert.equal(meta.target_balance.length,8)
   if(meta.target_balance?.length){
    await click('#targetBalance summary')
    assert.equal(await p.locator('#targetBalance tbody tr').count(),meta.target_balance.length)
    await p.locator('#targetBalance').screenshot({path:path.join(root,'target-reuse.png')})
    for(const [i,group] of meta.target_balance.entries()){
     const fields=await p.locator('#targetBalance tbody tr').nth(i).locator('td').allTextContents()
     assert.deepEqual(fields.slice(2,5).map(x=>Number(x.replaceAll(',',''))),[group.n,group.target_ids,group.distinct])
     assert(Math.abs(parseFloat(fields[7])-100*group.per_text)<.0051)
     const params=new URLSearchParams({bucket:'expanded',corpus:group.corpus,kind:group.kind,q:'='+group.example,limit:'100'})
     const target=await data('api/rows?'+params)
     assert.equal(target.total,group.most)
     assert(target.rows.every(x=>x.kind===group.kind&&x.corpus===group.corpus&&x.target===group.example))
     await click('[data-target-row="'+i+'"]')
     await p.waitForFunction(n=>Number(document.querySelector('#list .entry')?.dataset.row)===n,target.rows[0].row)
     assert.equal(await p.inputValue('#q'),'='+group.example)
     assert.equal(await p.locator('#list .entry').count(),Math.min(group.most,12))
    }
    await click('#targetBalance summary')
    log('per-target recovery and exact search across '+meta.target_balance.length+' measured strata')
   }
   if(stage==='release'){
    assert.equal(meta.second_asr.observations,13660)
    assert.equal(meta.second_asr.groups.length,26)
   }
   if(meta.second_asr){
    await click('#secondASR > summary')
    const groups=meta.second_asr.groups
    assert.equal(await p.locator('#secondASR tbody tr').count(),groups.length)
    await p.locator('#secondASR').screenshot({path:path.join(root,'asr-comparison.png')})
    let savedVCTK=false
    for(const [i,group] of groups.entries()){
     const tr=p.locator('#secondASR tbody tr').nth(i)
     const info=await tr.locator('td').allTextContents()
     assert.deepEqual(info[2].replaceAll(',','').split('/').map(Number),[group.n,group.units])
     assert(Math.abs(parseFloat(info[3])-100*group.main_edits/group.units)<.0051)
     assert(Math.abs(parseFloat(info[4])-100*group.second_edits/group.units)<.0051)
     assert.equal(Number(info[5].replaceAll(',','')),group.same)
     await tr.locator('button').click()
     const upper=group.arm.startsWith('upper-'),prefix=upper?'upper_':''
     const section='#modalContent .second-detail[data-round="'+(upper?'upper':'main')+'"]'
     await shown(section)
     const {rows:[item]}=await data('api/rows?limit=1&start='+(group.example-1))
     assert.equal(item.row,group.example)
     assert.equal(item[upper?'upper_wave':'sha256'],group.example_wave)
     const expect=[item[prefix+'asr'],item[prefix+'alt_asr']].map(s=>s||'（空转写）')
     assert.deepEqual(await p.locator(section+' .raw-transcript').allTextContents(),expect)
     const changes=await p.locator(section+' .alignment').evaluateAll(els=>els.map(el=>Number(el.dataset.edits)))
     assert.deepEqual(changes,[upper?item.upper_edits:item.asr_edits??item.edits,item[prefix+'alt_edits']])
     const sound=upper?'#originalFormat audio':'#modalContent audio'
     const route=await p.locator(sound).first().getAttribute('src')
     assert.equal(route,'/api/audio/'+group.example_wave+'.wav')
     const result=await context.request.get(url+route.slice(1))
     assert.equal(result.status(),200)
     assert.equal(sha(await result.body()),group.example_wave)
     if(i===0||group.kind==='marked'&&group.corpus==='vctk'||upper&&group.kind==='registered'){
      const doc=JSON.parse(await getFile('#modalContent [data-use=json]'))
      assert.deepEqual(doc,item)
      assert.equal(sha(await getFile(upper?'#originalFormat a[download]':'#modalContent a.outline[download]')),group.example_wave)
     }
     if(!savedVCTK&&group.kind==='marked'&&group.corpus==='vctk'){
      savedVCTK=true
      await p.locator(section).screenshot({path:path.join(root,'asr-example.png')})
      await p.setViewportSize({width:390,height:844})
      await p.locator(section+' .alignment summary').last().click()
      assert(await p.locator('#modal').evaluate(el=>el.scrollWidth<=el.clientWidth+1))
      await p.setViewportSize({width:1440,height:940})
     }
     await click('#dismiss')
    }
    for(const [key,upper] of [['asr_disagree',false],['upper_disagree',true]]){
     const expected=groups.filter(v=>v.arm.startsWith('upper-')===upper).reduce((n,v)=>n+v.n-v.same,0)
     if(!expected)continue
     const subset=await data('api/rows?show='+key)
     assert.equal(subset.total,expected)
     assert(subset.rows.every(r=>r[upper?'upper_alt_same':'alt_same']===false))
     await click('[data-second-filter="'+key+'"]')
     await p.waitForFunction(([x,n])=>document.querySelector('#filter').value===x&&Number(document.querySelector('#list .entry')?.dataset.row)===n,[key,subset.rows[0].row])
    }
    log('two complete English transcripts, raw examples and disagreement filters across '+groups.length+' groups')
    await click('#secondASR > summary')
   }
   if(meta.scale.level_check){
    await click('#levelCheck summary')
    const totals=meta.scale.level_check.groups.reduce((n,v)=>n+v.flagged,0)
    const flags=await data('api/rows?bucket=expanded&show=fullscale&limit=1')
    assert.equal(flags.total,totals)
    await click('[data-expand=fullscale]')
    if(totals){
     await p.waitForFunction(v=>Number(document.querySelector('#list .entry')?.dataset.row)===v,flags.rows[0].row)
     await click('#list .entry')
     const clip=JSON.parse(await getFile('#modalContent [data-use=json]'))
     log('full-scale sample count and waveform',clip.fullscale_samples>0&&clip.float_peak>=1&&clip.sha256===flags.rows[0].sha256)
     await click('#dismiss')
    }
    await click('#levelCheck summary')
   }
   if(meta.reference){
    const ref=meta.reference
    await click('#referenceBoard > summary')
    await shown('#referenceDetails[data-row]')
    assert.equal(await p.locator('#referenceId option').count(),ref.pairs)
    assert.equal(await p.locator('#referenceBoard > .table-wrap tbody tr').count(),ref.groups.length)
    const watermarked=ref.groups.find(v=>v.kind==='marked'&&v.corpus==='all')
    const bars=await p.locator('#referenceBoard .reference-change .bar-line strong').allInnerTexts()
    const expectedPairs=[watermarked.base_edits/watermarked.units,watermarked.aligned_edits/watermarked.units,
       watermarked.base_recovered/watermarked.n,watermarked.aligned_recovered/watermarked.n]
    assert.equal(bars.length,expectedPairs.length)
    bars.forEach((s,j)=>assert.ok(Math.abs(parseFloat(s)-100*expectedPairs[j])<.0051))
    await click('#referenceBoard .reference-times > summary')
    assert.equal(await p.locator('#referenceBoard .reference-times tbody tr').count(),2)
    await click('#referenceBoard .reference-repeat > summary')
    assert.equal(await p.locator('#referenceBoard .reference-repeat p').count(),2)
    await click('#referenceBoard .reference-bands > summary')
    assert.equal(await p.locator('#referenceBoard .reference-bands tbody tr').count(),ref.bands.filter(v=>v.kind==='marked').length)
    const ids=[...new Set(Object.values(ref.examples))]
    await p.locator('#referenceBoard').screenshot({path:path.join(root,'reference-overview.png')})
    let downloaded=0
    for(const [n,id] of ids.entries()){
     const pair=await data('api/reference?id='+encodeURIComponent(id))
     await click('#referenceBoard [data-reference="'+id+'"]')
     for(const k of ['marked','clean']){
      if(k==='clean')await p.selectOption('#referenceKind',k)
      const x=pair.pair.find(v=>v.kind===k)
      const panel='#referenceDetails[data-row="'+x.row+'"]'
      await shown(panel)
      const fields=['prompt','prepared','base','aligned']
      const paths=await p.locator(panel+' audio').evaluateAll(items=>items.map(el=>el.getAttribute('src')))
      assert.deepEqual(paths,fields.map(tag=>'/api/audio/'+x[tag+'_sha256']+'.wav'))
      const edits=await p.locator(panel+' .alignment').evaluateAll(items=>items.map(v=>Number(v.dataset.edits)))
      assert.deepEqual(edits,[x.base_edits,x.base_alt_edits,x.aligned_edits,x.aligned_alt_edits])
      assert.ok((await text(panel)).includes(x.target))
      await p.waitForFunction(id=>Array.from(document.querySelectorAll(id+' audio')).every(el=>el.duration>0),panel)
      const durations=await p.locator(panel+' audio').evaluateAll(items=>items.map(v=>v.duration))
      durations.forEach((v,j)=>assert.ok(Math.abs(v-x[fields[j]+'_duration'])<.002))
      if(n===0&&k==='marked'){
       assert.deepEqual(JSON.parse(await getFile('#saveReference')),pair)
       const sound=p.locator(panel+' audio')
       for(let i=0;i<fields.length;i++){
        await sound.nth(i).evaluate(a=>a.play())
        await p.waitForFunction(i=>document.querySelectorAll('#referenceDetails audio')[i].currentTime>.04,i)
        assert.equal(await sound.evaluateAll(items=>items.filter(a=>!a.paused).length),1)
        assert.equal(sha(await getFile(panel+' a[download$="-'+fields[i]+'.wav"]')),x[fields[i]+'_sha256'])
        downloaded++
       }
       await sound.last().evaluate(el=>el.pause())
       await p.locator(panel).screenshot({path:path.join(root,'reference-pair.png')})
       await p.setViewportSize({width:390,height:844})
       await p.locator(panel+' .alignment summary').last().click()
       assert(await p.evaluate(()=>document.documentElement.scrollWidth<=innerWidth+1))
       await p.locator(panel).screenshot({path:path.join(root,'reference-narrow.png')})
       await p.setViewportSize({width:1440,height:940})
       await click('#seeReferenceBase')
       await shown('#modalContent [data-use=json]')
       const base=JSON.parse(await getFile('#modalContent [data-use=json]'))
       assert.equal(base.sha256,x.base_sha256)
       assert.equal(base.row,x.row)
       await click('#dismiss')
      }
     }
    }
    const last=ref.ids.at(-1)
    await p.selectOption('#referenceId',last)
    await shown('#referenceDetails[data-row="'+(await data('api/reference?id='+last)).pair[0].row+'"]')
    await click('#referenceBoard > summary')
    log('long prompt pairs, four actual audio downloads, two transcription paths and link to original trial',downloaded===4&&ids.length>0)
   }
   if(meta.scale.direct.vctk){
    const below=await data('api/rows?bucket=expanded&show=below_gate&limit=100')
    const clips=Object.entries(meta.scale.direct).filter(([k])=>k!=='all').reduce((count,[k,v])=>count+v.exact-v.exact_and_gate,0)
    assert.equal(below.total,clips)
    assert.deepEqual(below.rows.map(v=>v.id),['p293_132','p339_249'])
    await click('[data-expand=below_gate]')
    await p.waitForFunction(n=>document.querySelector('#filter').value==='below_gate'&&
          Number(document.querySelector('#list .entry')?.dataset.row)===n,below.rows[0].row)
    assert.equal(await p.locator('#list .entry').count(),clips)
    for(const row of below.rows){
     assert.ok(row.truth===row.pred&&row.score<.01&&row.errors===0&&row.kind==='marked')
     await click('#list [data-row="'+row.row+'"]')
     const label=await text('#modalContent .low-score')
     assert.ok(label.includes(row.score.toFixed(7)))
     const file=JSON.parse(await getFile('#modalContent [data-use=json]'))
     assert.equal(file.sha256,row.sha256)
     await click('#dismiss')
    }
    log('exact F5 payloads under the score threshold stay identifiable')
   }
   if(meta.content?.groups.some(r=>r.corpus==='mandarin'&&r.kind==='registered')){
    await click('#mandarinAudit > summary')
    await shown('#zhSentence')
    const all=JSON.parse(await getFile('#exportZh'))
    const raw=await data('api/mandarin')
    assert.deepEqual(raw.variants,all.variants)
    assert.equal(all.observations.length,800)
    assert.equal(raw.rows.length,all.observations.length)
    const byRow=new Map(all.observations.map(v=>[v.row,v]))
    for(const x of raw.rows){
     const {raw:normal,folded,...v}=byRow.get(x.row)
     assert.deepEqual(v,x)
     assert.equal(normal.sub+normal.del+normal.ins,v.asr_edits)
     assert.equal(folded.sub+folded.del+folded.ins,v.asr_folded)
    }
    const targets=all.targets.filter(v=>v.over>0)
    const high=raw.rows.filter(v=>v.kind!=='source'&&v.asr_edits>v.asr_units)
    assert.equal(targets.length,new Set(high.map(v=>v.target_id)).size)
    assert.equal(all.targets.length,new Set(raw.rows.filter(v=>v.kind!=='source').map(v=>v.target_id)).size)
    let clips=0
    for(const v of targets){
     await p.selectOption('#zhSentence',String(all.targets.indexOf(v)))
     assert.equal(await p.locator('#zhRows [data-zh-row]').count(),v.rows.length)
     assert.equal(byRow.get(v.rows[0]).kind,'source')
     for(const number of v.rows){
      const entry=byRow.get(number)
      const key='#zhRows [data-zh-row="'+number+'"]'
      await click(key)
      assert.equal(await p.getAttribute(key,'aria-pressed'),'true')
      assert.equal(entry.asr_ref,v.text)
      assert.equal(entry.target_id,v.id)
      const audio=await p.locator('#zhClip audio').getAttribute('src')
      assert.ok(audio.includes(entry.sha256))
      const wav=await context.request.get(new URL(audio,url).href)
      assert.equal(wav.status(),200)
      assert.equal(sha(await wav.body()),entry.sha256)
      const panels=p.locator('#zhClip .alignment')
      assert.equal(await panels.count(),2)
      assert.equal(await panels.first().getAttribute('data-edits'),String(entry.asr_edits))
      assert.equal(await panels.last().getAttribute('data-edits'),String(entry.asr_folded))
      clips++
     }
    }
    await p.selectOption('#zhSentence','0')
    const worst=byRow.get(all.targets[0].worst)
    assert.equal(worst.asr_edits,Math.max(...all.observations.filter(x=>x.kind!=='source').map(x=>x.asr_edits)))
    await click('#zhClip .alignment > summary')
    assert.equal(await p.locator('#zhClip .alignment').first().locator('.unit.ins').count(),worst.raw.ins)
    await p.locator('#mandarinAudit').screenshot({path:path.join(root,'mandarin-cer.png')})
    await click('#zhProof')
    const record=JSON.parse(await getFile('#modalContent [data-use=json]'))
    assert.equal(record.sha256,worst.sha256)
    assert.equal(record.asr,worst.asr)
    await click('#dismiss')
    await click('#mandarinAudit > summary')
    log('Mandarin '+raw.rows.length+' character alignments in both scripts, '+clips+' same-sentence waveform checks')
   }
   if(meta.content){
    await click('#auditSpeech summary')
    assert.equal(await p.locator('#auditSpeech tbody tr').count(),meta.content.groups.length)
    await p.locator('#board').screenshot({path:path.join(root,'f5-audit.png')})
    if(meta.content.groups.some(x=>x.kind!=='source')){
     await click('[data-expand=asr]')
     await p.waitForFunction(()=>document.querySelector('#filter').value==='asr'&&document.querySelector('#list .entry'))
     await p.waitForFunction(async()=>{const f=document.querySelector('#list .entry');if(!f)return false;const r=await fetch('/api/rows?bucket=expanded&show=asr&limit=1');return (await r.json()).rows[0]?.row===Number(f.dataset.row)})
     await click('#list .entry')
     const e=JSON.parse(await getFile('#modalContent [data-use=json]'))
     assert.ok(e.asr_edits>0)
     log('unabridged ASR comparison', (await text('#modalContent')).includes('语句与音色复核'))
     await click('#dismiss')
    }
   }
  }
  if(meta.libri_split?.summary?.some(v=>v.bucket==='expanded')){
   await click('[data-board=scale]')
   await click('#libriDesign summary')
   await click('[data-split="test-other"]')
   await p.waitForFunction(()=>document.querySelector('#counts b').textContent.startsWith('174 ')&&
     document.querySelector('#scope').value==='expanded')
   await shown('[data-key=sentence_split]')
   await p.selectOption('[data-key=sentence_split]','test-other')
   await shown('.no-results')
   await p.selectOption('[data-key=libri_split]','test-clean')
   await p.waitForFunction(()=>document.querySelector('#counts b').textContent.startsWith('148 '))
   const r=await data('api/rows?bucket=expanded&libri_split=test-clean&sentence_split=test-other&kind=marked&limit=100')
   log('prompt source kept distinct from target text source',
       r.total===74&&r.rows.length===74&&r.rows.every(t=>t.sentence_split==='test-other'&&
         t.libri_split==='test-clean'&&t.target_id.startsWith('3528-')&&!t.id.startsWith('3528-')))
  }
  await click('#exampleD')
  await p.waitForFunction(()=>document.querySelector('#list').innerText.includes('未登记编号'))
  await click('#list .entry')
  const bad=JSON.parse(await getFile('#modalContent [data-use="json"]'))
  assert.equal(bad.result,'wrong')
  const again=await post('#modalContent [data-use="detect"]')
  log('recheck used selected waveform',again.source.sha256===bad.sha256)
  for(const tab of ['studio','clone','attribution','records'])await pageFit(tab,390)
  await pageFit('studio',1280)
  await click('[data-act=detect]')
  await click('#record');await shown('#record.recording')
  await p.waitForTimeout(2600);await click('#record')
  await p.waitForFunction(()=>document.querySelector('#audioTitle').textContent.includes('麦克风录音'))
  const mic=await post('#execute')
  report.capture={fixture:'samples/libri.wav',sha256:sha(fs.readFileSync(microphone)),method:'Chromium file-backed microphone, no human speaker or microphone hardware'}
  log('MediaRecorder, browser conversion and server detection',mic.source.duration>=.5&&mic.tracks[0].frame_scores.length>0)
  log('no page exceptions',!report.exceptions.length)
  log('no network request outside loopback',!report.external.length)
  report.end=new Date().toISOString()
 }catch(e){
  report.failure=String(e)
  await p.screenshot({path:path.join(root,'interrupted.png')}).catch(()=>{})
  throw e
 }finally{store('research.json',report);await browser.close()}
})().catch(e=>{console.error(e);process.exitCode=1})
