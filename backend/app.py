from flask import Flask, jsonify, request, send_from_directory, send_file
from flask_cors import CORS
import atexit
import os
import socket
import subprocess
import sys
import threading
import uuid

import vst_host

app = Flask(__name__)
CORS(app)

BASE_DIR = os.path.dirname(os.path.abspath(__file__))

# Live plugin host sessions: id -> {proc, port, path, role}
_live_sessions = {}
_live_lock = threading.Lock()
LIVE_READY_TIMEOUT = 30

# Sample / plugin library folders
LIBRARY_DIRS = {
    'samples': os.path.join(BASE_DIR, 'samples'),
    'effects': os.path.join(BASE_DIR, 'plugins', 'effects'),
    'instruments': os.path.join(BASE_DIR, 'plugins', 'instruments')
}
for folder in LIBRARY_DIRS.values():
    os.makedirs(folder, exist_ok=True)


def scan_tree(path, root):
    entries = []
    try:
        items = sorted(os.scandir(path), key=lambda e: (not e.is_dir(), e.name.lower()))
    except OSError:
        return entries
    for entry in items:
        rel = os.path.relpath(entry.path, root).replace('\\', '/')
        node = {
            'name': entry.name,
            'path': rel,
            'type': 'folder' if entry.is_dir() else 'file'
        }
        if entry.is_dir():
            node['children'] = scan_tree(entry.path, root)
        else:
            try:
                node['size'] = entry.stat().st_size
            except OSError:
                node['size'] = 0
        entries.append(node)
    return entries

# Configure static file serving
app.config['STATIC_FOLDER'] = os.path.join(os.path.dirname(os.path.abspath(__file__)), '../frontend/build')
app.config['CORS_ORIGINS'] = ['http://localhost:4200']

# Song data store (in-memory for demo)
songs = {}
current_song_id = 0

@app.route('/api/health', methods=['GET'])
def health():
    return jsonify({'status': 'ok', 'message': 'Backend is running'})

@app.route('/api/library', methods=['GET'])
def get_library():
    return jsonify({
        'root': BASE_DIR,
        'folders': {
            name: scan_tree(path, BASE_DIR)
            for name, path in LIBRARY_DIRS.items()
        }
    })


@app.route('/api/library/open', methods=['POST'])
def open_library_folder():
    data = request.json or {}
    name = data.get('folder', 'samples')
    path = LIBRARY_DIRS.get(name)
    if not path:
        return jsonify({'error': 'Unknown folder', 'folders': list(LIBRARY_DIRS.keys())}), 400
    os.makedirs(path, exist_ok=True)
    try:
        if sys.platform.startswith('win'):
            os.startfile(path)
        elif sys.platform == 'darwin':
            subprocess.Popen(['open', path])
        else:
            subprocess.Popen(['xdg-open', path])
    except Exception as exc:
        return jsonify({'error': str(exc)}), 500
    return jsonify({'opened': path})


@app.route('/api/library/file/<path:rel_path>', methods=['GET'])
def get_library_file(rel_path):
    return send_from_directory(BASE_DIR, rel_path)


@app.route('/api/plugins/capabilities', methods=['GET'])
def plugin_capabilities():
    available = vst_host.host_available()
    return jsonify({
        'available': available,
        'host': vst_host.host_name(),
        'sampleRate': vst_host.SAMPLE_RATE,
        'live': available,
        'hint': None if available else 'pip install dawdreamer'
    })


def _free_port():
    sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    sock.bind(('127.0.0.1', 0))
    port = sock.getsockname()[1]
    sock.close()
    return port


def _terminate(proc):
    if proc.poll() is not None:
        return
    try:
        proc.terminate()
        proc.wait(timeout=4)
    except Exception:
        try:
            proc.kill()
        except Exception:
            pass


def _prune_live_sessions():
    with _live_lock:
        dead = [
            sid for sid, info in _live_sessions.items()
            if info['proc'].poll() is not None
        ]
        for sid in dead:
            _live_sessions.pop(sid, None)


