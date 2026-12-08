"""Install only the LyricFloat extension; does not install Spicetify itself."""
import argparse
import os
from pathlib import Path
import shutil
import subprocess
from config import bridge_token

p = argparse.ArgumentParser()
p.add_argument('--extensions-dir', type=Path)
p.add_argument('--uninstall', action='store_true')
a = p.parse_args()
exe = shutil.which('spicetify')
if not exe:
    raise SystemExit('Install Spicetify first: https://spicetify.app/docs/getting-started')
root = Path(os.environ['APPDATA']) / 'spicetify' if os.name == 'nt' else Path(os.getenv('XDG_CONFIG_HOME', str(Path.home()/'.config'))) / 'spicetify'
folder = a.extensions_dir or root / 'Extensions'
name = 'lyricfloat.js'
if a.uninstall:
    subprocess.run([exe, 'config', 'extensions', name+'-'], check=True)
    (folder/name).unlink(missing_ok=True)
else:
    folder.mkdir(parents=True, exist_ok=True)
    script = Path(__file__).with_name('bridge.template.js').read_text(encoding='utf8')
    (folder/name).write_text(script.replace('__BRIDGE_TOKEN__', bridge_token()), encoding='utf8')
    subprocess.run([exe, 'config', 'extensions', name], check=True)
subprocess.run([exe, 'apply'], check=True)
print('Done. Restart Spotify if necessary.')
