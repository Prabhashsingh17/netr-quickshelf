"""Exercise the real crawler twice against a temporary local QuickShelf server."""
from http.server import ThreadingHTTPServer
from pathlib import Path
import os, sqlite3, subprocess, sys, tempfile, threading, time
from urllib.parse import urlsplit, parse_qs
from quickshelf_mock import H

def verify():
    observed = []
    class Recorder(H):
        def do_GET(self):
            url = urlsplit(self.path)
            if url.path == '/v1/search':
                q = parse_qs(url.query)
                observed.append((q['store'][0],q['keyword'][0],q['day'][0],int(q['page'][0])))
            super().do_GET()

    with tempfile.TemporaryDirectory() as folder, ThreadingHTTPServer(('127.0.0.1',0),Recorder) as server:
        threading.Thread(target=server.serve_forever,daemon=True).start()
        db = Path(folder)/'resume.db'
        env = dict(os.environ,SHELF_URL=f'http://127.0.0.1:{server.server_port}',SHELF_DB=str(db))
        def saved():
            if not db.exists(): return {}
            con = sqlite3.connect(db)
            try:
                if not con.execute("select 1 from sqlite_master where name='pages'").fetchone(): return {}
                return {tuple(row[:4]):row[4] for row in con.execute('select store,kw,day,p,body from pages where body is not null')}
            finally: con.close()

        def until(target):
            child = subprocess.Popen([sys.executable,str(Path(__file__).with_name('crawl.py'))],env=env)
            try:
                deadline = time.monotonic()+45
                while len(saved()) < target:
                    if child.poll() is not None or time.monotonic()>deadline:
                        raise RuntimeError('Crawler exited or timed out before checkpoint')
                    time.sleep(.1)
            finally:
                if child.poll() is None: child.kill()
                child.wait()
            return saved()
        try:
            first = until(24)
            observed.clear()
            second = until(len(first)+24)
            repeats = set(first).intersection(observed)
            if repeats or not first.items() <= second.items():
                raise RuntimeError('Cached page fetched again or data changed')
            print(f'PASS: {len(first)} committed before kill, {len(second)} after restart, {len(repeats)} committed pages requested again.')
        finally: server.shutdown()

if __name__=='__main__':
    verify()
