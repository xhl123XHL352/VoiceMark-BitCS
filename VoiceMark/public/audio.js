import {$,all,icon,esc,formatTime,save,toast,score} from './ui.js'
function peaks(x,cols){
 const step=x.length/cols
 return Array.from({length:cols},(_,i)=>{
  let min=0,max=0
  for(let p=Math.floor(i*step);p<Math.floor((i+1)*step);p++){
   if(x[p]<min)min=x[p];if(x[p]>max)max=x[p]
  }
  return [min,max]
 })
}
let ctx
function context(){
 if(!ctx||ctx.state==='closed')ctx=new AudioContext()
 return ctx
}
export async function decodeAudio(blob){
 const b=await blob.arrayBuffer()
 const view=new DataView(b)
 let sr=null,ch=null
 if(b.byteLength>=44&&view.getUint32(0)===0x52494646&&view.getUint32(8)===0x57415645){
  sr=view.getUint32(24,true);ch=view.getUint16(22,true)
 }
 const a=await context().decodeAudioData(b)
 return {wave:peaks(a.getChannelData(0),900),seconds:a.duration,
         rate:sr,channels:ch||a.numberOfChannels}
}
function encoder(samples,rate){
 const b=new ArrayBuffer(44+2*samples.length),v=new DataView(b)
 function str(i,s){for(let j=0;j<s.length;j++)v.setUint8(i+j,s.charCodeAt(j))}
 str(0,'RIFF');v.setUint32(4,b.byteLength-8,true);str(8,'WAVEfmt ')
 v.setUint32(16,16,true);v.setUint16(20,1,true);v.setUint16(22,1,true)
 v.setUint32(24,rate,true);v.setUint32(28,2*rate,true);v.setUint16(32,2,true);v.setUint16(34,16,true)
 str(36,'data');v.setUint32(40,samples.length*2,true)
 for(let i=0;i<samples.length;i++)v.setInt16(44+2*i,Math.max(-32768,Math.min(32767,Math.round(samples[i]*32768))),true)
 return new File([b],'麦克风录音.wav',{type:'audio/wav'})
}
export async function microphone(onTick,onStop,onError,limit=29,cancelled=()=>false){
 if(!navigator.mediaDevices?.getUserMedia||!window.MediaRecorder)throw Error('此浏览器不支持录音，请改用本机最新版 Chrome 或 Edge。')
 const stream=await navigator.mediaDevices.getUserMedia({audio:{channelCount:1,echoCancellation:false,autoGainControl:false,noiseSuppression:false}})
 try{
  if(cancelled()){stream.getTracks().forEach(t=>t.stop());return null}
  const recorder=new MediaRecorder(stream)
  const chunks=[],t0=performance.now()
  let handle,failed=false,stopping=false
  recorder.ondataavailable=e=>{if(e.data.size)chunks.push(e.data)}
  const end=()=>{
    if(stopping)return
    stopping=true
    if(recorder.state!=='inactive')recorder.stop()
    clearInterval(handle);stream.getTracks().forEach(t=>t.stop())
  }
  recorder.onerror=()=>{failed=true;end();onError(Error('无法录制音频。'))}
  recorder.onstop=async()=>{
    clearInterval(handle);stream.getTracks().forEach(t=>t.stop())
    if(failed)return
    try{
     const buf=await context().decodeAudioData(await new Blob(chunks).arrayBuffer())
     if(buf.duration<.5)throw Error('录音太短，请至少录制半秒。')
     onStop(encoder(buf.getChannelData(0),buf.sampleRate))
    }catch(e){onError(e)}
  }
  recorder.start(250)
  handle=setInterval(()=>{const t=(performance.now()-t0)/1000;onTick(t);if(t>=limit)end()},100)
  return end
 }catch(e){stream.getTracks().forEach(t=>t.stop());throw e}
}

