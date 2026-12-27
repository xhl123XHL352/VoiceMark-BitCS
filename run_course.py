"""Serve the PR #39 course frontend and the original demo on loopback."""
from pathlib import Path
import sys, os, json, mimetypes, argparse, webbrowser
from urllib.parse import urlsplit

ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT / "code"))
sys.path.insert(0, str(ROOT / "course"))
from voicemark_a021 import server as course
import live

SITE = ROOT / 'course' / 'site'
STATIC = {'/' + p.relative_to(SITE).as_posix():p for p in SITE.rglob('*')
          if p.is_file() and not p.is_symlink()}
STATIC['/'] = SITE / 'index.html'
STATIC['/demo'] = ROOT / '02_VoiceMark_Demo.html'
STATIC['/api/sample'] = ROOT / 'code/assets/voicemark/audios/1.wav'


class Gateway(course.Handler):
    def setup(self):
        super().setup()
        self.connection.settimeout(60)

    def do_GET(self):
        if not self.allowed():
            return self.respond(403, {'error':'Local tunnel required'})
        path = urlsplit(self.path).path
        if path == '/api/health':
            return self.respond(200, {'available':['VoiceMark'], 'status':'ok', 'version':1})
        if path not in STATIC:
            return super().do_GET()
        file = STATIC[path]
        data = file.read_bytes()
        if path == '/methods/voicemark_a021.json':
            cfg = json.loads(data)
            cfg['adapter']['endpoint'] = 'http://' + self.headers['Host'] + '/process'
            cfg['runtime'] = 'VoiceMark · CPU'
            return self.respond(200, cfg)
        mime = mimetypes.guess_type(str(file))[0] or 'application/octet-stream'
        if file.suffix == '.js':
            mime = 'text/javascript'
        return self.respond(200, data, mime)

    def do_POST(self):
        if self.path != '/api/process':
            return super().do_POST()
        if not self.allowed() or self.headers.get('X-VM-Client') != '1':
            return self.respond(403, {'error':'Local tunnel required'})
        return live.Handler.do_POST(self)

    send = live.Handler.send


if __name__ == '__main__':
    p = argparse.ArgumentParser()
    p.add_argument('--port', default=17861, type=int)
    p.add_argument('--open', choices=['course','demo'])
    args = p.parse_args()
    port = args.port
    if not 1 <= port <= 65535:
        p.error('please use a port between 1 and 65535')
    course.ORIGINS.clear()
    course.ORIGINS.update(f'http://{h}:{port}' for h in ('127.0.0.1','localhost'))
    os.environ.update(OMP_NUM_THREADS='2', MKL_NUM_THREADS='2', OPENBLAS_NUM_THREADS='1',
                      CUDA_VISIBLE_DEVICES='-1')
    live.THREADS = 2
    live.ASSETS = ROOT / 'code' / 'assets'
    live.LOCK = course.BUSY
    live.get_engine('VoiceMark')
    def infer(raw, method, mode, expected, bank):
        if method != 'VoiceMark':
            raise ValueError('该实例只启用 VoiceMark')
        return original(raw, method, mode, expected, bank)
    original = live.process
    live.process = infer
    with course.Server(('127.0.0.1', port), Gateway) as srv:
        srv.infer = infer
        print(f'VoiceMark A021 ready on 127.0.0.1:{port}', flush=True)
        url = f"http://127.0.0.1:{port}"
        routes = {'course':'/#/methods/voicemark_a021','demo':'/demo'}
        print("课程前端  "+url+routes["course"]+"\n八页演示  "+url+routes["demo"], flush=True)
        if args.open:
            webbrowser.open(url+routes[args.open], new=2)
        try:
            srv.serve_forever()
        except KeyboardInterrupt:
            pass
