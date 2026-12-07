'use strict';
const fs = require('node:fs');
const path = require('node:path');
const crypto = require('node:crypto');

const versionPattern = /^(?:0|[1-9]\d{0,3})\.(?:0|[1-9]\d{0,3})\.(?:0|[1-9]\d{0,3})$/;
const maxBytes = 16 * 1024 * 1024;
const message = ({version,size,hash}) => Buffer.from(`Zhijing-Scriptable-v1\n${version}\n${size}\n${hash}`);
const payloadName = version => `zhijing-${version}.js`;

function publish(folder, version, source, privateKey, pinnedKey) {
  const bytes = Buffer.from(source);
  if (!versionPattern.test(version) || !bytes.length || bytes.length > maxBytes) throw Error('iPhone 发布版本或大小无效。');
  if (crypto.createPublicKey(privateKey).export({format:'jwk'}).x !== pinnedKey) throw Error('iPhone 发布私钥与安装包内置的公钥不匹配。');
  const latest = {version, size:bytes.length, hash:crypto.createHash('sha512').update(bytes).digest('base64url')};
  latest.signature = crypto.sign(null,message(latest),privateKey).toString('base64url');
  fs.mkdirSync(folder,{recursive:true});
  const target = path.join(folder,payloadName(version));
  if (fs.existsSync(target)) {
    if (!bytes.equals(fs.readFileSync(target))) throw Error('这个 iPhone 版本已发布。修改后请提升版本号。');
  } else {
    fs.writeFileSync(target,bytes,{flag:'wx',flush:true});
  }
  const staged = path.join(folder,'latest.json.tmp');
  fs.writeFileSync(staged,JSON.stringify(latest),{flush:true});
  fs.renameSync(staged,path.join(folder,'latest.json'));
  return latest;
}

const installPage = `<!doctype html><html lang="zh-CN"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>安装知径 iPhone 版</title><main><h1>安装知径 iPhone 版</h1><ol><li>在 App Store 安装 <a href="https://apps.apple.com/cn/app/scriptable/id1405459188">Scriptable</a>。</li><li>在 Safari 点「下载知径脚本」，出现下载确认时点「下载」。</li><li>打开「文件 → 浏览 → 下载项」，点「知径离线版.scriptable」。如果只显示预览，点分享按钮，选择 Scriptable，再确认添加脚本。</li><li>打开 Scriptable，轻点「知径离线版」运行。到「局域网同步」粘贴电脑的配对码，并允许 Scriptable 使用本地网络。</li><li>以后在知径的「局域网同步」里点「检查更新」。</li></ol><p><a href="/iphone/installer.scriptable">下载知径脚本</a></p></main></html>`;

function serve(request,response,folder) {
  const route = request.url;
  if (route === '/iphone') {
    response.writeHead(200,{'Content-Type':'text/html; charset=utf-8','Cache-Control':'no-store',
      'Content-Security-Policy':"default-src 'none'; base-uri 'none'; frame-ancestors 'none'",'Referrer-Policy':'no-referrer'});
    response.end(request.method === 'HEAD' ? undefined : installPage);
    return;
  }
  const version = route.startsWith('/v1/iphone-update/') ? route.slice('/v1/iphone-update/'.length,-3) : '';
  const installer = route === '/iphone/installer.scriptable';
  const manifest = route === '/v1/iphone-update/latest.json';
  if (!installer && !manifest && (!route.endsWith('.js') || !versionPattern.test(version))) {
    response.writeHead(404).end();
    return;
  }
  const file = path.join(folder,installer?'installer.scriptable':manifest?'latest.json':payloadName(version));
  let info;
  try { info = fs.statSync(file); }
  catch { response.writeHead(404).end(); return; }
  const limit = manifest ? 2048 : maxBytes;
  if (!info.isFile() || info.size < 1 || info.size > limit) { response.writeHead(404).end(); return; }
  response.writeHead(200,{'Content-Type':manifest?'application/json':'application/octet-stream',
    'Content-Length':info.size,'Cache-Control':'no-store','X-Content-Type-Options':'nosniff',
    ...(installer?{'Content-Disposition':`attachment; filename="Zhijing.scriptable"; filename*=UTF-8''${encodeURIComponent('知径离线版.scriptable')}`}:{})});
  if (request.method==='HEAD') response.end();
  else fs.createReadStream(file).on('error',()=>response.destroy()).pipe(response);
}

module.exports={publish,serve,versionPattern};
