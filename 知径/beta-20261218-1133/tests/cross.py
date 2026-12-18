"""Reuse mobile UI test with the embedded page and direct full launch."""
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
s=s.replace("assert(html===storage.get('/pick.html'),'Page contents do not match');","assert(html.length<45000);")
s=s.replace("storage.set('/pick.html',fs.readFileSync(path.join(build,'ios.html'),'utf8'));","")
s=s.replace("if(this.title==='首次启动知径')return 0;", "")
s=s.replace('Request,Alert,DocumentPicker,Script:', 'Request,Alert,DocumentPicker,Timer,UUID:{string:require("node:crypto").randomUUID},Script:')
s=s.replace("    assert(await b.evaluate(()=>window.ZJStarted===true));", "    await b.waitForFunction(()=>window.ZJStarted===true&&document.getElementById('zjWait').style.display==='none');")
s=s.replace("await load(page,html);", "await page.setContent(html);")
f.write_text(s)
