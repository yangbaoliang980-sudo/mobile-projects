// Pako runs locally within this script. No network or extra installations.
function inflatePage() {
  const module={exports:{}};
  const exports=module.exports;
  __PAKO__
  return module.exports;
}
function unpack64(data){
  const alphabet='ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789+/';
  const table=new Uint8Array(128);
  for(let i=0;i<64;i++)table[alphabet.charCodeAt(i)]=i;
  const out=new Uint8Array(Math.floor(data.replace(/=+$/,'').length*3/4));
  let at=0;
  for(let i=0;i<data.length;i+=4){
    const n=(table[data.charCodeAt(i)]<<18)|(table[data.charCodeAt(i+1)]<<12)|
      (table[data.charCodeAt(i+2)]<<6)|table[data.charCodeAt(i+3)];
    out[at++]=n>>>16;
    if(at<out.length)out[at++]=n>>>8;
    if(at<out.length)out[at++]=n;
  }
  return out;
}
async function readPage(){
  const compressed=[
__PAYLOAD__
  ].join('');
  const html=inflatePage().ungzip(unpack64(compressed),{to:'string'});
  if(!html.startsWith('<!doctype html>') || !html.includes('window.ZJStarted'))throw Error('离线页面不完整，请重新下载或改用备用启动包。');
  return html;
}
