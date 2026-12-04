"""Run a live Unity studio and read its off-screen frames."""

from i18n import tr

import json
import mmap
import os
from pathlib import Path
import shutil
import subprocess
import struct
import threading
import uuid


class Preview:
    WIDTH, HEIGHT = 400, 560
    HEADER = struct.Struct('<iiii')

    def __init__(self, game, editor):
        self.game = game
        self.editor = editor
        self.mirror = editor / '.unity-preview'
        self.session = None
        self.process = None
        self.frames = None
        self.frame_sequence = 0
        self.close_lock = threading.Lock()

    def prepare(self):
        original = self.game / 'Border Keeper_Data'
        mirror_data = self.mirror / original.name
        managed = mirror_data / 'Managed'
        managed.mkdir(parents=True, exist_ok=True)
        special = {'Saves', 'settings.json', 'RuntimeInitializeOnLoads.json', 'ScriptingAssemblies.json'}
        for item in original.iterdir():
            if item.name in special:
                continue
            files = item.rglob('*') if item.is_dir() else (item,)
            for source in files:
                if source.is_file():
                    self.link(source, mirror_data / source.relative_to(original))
        for name in ('UnityPlayer.dll', 'UnityCrashHandler64.exe', 'Border Keeper.exe'):
            self.link(self.game / name, self.mirror / name)
        for directory in ('D3D12', 'MonoBleedingEdge'):
            for source in (self.game / directory).rglob('*'):
                if source.is_file():
                    self.link(source, self.mirror / source.relative_to(self.game))
        (mirror_data / 'Saves').mkdir(exist_ok=True)
        settings = mirror_data / 'settings.json'
        config = json.loads((original / settings.name).read_text(encoding='utf-8-sig'))
        config.update(fullscreen=False, resolution='640x480', volume=0, targetFramerate=30)
        settings.write_text(json.dumps(config), encoding='utf-8')

        bridge = 'BorderKeeperEditorPreview'
        dll = managed / (bridge + '.dll')
        compiler = (Path(os.environ['WINDIR']) / 'Microsoft.NET' / 'Framework64'
                    / 'v4.0.30319' / 'csc.exe')
        if not compiler.is_file():
            raise RuntimeError(tr('Для сборки предпросмотра нужен компилятор .NET Framework 4.'))
        refs = ('mscorlib', 'netstandard', 'System', 'System.Core', 'Assembly-CSharp', 'Newtonsoft.Json',
                'UnityEngine.CoreModule', 'UnityEngine.AnimationModule', 'UnityEngine.JSONSerializeModule',
                'Unity.Collections', 'Unity.RenderPipelines.Core.Runtime', 'Unity.RenderPipelines.HighDefinition.Runtime')
        result = subprocess.run(
            [str(compiler), '/nologo', '/noconfig', '/nostdlib+', '/utf8output', '/target:library', '/out:' + str(dll),
             *('/reference:' + str(managed / (ref + '.dll')) for ref in refs),
             str(Path(__file__).with_name('PreviewBridge.cs'))],
            capture_output=True, text=True, encoding='utf-8', errors='replace', creationflags=subprocess.CREATE_NO_WINDOW,
        )
        if result.returncode:
            raise RuntimeError((result.stdout + result.stderr).strip())
        for filename in ('ScriptingAssemblies.json', 'RuntimeInitializeOnLoads.json'):
            data = json.loads((original / filename).read_text(encoding='utf-8-sig'))
            if filename == 'ScriptingAssemblies.json':
                index = data['names'].index('Assembly-CSharp.dll')
                data['names'].append(dll.name)
                data['types'].append(data['types'][index])
            else:
                data['root'].append({'assemblyName': bridge, 'nameSpace': '', 'className': 'PreviewBridge',
                                     'methodName': 'StartPreview', 'loadTypes': 0, 'isUnityClass': False})
            (mirror_data / filename).write_text(json.dumps(data), encoding='utf-8')

    @staticmethod
    def link(source, target):
        if target.is_file():
            old, new = target.stat(), source.stat()
            if old.st_size == new.st_size and old.st_mtime_ns == new.st_mtime_ns:
                return
        target.parent.mkdir(parents=True, exist_ok=True)
        if target.exists():
            target.unlink()
        try:
            if source.suffix.lower() not in ('.assets', '.ress', '.resource'):
                shutil.copy2(source, target)
                return
            os.link(source, target)
        except OSError:
            temporary = target.with_name(target.name + '.copying')
            shutil.copy2(source, temporary)
            os.replace(temporary, target)

    def launch(self):
        self.prepare()
        token = uuid.uuid4().hex
        self.session = self.mirror / ('session-' + token)
        self.session.mkdir()
        mapping = 'Local\\BorderKeeperEditor-' + token
        self.frames = mmap.mmap(-1, self.HEADER.size + self.WIDTH * self.HEIGHT * 4, tagname=mapping)
        self.frame_sequence = 0
        env = dict(os.environ, BORDERKEEPER_EDITOR_PREVIEW=str(self.session), BORDERKEEPER_EDITOR_FRAMES=mapping)
        try:
            self.process = subprocess.Popen(
                [str(self.mirror / 'Border Keeper.exe'), '-popupwindow', '-screen-fullscreen', '0',
                 '-screen-width', '640', '-screen-height', '480', '-logFile', str(self.session / 'unity.log')],
                cwd=self.mirror, env=env, startupinfo=self.hidden_window(),
            )
        except OSError:
            self.frames.close()
            self.frames = None
            raise

    @staticmethod
    def hidden_window():
        info = subprocess.STARTUPINFO()
        info.dwFlags |= subprocess.STARTF_USESHOWWINDOW
        info.wShowWindow = 7  # SW_SHOWMINNOACTIVE
        return info

    def send(self, name, data):
        path = self.session / (name + '.json')
        pending = path.with_suffix('.tmp')
        pending.write_text(json.dumps(data, ensure_ascii=False, allow_nan=False), encoding='utf-8')
        os.replace(pending, path)

    def frame(self):
        sequence, width, height, revision = self.HEADER.unpack_from(self.frames)
        if not sequence or sequence % 2 or sequence == self.frame_sequence or (width, height) != (self.WIDTH, self.HEIGHT):
            return None
        pixels = self.frames[self.HEADER.size:]
        if struct.unpack_from('<i', self.frames)[0] != sequence:
            return None
        self.frame_sequence = sequence
        return width, height, revision, pixels

    def close(self):
        with self.close_lock:
            try:
                if self.process and self.process.poll() is None:
                    (self.session / 'stop').touch()
                    try:
                        self.process.wait(timeout=4)
                    except subprocess.TimeoutExpired:
                        self.process.terminate()
                        self.process.wait(timeout=4)
            finally:
                if self.frames is not None:
                    self.frames.close()
                    self.frames = None
