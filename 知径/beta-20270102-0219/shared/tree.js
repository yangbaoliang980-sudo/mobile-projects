  function installTree(){
    const panel=document.createElement('dialog')
    panel.id='forest'
    panel.innerHTML=`<div class="ft-top"><strong>笔记树</strong><button id="ftFold">收起全部</button><button id="ftTheme">背景</button><button id="ftClose" aria-label="关闭笔记树">×</button></div>
    <div id="ftTree"><div id="ftInfo"></div><div id="ftList"></div></div>
    <div id="ftPaper" hidden>
     <div id="ftPreview"><b>我的笔记</b><p>调整图片浓度，让文字看得清。</p></div>
     <input hidden id="ftFile" type="file" accept="image/png,image/jpeg,image/webp">
     <button id="ftPick">选择本机图片</button>
     <label>图片浓度 <output id="ftValue"></output><input type="range" min="8" max="60" value="28" id="ftRange"></label>
     <p id="ftHint" role="status">支持 JPG、PNG 和 WebP。只在本机显示。</p>
     <div class="ft-bottom"><button id="ftDefault">恢复默认</button><button id="ftSave">应用背景</button></div>
    </div>`
    document.body.append(panel)
    const desktop=matchMedia('(min-width: 961px)')
    const icon=name=>'<svg width="17" height="17" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.7" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="'+({fold:'M6 9l6-6 6 6M6 15l6 6 6-6',folder:'M3 6h7l2 3h9v11H3z M3 6V4h7l2 2h9v3',doc:'M5 3h9l5 5v13H5z M14 3v6h5 M9 13h6M9 17h4',tree:'M3 4h18v16H3z M10 4v16 M5.5 8h2 M5.5 12h2',photo:'M3 4h18v16H3z M3 17l5-5 4 4 4-6 5 7 M8 8h1',search:'M16 16l5 5 M18 10a8 8 0 1 1-16 0 8 8 0 1 1 16 0',next:'M9 5l7 7-7 7',close:'M6 6l12 12M18 6L6 18'})[name]+'"/></svg>'
    function mark(btn,name,label){
      btn.title=label;btn.setAttribute('aria-label',label);btn.innerHTML=icon(name)
    }
    mark($('ftFold'),'fold','收起全部')
    mark($('ftClose'),'close','关闭侧栏')
    panel.querySelector('strong').insertAdjacentHTML('beforebegin',icon('tree'))
    $('ftInfo').insertAdjacentHTML('beforebegin','<button id="ftSearch">'+icon('search')+'章节检索</button>')
    const sticky=()=>desktop.matches&&panel.open&&panel.classList.contains('docked')
    function leave(){
      document.body.classList.remove('ft-docked','ft-reading')
      panel.classList.remove('docked')
      if(panel.open)closeDialog('forest')
    }
    $('ftSearch').onclick=()=>{leave();if(document.body.classList.contains('reader-open')){navigation.readerLeft();document.body.classList.remove('reader-open');if(panel.open)leave()}$('qLookup')?.click();$('searchTab').click();$('query').focus()}
    desktop.addEventListener('change',()=>{if(panel.open)leave()})
    const grip=document.createElement('div')
    grip.id='ftGrip'
    panel.append(grip)
    grip.onpointerdown=e=>grip.setPointerCapture(e.pointerId)
    grip.onpointermove=e=>{if(grip.hasPointerCapture(e.pointerId))document.body.style.setProperty('--ft-width',Math.min(innerWidth*.41,460,Math.max(247,e.clientX))+'px')}
    
    const tree=$('ftTree'),list=$('ftList'),paper=$('ftPaper'),range=$('ftRange'),key='zj-local-paper-v1'
    const expanded=new Set()
    let last='',scroll=0,stored=null,draft=null,session=0
    const button=(name,fn,cls='')=>{
      const b=document.createElement('button');b.type='button';b.textContent=name;b.className=cls;b.onclick=fn;return b
    }
    function toolbar(host){
      if(!host)return
      const bar=document.createElement('div');bar.className='ft-tools'
      bar.append(button('笔记树',()=>open(false)),button('背景',()=>open(true)))
      bar.firstChild.insertAdjacentHTML('afterbegin',icon('tree'))
      bar.lastChild.insertAdjacentHTML('afterbegin',icon('photo'))
      host.append(bar)
    }
    toolbar(document.querySelector('.intro-copy'))
    toolbar(document.querySelector('#capture .q-head'))
    window.zjTreeReturn=()=>open(false)
    const rail=button('笔记树',()=>open(false),'nav-item ft-rail')
    rail.insertAdjacentHTML('afterbegin',icon('tree'))
    $('searchTab').after(rail)
    document.addEventListener('keydown',e=>{if(e.key==='Escape'&&sticky()&&!document.querySelector('dialog[open]:not(#forest)'))leave()})
    let edge=null
    document.addEventListener('touchstart',e=>{const t=e.touches[0];edge=!desktop.matches&&e.touches.length===1&&!document.querySelector('dialog[open]:not(#forest)')&&(panel.open||t.clientX<32)?[t.clientX,t.clientY]:null},{passive:true})
    document.addEventListener('touchend',e=>{
      if(!edge)return
      const [x,y]=edge;edge=null
      const t=e.changedTouches[0],dx=t.clientX-x
      if(Math.abs(dx)<75||Math.abs(t.clientY-y)>40)return
      if(panel.open&&dx<0&&!tree.hidden)leave()
      else if(!panel.open&&dx>0)open(false)
    },{passive:true})
    function select(visit,row){
      if(sticky()){
        document.body.classList.add('ft-reading')
        list.querySelector('.ft-active')?.classList.remove('ft-active')
        row?.classList.add('ft-active')
        visit()
        window.scrollTo(0,0)
      }else{leave();visit()}
    }
    window.refreshTree=()=>{if(sticky()&&!tree.hidden){scroll=list.scrollTop;browse()}}
    
    const jump=button('笔记树',()=>open(false),'inp-button ft-return')
    $('readerCopySection').before(jump)
    function browse(){
      list.replaceChildren()
      const docs=state.documents,root={dirs:new Map(),docs:[]}
      $('ftInfo').textContent=docs.length?'我的笔记   ·   '+docs.length+' 份文件':'导入笔记或写下随记后，就能在这里查看目录。'
      for(const doc of docs){
        const path=(doc.relativePath||doc.name).split(/[\\/]/).filter(Boolean),name=path.pop()||doc.name
        let folder=root
        for(const part of path){
          if(!folder.dirs.has(part))folder.dirs.set(part,{dirs:new Map(),docs:[]})
          folder=folder.dirs.get(part)
        }
        folder.docs.push({doc,name})
      }
      function branch(parent,id,label,badge,children,visit){
        const row=document.createElement('div');row.className='ft-row'
        if(last===id)row.classList.add('ft-active')
        const group=document.createElement('div');group.className='ft-children'
        let built=false
        function toggle(){
          const visible=expanded.has(id)
          group.hidden=!visible
          arrow.innerHTML=icon('next')
          arrow.setAttribute('aria-expanded',String(visible))
          if(visible&&!built){built=true;children(group)}
        }
        function flip(){expanded.has(id)?expanded.delete(id):expanded.add(id);toggle()}
        const arrow=button('›',flip,'ft-arrow')
        arrow.setAttribute('aria-label','展开或收起 '+label)
        if(!children){arrow.disabled=true;arrow.textContent='·'}
        const title=button(label,visit?()=>{
          last=id;scroll=list.scrollTop
          if(children)expanded.add(id)
          if(children&&sticky())toggle()
          select(visit,row)
        }:flip,'ft-title')
        const tag=document.createElement('small');tag.textContent=badge
        if(badge==='目录'||badge==='文件'){tag.innerHTML=icon(badge==='目录'?'folder':'doc');row.classList.add('ft-file')}
        else row.dataset.depth=badge
        row.append(arrow,tag,title);parent.append(row)
        if(children){parent.append(group);toggle()}
      }
      function outline(parent,doc){
        const top={nodes:[],level:0},stack=[top]
        for(const s of sectionsFor(doc)){
          if(!s.level)continue
          while(stack.length>1&&stack.at(-1).level>=s.level)stack.pop()
          const node={s,level:s.level,nodes:[]};stack.at(-1).nodes.push(node);stack.push(node)
        }
        function append(container,items){
          for(const {s,nodes} of items)branch(container,'s:'+s.id,s.title||'未命名标题','H'+s.level,nodes.length?el=>append(el,nodes):null,()=>readDocument(doc.id,s.id,s.startLine,'forest'))
        }
        if(!top.nodes.length)parent.append(button('无分级标题，阅读全文',()=>{select(()=>readDocument(doc.id,'full',0,'forest'))},'ft-title'))
        else append(parent,top.nodes)
      }
      function folders(el,dir,path){
        for(const [name,child] of dir.dirs)branch(el,'p:'+path+name,name,'目录',target=>folders(target,child,path+name+'/'))
        for(const {doc,name} of dir.docs)branch(el,'d:'+doc.id,name,'文件',target=>outline(target,doc),()=>readDocument(doc.id,'full',0,'forest'))
      }
      folders(list,root,'')
      list.scrollTop=scroll
    }
    function open(theme){
      if(!panel.open){
        session++
        if(desktop.matches&&!document.body.classList.contains('q-active')){
          panel.classList.add('docked');document.body.classList.add('ft-docked')
          panel.show()
        }else showDialog('forest')
      }
      else if(!tree.hidden)scroll=list.scrollTop
      tree.hidden=theme;paper.hidden=!theme;$('ftFold').hidden=theme
      panel.querySelector('strong').textContent=theme?'笔记背景':'笔记树'
      mark($('ftTheme'),theme?'tree':'photo',theme?'笔记树':'背景')
      if(theme){draft=stored?.url||'';range.value=stored?.strength||28;preview()}
      else browse()
    }
    $('ftClose').onclick=leave
    $('ftTheme').onclick=()=>open(!tree.hidden)
    $('ftFold').onclick=()=>{expanded.clear();scroll=0;browse()}
    panel.addEventListener('close',()=>{session++})
    function paint(target,value){
      const url=value?.url
      const ok=typeof url==='string'&&url.length<=440000&&/^data:image\/jpeg;base64,[a-z0-9+/]+=*$/i.test(url)
      target.style.setProperty('--ft-image',ok?'url("'+url+'")':'none')
      target.style.setProperty('--ft-mask',1-(ok?Math.max(8,Math.min(60,+value.strength||28))/100:0))
      target.classList.toggle('ft-picture',!!ok)
    }
    function preview(){
      $('ftValue').textContent=range.value+'%'
      paint($('ftPreview'),{url:draft,strength:range.value})
    }
    range.oninput=preview
    const hint=$('ftHint')
    async function convert(url){
      const img=new Image()
      await new Promise((resolve,reject)=>{img.onload=resolve;img.onerror=()=>reject(Error('无法读取图片，请选择 JPG 或 PNG'));img.src=url})
      const c=document.createElement('canvas')
      let scale=Math.min(1,1600/Math.max(img.width,img.height))
      for(let n=0;n<6;n++){
        c.width=Math.max(1,Math.round(img.width*scale));c.height=Math.max(1,Math.round(img.height*scale))
        const ctx=c.getContext('2d');ctx.fillStyle='white';ctx.fillRect(0,0,c.width,c.height);ctx.drawImage(img,0,0,c.width,c.height)
        const result=c.toDataURL('image/jpeg',.82)
        if(result.startsWith('data:image/jpeg;base64,')&&result.length<=440000)return result
        scale*=.75
      }
      throw Error('图片过大，请换一张较小的图片')
    }
    async function choose(file){
      const token=session
      try{
        let src
        if(Native){
          const picked=await Native.request('files.pick',{folder:false,kind:'image'})
          if(picked.cancelled)return
          const pic=Object.values(picked.assets||{})[0]||picked.files?.[0]
          if(!pic?.data)throw Error(picked.errors?.[0]?.reason||'请从文件中选择一张图片（5 MB 以内）')
          src='data:'+(/^image\/(png|webp|jpeg)$/.test(pic.mime)?pic.mime:'image/jpeg')+';base64,'+pic.data
        }else{
          if(!file)return
          if(file.size>5*1024*1024)throw Error('请选择 5 MB 以内的图片')
          src=await new Promise((resolve,reject)=>{const r=new FileReader();r.onload=()=>resolve(r.result);r.onerror=()=>reject(Error('图片读取失败'));r.readAsDataURL(file)})
        }
        const img=await convert(src)
        if(token!==session)return
        draft=img;preview();hint.textContent='调整浓度后，点「应用背景」。'
      }catch(e){hint.textContent=e.message}
    }
    $('ftPick').onclick=()=>Native?choose():$('ftFile').click()
    $('ftFile').onchange=e=>{choose(e.target.files[0]);e.target.value=''}
    async function apply(value){
      try{
        if(Native)await Native.request('paper.save',{value})
        else if(value)localStorage.setItem(key,JSON.stringify(value))
        else localStorage.removeItem(key)
        stored=value;paint(document.body,value);if(sticky()&&document.body.classList.contains('ft-reading'))open(false);else leave()
      }catch(e){hint.textContent='未能保存背景。'+e.message}
    }
    $('ftSave').onclick=()=>draft?apply({url:draft,strength:+range.value}):$('ftPick').click()
    $('ftDefault').onclick=()=>apply(null)
    panel.addEventListener('click',e=>{if(e.target===panel&&e.clientX>panel.getBoundingClientRect().right)leave()})
    try{stored=Native?window.zjLocalPaper:JSON.parse(localStorage.getItem(key));paint(document.body,stored)}catch{}
  }
