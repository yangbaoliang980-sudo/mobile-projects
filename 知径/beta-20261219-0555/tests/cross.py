"""Use the real bundled page, disallow downloads and manual picking."""
from pathlib import Path
import subprocess,sys
out=Path(sys.argv[1]).resolve()
here=Path(__file__).resolve().parents[1]
base=here.parent/'beta-20261219-0221'
subprocess.run([sys.executable,base/'tests/cross.py',out],check=True)
f=out/'mobile.cjs'
s=f.read_text().replace("storage.set('/pick.html',fs.readFileSync(path.join(build,'ios.html'),'utf8'));","")
s=s.replace("storage.get('/pick.html')","fs.readFileSync(path.join(build,'ios.html'),'utf8')")
s=s.replace("openFile:async()=>'/pick.html'", "openFile:async()=>{throw Error('unexpected picker');}")
s=s[:s.index("      if(this.title==='首次打开安卓风格界面')")]+s[s.index("      throw Error(this.title"):]
f.write_text(s)
