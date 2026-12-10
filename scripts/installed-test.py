#!/usr/bin/env python3
"""Exercise Snipes rendering, movement/fire recording and replay playback on X11."""
import argparse
import array
import hashlib
import json
import os
from pathlib import Path
import re
import shutil
import struct
import subprocess
import tempfile
import time
from PIL import ImageGrab, ImageStat


def xdo(*args):
    return subprocess.check_output(['xdotool', *args], text=True).strip()


def window(process):
    deadline = time.monotonic() + 30
    while time.monotonic() < deadline:
        assert process.poll() is None, f'Application exited: {process.returncode}'
        found = subprocess.run(['xdotool', 'search', '--onlyvisible', '--name', '^Snipes$'], capture_output=True, text=True)
        if found.returncode == 0:
            w = found.stdout.splitlines()[-1]
            xdo('windowactivate', '--sync', w)
            xdo('windowsize', w, '960', '720')
            xdo('windowmove', w, '50', '30')
            time.sleep(1)
            return w
        time.sleep(0.2)
    raise AssertionError('Snipes window never appeared')


def capture(w, path):
    # xwininfo gives client coordinates without counting frame offsets twice.
    info = subprocess.check_output(['xwininfo', '-id', w], text=True)
    fields = ('Absolute upper-left X', 'Absolute upper-left Y', 'Width', 'Height')
    geometry = {key: int(re.search(re.escape(key)+r':\s*(-?\d+)', info).group(1)) for key in fields}
    x, y, width, height = (geometry[key] for key in fields)
    image = ImageGrab.grab(bbox=(x, y, x+width, y+height), xdisplay=os.environ['DISPLAY'])
    image.save(path)
    assert width >= 600 and height >= 350, geometry
    assert max(ImageStat.Stat(image.convert('RGB')).stddev) > 10, 'Blank window'
    return hashlib.sha256(image.tobytes()).hexdigest()


def stop(process):
    if process.poll() is None:
        process.terminate()
        try:
            process.wait(timeout=5)
        except subprocess.TimeoutExpired:
            process.kill()
            process.wait()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--native', type=Path, help='native binary; no confinement claim')
    parser.add_argument('--font', type=Path, help='native font path')
    args = parser.parse_args()
    output = Path('test-results').resolve()
    output.mkdir(exist_ok=True)
    result = {'passed': False, 'installed_snap': not bool(args.native), 'checks': []}
    command = [str(args.native.resolve())] if args.native else ['snap', 'run', 'snipes']
    deadline = time.monotonic() + 15
    while time.monotonic() < deadline:
        ready = subprocess.run(['xprop', '-root', '_NET_SUPPORTED'], capture_output=True, text=True)
        if '_NET_ACTIVE_WINDOW' in ready.stdout:
            break
        time.sleep(0.1)
    else:
        raise AssertionError('Window manager did not become ready')
    sink = 'snipes_test_' + str(os.getpid())
    module = recorder = audio = None
    if not args.native:
        module = subprocess.check_output(['pactl', 'load-module', 'module-null-sink',
                                          'sink_name='+sink, 'rate=48000', 'channels=1'], text=True).strip()
    try:
        with tempfile.TemporaryDirectory(prefix='snipes-test-', dir=Path.home()) as temporary:
            root = Path(temporary)
            env = dict(os.environ)
            if args.native:
                assert args.font
                env.update(SNIPES_FONT=str(args.font.resolve()), SDL_AUDIODRIVER='dummy')
                replay_dir = root
            else:
                replay_dir = Path.home() / 'snap/snipes/common/replays'
                env['PULSE_SINK'] = sink
                audio = (output/'playback.s16le').open('wb')
                recorder = subprocess.Popen(['parec', '--device='+sink+'.monitor', '--format=s16le',
                                             '--rate=48000', '--channels=1'], stdout=audio)
            before = set(replay_dir.glob('*.SnipesGame'))
            assert not before, 'Run this check only with an empty disposable replay directory'
            with (output/'record.log').open('w') as log:
                process = subprocess.Popen(command, cwd=root, env=env, stdout=log, stderr=subprocess.STDOUT)
                try:
                    w = window(process)
                    menu = capture(w, output/'menu.png')
                    xdo('type', '--clearmodifiers', '--delay', '100', 'A1')
                    xdo('key', 'Return')
                    time.sleep(2)
                    # Shooting sounds start disabled; F2 is the game's toggle.
                    xdo('key', 'F2')
                    for keys in [('Right', 'd'), ('Up', 'w')]:
                        xdo('keydown', *keys)
                        time.sleep(1)
                        xdo('keyup', *keys)
                    time.sleep(1)
                    assert capture(w, output/'gameplay.png') != menu
                    xdo('key', '--clearmodifiers', 'alt+F4')
                    assert process.wait(timeout=10) == 0
                finally:
                    stop(process)
            if recorder:
                stop(recorder)
                audio.close()
                samples = array.array('h', (output/'playback.s16le').read_bytes())
                assert len(samples) > 48000 and max(abs(x) for x in samples) > 100, 'Silent PulseAudio output'
                result['audio'] = {'samples': len(samples), 'peak': max(abs(x) for x in samples), 'rate': 48000}
                result['checks'].append('gameplay produces captured PulseAudio output')
            created = set(replay_dir.glob('*.SnipesGame')) - before
            assert len(created) == 1, f'Expected one new replay, got {created}'
            replay = created.pop()
            data = replay.read_bytes()
            assert len(data) > 20, 'Replay has no gameplay frames'
            low, high, letter, number = struct.unpack('<HHBB', data[:6])
            assert (letter, number) == (0, 1), (letter, number)
            assert any((b & 0x7f) % 9 for b in data[6:]), 'No recorded movement'
            assert any((b & 0x7f) // 9 % 9 for b in data[6:]), 'No recorded firing'
            result['replay'] = {'sha256': hashlib.sha256(data).hexdigest(), 'bytes': len(data), 'frames': len(data)-6, 'skill': 'A1'}
            result['checks'] += ['rendered menu and gameplay', 'movement and firing in replay', 'clean close and saved replay']
            # A relative path containing spaces must survive the snap launcher.
            caller = root/'caller'
            caller.mkdir()
            own_replay = caller/'owned replay.SnipesGame'
            shutil.copy2(replay, own_replay)
            shutil.copy2(replay, output/'owned replay.SnipesGame')
            with (output/'playback.log').open('w') as log:
                process = subprocess.Popen(command+[own_replay.name], cwd=caller, env=env, stdout=log, stderr=subprocess.STDOUT)
                try:
                    w = window(process)
                    capture(w, output/'playback.png')
                    # Playback consumes the recorded frames, then waits for a key.
                    time.sleep(min(20, (len(data)-6)/18.2 + 3))
                    xdo('key', 'Return')
                    assert process.wait(timeout=10) == 0, 'Playback did not finish'
                finally:
                    stop(process)
            assert own_replay.read_bytes() == data
            assert set(replay_dir.glob('*.SnipesGame')) == before | {replay}, 'Playback unexpectedly recorded another game'
            result['checks'].append('relative-path replay playback finishes without modifying input or recording another game')
            result['passed'] = True
    finally:
        if recorder:
            stop(recorder)
        if audio:
            audio.close()
        if module:
            subprocess.run(['pactl', 'unload-module', module], check=True)
        (output/'result.json').write_text(json.dumps(result, indent=2)+'\n')
    print('Snipes gameplay and replay checks passed')


if __name__ == '__main__':
    main()
