  // Offline import never replaces an existing version with a different revision.
  // Keep credentials out of the file. Reuse the application's authenticated packet API.
  function fileKey(code) {
    code=String(code||'').trim();
    check(/^ZJF1@[A-Za-z0-9_-]{43}$/.test(code),'请填写发送端显示的完整 ZJF1 文件口令。');
    return P.decode(code.slice(5));
  }
  function packFile(documents) {
    const docs=documents.filter(d=>!d.demo);
    check(docs.length,'还没有可以发送的笔记。');
    root.ZhijingImports.validateDocuments(docs);
    const code='ZJF1@'+hash('zhijing-file/'+P.randomId()+'.'+P.randomId());
    const key=fileKey(code);
    const text=JSON.stringify(docs), parts=[], size=256*1024, count=Math.ceil(text.length/size);
    check(count<=448,'笔记库太大，请分批导出普通备份。');
    for(let i=0;i<count;i++){
      parts.push(P.seal('zhijing-file-v1',{i,count,text:text.slice(i*size,(i+1)*size)},key));
    }
    const content=JSON.stringify({format:'zhijing-transfer-1',parts});
    check(content.length<155*1024*1024,'加密包超过 155 MB，请分批导出普通备份。');
    return {content,code,count:docs.length};
  }
  function readFile(content,code,documents) {
    const key=fileKey(code),bad='口令错误或文件损坏，未写入笔记。';
    let incoming;
    try {
      const file=JSON.parse(content);
      check(file.format==='zhijing-transfer-1'&&Array.isArray(file.parts)&&file.parts.length>0&&file.parts.length<=448);
      const pieces=file.parts.map((packet,i)=>{
        const part=P.open(packet,'zhijing-file-v1',key);
        check(part.i===i&&part.count===file.parts.length&&typeof part.text==='string'&&part.text.length<=256*1024);
        return part.text;
      });
      incoming=root.ZhijingImports.validateDocuments(JSON.parse(pieces.join('')));
    }catch(_){throw Error(bad);}
    const local=index(documents),remote=index(incoming);
    const {result,conflicts}=merge(local,remote,remote,{});
    return {...materialize(local,result,documents),conflicts,total:incoming.length};
  }
