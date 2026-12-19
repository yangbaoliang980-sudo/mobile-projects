    function offline(){
      let pendingFile,locked=false;
      const key=$('transferKey'), summary=$('transferSummary');
      const input=$('receiveKey');
      const box=$('offlineTransfer');
      function forget(){
        pendingFile=null;
        key.value=input.value=summary.textContent='';
        $('transferSent').hidden=$('transferReview').hidden=true;
        $('transferPick').disabled=$('transferMake').disabled=false;
      }
      function setBusy(value){
        locked=value;
        $('phoneMode').disabled=value;
        for(const button of box.querySelectorAll('button'))button.disabled=value;
        $('phoneClose').disabled=value;
      }
      async function perform(job){
        if(locked)return;
        try{setBusy(true);await job();}
        catch(e){forget();status(e.message||'操作失败，请重新选择文件。',true);}
        finally{setBusy(false);}
      }
      $('transferMake').onclick=()=>perform(async()=>{
        forget();
        status('正在本机打包…');
        const pack=core.packFile(state.documents);
        const result=await Native.request('files.export',{name:'Zhijing-'+Date.now()+'.json',content:pack.content});
        if(result.cancelled)return status('已取消保存。');
        key.value=pack.code;
        $('transferSent').hidden=false;
        status('已导出 '+pack.count+' 份笔记。请单独保存口令，关闭页面后不再显示。');
      });
      $('transferCopy').onclick=async()=>{
        try{await Native.request('notes.copy',{text:key.value});status('口令已复制。请和文件分开发送。');}
        catch(_){key.select();status('请长按复制文件口令。');}
      };
      $('transferPick').onclick=()=>perform(async()=>{
        const code=input.value.trim();
        forget();
        if(!code.startsWith('ZJF1@'))throw Error('先粘贴 ZJF1 文件口令，再选择加密包。');
        const picked=await Native.request('files.pick',{kind:'restore',folder:false});
        if(picked.cancelled)return status('已取消选择。');
        if(picked.errors?.length||picked.files?.length!==1)throw Error('请选择一个知径加密包（.json）。');
        const before=state.documents;
        const plan=core.readFile(picked.files[0].content,code,before);
        if(!plan.changed)return status('内容均已存在，无需重复导入。');
        pendingFile={before,plan};
        summary.textContent='包内 '+plan.total+' 份，将新增 '+plan.changed+' 份。同名内容不同会保留副本，不覆盖本机版本。';
        $('transferReview').hidden=false;
        status('请核对后确认合并。');
      });
      $('transferCancel').onclick=()=>{forget();status('已取消合并，笔记未变动。');};
      $('transferSave').onclick=()=>perform(async()=>{
        const {before,plan}=pendingFile;
        await libraryWrite(async()=>{
          if(state.readOnly||state.documents!==before)throw Error('本机笔记有变化，请重新导入。');
          await persistDocuments(plan.next,{importUpdate:true});
          state.undoAvailable=true;
          setLibrary(plan.next);
          refresh();
        });
        forget();
        status('已合并 '+plan.changed+' 份。需要回传时，请从这台手机导出加密包，再在另一台导入。');
      });
      return {forget,locked:()=>locked};
    }
    const files=offline();
    function mode(){
      files.forget();
      const local=$('phoneMode').value==='file',via=$('phoneMode').value==='relay';
      $('relayInfo').hidden=!via;
      $('relayConsent').checked=false;
      if(local)$('phoneInput').value='';
      $('phoneInput').placeholder=via?'粘贴 ZJR1 中转配对码':'粘贴 ZJR1 中转码或 ZJM1 直连码';
      $('phoneStart').textContent=via?'创建中转配对码':'创建 Wi-Fi 直连码（ZJM1）';
      $('phoneAddressLabel').hidden=via||$('phoneAddress').options.length<2;
      $('phoneStart').disabled=!via&&!$('phoneAddress').options.length;
      $('phoneConnect').disabled=false;
      $('phoneConnect').textContent=via?'开始加密双向同步':'开始双向同步';
      $('offlineTransfer').hidden=!local;
      $('phoneHelp').hidden=local||via;
      if(local){
        visible();
        status('离线文件由你自行传递，软件不会上传。');
      }else{
        visible(...(isIOS&&!via?['Join']:['Host','Join']));
        status('本机有 '+state.documents.filter(d=>!d.demo).length+' 份笔记。');
      }
    }
    const input=$('phoneInput'), selector=$('phoneMode'), consent=$('relayConsent');
    const wrongCode='收到的是 ZJM1 直连码。要跨网互传，请在出码手机上关闭旧码，选择「加密中转」并创建 ZJR1 中转码。';
    function identify(final=false){
      if(session||selector.value==='file')return;
      // Once a code has been entered this device is joining. Avoid creating a
      // different room from the adjacent button while confirming consent.
      $('phoneHost').hidden=!!input.value.trim()||(isIOS&&selector.value!=='relay');
      if(!input.value.trim()&&!final){status('请粘贴另一台手机的配对码。');return;}
      let pair;
      try{pair=core.parse(input.value);}
      catch(e){if(final||/^\s*(ZJF1|ZJ1)@/.test(input.value))status(e.message,true);return;}
      if(pair.relay){
        if(selector.value!=='relay'){
          selector.value='relay';
          mode();
          $('phoneHost').hidden=true;
        }
        status(consent.checked?'已识别中转码。请点「开始加密双向同步」。':'已识别 ZJR1 中转码。请勾选授权，再点「开始加密双向同步」。');
      }else if(selector.value==='relay'){
        status(wrongCode,true);
        return;
      }else status('已识别 ZJM1 直连码。请在同一 Wi-Fi 下开始双向同步。');
      return pair;
    }
    function received(code){
      if(!session&&dialog.open&&selector.value!=='file'){
        input.value=code;
        identify(true);
      }
    }
    input.addEventListener('input',()=>identify());
    consent.onchange=()=>{if(input.value.trim())identify();};
    selector.onchange=()=>{
      mode();
      if(selector.value==='relay'&&input.value.trim())identify();
      if(selector.value==='lan'&&input.value.trim())$('phoneHost').hidden=true;
      if(selector.value==='lan'&&input.value.trim().startsWith('ZJR1@'))
        status('输入框中仍是中转码。要直连，请换成对方新建的 ZJM1 码。');
    };
