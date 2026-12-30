"""用系統 curl 抓 JSON。python.org 版 Python 在 macOS 上常缺 CA 憑證，curl 則用系統憑證，驗證維持開啟。"""
import json, subprocess

def get_json(url, timeout=30):
    p = subprocess.run(['curl', '-sS', '-f', '--compressed', '-m', str(timeout), '-A', 'Mozilla/5.0', url], capture_output=True)
    if p.returncode: raise OSError(p.stderr.decode(errors='replace').strip())
    return json.loads(p.stdout)
