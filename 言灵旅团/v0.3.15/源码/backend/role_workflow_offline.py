"""Local, disconnected launcher for the portable role recipe editor."""
import json
import os
from pathlib import Path
import secrets
import sys
import webbrowser
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from threading import RLock
from zipfile import BadZipFile

ROOT=Path(__file__).resolve().parent
if (ROOT/"vendor").is_dir():
    sys.path.insert(0,str(ROOT/"vendor"))
from studio_merge import EditConflict, merge_edit
from studio_role_recipe import RecipeStore, actions

FILES={"/":"role-workflow-offline.html","/role-workflow.mjs":"role-workflow.mjs","/role-workflow.css":"role-workflow.css"}
TYPES={".html":"text/html; charset=utf-8",".mjs":"text/javascript; charset=utf-8",".css":"text/css; charset=utf-8"}


def serve(open_browser=True):
    store=RecipeStore(ROOT/"我的角色制作稿",merge_edit)
    routes=actions(store)
    token=secrets.token_urlsafe(25)
    lock=RLock()

    class Handler(BaseHTTPRequestHandler):
        def send(self,status,raw,kind):
            self.send_response(status)
            self.send_header("Content-Type",kind)
            self.send_header("Content-Length",str(len(raw)))
            self.send_header("Cache-Control","no-store")
            self.send_header("X-Content-Type-Options","nosniff")
            self.end_headers()
            self.wfile.write(raw)

        def result(self,status,value):
            self.send(status,json.dumps(value,ensure_ascii=False).encode("utf-8"),"application/json")

        def local(self):
            return self.headers.get("Host")==f"127.0.0.1:{self.server.server_port}"

        def do_GET(self):
            filename=FILES.get(self.path)
            if not self.local() or not filename:
                self.result(404,{"error":"没有此离线页面"})
                return
            file=ROOT/filename
            self.send(200,file.read_bytes(),TYPES[file.suffix])

        def do_POST(self):
            prefix="/api/role-workflow/"
            action=self.path.removeprefix(prefix)
            if not self.local() or self.headers.get("X-Studio-Token")!=token:
                self.result(403,{"error":"请从离线启动器打开页面"})
                return
            if not self.path.startswith(prefix) or action not in routes:
                self.result(404,{"error":"没有此离线功能"})
                return
            try:
                length=int(self.headers.get("Content-Length","0"))
                if not 0<length<=30*1024*1024:
                    raise ValueError("请求过大或为空")
                body=json.loads(self.rfile.read(length))
                with lock:
                    value=routes[action](body)
                self.result(200,value)
            except EditConflict as error:
                self.result(409,{"error":str(error),"conflicts":error.entries})
            except (OSError,ValueError,TypeError,KeyError,BadZipFile) as error:
                self.result(400,{"error":str(error)})

        def log_message(self,*args):
            pass

    with ThreadingHTTPServer(("127.0.0.1",0),Handler) as server:
        url=f"http://127.0.0.1:{server.server_port}/#{token}"
        if open_browser:
            print("角色制作工具已打开。保存后可按 Ctrl+C 退出。",flush=True)
            webbrowser.open(url)
        else:
            print(url,flush=True)
        try:
            server.serve_forever()
        except KeyboardInterrupt:
            pass


if __name__=="__main__":
    serve("--no-browser" not in sys.argv)
