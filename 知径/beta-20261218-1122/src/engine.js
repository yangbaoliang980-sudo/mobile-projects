// Keep all web-only globals local to the protocol and chapter helpers.
let loaded;
function engine(){
  if(loaded)return loaded;
  const globalThis={ZhijingINPIndex:{project:markdown=>({markdown})}},self=globalThis;
  const module=undefined,require=undefined,Buffer=undefined;
  class TextEncoder {
    encode(input){return new Uint8Array(Data.fromString(input).getBytes());}
  }
  class TextDecoder {
    decode(input){return Data.fromBytes(Array.from(input)).toRawString();}
  }
  function btoa(text){
    return Data.fromBytes(Array.from(text,c=>c.charCodeAt(0))).toBase64String();
  }
  function atob(text){
    const bytes=Data.fromBase64String(text+'='.repeat((4-text.length%4)%4)).getBytes();
    let result='';
    for(let i=0;i<bytes.length;i+=4096)result+=String.fromCharCode(...bytes.slice(i,i+4096));
    return result;
  }
  __NACL__
  // Use only the random bytes in fresh system UUIDv4s for nonces and device IDs.
  self.nacl.setPRNG((out,n)=>{
    for(let pos=0;pos<n;){
      const hex=UUID.string().replace(/-/g,'');
      if(!/^[0-9a-f]{12}4[0-9a-f]{3}[89ab][0-9a-f]{15}$/i.test(hex))throw Error('系统随机数不可用，已停止本次同步。');
      for(let j=0;j<32&&pos<n;j+=2)if(j!==12&&j!==16)out[pos++]=parseInt(hex.slice(j,j+2),16);
    }
  });
  __HELPERS__
  loaded=globalThis;
  return loaded;
}
