"""Reuse mobile UI test with the direct launcher menu and resource picker."""
from pathlib import Path
import subprocess,sys
out=Path(sys.argv[1]).resolve()
here=Path(__file__).resolve().parents[1]
base=here.parent/'beta-20261218-1106'
subprocess.run([sys.executable,base/'tests/check.py',out],check=True)
f=out/'mobile.cjs'
s=f.read_text().replace('  class Alert {',"""  let ran=false;
  const Timer={schedule(ms,repeat,callback){
    const id=setTimeout(callback,ms);return {invalidate(){clearTimeout(id);}};
  }};
  class Alert {""")
s=s.replace("if(this.title==='首次启动知径')return 0;", """if(this.title==='首次打开完整版')return 0;
      if(this.title.includes('知径直开')){if(ran)return -1;ran=true;return 5;}""")
s=s.replace('Request,Alert,DocumentPicker,Script:', 'Request,Alert,DocumentPicker,Timer,UUID:{string:require("node:crypto").randomUUID},Script:')
s=s.replace("    assert(await b.evaluate(()=>window.ZJStarted===true));", "    await b.waitForFunction(()=>window.ZJStarted===true&&document.getElementById('zjWait').style.display==='none');")
f.write_text(s)
