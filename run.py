"""Start the supplied server, crawl and serve the dashboard in one terminal."""
import subprocess,sys,time,os
from pathlib import Path
import uvicorn
from crawl import BASE
import httpx

def _probe_health(client):
    try:
        client.get(BASE+'/health').raise_for_status()
        return True
    except httpx.ConnectError:
        return False
    except httpx.TimeoutException:
        return None

def main():
    os.chdir(Path(__file__).resolve().parent)
    workers=[]
    try:
        with httpx.Client(trust_env=False,timeout=2) as http:
            health=_probe_health(http)
            if health is not True:
                if BASE!='http://127.0.0.1:8765':
                    if health is None:
                        raise RuntimeError(f'Health check timed out at {BASE}/health')
                    raise RuntimeError(f'Mock server unavailable at {BASE}/health')
                workers.append(subprocess.Popen([sys.executable,'quickshelf_mock.py']))
                timed_out=health is None
                for i in range(40):
                    time.sleep(.15)
                    health=_probe_health(http)
                    if health is True: break
                    timed_out=timed_out or health is None
                else:
                    if timed_out:
                        raise RuntimeError(f'Mock health check timed out at {BASE}/health')
                    raise RuntimeError('Mock unavailable')
        workers.append(subprocess.Popen([sys.executable,'crawl.py']))
        print('Open http://127.0.0.1:8000 and refresh as the crawl advances.',flush=True)
        uvicorn.run('app:app',host='127.0.0.1',port=8000)
    finally:
        for p in reversed(workers):
            if p.poll() is None: p.terminate()
            p.wait()
if __name__=='__main__': main()
