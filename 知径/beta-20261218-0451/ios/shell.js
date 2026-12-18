// Variables used by Scriptable.
// These must be at the very top of the file. Do not edit.
// icon-color: deep-blue; icon-glyph: book-open;
// 知径测试版 __BUILD__ · 本地文件和局域网互传
const fm=FileManager.local();
const home=fm.joinPath(fm.libraryDirectory(),'Zhijing-Mobile-v1');
if (!fm.fileExists(home)) fm.createDirectory(home,true);

function read(name) {
  const path=fm.joinPath(home,name);
  if (fm.fileExists(path)) return fm.readString(path);
  if (fm.fileExists(path+'.prev')) return fm.readString(path+'.prev');
  return null;
}
function write(name,text) {
  const path=fm.joinPath(home,name);
  fm.writeString(path+'.tmp',text);
  if (!fm.fileExists(path+'.tmp') || fm.readString(path+'.tmp')!==text) throw Error('无法写入本机，请检查剩余空间。');
  if (fm.fileExists(path)) {
    if (fm.fileExists(path+'.prev')) fm.remove(path+'.prev');
    fm.move(path,path+'.prev');
  }
  fm.move(path+'.tmp',path);
}

function localIPv4(host) {
  if (typeof host!=='string' || !/^\d{1,3}(\.\d{1,3}){3}$/.test(host)) return false;
  const parts=host.split('.').map(Number);
  const [a,b]=parts;
  return parts.join('.')===host && parts.every(v=>v<=255)
    && (a===10 || a===192 && b===168 || a===172 && b>=16 && b<=31);
}
async function exchange({host,port,packet,id},method) {
  const phone=method==='peer.post', join=method==='sync.join';
  if (!localIPv4(host) || !Number.isInteger(port) || port<(phone?1024:1) || port>65535)
    throw Error('配对地址无效，仅限同一局域网。');
  const endpoint=phone?'/zhijing/peer/v1':join?'/v1/iphone-join':'/v1/phone';
  if (!phone && !join && !String(JSON.parse(read('desktop.json')||'{}').code||'').startsWith('ZJ1@'+host+':'+port+'/'))
    throw Error('请重新保存电脑配对码。');
  const req=new Request('http://'+host+':'+port+endpoint);
  req.method='POST';
  req.headers={'Content-Type':'application/json','Cache-Control':'no-store','X-Zhijing-Client':'Scriptable'};
  req.timeoutInterval=phone?58:32;
  req.onRedirect=()=>null;
  req.body=JSON.stringify(join?{id,packet}:packet);
  let res;
  try { res=await req.loadString(); }
  catch (_) { throw Error('连接失败，请允许 Scriptable 使用本地网络，确认同一 Wi-Fi 及配对码有效。'); }
  if (req.response.statusCode!==200 || res.length>(phone?2:21)*1024*1024)
    throw Error('同步连接被拒绝，请检查配对码和接收端。');
  return JSON.parse(res);
}

async function pick({folder,kind}) {
  const files=[], assets={}, archives=[], errors=[];
  const list=[];
  function collect(path,prefix,depth) {
    if (depth>20 || list.length>1000) throw Error('文件夹过大，请分批选择。');
    if (fm.isDirectory(path)) {
      for(const child of fm.listContents(path)) {
        if (child.startsWith('.') || child==='__MACOSX') continue;
        collect(fm.joinPath(path,child),prefix+child+'/',depth+1);
      }
    } else list.push({path,name:prefix.slice(0,-1)});
  }
  let paths;
  try { paths=folder?[await DocumentPicker.openFolder()]:await DocumentPicker.open(['public.item']); }
  catch (_) {return {cancelled:true};}
  for(const path of paths||[]) if(path) collect(path,fm.fileName(path,true)+'/',0);
  if (!list.length) return {cancelled:true};
  const images={png:'image/png',jpg:'image/jpeg',jpeg:'image/jpeg',gif:'image/gif',webp:'image/webp'};
  let total=0;
  for(const {path,name} of list) {
    const ext=name.toLowerCase().split('.').pop();
    try {
      if (kind!=='archive' && kind!=='restore' && !/^(md|markdown|txt|png|jpg|jpeg|gif|webp)$/.test(ext)) {
        errors.push({name,code:'unsupported',reason:'不支持此文件格式'}); continue;
      }
      await fm.downloadFileFromiCloud(path);
      // Scriptable reports kilobytes. Use the data length below for exact byte counts.
      const size=Math.ceil((fm.fileSize(path)||0)*1024);
      const limit=kind==='restore'?160:kind==='archive'?16:images[ext]?5:10;
      if (size>limit*1024*1024 || (total+=size)>160*1024*1024) throw Error('文件过大，请拆分后导入。');
      if (kind==='restore') files.push({name,size,content:fm.readString(path)});
      else {
        const data=fm.read(path).toBase64String();
        const bytes=data.length*3/4-(data.endsWith('==')?2:data.endsWith('=')?1:0);
        if(bytes>limit*1024*1024) throw Error('文件过大，请拆分后导入。');
        if (kind==='archive') archives.push({name,data,size:bytes});
        else if (images[ext]) assets[name]={mime:images[ext],data};
        else files.push({name,size:bytes,data});
      }
    } catch(e) {errors.push({name,reason:e.message || '读取失败，请在「文件」里先下载到本机。'});}
  }
  return {files,assets,archives,errors};
}
function component(part) {
  if (!part || part==='.' || part==='..' || /[\/\\:\0]/.test(part)) throw Error('无效的导出路径。');
  return part;
}
async function exportFiles({name,files,data,content}) {
  component(name);
  if (!files) {
    const paths=typeof data==='string' ? await DocumentPicker.exportData(Data.fromBase64String(data),name)
      : await DocumentPicker.exportString(content,name);
    return {cancelled:!paths?.length};
  }
  const parent=await DocumentPicker.openFolder();
  if (!parent) return {cancelled:true};
  const output=fm.joinPath(parent,name);
  if(fm.fileExists(output)) throw Error('已有同名目录，请更换导出位置。');
  fm.createDirectory(output,true);
  for (const file of files) {
    const parts=file.path.split('/').map(component);
    const filename=parts.pop();
    let dir=output;
    for (const part of parts) dir=fm.joinPath(dir,part);
    if (!fm.fileExists(dir)) fm.createDirectory(dir,true);
    const dest=fm.joinPath(dir,filename);
    if (fm.fileExists(dest)) throw Error('导出目录中有同名文件。');
    if(typeof file.data==='string') fm.write(dest,Data.fromBase64String(file.data));
    else fm.writeString(dest,file.content);
  }
  return {cancelled:false};
}

