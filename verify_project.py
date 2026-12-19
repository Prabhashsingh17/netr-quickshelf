"""Run the review checks against a copy of the bundled fixture. No provider keys needed."""
import os, sqlite3, subprocess, sys, tempfile
from pathlib import Path

def main():
    root=Path(__file__).resolve().parent
    with tempfile.TemporaryDirectory() as tmp:
        db=Path(tmp)/'snapshot.db'
        src=sqlite3.connect((root/'shelf.db').as_uri()+'?mode=ro',uri=True)
        dst=sqlite3.connect(db)
        try:
            src.backup(dst)
            if dst.execute('pragma integrity_check').fetchall()!=[('ok',)]:
                raise RuntimeError('SQLite integrity check failed')
        finally:
            src.close()
            dst.close()
        env=dict(os.environ,SHELF_DB=str(db),GEMINI_API_KEY='',OPENAI_API_KEY='',
                 SHELF_URL='http://127.0.0.1:8765',PYTHONIOENCODING='utf-8')
        commands=[['-m','unittest','-q'],['audit.py'],['evaluate.py'],['reviewer_checks.py'],
                  ['verify_samples.py'],['verify_visibility.py'],['verify_coverage.py'],['verify_restart.py']]
        for args in commands:
            print('Running',' '.join(args),flush=True)
            p=subprocess.run([sys.executable,'-B',*args],cwd=root,env=env,
                capture_output=True,encoding='utf-8',errors='replace',timeout=150)
            if p.returncode:
                print(p.stdout,p.stderr)
                return p.returncode
            if args[0]=='verify_coverage.py':
                if p.stdout.splitlines()!=(root/'zepto_coverage.csv').read_text(encoding='utf8').splitlines():
                    raise ValueError('Coverage file differs from saved snapshot')
            if args[0]=='audit.py': print(p.stdout.splitlines()[0])
            if args[0] in ['reviewer_checks.py','verify_restart.py']: print(p.stdout.strip().splitlines()[-1])
        print('PASS. Offline review only. See README.md for data limitations.')
    return 0

if __name__=='__main__':
    raise SystemExit(main())
