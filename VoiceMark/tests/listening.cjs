/* Offline playback and gating only. Never press a rating button or emit listener data. */
const {chromium}=require('playwright'),assert=require('node:assert/strict')
const path=require('node:path'),{pathToFileURL}=require('node:url')
const channel=process.argv[2]||'chrome'
const file=path.resolve(__dirname,'../records/suite/listening/SMOS.html')
const url=pathToFileURL(file).href
;(async()=>{
 const browser=await chromium.launch({headless:true,channel,args:['--mute-audio','--no-first-run','--disable-background-networking']})
 try{
  const context=await browser.newContext({acceptDownloads:false})
  const errors=[],external=[]
  const p=await context.newPage()
  p.on('pageerror',e=>errors.push(e.message))
  p.on('download',d=>errors.push('unexpected exported response'))
  await p.route('**/*',r=>{
   const target=r.request().url()
   if(target===url||target.startsWith('data:'))return r.continue()
   external.push(target);return r.abort()
  })
  await p.goto(url,{waitUntil:'domcontentloaded'})
  const rows=await p.evaluate(()=>({count:items.length,sessions:orders.length,valid:orders.every(row=>
    row.length===40&&new Set(row).size===40&&row.every(i=>Number.isInteger(i)&&i>=0&&i<40))}))
  assert.deepEqual(rows,{count:40,sessions:15,valid:true})
  assert.equal(await p.locator('#session option').count(),15)
  for(let n=15;n>=1;n--){
   await p.selectOption('#session',String(n))
   assert(await p.evaluate(()=>index===0&&items[orders[session-1][0]][0]===key&&
           A.src.startsWith('data:audio/wav;base64,')&&B.src.startsWith('data:audio/wav;base64,')&&
           !Object.keys(ratings).length&&!localStorage.length))
  }
  const enabled=()=>p.locator('#score button:enabled').count()
  assert.equal(await enabled(),0)
  for(const id of ['a','b']){
   const duration=await p.locator('#'+id).evaluate(async a=>{
    await a.play()
    await new Promise((resolve,reject)=>{
     a.addEventListener('ended',resolve,{once:true})
     a.addEventListener('error',()=>reject(Error('bad audio')),{once:true})
     setTimeout(()=>reject(Error('playback timed out')),60000)
    })
    return a.duration
   })
   console.log(channel,'playback',id,duration)
   assert(duration>0)
   assert.equal(await enabled(),id==='a'?0:5)
   assert(await p.isDisabled('#next'))
  }
  assert(await p.evaluate(()=>!Object.keys(ratings).length&&!localStorage.length))
  assert.deepEqual(errors,[]);assert.deepEqual(external,[])
  console.log(browser.version(),rows,'playback only, 0 ratings')
 }finally{await browser.close()}
})().catch(e=>{console.error(e);process.exitCode=1})
