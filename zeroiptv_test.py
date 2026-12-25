"""ZeroIPTV standalone offline test runner. Python 3.9+."""
import hashlib
import json
import subprocess
import sys
import tempfile
import time
import urllib.request
import zipfile
from pathlib import Path

URL = 'https://github.com/opitiopiti/zeroiptv-extensions/archive/refs/heads/main.zip'
OUTPUT = Path(__file__).resolve().parent


def run(root):
    report = {'scope': 'offline; no live playback verification', 'indexes': {}, 'tests': {}}
    for name in ('repo.tsv', 'repo_beta.tsv', 'extractors.tsv', 'extractors_beta.tsv'):
        rows = []
        report['indexes'][name] = rows
        try:
            lines = (root / name).read_text(encoding='utf-8-sig').splitlines()
            expected = 'ZEROIPTV-EXTRACTORS-1' if name.startswith('extractors') else 'ZEROIPTV-PYTHON-3'
            if not lines or lines[0] != expected:
                raise ValueError('Invalid index header')
            for line in lines[1:]:
                if not line.strip(): continue
                fields = line.split('\t')
                row = {'id': fields[0], 'status': 'PASS'}
                rows.append(row)
                try:
                    if len(fields) != (4 if name.startswith('extractors') else 9): raise ValueError('Invalid field count')
                    p = (root / fields[-2]).resolve()
                    if not p.is_relative_to(root.resolve()): raise ValueError('Invalid package path')
                    if hashlib.sha256(p.read_bytes()).hexdigest() != fields[-1]: raise ValueError('SHA256 mismatch')
                    with zipfile.ZipFile(p) as z:
                        if z.testzip(): raise ValueError('Corrupt ZIP')
                        sources = [n for n in z.namelist() if n.endswith('.py')]
                        if not sources: raise ValueError('No Python sources')
                        for n in sources: compile(z.read(n), n, 'exec')
                except Exception as e:
                    row.update(status='FAIL', error=str(e))
                print(name, row['id'], row['status'], row.get('error', ''), flush=True)
        except Exception as e:
            rows.append({'status':'FAIL','error':str(e)})
    for module in ('test_plugins', 'test_extractors'):
        start = time.monotonic()
        try:
            result = subprocess.run([sys.executable, '-m', 'unittest', '-v', module], cwd=root, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, encoding='utf-8', errors='replace', timeout=180)
            print(result.stdout, flush=True)
            report['tests'][module] = {'status': 'PASS' if result.returncode == 0 else 'FAIL', 'output': result.stdout, 'seconds': round(time.monotonic()-start, 2)}
        except Exception as e:
            report['tests'][module] = {'status':'FAIL','error':str(e)}
    return report


def main():
    print('ZEROIPTV EXTENSION TESTER - OFFLINE TESTS', flush=True)
    report = {}
    try:
        with tempfile.TemporaryDirectory(prefix='zeroiptv-test-') as tmp:
            folder = Path(tmp)
            archive = folder / 'repo.zip'
            print('Downloading GitHub main...', flush=True)
            with urllib.request.urlopen(URL, timeout=60) as response, archive.open('wb') as out:
                while True:
                    chunk = response.read(65536)
                    if not chunk: break
                    out.write(chunk)
                    if out.tell() > 200*1024*1024: raise ValueError('Archive too large')
            with zipfile.ZipFile(archive) as z:
                for member in z.infolist():
                    if not (folder / member.filename).resolve().is_relative_to(folder.resolve()): raise ValueError('Unsafe ZIP path')
                z.extractall(folder)
            root = folder / 'zeroiptv-extensions-main'
            report = run(root)
    except Exception as e:
        report['error'] = str(e)
        print('ERROR:', e)
    path = OUTPUT / 'zeroiptv_test_report.json'
    path.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding='utf-8')
    print('Report:', path)
    failed = 'error' in report or any(r['status']=='FAIL' for rows in report.get('indexes', {}).values() for r in rows) or any(r['status']=='FAIL' for r in report.get('tests', {}).values())
    return int(failed)

if __name__ == '__main__':
    sys.exit(main())
