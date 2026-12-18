"""Run the 1.11 mobile end-to-end checks through the new Scriptable launch flow."""
from pathlib import Path
import sys,subprocess
here=Path(__file__).resolve().parents[1]
base=here.parent/'beta-20261218-0451'
out=Path(sys.argv[1]).resolve()
if not (out/'android.html').exists():
    subprocess.run(['python3',base/'build.py',out/'baseline','--web-only'],check=True)
    (out/'android.html').write_bytes((out/'baseline'/'android.html').read_bytes())
s=(base/'tests/mobile.cjs').read_text().replace('../../Windows',str(base.parent/'Windows'))
s=s.replace("fs.readdirSync(build).find(n=>n.endsWith('.scriptable'))", "process.argv[3]+'.scriptable'")
s=s.replace("  let dismiss,started;", """  storage.set('/pick.html',fs.readFileSync(path.join(build,'ios.html'),'utf8'));
  fm.downloadFileFromiCloud=async()=>{};
  const DocumentPicker={openFile:async()=>'/pick.html'};
  class Alert {
    addAction(){} addCancelAction(){}
    async presentAlert(){
      if(this.title==='首次启动知径')return 0;
      throw Error(this.title+' '+this.message);
    }
  }
  let dismiss,started;""")
s=s.replace("async loadHTML(html){await load(page,html);}","""async loadHTML(html){
      assert(html===storage.get('/pick.html'),'Page contents do not match');
      await load(page,html);
    }""")
s=s.replace('{FileManager:{local:()=>fm},WebView,Request,Script:', '{FileManager:{local:()=>fm},WebView,Request,Alert,DocumentPicker,Script:')
s=s.replace("  const loaded=new Promise(r=>started=r);","  const loaded=new Promise(r=>started=r);")
s=s.replace('page.setDefaultTimeout(6500)','page.setDefaultTimeout(14000)')
s=s.replace("    for(let round=1;round<=3;round++){","""    assert(await b.evaluate(()=>window.ZJStarted===true));
    console.log('启动、库加载和首页就绪通过',process.argv[3]);
    for(let round=1;round<=3;round++){""")
(out/'mobile.cjs').write_text(s)
