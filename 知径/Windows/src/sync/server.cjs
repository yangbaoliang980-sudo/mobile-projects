'use strict';
const http = require('node:http');
const fs = require('node:fs');
const path = require('node:path');
const os = require('node:os');
const crypto = require('node:crypto');
const { spawn } = require('node:child_process');
const Protocol = require('./protocol.js');
const Files = require('./files-server.cjs');
const Direction = require('./direction.cjs');
const IphoneRelease = require('./iphone-release.cjs');
const IphonePairing = require('./iphone-pairing.cjs');
const UsbDirect = require('./usb-direct.cjs');
const { SENT, DELIVERED, ORGANIZED } = Protocol.STATUS;

function save(file, value) {
  const temporary = file + '.' + crypto.randomUUID() + '.tmp';
  try {
    fs.writeFileSync(temporary, JSON.stringify(value), { mode: 0o600, flag: 'wx', flush: true });
    fs.renameSync(temporary, file);
  } finally {
    if (fs.existsSync(temporary)) fs.unlinkSync(temporary);
  }
}

function read(file, fallback) {
  if (!fs.existsSync(file)) return fallback;
  return JSON.parse(fs.readFileSync(file, 'utf8'));
}

function acceptIds(list, maximum = 256) {
  if (!Array.isArray(list) || list.length > maximum || !list.every(Protocol.isId)) throw Error('随记编号无效。');
  return [...new Set(list)];
}

function phoneExchange(payload, db, outbox, direction, pairKey) {
  if (!Protocol.isId(payload.device)) throw Error('手机标识无效。');
  const ids = acceptIds(payload.ids);
  if (!Array.isArray(payload.entries) || payload.entries.length > 24 || !payload.entries.every(entry => Protocol.isEntry(entry) && ids.includes(entry.id))) throw Error('随记批次无效。');
  let changed = false;
  const prefix = 'p_' + payload.device + '_';
  for (const entry of payload.entries) {
    if (!Protocol.canSend(direction,'phone')) break;
    const key = prefix + entry.id;
    if (!Protocol.isId(key)) throw Error('随记编号过长。');
    if (Object.hasOwn(db, key)) continue;
    const note={...entry,id:key};
    db[key] = { status: SENT, entry:note, owner:payload.device, peer:Protocol.seal('jot-peer',note,pairKey), peerReceived:[] };
    changed = true;
  }
  const statuses = ids.flatMap(id => Object.hasOwn(db, prefix + id) ? [[id, db[prefix + id].status]] : []);
  const reply = { statuses };
  if(payload.peerReceived!==undefined){
    for(const id of acceptIds(payload.peerReceived)){
      const row=db[id];
      if(!row?.peer||row.owner===payload.device||row.peerReceived.includes(payload.device)||row.peerReceived.length>=32)continue;
      db[id]={...row,peerReceived:[...row.peerReceived,payload.device]};
      changed=true;
    }
  }
  let outboxChanged = false;
  if (payload.pull === true || payload.received !== undefined) {
    const received = acceptIds(payload.received || []);
    for (const id of received) {
      const row = outbox[id];
      if (!row || row.devices.includes(payload.device)) continue;
      outbox[id] = { ...row, devices: [...row.devices, payload.device] };
      outboxChanged = true;
    }
    if (payload.pull === true && Protocol.canReceive(direction,'phone')) {
      let size = 0;
      reply.desktopArrivals = [];
      const existing=payload.repairPull===true ? new Set(acceptIds(payload.existing||[],20000)) : null;
      for (const row of Object.values(outbox)) {
        if (existing ? existing.has(row.entry.id) : row.devices.includes(payload.device)) continue;
        const bytes = Buffer.byteLength(JSON.stringify(row.entry));
        if (reply.desktopArrivals.length >= 24 || (size + bytes > 2 * 1024 * 1024 && reply.desktopArrivals.length)) break;
        reply.desktopArrivals.push(row.entry);
        size += bytes;
      }
    }
  }
  if(payload.peerReceived!==undefined&&payload.pull===true&&direction===Protocol.DIRECTION.BOTH&&!reply.desktopArrivals?.length){
    reply.peerArrivals=[];
    let size=0;
    const existing=payload.repairPull===true?new Set(acceptIds(payload.existing||[],20000)):null;
    for(const row of Object.values(db)){
      if(!row.peer||row.owner===payload.device||!existing&&row.peerReceived.includes(payload.device))continue;
      const entry=Protocol.open(row.peer,'jot-peer',pairKey);
      if(existing?.has(entry.id))continue;
      const bytes=Buffer.byteLength(JSON.stringify(entry));
      if(reply.peerArrivals.length>=24||size+bytes>2*1024*1024&&reply.peerArrivals.length)break;
      reply.peerArrivals.push(entry);
      size+=bytes;
    }
  }
  return { changed, outboxChanged, reply };
}