def _hostable_plugin(rel_path):
    """Resolve a requested plugin and reject binaries we cannot host.

    Returns ``(plugin_path, None)`` on success, otherwise ``(None, response)``.
    """
    plugin_path = vst_host.resolve_plugin_path(rel_path)
    if not plugin_path or not os.path.isfile(plugin_path):
        return None, (jsonify({
            'error': 'Plugin not found',
            'hint': 'Choose a .dll or .vst3 plugin from the browser.',
        }), 404)
    arch = vst_host.plugin_arch(plugin_path)
    if arch == 'x86' and plugin_path.lower().endswith('.vst3'):
        return None, (jsonify({
            'error': '32-bit VST3 plugins are not supported',
            'hint': 'Add the 64-bit VST3 build, or use a 32-bit VST2 .dll.',
            'arch': arch,
        }), 422)
    return plugin_path, None


def _host_ready(plugin_path):
    """32-bit plugins do not need dawdreamer; everything else does."""
    return vst_host.host_available() or vst_host.plugin_arch(plugin_path) == 'x86'


def _launch_live_host(plugin_path, role):
    port = _free_port()
    flags = 0x08000000 if sys.platform.startswith('win') else 0  # CREATE_NO_WINDOW
    proc = subprocess.Popen(
        [
            vst_host.vst_python(),
            os.path.join(BASE_DIR, 'vst_live.py'),
            '--plugin', plugin_path,
            '--role', role,
            '--port', str(port),
        ],
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
        text=True,
        cwd=BASE_DIR,
        bufsize=1,
        creationflags=flags,
    )
    state = {'ready': False, 'error': None, 'log': []}
    ready = threading.Event()

    def reader():
        try:
            for raw in proc.stdout:
                line = raw.rstrip('\r\n')
                if not line:
                    continue
                state['log'].append(line)
                del state['log'][:-20]
                if line == 'READY':
                    state['ready'] = True
                    ready.set()
                elif line.startswith('ERROR'):
                    state['error'] = line
                    ready.set()
        finally:
            ready.set()

    threading.Thread(target=reader, daemon=True).start()
    ready.wait(timeout=LIVE_READY_TIMEOUT)

    if not state['ready']:
        _terminate(proc)
        message = state['error'] or 'Timed out loading the plugin'
        if state['log']:
            message += ' (' + ' | '.join(state['log'][-4:]) + ')'
        raise RuntimeError(message)
    return proc, port


@app.route('/api/plugins/live', methods=['POST'])
def start_live_session():
    _prune_live_sessions()
    data = request.json or {}
    rel_path = data.get('path') or data.get('pluginPath')
    plugin_path, error = _hostable_plugin(rel_path)
    if error:
        return error
    if not _host_ready(plugin_path):
        return jsonify({
            'error': 'No VST host installed on the server',
            'hint': 'Run the backend with the 3.13 venv (pip install dawdreamer)'
        }), 503

    role = 'effect' if data.get('role') == 'effect' else 'instrument'
    try:
        proc, port = _launch_live_host(plugin_path, role)
    except Exception as exc:
        return jsonify({'error': 'Could not open plugin: ' + str(exc)}), 500

    session_id = uuid.uuid4().hex
    with _live_lock:
        _live_sessions[session_id] = {
            'proc': proc,
            'port': port,
            'path': plugin_path,
            'role': role,
        }
    return jsonify({
        'id': session_id,
        'ws': 'ws://127.0.0.1:%d' % port,
        'role': role,
        'name': os.path.splitext(os.path.basename(plugin_path))[0],
    })


@app.route('/api/plugins/live/<session_id>', methods=['DELETE'])
def stop_live_session(session_id):
    with _live_lock:
        session = _live_sessions.pop(session_id, None)
    if not session:
        return jsonify({'error': 'Session not found'}), 404
    _terminate(session['proc'])
    return jsonify({'result': 'stopped'})


@app.route('/api/plugins/live', methods=['GET'])
def list_live_sessions():
    with _live_lock:
        sessions = [
            {'id': sid, 'role': info['role'], 'port': info['port']}
            for sid, info in _live_sessions.items()
        ]
    return jsonify({'sessions': sessions})


@atexit.register
def _stop_all_live_sessions():
    with _live_lock:
        sessions = list(_live_sessions.values())
        _live_sessions.clear()
    for session in sessions:
        _terminate(session['proc'])


