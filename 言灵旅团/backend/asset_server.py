"""Explicit public assets shared by the camp and the battle worker."""
from pathlib import Path
import mimetypes
ROOT=Path(__file__).resolve().parent/'assets'
def asset_route(handler,path):
    if not path.startswith('/assets/'):return False
    target=(ROOT/path[len('/assets/'):]).resolve()
    if not target.is_relative_to(ROOT) or target.suffix not in {'.png','.svg','.css','.mjs','.woff2','.wav','.json'} or not target.is_file():
        handler.send(404,{'error':'资源不存在'});return True
    from content_runtime import runtime
    import os
    pack = runtime()
    if pack:
        identifier=pack["resource_overrides"].get("legacy/" + target.relative_to(ROOT).as_posix())
        if identifier:
            blob=Path(os.environ["YL_CONTENT_PACK"]).parent/"blobs"/pack["assets"][identifier]["file"]
            handler.send(200,blob.read_bytes(),"audio/wav" if blob.suffix==".wav" else "image/png")
            return True
    mime={'.mjs':'text/javascript; charset=utf-8','.svg':'image/svg+xml','.css':'text/css; charset=utf-8'}.get(target.suffix,mimetypes.guess_type(str(target))[0])
    handler.send(200,target.read_bytes(),mime);return True