function desktopExchange(payload, db, outbox, direction) {
  const delivered = acceptIds(payload.delivered);
  const organized = acceptIds(payload.organized);
  let changed = false;
  for (const id of delivered) {
    if (db[id]?.status !== SENT) continue;
    const {entry,...row}=db[id];
    db[id] = { ...row,status: DELIVERED };
    changed = true;
  }
  const marked = [];
  for (const id of organized) {
    if (!Object.hasOwn(db, id) || db[id].status === SENT) continue;
    marked.push(id);
    if (db[id].status === ORGANIZED) continue;
    db[id] = { ...db[id],status: ORGANIZED };
    changed = true;
  }
  let bytes = 0, waiting = 0;
  const arrivals = [];
  for (const item of Object.values(db)) {
    if (item.status !== SENT) continue;
    waiting++;
    if (!Protocol.canReceive(direction,'desktop') || payload.receive === false || arrivals.length >= 24) continue;
    const size = Buffer.byteLength(JSON.stringify(item.entry));
    if (bytes + size > 2 * 1024 * 1024 && arrivals.length) continue;
    bytes += size;
    arrivals.push(item.entry);
  }
  const reply = { arrivals, marked, waiting };
  let outboxChanged = false;
  if (payload.outbox !== undefined) {
    const ids = acceptIds(payload.outboxIds);
    if (!Array.isArray(payload.outbox) || payload.outbox.length > 24 ||
        !payload.outbox.every(entry => Protocol.isEntry(entry) && ids.includes(entry.id) && Protocol.isId('d_' + entry.id))) throw Error('电脑版随记批次无效。');
    for (const entry of payload.outbox) {
      if (!Protocol.canSend(direction,'desktop')) break;
      const id = 'd_' + entry.id;
      if (Object.hasOwn(outbox, id)) continue;
      outbox[id] = { entry: { ...entry, id }, devices: [] };
      outboxChanged = true;
    }
    reply.desktopStatuses = ids.flatMap(id => Object.hasOwn(outbox, 'd_' + id)
      ? [[id, outbox['d_' + id].devices.length ? DELIVERED : SENT]] : []);
  }
  return { changed, outboxChanged, reply };
}

function json(res, code, data) {
  res.writeHead(code, { 'Content-Type': 'application/json; charset=utf-8', 'Cache-Control': 'no-store' });
  res.end(JSON.stringify(data));
}

async function body(request,limit=Protocol.MAX_PACKET+512) {
  if (Number(request.headers['content-length']) > limit) throw Error('同步批次过大。');
  const parts = [];
  let length = 0;
  for await (const chunk of request) {
    length += chunk.length;
    if (length > limit) throw Error('同步批次过大。');
    parts.push(chunk);
  }
  return JSON.parse(Buffer.concat(parts).toString('utf8'));
}