// A second Scriptable window must not silently overwrite another session's saved notes.
let lastRead;
async function dispatch({method,params:p}) {
  switch(method) {
    case 'library.read':
      lastRead=read('notes.json');
      return lastRead;
    case 'library.write':
      if (read('notes.json')!==lastRead) throw Error('另一窗口已经更改笔记，请关闭并重新打开知径。');
      write('notes.json',p.content);
      lastRead=p.content;
      return true;
    case 'peer.load': return JSON.parse(read('peers.json')||'{}');
    case 'peer.save': write('peers.json',JSON.stringify(p.value));return true;
    case 'files.pick': return pick(p);
    case 'files.export': case 'files.exportFolder': return exportFiles(p);
    case 'notes.paste': return Pasteboard.pasteString()||'';
    case 'notes.copy': Pasteboard.copyString(p.text);return true;
    case 'sync.load': return JSON.parse(read('desktop.json')||'{}');
    case 'sync.configure': write('desktop.json',JSON.stringify({code:p.code}));return true;
    case 'sync.progress': {
      const saved=JSON.parse(read('desktop.json')||'{}');
      saved.progress=p;
      write('desktop.json',JSON.stringify(saved));return true;
    }
    case 'sync.exchange': case 'peer.post': case 'sync.join': return exchange(p,method);
    default: throw Error('不支持的操作。');
  }
}

async function runPage(html) {
  const view=new WebView();
  await view.loadHTML(html,'https://zhijing.invalid/');
  view.shouldAllowRequest=req=>req.url.startsWith('https://zhijing.invalid/') || req.url.startsWith('about:blank') || req.url.startsWith('blob:') || req.url.startsWith('data:image/');
  let closed=false;
  const presented=view.present(true).then(()=>{closed=true;});
  const quote=s=>JSON.stringify(s).replace(/\u2028/g,'\\u2028').replace(/\u2029/g,'\\u2029');
  try {
    while(!closed) {
      let part, text='';
      do {
        part=await view.evaluateJavaScript('window.ZJScriptable.next(completion)',true);
        if (part) text+=part.text;
      } while (!closed && part && !part.last);
      if(closed || !text) continue;
      const request=JSON.parse(text);
      if (!Number.isSafeInteger(request.id)) continue;
      let reply;
      try {reply={ok:true,value:await dispatch(request)};}
      catch (e) {reply={ok:false,error:e.message || '本机操作失败。'};}
      const body=JSON.stringify(reply);
      for(let at=0;at<body.length && !closed;) {
        let end=Math.min(body.length,at+160000);
        if(end<body.length && /[\ud800-\udbff]/.test(body[end-1])) end--;
        await view.evaluateJavaScript('window.ZhijingMobileShell.chunk('+request.id+','+
          quote(body.slice(at,end))+','+(end===body.length)+');true');
        at=end;
      }
    }
  } catch(e) {if(!closed) throw e;}
  await presented;
}
await runPage(__PAGE__);
Script.complete();
