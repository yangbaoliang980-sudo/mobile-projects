"""Reuse mobile UI test with verified offline file loading."""
from pathlib import Path
import subprocess,sys
out=Path(sys.argv[1]).resolve()
here=Path(__file__).resolve().parents[1]
base=here.parent/'beta-20261218-1106'
subprocess.run([sys.executable,base/'tests/check.py',out],check=True)
f=out/'mobile.cjs'
s=f.read_text().replace('  class Alert {',"""
  const Timer={schedule(ms,repeat,callback){
    const id=setTimeout(callback,ms);return {invalidate(){clearTimeout(id);}};
  }};
  class Alert {""")
s=s.replace('async loadHTML(html){','async loadFile(url){')
s=s.replace("assert(html===storage.get('/pick.html'),'Page contents do not match');",
    "assert.equal(storage.get(new URL(url).pathname),storage.get('/pick.html'));")
s=s.replace("if(this.title==='首次启动知径')return 0;", """if(this.title==='首次打开安卓风格界面')return 0;
      if(this.title==='知径 · 测试版')return dismiss?-1:7;""")
s=s.replace('Request,Alert,DocumentPicker,Script:', 'Request,Alert,DocumentPicker,Timer,UUID:{string:require("node:crypto").randomUUID},Script:')
s=s.replace("    assert(await b.evaluate(()=>window.ZJStarted===true));", "    await b.waitForFunction(()=>window.ZJStarted===true);")
s=s.replace("await load(page,html);", "await page.goto(require('node:url').pathToFileURL(path.join(build,'ios.html')).href);")
f.write_text(s)