function start({ directory, port = Protocol.PORT, host = '0.0.0.0', appFile = path.resolve(__dirname,'..','..','知径-电脑离线版-恢复版.html'),
  iphoneRelease = path.resolve(__dirname,'..','iphone-release') } = {}) {
  const folder = directory || path.join(process.env.LOCALAPPDATA || os.homedir(), 'ZhijingLanSync');
  fs.mkdirSync(folder, { recursive: true });
  const credentialsPath = path.join(folder, 'pair.json');
  const dbPath = path.join(folder, 'inbox-v1.json');
  const outboxPath = path.join(folder, 'outbox-v1.json');
  let credentials = read(credentialsPath, null);
  if (!credentials) {
    credentials = { id: Protocol.randomId(), secret: crypto.randomBytes(32).toString('base64url') };
    fs.writeFileSync(credentialsPath, JSON.stringify(credentials), { mode: 0o600, flag: 'wx', flush: true });
  }
  if (!/^[A-Za-z0-9_-]{22}$/.test(credentials.id) || !/^[A-Za-z0-9_-]{43}$/.test(credentials.secret)) throw Error('本地配对配置格式无效。');
  const key = Protocol.decode(credentials.secret, 43);
  const invitations=IphonePairing.create((host,port)=>Protocol.pairCode(host,port,credentials.id,key));
  const iphoneTrace=[];
  function iphoneEvent(stage){
    const at=new Date().toISOString();
    if(iphoneTrace.some(event=>event.stage===stage&&Date.now()-Date.parse(event.at)<15000))return;
    iphoneTrace.unshift({stage,at});
    if(iphoneTrace.length>20)iphoneTrace.pop();
  }
  let db = Object.assign(Object.create(null), read(dbPath, {}));
  let outbox = Object.assign(Object.create(null), read(outboxPath, {}));
  const syncFiles=Files.create(path.join(folder,'library-v1'),save);
  const directionFile=path.join(folder,'direction-v1.json');
  const mode=Direction.create(()=>read(directionFile,null),value=>save(directionFile,value));
  const fullFolder=path.join(folder,'library-full-copy-v1');
  let fullCache;

  function fullLibrary(request,role){
    const {device,full:id,op}=request;
    if(!Protocol.isId(device)||!Protocol.isId(id))throw Error('整库补传编号无效。');
    const access=mode.fullAccess(role,device,id);
    if(!access)throw Error('整库补传已切换方向或由另一台设备发起。');
    const {job,send}=access;
    if(fullCache?.id!==id)fullCache={id,files:Files.create(path.join(fullFolder,id),save)};
    const use=(fields)=>fullCache.files({...fields,device},role,mode.current());
    const manifest=job.items&&new Map(job.items.map(item=>[item.key,item.rev]));
    if(op==='offer'||op==='write'){
      if(!send||manifest)throw Error('这次整库补传的发送目录已锁定。');
      return use(request);
    }
    if(op==='publish'){
      if(!send||!Array.isArray(request.items)||request.items.length>Protocol.FILE.MAX_CATALOG)throw Error('整库补传目录无效。');
      const {files}=use({op:'catalog'});
      const actual=new Map(files.filter(item=>item.own).map(item=>[item.key,item.rev]));
      const listed=new Set();
      for(const item of request.items){
        if(!item||typeof item.rev!=='string'||actual.get(item.key)!==item.rev||listed.has(item.key))throw Error('整库补传仍有文件未发完。');
        listed.add(item.key);
      }
      mode.publishFull(job,request.items);
      return {count:job.items?.length??listed.size};
    }
    if(op==='catalog'){
      if(!send&&!manifest)throw Error('仍在等发送端整理全部笔记。');
      const {files}=use({op:'catalog'});
      return {files:manifest?files.filter(item=>manifest.get(item.key)===item.rev):files};
    }
    if(op==='report'){
      const receiver=send?job.received[0]:device;
      if(!manifest||!receiver||!job.received.includes(receiver))throw Error('等待接收设备写入后才能查看笔记比对。');
      const receiverRole=send?(role==='phone'?'desktop':'phone'):role;
      const {files}=fullCache.files({op:'catalog',device:receiver,withComparison:true},receiverRole,mode.current());
      const rows=files.filter(item=>manifest.get(item.key)===item.rev).flatMap(item=>item.comparison?[item.comparison]:[]);
      const exact=rows.filter(row=>row.kind==='exact').length;
      const differences=rows.filter(row=>row.kind==='different');
      const sameContent=rows.length-exact-differences.length;
      return {exact,different:differences.length,sameContent,
        rows:[...differences,...rows.filter(row=>row.kind!=='different')].slice(0,150)};
    }
    if(send||!manifest)throw Error('整库补传当前不能接收。');
    if(op==='pull'&&manifest.get(request.key)===request.rev)return use(request);
    if(op==='ack'&&Array.isArray(request.items)&&request.items.every(item=>item&&manifest.get(item.key)===item.rev))return use({...request,withComparison:true});
    if(op==='finish'){
      const {files}=use({op:'catalog'});
      if(files.filter(item=>item.confirmed&&manifest.get(item.key)===item.rev).length!==manifest.size)throw Error('仍有笔记等待本机写入确认。');
      mode.finishFull(job,device);
      return {done:true};
    }
    throw Error('未知的整库补传操作。');
  }
  const installedDesktop = fs.existsSync(appFile);
  const preferredAdapter = name => /WLAN|Wi-Fi|以太网|Ethernet|USB|RNDIS/i.test(name);
  function currentAdapters() {
    const entries = Object.entries(os.networkInterfaces())
      .sort(([a], [b]) => Number(preferredAdapter(b)) - Number(preferredAdapter(a)))
      .flatMap(([name, list]) => (list || [])
        .filter(item => item.family === 'IPv4' && Protocol.privateIPv4(item.address))
        .map(item => ({ name, address: item.address })));
    const byAddress = new Map();
    for (const adapter of entries) {
      if (!byAddress.has(adapter.address)) byAddress.set(adapter.address, adapter);
    }
    return [...byAddress.values()];
  }
  const currentAddresses = () => currentAdapters().map(item => item.address);

  const usbDirect = UsbDirect.create(dispatch);
  async function dispatch(request, response) {
    const remote = (request.socket.remoteAddress || '').replace(/^::ffff:/, '');
    const isLoopback = remote === '127.0.0.1' || remote === '::1';
    const actualPort=server.address().port;
    const localOrigin='http://127.0.0.1:'+actualPort;
    const localHost=isLoopback && request.headers.host === '127.0.0.1:'+actualPort;
    const origin = request.headers.origin;
    const requestPath=request.url?.split('?')[0];
    const isPrivate=isLoopback||Protocol.privateIPv4(remote);
    const handset=/iPhone|iPad|Scriptable/i.test(request.headers['user-agent']||'');
    const scriptable=!isLoopback&&request.headers['x-zhijing-client']==='Scriptable';
    const localPage=localHost&&request.headers['sec-fetch-site']==='same-origin'&&(!origin||origin===localOrigin);
    if(request.method==='GET'&&request.url==='/v1/local-iphone-trace'){
      if(!localPage)return json(response,403,{error:'仅知径本机页面可查看连接阶段。'});
      return json(response,200,{events:iphoneTrace});
    }
    if(request.method==='GET'&&request.url==='/iphone/check'){
      if(!isPrivate)return json(response,403,{error:'请连接同一局域网。'});
      if(handset&&!isLoopback)iphoneEvent('Safari 已到达电脑');
      response.writeHead(200,{'Content-Type':'text/html; charset=utf-8','Cache-Control':'no-store','X-Content-Type-Options':'nosniff',
        'Content-Security-Policy':"default-src 'none'; frame-ancestors 'none'",'Referrer-Policy':'no-referrer'});
      return response.end('<!doctype html><html lang="zh-CN"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>知径连接检查</title><main><h1>Safari 已连到知径电脑</h1><p>接收程序在线。请返回知径扫码配对。</p><p><a href="/iphone">打开 iPhone 安装页</a></p></main></html>');
    }
    if(request.method==='GET'&&request.url==='/iphone/pair'){
      if(!isPrivate)return json(response,403,{error:'请连接同一局域网。'});
      if(handset&&!isLoopback)iphoneEvent('Safari 已打开扫码页面');
      return IphonePairing.serveLanding(response);
    }
    if(request.method==='POST'&&request.url==='/v1/local-invite'){
      if(!localPage)return json(response,403,{error:'仅知径电脑版可生成配对二维码。'});
      const addresses=currentAddresses();
      if(!addresses.length)return json(response,503,{error:'未找到电脑的局域网 IPv4 地址。'});
      const {image,expires}=invitations.issue(addresses[0],actualPort);
      return json(response,200,{image,expires});
    }
    if(request.method==='POST'&&request.url==='/v1/iphone-join'){
      if(!isPrivate||origin)return json(response,403,{error:'请从 iPhone 知径配对。'});
      if(!isLoopback)iphoneEvent('电脑收到 Scriptable 配对请求');
      try{
        const accepted=invitations.accept(await body(request,2048));
        if(!isLoopback)iphoneEvent('电脑已验证配对二维码');
        return json(response,200,accepted);
      }catch{
        if(!isLoopback)iphoneEvent('收到 iPhone 配对请求，但二维码无效或过期');
        return json(response,401,{error:'二维码无效、已使用或已过期，请在电脑重新生成。'});
      }
    }
    if (['GET','HEAD'].includes(request.method) && (request.url==='/iphone' || request.url==='/iphone/installer.scriptable' || request.url?.startsWith('/v1/iphone-update/'))) {
      if (!(isLoopback || Protocol.privateIPv4(remote)) || origin ||
          request.url.startsWith('/v1/iphone-update/') && request.headers['sec-fetch-site']==='cross-site') {
        return json(response,403,{error:'请在同一局域网直接打开 iPhone 安装地址。'});
      }
      if(handset&&!isLoopback&&request.url==='/iphone')iphoneEvent('Safari 已打开 iPhone 安装页');
      if(scriptable&&request.url==='/v1/iphone-update/latest.json')iphoneEvent('电脑收到 Scriptable 更新检查');
      return IphoneRelease.serve(request,response,iphoneRelease);
    }
    if (request.method === 'GET' && requestPath === '/app') {
      if (!localHost) return json(response,403,{error:'电脑版入口仅在这台电脑打开'});
      let html;
      try { html=fs.readFileSync(appFile); }
      catch { return json(response,404,{error:'找不到电脑版离线文件'}); }
      response.writeHead(200,{'Content-Type':'text/html; charset=utf-8','Cache-Control':'no-store','X-Content-Type-Options':'nosniff',
        'X-Frame-Options':'DENY','Referrer-Policy':'no-referrer'});
      response.end(html);
      return;
    }
    if (request.method === 'GET' && requestPath === '/v1/local-setup') {
      if (!localPage) return json(response,403,{error:'仅知径本机页面可读取配对设置'});
      const adapters = currentAdapters();
      if (!adapters.length) return json(response,503,{error:'未检测到电脑的局域网 IPv4 地址。'});
      const address = new URL(request.url,localOrigin).searchParams.get('address');
      if (address !== null && !adapters.some(item => item.address === address)) {
        return json(response,400,{error:'该网络已断开，请重开同步面板后选择当前连接。'});
      }
      return json(response,200,{
        code:Protocol.pairCode(address ?? adapters[0].address,actualPort,credentials.id,key),
        adapters,
      });
    }
    if (request.method === 'POST' && request.url === '/v1/local-usb') {
      if (!localPage) return json(response,403,{error:'仅知径本机页面可建立 USB 直连'});
      try {
        const {host,port} = await usbDirect.connect();
        return json(response,200,{code:Protocol.pairCode(host,port,credentials.id,key)});
      } catch (error) {
        return json(response,503,{error:error.message});
      }
    }
    if (request.method === 'GET' && request.url === '/health' && isLoopback) {
      const waiting = Object.values(db).filter(item => item.status === SENT).length;
      response.writeHead(200, { 'Content-Type': 'text/plain; charset=utf-8', 'Cache-Control': 'no-store',
        'Content-Security-Policy': "default-src 'none'; frame-ancestors 'none'", 'X-Content-Type-Options': 'nosniff', 'X-Zhijing-Sync': '1' });
      response.end('知径的电脑接收程序正在运行。\n等待电脑版写入的随记：' + waiting + ' 条。\n在 Edge 打开知径电脑版同步入口 http://127.0.0.1:' + actualPort + '/app ，然后选择同步方向。\n');
      return;
    }
    const desktop = request.url === '/v1/desktop';
    const phone = request.url === '/v1/phone';
    if (!desktop && !phone) return json(response, 404, { error: '未知请求' });
    if (desktop ? !isLoopback : !(isLoopback || Protocol.privateIPv4(remote))) return json(response, 403, { error: '仅接受本地网络连接' });
    if (origin && !(desktop && (origin === 'null' || (localHost && origin === localOrigin)))) return json(response, 403, { error: '未知来源' });
    if (desktop && origin === 'null') {
      response.setHeader('Access-Control-Allow-Origin', 'null');
      response.setHeader('Access-Control-Allow-Methods', 'POST');
      response.setHeader('Access-Control-Allow-Headers', 'Content-Type');
      response.setHeader('Vary', 'Origin');
    }
    if (request.method === 'OPTIONS' && desktop) { response.writeHead(204).end(); return; }
    if (request.method !== 'POST') return json(response, 405, { error: '未知请求' });
    const kind = desktop ? 'desktop' : 'phone';
    if(phone&&scriptable)iphoneEvent('电脑收到 Scriptable 同步请求');
    let packet, value;
    try {
      packet = await body(request);
      value = Protocol.open(packet, kind, key);
    } catch {
      if(phone&&(scriptable||handset&&!isLoopback))iphoneEvent('收到 iPhone 同步，但配对验证失败');
      return json(response, 401, { error: '无法验证配对请求' });
    }
    try {
      if (desktop && origin === 'null' && installedDesktop) {
        return json(response,200,Protocol.seal(kind+'-reply',{
          server:credentials.id,error:'请在 Edge 打开「电脑版同步入口」收发手机笔记。原网页可以把已有笔记复制过去。',
        },key,packet.nonce));
      }
      if (value.library !== undefined) {
        const direction=mode.current();
        const request=value.library;
        const library=request?.full?fullLibrary(request,kind):syncFiles(request&&{...request,withComparison:false},kind,direction);
        return json(response,200,Protocol.seal(kind+'-reply',{server:credentials.id,direction,library},key,packet.nonce));
      }
      if(value.control!==undefined){
        if(phone&&value.control?.platform==='iPhone'&&!isLoopback)iphoneEvent('iPhone 已通过同步认证');
        const previous=mode.fullId();
        const control=mode.update(kind,value.control);
        if(Protocol.isId(previous)&&mode.fullId()!==previous){
          if(fullCache?.id===previous)fullCache=null;
          try{fs.rmSync(path.join(fullFolder,previous),{recursive:true,force:true});}
          catch{console.error('清理上次整库补传缓存未完成。');}
        }
        return json(response,200,Protocol.seal(kind+'-reply',{server:credentials.id,control},key,packet.nonce));
      }
      const direction=mode.current();
      const next = Object.assign(Object.create(null), db);
      const nextOutbox = Object.assign(Object.create(null), outbox);
      const result = desktop ? desktopExchange(value, next, nextOutbox,direction) : phoneExchange(value, next, nextOutbox,direction,key);
      if (result.changed) { save(dbPath, next); db = next; }
      if (result.outboxChanged) { save(outboxPath, nextOutbox); outbox = nextOutbox; }
      return json(response, 200, Protocol.seal(kind + '-reply', { ...result.reply, direction, server: credentials.id }, key, packet.nonce));
    } catch (error) {
      return json(response, 200, Protocol.seal(kind + '-reply', { server: credentials.id, error: error.message }, key, packet.nonce));
    }
  }
  const server = http.createServer(dispatch);
  server.once('close', () => usbDirect.close());
  server.requestTimeout = 20000;
  server.headersTimeout = 8000;
  server.maxConnections = 20;
  return new Promise((resolve, reject) => {
    server.once('error', reject);
    server.listen(port, host, () => {
      const actualPort = server.address().port;
      resolve({ server, port: actualPort, get addresses(){return currentAddresses();}, folder,
        codeFor: address => Protocol.pairCode(address, actualPort, credentials.id, key) });
    });
  });
}