@app.route('/api/plugins/render', methods=['POST'])
def render_plugin():
    data = request.json or {}
    rel_path = data.get('path') or data.get('pluginPath')
    plugin_path, error = _hostable_plugin(rel_path)
    if error:
        return error
    if not _host_ready(plugin_path):
        return jsonify({
            'error': 'No VST host installed on the server',
            'hint': 'pip install dawdreamer'
        }), 503
    try:
        note = int(data.get('note', 60))
        duration = max(0.05, min(8.0, float(data.get('duration', 1.0))))
        velocity = max(1, min(127, int(data.get('velocity', 100))))
        wav_path = vst_host.render_plugin_note(
            plugin_path, note, duration, velocity
        )
    except vst_host.HostUnavailable as exc:
        hint = 'pip install dawdreamer'
        if '32-bit' in str(exc):
            hint = ('Check the network connection: the 32-bit Python runtime '
                    'could not be downloaded')
        return jsonify({'error': str(exc), 'hint': hint}), 503
    except Exception as exc:
        message = str(exc)
        if 'Unable to load' in message or 'does not accept MIDI' in message:
            return jsonify({
                'error': 'Plugin cannot be rendered on this host: ' + message,
                'hint': 'Choose an instrument plugin that accepts MIDI notes'
            }), 503
        return jsonify({'error': 'Render failed: ' + message}), 500
    return send_file(wav_path, mimetype='audio/wav', as_attachment=False)


@app.route('/api/songs', methods=['GET'])
def get_songs():
    return jsonify({'songs': list(songs.values())})


@app.route('/api/songs', methods=['POST'])
def create_song():
    global current_song_id
    data = request.json or {}
    song_id = str(current_song_id)
    current_song_id += 1
    song = {
        'id': song_id,
        'name': data.get('name', 'Untitled'),
        'patterns': data.get('patterns', []),
        'bpm': data.get('bpm', 120),
        'status': 'stopped'
    }
    songs[song_id] = song
    return jsonify(song), 201

@app.route('/api/songs/<song_id>', methods=['GET'])
def get_song(song_id):
    song = songs.get(song_id)
    if song:
        return jsonify(song)
    return jsonify({'error': 'Song not found'}), 404

@app.route('/api/songs/<song_id>', methods=['PUT'])
def update_song(song_id):
    song = songs.get(song_id)
    if not song:
        return jsonify({'error': 'Song not found'}), 404
    data = request.json or {}
    song['name'] = data.get('name', song['name'])
    song['bpm'] = data.get('bpm', song['bpm'])
    song['patterns'] = data.get('patterns', song['patterns'])
    return jsonify(song)

@app.route('/api/songs/<song_id>', methods=['DELETE'])
def delete_song(song_id):
    if song_id in songs:
        del songs[song_id]
        return jsonify({'result': 'deleted'})
    return jsonify({'error': 'Song not found'}), 404

# Serve Angular app
@app.route('/', defaults={'path': ''})
@app.route('/<path:path>')
def serve_angular(path):
    if path.startswith('api/'):
        return jsonify({'error': 'Not found'}), 404
    return send_from_directory(app.config['STATIC_FOLDER'], 'index.html')

def _dawdreamer_available(python_exe=None):
    """Whether the current (or given) interpreter can import dawdreamer."""
    if python_exe is None:
        try:
            import dawdreamer  # noqa: F401
            return True
        except Exception:
            return False
    try:
        probe = subprocess.run(
            [python_exe, '-c', 'import dawdreamer'],
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            timeout=45,
        )
        return probe.returncode == 0
    except Exception:
        return False


def _ensure_vst_interpreter():
    """Re-launch under the 3.13 venv when started with a plain Python.

    dawdreamer only ships CPython 3.13 wheels, so a backend started with the
    system Python (3.14 here) cannot host native VSTs. Swap to ``venv313`` so
    plugin hosting works no matter how the server was launched.
    """
    if _dawdreamer_available():
        return
    if sys.platform.startswith('win'):
        candidate = os.path.join(BASE_DIR, 'venv313', 'Scripts', 'python.exe')
    else:
        candidate = os.path.join(BASE_DIR, 'venv313', 'bin', 'python')
    if not os.path.isfile(candidate):
        return
    same = os.path.normcase(os.path.abspath(candidate)) == os.path.normcase(
        os.path.abspath(sys.executable)
    )
    if same or not _dawdreamer_available(candidate):
        return
    print(f'Re-launching backend with VST-capable interpreter: {candidate}',
          flush=True)
    script = os.path.abspath(sys.argv[0])
    sys.stdout.flush()
    sys.stderr.flush()
    os.execv(candidate, [candidate, script, *sys.argv[1:]])


if __name__ == '__main__':
    _ensure_vst_interpreter()
    app.run(host='0.0.0.0', port=5000, debug=True)