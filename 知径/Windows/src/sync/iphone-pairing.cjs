'use strict';
const crypto=require('node:crypto');
const P=require('./protocol.js');
const qrCode=require('../vendor/qrcode-generator-2.0.4.js');

const lifetime=5*60*1000;
const landingScript=`
const match=/^#([A-Za-z0-9_-]{22})\\/([A-Za-z0-9_-]{43})$/.exec(location.hash);
history.replaceState(null,'',location.pathname);
if(match){
  const invite='ZJQ1@'+location.hostname+':'+(location.port||'80')+'/'+match[1]+'/'+match[2];
  const link=document.getElementById('open');
  link.href='scriptable:///run/'+encodeURIComponent('知径离线版')+'?zjInvite='+encodeURIComponent(invite);
  link.hidden=false;
  document.getElementById('message').textContent='请在接下来打开的知径里完成配对。';
  const fallback=document.getElementById('manual');
  fallback.hidden=false;
  const field=document.getElementById('invite');field.value=invite;
  document.getElementById('copy').onclick=()=>{
    field.focus();field.select();field.setSelectionRange(0,invite.length);
    if(document.execCommand('copy'))document.getElementById('copied').textContent='已复制。打开新版知径，点「从 iPhone 剪贴板粘贴并配对」。';
    else document.getElementById('copied').textContent='已选中临时配对码。长按「复制」，然后打开新版知径。';
  };
}`;
const scriptHash=crypto.createHash('sha256').update(landingScript).digest('base64');
const landing=`<!doctype html><html lang="zh-CN"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>知径扫码配对</title><style>:root{font-family:system-ui,sans-serif;color:#292442;background:#f4f1fa}main{max-width:30rem;margin:14vh auto;padding:24px}a.primary,button{display:inline-block;padding:12px 18px;background:#5d4d82;color:white;border:0;border-radius:12px;font:inherit;cursor:pointer}a.primary{text-decoration:none}input{display:block;width:100%;box-sizing:border-box;margin:12px 0;padding:8px}details{margin:24px 0}[hidden]{display:none!important}</style><main><h1>知径扫码配对</h1><p id="message">请从电脑生成新的二维码，再用 iPhone 相机扫描。</p><a id="open" class="primary" hidden>打开知径并配对</a><details id="manual" hidden><summary>打不开脚本时</summary><p>如果 Scriptable 里新版脚本是带编号的名字，可以复制下面的临时配对码，从新版知径的「设置配对」粘贴。</p><input id="invite" aria-label="临时配对码" readonly><button type="button" id="copy">复制临时配对码</button><p id="copied" role="status"></p></details><p><a href="/iphone">安装或更新 iPhone 版</a></p></main><script>${landingScript}</script></html>`;

function serveLanding(response){
  response.writeHead(200,{'Content-Type':'text/html; charset=utf-8','Cache-Control':'no-store','Referrer-Policy':'no-referrer',
    'Content-Security-Policy':`default-src 'none'; script-src 'sha256-${scriptHash}'; style-src 'unsafe-inline'; frame-ancestors 'none'; base-uri 'none'; form-action 'none'`,
    'X-Content-Type-Options':'nosniff'});
  response.end(landing);
}

function create(pairCode,now=Date.now){
  let current;
  function issue(host,port){
    const id=P.randomId(),key=crypto.randomBytes(32);
    const token=id+'/'+P.encode(key);
    const expires=now()+lifetime;
    current={id,key,host,port,expires};
    const url='http://'+host+':'+port+'/iphone/pair#'+token;
    const qr=qrCode(0,'M');
    qr.addData(url);
    qr.make();
    return {image:qr.createDataURL(6,24),expires,url};
  }
  function accept(value){
    if(!current||current.expires<=now()||value?.id!==current.id)throw Error('二维码已失效，请在电脑重新生成。');
    const packet=value.packet;
    if(current.nonce&&current.nonce!==packet?.nonce)throw Error('二维码已使用，请在电脑重新生成。');
    const request=P.open(packet,'pair-join',current.key);
    if(request.id!==current.id)throw Error('二维码校验失败。');
    current.nonce=packet.nonce;
    return P.seal('pair-reply',{code:pairCode(current.host,current.port)},current.key,packet.nonce);
  }
  return {issue,accept};
}

module.exports={create,serveLanding};
