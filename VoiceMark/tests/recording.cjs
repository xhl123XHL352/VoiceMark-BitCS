/* Real browser recording, using a WAV-backed Chromium device. No access to a physical microphone. */
const {chromium}=require('playwright'),assert=require('node:assert/strict'),path=require('node:path')
const fs=require('node:fs'),crypto=require('node:crypto')
const [url,out,channel='chrome']=process.argv.slice(2)
assert(/^http:\/\/127\.0\.0\.1:\d+\/$/.test(url)&&out&&['chrome','msedge'].includes(channel),
 'node tests/recording.cjs http://127.0.0.1:7860/ <empty-output-path> [chrome|msedge]')
const source=path.resolve(__dirname,'../samples/libri.wav')
const sha=p=>crypto.createHash('sha256').update(fs.readFileSync(p)).digest('hex')
fs.mkdirSync(out)
const f=k=>path.resolve(out,k)
const info={channel,start:new Date().toISOString(),source:'samples/libri.wav',sha256:sha(source),
 device:'Chromium file-backed capture',physical_microphone:false,checks:[]}
function check(ok,label){assert.ok(ok,label);info.checks.push(label);console.log('OK',label)}
;(async()=>{
 const browser=await chromium.launch({headless:true,channel,args:['--disable-background-networking','--no-first-run',
  '--use-fake-device-for-media-stream','--use-file-for-fake-audio-capture='+source,'--mute-audio']})
 info.version=browser.version()
 try{
  const ctx=await browser.newContext({acceptDownloads:true,viewport:{width:1366,height:768}})
  await ctx.grantPermissions(['microphone'],{origin:new URL(url).origin})
  const p=await ctx.newPage()
  const errors=[],requests=[]
  p.setDefaultTimeout(120000)
  p.on('pageerror',e=>errors.push(String(e)))
  p.on('request',q=>{if(q.method()==='POST')requests.push(new URL(q.url()).pathname)})
  await p.route('**/*',r=>r.request().url().startsWith(url)?r.continue():r.abort())
  // Keep the real browser stream and defer returning permission once to exercise cancellation.
  await p.addInitScript(()=>{
   const device=navigator.mediaDevices
   const capture=device.getUserMedia.bind(device)
   window.tracks=[]
   device.getUserMedia=async o=>{
    const s=await capture(o)
    window.tracks.push(...s.getTracks())
    if(window.tracks.length===1)await new Promise(r=>window.allowStream=r)
    return s
   }
  })
  await p.goto(url)
  await p.waitForSelector('#execute:enabled')
  const ended=async n=>p.waitForFunction(n=>tracks.length===n&&tracks.every(t=>t.readyState==='ended'),n,{timeout:10000})
  await p.click('#record')
  await p.waitForFunction(()=>!!window.allowStream,null,{timeout:15000})
  check(await p.isDisabled('#execute'),'no submission while waiting for permission')
  await p.click('#record')
  await p.evaluate(()=>window.allowStream())
  await ended(1)
  check(await p.isEnabled('#execute'),'cancel releases a delayed stream')
  await p.click('#record')
  await p.waitForSelector('#record.recording')
  await p.waitForTimeout(1100)
  await p.click('[data-tab="attribution"]')
  await ended(2)
  await p.click('[data-tab="studio"]')
  await p.waitForFunction(()=>document.querySelector('#audioTitle').textContent.includes('麦克风录音.wav'))
  check(requests.length===0,'leaving the workbench releases the input without submitting it')
  await p.click('#record')
  await p.waitForSelector('#record.recording')
  check(await p.isDisabled('#execute'),'writing disabled during recording')
  await p.waitForTimeout(3600)
  await p.click('#record')
  await ended(3)
  await p.waitForSelector('#execute:enabled')
  const save=async(sel,key)=>{
   const waiting=p.waitForEvent('download')
   await p.click(sel)
   await (await waiting).saveAs(f(key))
  }
  await save('#saveAudio','capture.wav')
  check(requests.length===0,'record button and save trigger no model call')
  await p.fill('#bits','1000010101010011')
  const result=async(btn,key)=>{
   const ready=p.waitForResponse(r=>r.request().method()==='POST')
   await p.click(btn)
   assert.equal((await ready).status(),202)
   await p.waitForSelector('#execute:enabled')
   if(await p.isVisible('#notice'))throw Error(await p.locator('#notice').innerText())
   await save('[data-use="json"]',key)
   return JSON.parse(fs.readFileSync(f(key),'utf8'))
  }
  const write=await result('#execute','embed.json')
  const [raw,marked]=write.tracks
  check(write.source.sha256===sha(f('capture.wav'))&&write.source.duration>2.9&&
        write.source.channels===1&&write.source.sha256!==info.sha256,'uploaded actual captured WAV')
  await save('#saveAudio','marked.wav')
  await p.click('[data-track="0"]')
  await save('#saveAudio','source.wav')
  check(raw.sha256===sha(f('source.wav'))&&marked.sha256===sha(f('marked.wav'))&&
        raw.sha256!==marked.sha256,'downloaded both analysis waveforms')
  await p.click('[data-track="1"]')
  const read=await result('[data-use="blind"]','blind.json')
  check(read.source.sha256===marked.sha256&&!read.tracks[0].check&&read.id!==write.id&&
        read.tracks[0].prediction===marked.prediction,'blind read uses independently submitted bytes')
  assert.deepEqual(errors,[])
  assert.deepEqual(requests,['/api/embed','/api/detect'])
  info.requests=requests;info.end=new Date().toISOString()
  fs.writeFileSync(f('capture.json'),JSON.stringify(info,null,2)+'\n')
  console.log(info.version,write.source.duration,marked.prediction,marked.check.correct_bits,marked.score)
 }finally{await browser.close()}
})().catch(e=>{console.error(e);process.exitCode=1})
