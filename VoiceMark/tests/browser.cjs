/* Optional UI acceptance test. Requires Playwright and an installed browser. */
const {chromium}=require('playwright'),assert=require('node:assert/strict'),path=require('node:path'),fs=require('node:fs'),crypto=require('node:crypto')
const [url,out,channel='chrome',extra='']=process.argv.slice(2)
if(!url||!/^http:\/\/127\.0\.0\.1:\d+\/$/.test(url)||!out)throw Error('node tests/browser.cjs http://127.0.0.1:7860/ <new-output-dir> [chrome|msedge] [clone]')
const fresh=path.resolve(__dirname,'fixtures/fresh.flac')
const sha=b=>crypto.createHash('sha256').update(b).digest('hex')
const mkdir=path.resolve(out)
fs.mkdirSync(mkdir)
const dest=f=>path.join(mkdir,f)
const json=(name,data)=>fs.writeFileSync(dest(name),JSON.stringify(data,null,2))
const proof={channel,time:new Date().toISOString(),actions:[],checks:[]}
;(async()=>{
 const browser=await chromium.launch({headless:true,channel,args:['--mute-audio','--disable-background-networking','--no-first-run']})
 proof.version=browser.version()
 const log=(name,ok)=>{assert.ok(ok,name);proof.checks.push(name);console.log('OK',name)}
 try{
 const context=await browser.newContext({viewport:{width:1366,height:768},acceptDownloads:true})
 const p=await context.newPage()
 const errors=[]
 p.setDefaultTimeout(240000)
 p.on('pageerror',e=>errors.push(String(e)))
 await p.route('**/*',r=>r.request().url().startsWith(url)?r.continue():r.abort())
 await p.goto(url)
 await p.waitForSelector('#execute:enabled',{timeout:25000})
 log('first real waveform',await p.locator('#audioTitle').innerText()!=='载入录音')
 const post=async(button='#execute')=>{
  const received=p.waitForResponse(r=>r.url().includes('/api/')&&r.request().method()==='POST')
  await p.locator(button).click()
  const res=await received
  assert.equal(res.status(),202,'asynchronous inference')
  const id=(await res.json()).job
  await p.waitForFunction(()=>!!document.querySelector('.result-grid')||!document.querySelector('#notice').hidden,null,{timeout:1200000})
  if(await p.locator('#notice').isVisible())throw Error(await p.locator('#notice').textContent())
  await p.waitForSelector('#execute:enabled')
  await p.locator('[data-use="json"]').scrollIntoViewIfNeeded()
  const down=p.waitForEvent('download')
  await p.click('[data-use="json"]')
  const file=await down
  const obj=JSON.parse(fs.readFileSync(await file.path(),'utf8'))
  assert(obj.id&&obj.model.weights&&obj.tracks.length)
  json('receipt-'+obj.action+'-'+proof.actions.length+'.json',obj)
  let t=obj.tracks.at(-1)
  proof.actions.push({action:obj.action,source:obj.source.sha256,target:t.sha256,bits:t.prediction,score:t.score,seconds:obj.elapsed})
  json('progress.json',proof)
  return obj
 }
 const load=async(file,name)=>{
  await p.setInputFiles('#file',file)
  await p.waitForFunction(n=>document.querySelector('#audioTitle').textContent.includes(n),name)
  await p.waitForSelector('#execute:enabled')
 }
 await load(fresh,'fresh.flac')
 await p.fill('#bits','0010100011001111')
 let embed=await post(),wm=embed.tracks[1]
 log('unseen file submitted byte-for-byte',embed.source.sha256===sha(fs.readFileSync(fresh)))
 log('16-bit leading zeros',wm.check.expected==='0010100011001111')
 log('separate dry and protected tracks',embed.tracks.length===2&&wm.sha256!==embed.tracks[0].sha256)
 for(const [i,mode]of ['spec','frames','wave'].entries()){
  await p.click('[data-plot="'+mode+'"]')
  log('view '+mode,!await p.locator('#plotMessage').isVisible())
 }
 await p.click('#play');await p.waitForFunction(()=>document.querySelector('#audio').currentTime>0.03,null,{timeout:15000})
 await p.click('#play')
 log('audio playback',await p.locator('#audio').evaluate(a=>a.currentTime>0))
 const download=p.waitForEvent('download')
 await p.click('#saveAudio')
 await (await download).saveAs(dest('marked.wav'))
 log('download bytes',sha(fs.readFileSync(dest('marked.wav')))===wm.sha256)
 await p.click('[data-use=registry]')
 await p.waitForSelector('#registryOutput tbody tr')
 log('100-label lookup',await p.locator('#registryOutput .registry-readout > .table-wrap tbody tr').count()===2&&
      (await p.locator('#registryOutput .result-grid strong').first().textContent())==='100')
 await p.selectOption('#registryMode','default')
 await p.waitForFunction(()=>document.querySelector('#registryOutput .result-grid strong')?.textContent==='10')
 const getCapture=async()=>{
  const ready=p.waitForEvent('download')
  await p.click('#registryExport')
  return JSON.parse(fs.readFileSync(await (await ready).path(),'utf8'))
 }
 const result=await getCapture()
 log('same scores without new inference',result.source_request===embed.id&&result.results[1].score===wm.score&&
   result.track_sha256[1]===wm.sha256&&result.results[1].votes.adaptive===wm.improved.bits)
 await p.click('#registryCopy')
 const entry='授权测试  '+wm.check.expected
 await p.fill('#registryItems',entry+'\n'+entry)
 await p.click('#applyRegistry')
 await p.waitForSelector('#registryError:not([hidden])')
 log('duplicate library rejected',(await p.locator('#registryError').innerText()).includes('重复'))
 await p.fill('#registryItems',entry)
 await p.click('#applyRegistry')
 await p.waitForSelector('#registryOutput tbody tr')
 const personal=await getCapture()
 log('local label resolved',personal.labels.length===1&&personal.results[1].labels.adaptive==='授权测试')
 log('exact match retained by class review',personal.results[1].review.retained&&personal.results[1].review.ratio===1)
 await p.locator('#modal').screenshot({path:dest('library.png')})
 const closeCode=(wm.prediction[0]==='0'?'1':'0')+wm.prediction.slice(1)
 await p.fill('#registryItems','单比特近邻  '+closeCode)
 await p.click('#applyRegistry')
 await p.waitForSelector('#registryOutput tbody tr')
 const neighbor=await getCapture()
 const reviewed=neighbor.results[1].review
 assert.deepEqual(neighbor.weights[1],wm.symbols.map(x=>x.values))
 log('one-bit neighbor rejected by class weights',neighbor.results[1].votes.adaptive===closeCode&&reviewed&&!reviewed.retained&&reviewed.ratio<.25&&neighbor.track_sha256[1]===wm.sha256)
 await p.click('.support-live summary')
 assert.equal(await p.locator('.support-heads tbody tr').count(),4)
 await p.locator('.support-live').screenshot({path:dest('review.png')})
 json('review.json',neighbor)
 await p.click('#dismiss')
 await p.click('[data-act="detect"]')
 await load(dest('marked.wav'),'marked.wav')
 const det=await post(),v=det.tracks[0]
 log('blind detection used downloaded bytes',det.source.sha256===wm.sha256&&!v.check)
 log('same result without truth',wm.prediction===v.prediction&&Math.abs(wm.score-v.score)<.00001)
 await p.click('[data-use="edit"]')
 await p.selectOption('#effect','resample8k')
 const fx=await post()
 log('actual resampling',fx.tracks.length===2&&fx.tracks[0].sha256===v.sha256&&fx.tracks[1].sha256!==v.sha256)
 const blind=await post('[data-use="blind"]')
 log('resampled roundtrip',blind.tracks[0].sha256===fx.tracks[1].sha256&&!blind.tracks[0].check)
 await p.click('[data-act="embed"]');await p.fill('#bits','1002')
 log('bad ID disabled',await p.isDisabled('#execute'))
 await p.click('#random')
 log('random code format',/^[01]{16}$/.test((await p.inputValue('#bits')).replace(/\s/g,'')))
 await p.click('#history')
 log('session history entries',await p.locator('.history-row').count()===4)
 await p.click('#dismiss')
 await p.click('#device')
 log('hardware details',await p.locator('#modalContent').innerText().then(s=>s.includes('PyTorch')))
 await p.click('#dismiss')
 await p.setViewportSize({width:390,height:844})
 await p.click('[data-example="mandarin"]')
 await p.waitForFunction(()=>document.querySelector('#audioTitle').textContent.includes('植物'))
 await p.selectOption('#labelSelect','1000010101010011')
 const cn=await post()
 log('Mandarin processed on mobile layout',cn.tracks.length===2&&cn.source.frames>0)
 log('mobile width',await p.evaluate(()=>document.body.scrollWidth<=innerWidth))
 await p.click('[data-act="pair"]')
 await p.click('#loadAcceptance')
 await p.waitForFunction(()=>document.querySelector('#audioTitle').textContent.includes('验收录音'))
 const challenge=await post()
 log('pair preset uses the held-out FLAC',challenge.action==='pair'&&challenge.source.sha256===sha(fs.readFileSync(fresh))&&
    challenge.tracks.length===3&&challenge.unknown===embed.payload)
 const outside=challenge.tracks[1]
 log('fresh unknown is independently encoded and compared',outside.kind==='unknown'&&outside.sha256===wm.sha256&&
    outside.prediction===wm.prediction&&outside.outcomes.demo==='wrong'&&outside.outcomes.improved==='reject')
 for(const [i,v] of challenge.tracks.entries()){
  await p.click('[data-paired="'+i+'"]')
  const next=p.waitForEvent('download')
  await p.click('#saveAudio')
  const track=await next
  const output=dest('challenge-'+v.kind+'.wav')
  await track.saveAs(output)
  assert.equal(sha(fs.readFileSync(output)),v.sha256)
 }
 await p.click('[data-paired="1"]')
 const why=await p.locator('#pairWhy').innerText()
 log('decision rationale comes from the measured distances',why.includes('示例数差为 '+outside.demo.distance)&&
     why.includes('逐位最近相差 '+outside.improved.distance+' 位'))
 await p.locator('.pair-result').screenshot({path:dest('challenge.png')})
 log('mobile preset width',await p.evaluate(()=>document.body.scrollWidth<=innerWidth))
 log('both decisions visible side by side',await p.locator('.pair-result .table-wrap').evaluate(el=>el.scrollWidth<=el.clientWidth+1))
 if(extra==='clone'){
  const saveGenerated=async(language,track)=>{
   const next=p.waitForEvent('download')
   await p.click('#saveAudio')
   const output=dest('clone-'+language+'.wav')
   await (await next).saveAs(output)
   log('downloaded '+language+' F5 output is byte-identical',sha(fs.readFileSync(output))===track.sha256)
  }
  await p.setViewportSize({width:1440,height:930})
  await p.click('[data-act="clone"]')
  await p.click('[data-example="libri"]')
  await p.waitForFunction(()=>document.querySelector('#refText').value.includes('METERS'))
  const r=await post()
  log('F5 generated distinct waveform',r.tracks.length===3&&r.tracks[1].sha256!==r.tracks[2].sha256&&r.clone.reference_sha256===r.tracks[1].sha256)
  log('live all-capitals policy matches the measured protocol',r.clone.case_mode==='auto'&&r.clone.formatted.includes('ref')&&r.clone.ref_sha256===sha(Buffer.from('We had meters in which there were two bottles of liquid.')))
  assert.equal(r.speech.status,'ok')
  const readings=r.speech.readings
  log('unprompted speech checks use the exact returned audio',readings.clone.sha256===r.tracks[2].sha256&&readings.source.sha256===r.tracks[0].sha256&&r.speech.metric==='WER'&&r.speech.cosine<=1.00001&&r.speech.cosine>=-1.00001)
  log('ASR in result',await p.locator('#liveSpeech').isVisible() && (await p.locator('#liveSpeech').innerText()).includes(readings.clone.transcript))
  await saveGenerated('en',r.tracks[2])
  const verify=await post('[data-use="blind"]')
  log('blind read of F5 output',verify.source.sha256===r.tracks[2].sha256&&verify.tracks[0].prediction===r.tracks[2].prediction)
  await p.click('[data-act="clone"]')
  await p.click('[data-example="mandarin"]')
  await p.waitForFunction(()=>document.querySelector('#refText').value.includes('植物'))
  const z=await post()
  assert.equal(z.speech.status,'ok')
  const m=z.speech.readings.clone
  log('Mandarin raw transcript belongs to the synthesized WAV',z.speech.metric==='CER'&&
      m.sha256===z.tracks[2].sha256&&z.source.sha256===cn.source.sha256&&m.units===19)
  const foldedText=await p.locator('#foldedReading').innerText()
  log('both Mandarin edit distances shown',m.folded.units===19&&
      (await p.locator('#liveSpeech').innerText()).includes(m.transcript)&&
      foldedText.includes('原字形计错 '+m.edits+' / '+m.units)&&
      foldedText.includes('再比较，计错 '+m.folded.edits+' / '+m.folded.units)&&foldedText.includes(m.folded.transcript))
  await p.locator('#liveSpeech').screenshot({path:dest('mandarin.png')})
  await saveGenerated('zh',z.tracks[2])
  const blindZH=await post('[data-use="blind"]')
  log('blind read of Mandarin F5 waveform',blindZH.source.sha256===z.tracks[2].sha256&&
      blindZH.tracks[0].prediction===z.tracks[2].prediction&&!blindZH.tracks[0].check)
 }
 assert.deepEqual(errors,[])
 proof.completed=new Date().toISOString()
 json('browser.json',proof)
 }finally{await browser.close()}
})().catch(e=>{console.error(e);process.exitCode=1})