function fftImg(raw){
 const c=document.createElement('canvas')
 c.width=raw.width;c.height=raw.height
 const ctx=c.getContext('2d'),im=ctx.createImageData(c.width,c.height)
 const bytes=atob(raw.column_major)
 const stops=[[9,20,43],[19,34,73],[56,69,149],[75,148,207],[68,226,192],[250,232,149],[255,248,230]]
 for(let i=0;i<c.width;i++)for(let j=0;j<c.height;j++){
  const k=(i+(c.height-1-j)*c.width)*4
  const x=bytes.charCodeAt(i*c.height+j)/255*(stops.length-1),l=Math.min(stops.length-2,Math.floor(x))
  for(let p=0;p<3;p++)im.data[k+p]=stops[l][p]*(1-x+l)+stops[l+1][p]*(x-l)
  im.data[k+3]=255
 }
 ctx.putImageData(im,0,0)
 return c
}
export function preview(canvas,series,plot='wave'){
 const w=canvas.clientWidth,h=canvas.clientHeight
 if(!w||!h)return
 const ratio=Math.min(2,devicePixelRatio||1)
 canvas.width=w*ratio;canvas.height=h*ratio
 const c=canvas.getContext('2d')
 c.scale(ratio,ratio);c.lineWidth=1
 const grid=()=>{
  c.beginPath();c.strokeStyle='#adc3e621'
  for(let y=0;y<=4;y++){c.moveTo(0,Math.round(y*h/4)+.5);c.lineTo(w,Math.round(y*h/4)+.5)}
  for(let x=0;x<=10;x++){c.moveTo(Math.round(x*w/10)+.5,0);c.lineTo(Math.round(x*w/10)+.5,h)}
  c.stroke()
 }
 grid()
 if(!series)return
 if(plot==='spec'){
  if(series.fft){
   c.drawImage(fftImg(series.fft),0,0,w,h)
   c.font='11px Consolas,monospace';c.fillStyle='#ffffffdd'
   c.fillText('8 kHz',5,13);c.fillText('4 kHz',5,h/2);c.fillText('0 Hz',5,h-4)
  }
 }else if(plot==='frames'){
  if(series.frame_scores){
   const v=series.frame_scores;c.beginPath();c.lineJoin='round'
   for(let i=0;i<v.length;i++){
    const x=i*w/Math.max(1,v.length-1),y=(h-8)*(1-v[i])+4
    if(i)c.lineTo(x,y);else c.moveTo(x,y)
   }
   c.strokeStyle='#50e6bf';c.lineWidth=1.8;c.stroke()
   c.lineTo(w,h);c.lineTo(0,h);c.closePath()
   const g=c.createLinearGradient(0,0,0,h)
   g.addColorStop(0,'#5afad663');g.addColorStop(1,'#5afad60c');c.fillStyle=g;c.fill()
   c.setLineDash([5,5]);c.strokeStyle='#f1bc6d';c.lineWidth=1
   const m=(h-8)*(1-series.score)+4;c.beginPath();c.moveTo(0,m);c.lineTo(w,m);c.stroke()
   c.fillStyle='#ffe7b0';c.font='12px Consolas,monospace';c.fillText('μ = '+score(series.score),8,Math.max(14,m-7))
   c.fillStyle='#c6d6ec';c.fillText('1',w-12,12);c.fillText('0',w-12,h-3)
  }
 }else if(series.wave){
  const v=series.wave,n=Math.floor(w/2.6)
  let peak=.04
  for(const p of v)peak=Math.max(peak,Math.abs(p[0]),p[1])
  const grad=c.createLinearGradient(0,0,w,0)
  grad.addColorStop(0,'#72e6de');grad.addColorStop(.55,'#5ed7ce');grad.addColorStop(1,'#78abff')
  c.strokeStyle=grad;c.lineCap='round';c.lineWidth=w/n*.7;c.beginPath()
  for(let i=0;i<n;i++){
   let lo=0,hi=0
   for(let k=Math.floor(i*v.length/n);k<Math.ceil((i+1)*v.length/n)&&k<v.length;k++){
    lo=Math.min(lo,v[k][0]);hi=Math.max(hi,v[k][1])
   }
   const x=(i+.5)*w/n
   c.moveTo(x,h/2-hi*h*.475/peak-.5)
   c.lineTo(x,h/2-lo*h*.475/peak+.5)
  }
  c.stroke()
 }
}
export function player(){
 const el=$('#audio'),can=$('#wave'),play=$('#play'),tip=$('#hoverTag')
 let url,plot='wave',track=null,raf,seq=0
 const updates=()=>{
  if(!track)return
  const ratio=el.currentTime/(el.duration||track.seconds||1)
  $('#cursor').style.left=Math.min(100,100*ratio)+'%'
  $('#pos').textContent=formatTime(el.currentTime)
  can.setAttribute('aria-valuenow',String(Math.round(ratio*100)||0))
 }
 function tick(){updates();if(!el.paused)raf=requestAnimationFrame(tick)}
 const painting=()=>{
  preview(can,track,plot)
  const box=$('#plotMessage')
  box.hidden=plot==='wave'||!!(plot==='spec'?track?.fft:track?.frame_scores)
  box.textContent=plot==='spec'?'运行后可查看 0–8 kHz 频谱':'运行后可查看模型的逐帧分数和全句均值'
  $('#cursor').hidden=!box.hidden
 }
 new ResizeObserver(painting).observe(can)
 function pause(){el.pause();cancelAnimationFrame(raf)}
 function show(data){
  pause();seq++;track=data
  if(url)URL.revokeObjectURL(url)
  url=URL.createObjectURL(data.blob);el.src=url
  $('#audioTitle').textContent=data.title
  $('#audioTitle').title=data.title
  $('#audioKind').textContent=data.subtitle
  $('#dur').textContent=data.seconds?formatTime(data.seconds):'--:--'
  $('#format').textContent=[data.rate?data.rate/1000+' kHz':'',data.channels===1?'单声道':data.channels===2?'立体声':'',data.type||''].filter(Boolean).join(' · ')
  $('#pos').textContent='00:00.0';$('#cursor').style.left='0%'
  play.disabled=false
  $('#ticks').innerHTML=Array.from({length:6},(_,i)=>'<span>'+(data.seconds?(i*data.seconds/5).toFixed(1)+' s':'')+'</span>').join('')
  painting()
 }
 const set=p=>{
  plot=p
  for(const b of all('[data-plot]')){b.classList.toggle('active',b.dataset.plot===plot);b.setAttribute('aria-pressed',String(b.dataset.plot===plot))}
  painting()
 }
 all('[data-plot]').forEach(b=>b.onclick=()=>set(b.dataset.plot))
 el.onplay=()=>{play.innerHTML=icon('pause');play.setAttribute('aria-label','暂停');cancelAnimationFrame(raf);tick()}
 el.onpause=()=>{play.innerHTML=icon('play');play.setAttribute('aria-label','播放');cancelAnimationFrame(raf);updates()}
 el.onended=()=>{el.currentTime=0;updates()}
 el.ontimeupdate=updates
 el.onloadedmetadata=()=>{if(el.duration&&Number.isFinite(el.duration))$('#dur').textContent=formatTime(el.duration)}
 play.onclick=()=>{if(!track)return;if(el.paused)el.play().catch(()=>toast('当前浏览器无法试听，请尝试处理为 WAV 后下载。'));else pause()}
 const ratio=e=>Math.min(1,Math.max(0,(e.clientX-can.getBoundingClientRect().left)/can.clientWidth))
 function seek(r){if(!el.duration||!Number.isFinite(el.duration))return;el.currentTime=Math.min(1,Math.max(0,r))*el.duration;updates()}
 can.onpointerdown=e=>{seek(ratio(e))}
 can.onpointermove=e=>{
  if(!track||!track.seconds)return
  if(e.buttons===1)seek(ratio(e))
  const r=ratio(e)
  tip.hidden=false;tip.textContent=formatTime(track.seconds*r)
  if(plot==='frames'&&track.frame_scores){const v=track.frame_scores;tip.textContent+=' · '+score(v[Math.round((v.length-1)*r)])}
  tip.style.left=Math.max(0,Math.min(r*can.clientWidth+5,can.clientWidth-tip.offsetWidth))+'px'
 }
 can.onpointerleave=()=>{tip.hidden=true}
 can.onkeydown=e=>{
  if(e.key==='ArrowLeft'||e.key==='ArrowRight'){e.preventDefault();seek((el.currentTime+(e.key==='ArrowRight'?1:-1)) / el.duration)}
  else if(e.key===' '){e.preventDefault();play.click()}
 }
 $('#saveAudio').onclick=()=>{if(track)save(track.blob,track.name)}
 return {show,paint:painting,pause,set,toggle:()=>play.click(),file:()=>track}
}
