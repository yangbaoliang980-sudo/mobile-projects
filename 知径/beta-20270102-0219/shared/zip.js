// ZIP32 for notebook interchange. 7z still uses the optional archive worker.
async function readNotebookZip(bytes,onProgress,signal) {
 const dv=new DataView(bytes.buffer,bytes.byteOffset,bytes.length);
 const u16=p=>dv.getUint16(p,true),u32=p=>dv.getUint32(p,true);
 const check=(ok,msg='ZIP 目录或数据损坏，请重新导出')=>{if(!ok)throw Error(msg)};
 let end=bytes.length-22;
 while(end>=0 && end>=bytes.length-65557 && (u32(end)!==0x06054b50||end+22+u16(end+20)!==bytes.length))end--;
 check(end>=0&&end>=bytes.length-65557&&!u32(end+4)&&u16(end+8)===u16(end+10));
 const count=u16(end+10),start=u32(end+16);
 check(start+u32(end+12)===end&&count<=4096,'ZIP 目录异常或超过 4096 项，请拆分');
 const files=[],errors=[],seen=new Set(),mb=1048576;
 let p=start,total=0,images=0,docs=0,last=performance.now();
 const table=Uint32Array.from({length:256},(_,v)=>{for(let i=0;i<8;i++)v=(v>>>1)^((v&1)?0xedb88320:0);return v});
 for(let i=0;i<count;i++){
  if(signal?.aborted)throw Error('已取消解压');
  check(p+46<=end&&u32(p)===0x02014b50);
  const flags=u16(p+8),method=u16(p+10),crc=u32(p+16),packed=u32(p+20),size=u32(p+24),n=u16(p+28),local=u32(p+42);
  const label=bytes.subarray(p+46,p+46+n);
  p+=46+n+u16(p+30)+u16(p+32);
  check(p<=end&&local+30<=start&&u32(local)===0x04034b50);
  check(!(flags&1)&&[0,8].includes(method),'请使用未加密的标准 ZIP（存储或 Deflate）');
  check(u16(local+6)===flags&&u16(local+8)===method&&u16(local+26)===n&&label.every((v,j)=>v===bytes[local+30+j]));
  const pos=local+30+n+u16(local+28);
  check(pos+packed<=start);
  let name;
  try{name=new TextDecoder('utf-8',{fatal:true}).decode(label)}catch{check(!(flags&2048));name=new TextDecoder('gb18030',{fatal:true}).decode(label)}
  name=name.replace(/\\/g,'/').replace(/^(\.\/)+/,'');
  check(!/^(\/|[A-Za-z]:)|[\x00-\x1f]|(^|\/)\.\.(\/|$)/.test(name),'ZIP 内含不安全的文件路径');
  if(name.endsWith('/')||name.startsWith('__MACOSX/')||/(^|\/)\._/.test(name))continue;
  check(!seen.has(name),'ZIP 内文件路径重复，请先检查同名文件');seen.add(name);
  const image=/\.(png|jpe?g|gif|webp)$/i.test(name);
  if(!image&&!/\.(md|markdown|txt)$/i.test(name)){errors.push({name,status:'skipped',reason:'不支持的文件格式'});continue}
  check(image?size<=5*mb&&(images+=size)<=20*mb:size<=10*mb&&(total+=size)<=60*mb&&++docs<=1000,'超过笔记库容量，请拆分导入');
  const raw=bytes.subarray(pos,pos+packed);
  const data=method===0?raw.slice():root.fflate.inflateSync(raw,{out:new Uint8Array(size+1)});
  check(data.length===size);
  let c=0xffffffff;
  for(let j=0;j<size;j++)c=(c>>>8)^table[(c^data[j])&255];
  check(((c^0xffffffff)>>>0)===crc,'ZIP 校验失败，请重新传输文件');
  files.push({name,bytes:data});
  if(performance.now()-last>25){onProgress?.({entries:i+1,files:files.length,name});await new Promise(r=>setTimeout(r,0));last=performance.now()}
 }
 check(p===end);
 return {files,errors};
}