function openDesktop(port) {
  const url = 'http://127.0.0.1:' + port + '/app';
  const roots = [process.env['ProgramFiles(x86)'], process.env.ProgramFiles, process.env.LOCALAPPDATA].filter(Boolean);
  const edge = roots.map(folder=>path.join(folder,'Microsoft','Edge','Application','msedge.exe')).find(file=>fs.existsSync(file));
  const command = edge || 'rundll32.exe';
  const args = edge ? [url] : ['url.dll,FileProtocolHandler', url];
  const browser = spawn(command,args,{detached:true,stdio:'ignore',windowsHide:true});
  browser.on('error',()=>console.error('无法自动打开浏览器。请在 Edge 输入 '+url));
  browser.unref();
}

async function run() {
  const launch = process.platform === 'win32' && process.argv.includes('--open-desktop');
  let service;
  try { service=await start(); }
  catch (error) {
    if (!launch || error.code !== 'EADDRINUSE') throw error;
    const existing=await fetch('http://127.0.0.1:'+Protocol.PORT+'/health',{signal:AbortSignal.timeout(2000),redirect:'error'});
    if (!existing.ok || existing.headers.get('x-zhijing-sync')!=='1') throw error;
    openDesktop(Protocol.PORT);
    return;
  }
  console.log('\n知径局域网同步已启动。同步时请保持此窗口和 Edge 的知径页面打开。\n');
  console.log('电脑版同步入口 http://127.0.0.1:' + service.port + '/app 。可在 Edge 中复制手机配对码。\n');
  if (!service.addresses.length) console.log('未找到局域网地址，请连接 Wi-Fi 或网线后重新启动。');
  if (launch) openDesktop(service.port);
}

if (require.main === module) run().catch(error => { console.error('同步接收程序启动失败 · ' + error.message); process.exitCode = 1; });

exports.start = start;
