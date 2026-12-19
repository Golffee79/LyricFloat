"""Install or remove Linux desktop shortcut and autostart entries for LyricFloat."""
import argparse
import os
from pathlib import Path
import sys


def desktop_entry(exec_cmd, icon_path, autostart=False):
    lines = [
        '[Desktop Entry]',
        'Type=Application',
        'Name=LyricFloat',
        'Comment=Spotify Desktop Lyrics Overlay',
        f'Exec={exec_cmd}',
        f'Icon={icon_path}',
        'Terminal=false',
        'Categories=AudioVideo;Audio;Utility;',
    ]
    if autostart:
        lines.append('X-GNOME-Autostart-enabled=true')
    return '\n'.join(lines) + '\n'


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--uninstall', action='store_true')
    ap.add_argument('--no-autostart', action='store_true')
    args = ap.parse_args()

    project_dir = Path(__file__).resolve().parent
    venv_python = project_dir / '.venv' / 'bin' / 'python'
    python_bin = venv_python if venv_python.exists() else Path(sys.executable)
    main_py = project_dir / 'main.py'
    icon_path = project_dir / 'assets' / 'lyricfloat.svg'

    data_home = Path(os.getenv('XDG_DATA_HOME', str(Path.home() / '.local' / 'share')))
    config_home = Path(os.getenv('XDG_CONFIG_HOME', str(Path.home() / '.config')))
    app_file = data_home / 'applications' / 'lyricfloat.desktop'
    autostart_file = config_home / 'autostart' / 'lyricfloat.desktop'
    desktop_file = Path.home() / 'Desktop' / 'LyricFloat.desktop'

    if args.uninstall:
        for path in (app_file, autostart_file, desktop_file):
            path.unlink(missing_ok=True)
            print(f'Removed: {path}')
        return

    app_file.parent.mkdir(parents=True, exist_ok=True)
    app_file.write_text(
        desktop_entry(f'{python_bin} {main_py}', icon_path, autostart=False),
        encoding='utf8',
    )
    print(f'Installed shortcut: {app_file}')

    if not args.no_autostart:
        autostart_file.parent.mkdir(parents=True, exist_ok=True)
        autostart_file.write_text(
            desktop_entry(f'{python_bin} {main_py} --minimized', icon_path, autostart=True),
            encoding='utf8',
        )
        print(f'Installed autostart: {autostart_file}')

    if desktop_file.parent.exists():
        desktop_file.write_text(
            desktop_entry(f'{python_bin} {main_py}', icon_path, autostart=False),
            encoding='utf8',
        )
        desktop_file.chmod(0o755)
        print(f'Installed desktop shortcut: {desktop_file}')


if __name__ == '__main__':
    main()
