"""Reuse imports while keeping each native request's Collection session exclusive."""
import atexit
import json
import queue
import subprocess
import tempfile
import threading


class NativeWorker:
    def __init__(self, python, script, env):
        self.configuration = (str(python), str(script), env.get('YL_ANKI_PACKAGES'))
        self.responses = queue.Queue()
        self.lock = threading.RLock()
        self.errors = tempfile.TemporaryFile()
        self.process = subprocess.Popen(
            [python, '-B', '-X', 'utf8', str(script), '--serve'],
            stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=self.errors,
            encoding='utf-8', env=env,
            creationflags=getattr(subprocess, 'CREATE_NO_WINDOW', 0))
        self.reader = threading.Thread(target=self._read_responses, daemon=True)
        self.reader.start()
        atexit.register(self.close)

    def _read_responses(self):
        try:
            for line in self.process.stdout:
                if line.startswith('YL_NATIVE_RESULT '):
                    self.responses.put(line[len('YL_NATIVE_RESULT '):])
        finally:
            self.responses.put(None)

    def available(self, python, script, env):
        return (self.process.poll() is None and
                self.configuration == (str(python), str(script), env.get('YL_ANKI_PACKAGES')))

    def call(self, request):
        with self.lock:
            try:
                self.process.stdin.write(json.dumps(request) + '\n')
                self.process.stdin.flush()
                response = self.responses.get(timeout=900 if request.get('op') == 'accountSync' else 45)
                if response is None:
                    self.errors.seek(0, 2)
                    self.errors.seek(max(0, self.errors.tell() - 1400))
                    raise ValueError(self.errors.read().decode('utf-8', errors='replace')[-700:]
                                     or '本地处理进程已退出，请重新核对本次操作。')
                value = json.loads(response)
            except queue.Empty as exc:
                self.close()
                raise ValueError('本地处理请求超时，请重新核对本次操作。') from exc
            except (OSError, ValueError):
                self.close()
                raise
            if 'error' in value:
                raise ValueError(value['error'])
            return value

    def close(self):
        with self.lock:
            atexit.unregister(self.close)
            if self.process.poll() is None:
                try:
                    self.process.stdin.close()
                    self.process.wait(timeout=2)
                except (OSError, subprocess.TimeoutExpired):
                    self.process.kill()
                    self.process.wait()
            self.reader.join(timeout=2)
            if not self.reader.is_alive():
                self.process.stdout.close()
            if not self.process.stdin.closed:
                self.process.stdin.close()
            self.errors.close()
