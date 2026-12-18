async function presentApp(html) {
  let web=new WebView();
  stage='打开离线页面';
  try {
    await web.loadHTML(html);
    if(!await web.evaluateJavaScript('!!(window.ZJScriptable && window.ZhijingMobileShell)')) {
      throw Error('页面未正确载入。');
    }
  } catch (primary) {
    // Some WebKit versions fail on long in-memory documents. Try the same bundled data as a local file.
    stage='从本地文件打开页面';
    const file=fm.joinPath(fm.temporaryDirectory(),'zhijing-__BUILD__.html');
    fm.writeString(file,html);
    web=new WebView();
    await web.loadFile('file://'+file.split('/').map(encodeURIComponent).join('/'));
  }
  html=null;
  const quote=text=>JSON.stringify(text).replace(/\u2028/g,'\\u2028').replace(/\u2029/g,'\\u2029');
  let closed=false;
  let inflight='';
  async function consume(line) {
    if (!line) return;
    const part=JSON.parse(line);
    inflight+=part.text;
    if (!part.last) return;
    const req=JSON.parse(inflight);
    inflight='';
    if (!Number.isSafeInteger(req.id)) throw Error('页面请求损坏。');
    let reply;
    try {reply={ok:true,value:await dispatch(req)};}
    catch(e){reply={ok:false,error:e.message||'本机操作失败。'};}
    const body=JSON.stringify(reply);
    for(let at=0;at<body.length && !closed;) {
      let end=Math.min(body.length,at+96000);
      if(end<body.length && /[\ud800-\udbff]/.test(body[end-1]))end--;
      await web.evaluateJavaScript('window.ZhijingMobileShell.chunk('+req.id+','+
        quote(body.slice(at,end))+','+(end===body.length)+');true');
      at=end;
    }
  }
  stage='连接本地笔记库';
  for(let i=0;i<32;i++) {
    const result=JSON.parse(await web.evaluateJavaScript(
      'JSON.stringify({ready:!!window.ZJStarted,err:window.ZJError||"",line:window.ZJScriptable?window.ZJScriptable.poll():""})'));
    if(result.err && !result.ready)throw Error(result.err);
    if (result.line) await consume(result.line);
    else if(result.ready) break;
    else if(i>=31)throw Error('未收到首页响应，请更新 Scriptable 或使用备用启动包。');
  }
  web.shouldAllowRequest=req=>{
    const url=String(req.url||'');
    return url==='about:blank'||url.startsWith('blob:')||url.startsWith('data:image/')||url.startsWith('about:blank#');
  };
  stage='显示首页';
  const presented=web.present(false).then(()=>{closed=true;return '';});
  try {
    while(!closed) {
      const line=await Promise.race([presented,web.evaluateJavaScript('window.ZJScriptable.next(completion)',true)]);
      if(!closed) await consume(line);
    }
  }catch(error){
    if(!closed)throw error;
  }
  await presented;
}

async function notice(title,text) {
  const alert=new Alert();
  alert.title=title;
  alert.message=text;
  alert.addAction('好');
  await alert.presentAlert();
}
let stage='准备本机文件';
async function launch() {
  try{
    if(!fm.fileExists(home))fm.createDirectory(home,true);
    stage='读取离线资源';
    const page=await readPage();
    if (page) await presentApp(page);
  }catch(error){
    const alert=new Alert();
    alert.title='知径未能启动';
    alert.message=stage+' · '+String(error.message||error).slice(0,200)+'\n版本 __BUILD__。请保留 Scriptable 和笔记，不要卸载。';
    alert.addAction('只读查看本机笔记');
    alert.addCancelAction('关闭');
    if(await alert.presentAlert()===0) {
      try{
        const stored=JSON.parse(read('notes.json')||'{}');
        const docs=(stored.library&&stored.library.documents)||[];
        if(docs.length)await QuickLook.present(docs.map(d=>'【'+d.name+'】\n'+d.content).join('\n\n'));
        else await notice('本机笔记库','没有读取到笔记。请保留原文件。');
      }catch(e){await notice('只读查看失败','原文件已保留，请勿卸载 Scriptable。');}
    }
  }
}
await launch();
Script.complete();
