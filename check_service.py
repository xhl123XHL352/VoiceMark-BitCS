"""Exercise the course API and re-upload its actual WAV to the demo API."""
import sys,json,time,urllib.request as u,uuid,hashlib
if not __debug__: raise SystemExit("Run without -O")
open_url=u.build_opener(u.ProxyHandler({})).open
base='http://127.0.0.1:'+str(int(sys.argv[1] if len(sys.argv)>1 else 17861))
def req(path,data=None,headers=None):
    headers={'Origin':base,**(headers or {})}
    with open_url(u.Request(base+path,data,headers),timeout=150) as r:return r.read()
def test():
    assert json.loads(req('/health'))['status']=='ok'
    assert 'VoiceMark' in json.loads(req('/api/health'))['available']
    assert b'<!doctype html' in req('/').lower()[:150]
    assert len(req('/demo'))>35000000
    m=json.loads(req('/methods/voicemark_a021.json'))
    assert m['adapter']['endpoint']==base+'/process'
    ex=m['examples'][0]
    raw=req('/'+ex['input']['src'])
    params=ex['parameters'].copy()
    tag=uuid.uuid4().hex
    buf=b''
    for k,v in [('method_id',m['id']),('parameters',json.dumps(params))]:
        buf+=f'--{tag}\r\nContent-Disposition: form-data; name="{k}"\r\n\r\n{v}\r\n'.encode()
    buf+=f'--{tag}\r\nContent-Disposition: form-data; name="audio"; filename="sample.wav"\r\nContent-Type: audio/wav\r\n\r\n'.encode()+raw+f'\r\n--{tag}--\r\n'.encode()
    start=time.monotonic()
    reply=json.loads(req('/process',buf,{'Content-Type':'multipart/form-data; boundary='+tag}))
    results={a['filename']:req('/'+a['url']) for a in reply['artifacts']}
    report=json.loads(results['report.json'])
    wav=results['marked.wav']
    assert wav.startswith(b'RIFF') and report['correct']==16 and report['registry_row']==2,report
    print('course embed',report['bits'],report['correct'],report['registry_row'],round(time.monotonic()-start,2),flush=True)
    detected=json.loads(req('/api/process',wav,{'X-Action':'detect','X-VM-Client':'1','Content-Type':'audio/wav','X-Expected':params['bits']}))
    assert detected['bits']==params['bits'] and detected['correct']==16
    print('demo detect',detected['bits'],detected['correct'],'wav sha256',hashlib.sha256(wav).hexdigest(),flush=True)
if __name__=='__main__':
    test()
    print('A021_CHECK_PASS')
