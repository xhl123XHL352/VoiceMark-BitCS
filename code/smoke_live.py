from pathlib import Path
import json,base64,urllib.request as u,urllib.error,hashlib,sys,time
url=sys.argv[1] if len(sys.argv)>1 else "http://127.0.0.1:7860"
def go(wav,m,act,truth,b):
    req=u.Request(url+'/api/process',data=wav,headers={'Content-Type':'audio/wav','X-VM-Client':'1','X-Action':act,'X-Method':m,'X-Expected':truth,'X-Bank':b})
    return json.load(u.urlopen(req,timeout=600))
data=u.urlopen(url+'/api/sample').read()
bench={'health':json.load(u.urlopen(url+'/api/health')),'input_sha256':hashlib.sha256(data).hexdigest(),'runs':{}}
bits='1000010001011100';bank=bits+' 0111100111100001'
assert bench['health']['available']==['VoiceMark','AudioSeal','WavMark']
for m in bench['health']['available']:
 try:
    mark=go(data,m,'embed',bits,bank)
    wave=base64.b64decode(mark.pop('wav_base64'))
    assert wave[:4]==b'RIFF'
    check=go(wave,m,'detect',bits,bank)
    assert mark['bits']==check['bits']==bits and mark['correct']==check['correct']==16
    bench['runs'][m]={'embed':mark,'detect':check,'out_sha256':hashlib.sha256(wave).hexdigest()}
    print(m,mark,flush=True)
 except urllib.error.HTTPError as e:print(m,e.code,e.read().decode(),flush=True);continue
for bad_data,bad_bits in [(b'X'*51,bits),(data,'111')]:
 try:go(bad_data,'VoiceMark','embed',bad_bits,bank);raise AssertionError()
 except urllib.error.HTTPError as exc:assert exc.code==400,exc.code
assert len(bench['runs'])==3
dest=Path(__file__).resolve().parents[1]/'rebuilt/live_check.json'
dest.parent.mkdir(exist_ok=True)
dest.write_text(json.dumps(bench,ensure_ascii=False,indent=2),encoding='utf8')
