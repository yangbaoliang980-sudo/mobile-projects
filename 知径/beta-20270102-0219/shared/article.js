  function showArticle(doc,result){
    const panel=$('readerContent'),body=$('markdownBody'),scroller=$('readerScroll')
    const direct=!!state.directRead
    panel.classList.toggle('z-article',direct)
    $('articleBranches')?.remove()
    if(!direct)return
    const toolbar=panel.querySelector('.reader-toolbar')
    if(!$('articleMore')){
      const more=document.createElement('button')
      more.type='button';more.id='articleMore';more.textContent='•••';more.title='阅读工具';more.setAttribute('aria-label','阅读工具')
      more.onclick=()=>more.setAttribute('aria-expanded',String(panel.classList.toggle('z-options')))
      toolbar.append($('articleTree'),more)
    }
    panel.classList.remove('z-options')
    $('articleMore').setAttribute('aria-expanded','false')
    const parts=sectionsFor(doc).filter(s=>s.level>0&&s.startLine>=result.startLine&&s.startLine<result.endLine)
    const heads=[...body.querySelectorAll('h1,h2,h3,h4,h5,h6')].filter(h=>!h.closest('.inp-block,blockquote,li'))
    const nav=document.createElement('nav')
    nav.id='articleBranches';nav.setAttribute('aria-label','本节分支')
    let level=result.level||0,idx=0
    const links=[]
    for(const part of parts){
      const h=heads[idx]
      if(!h||h.tagName!=='H'+part.level)continue
      idx++
      const edit=h.nextElementSibling
      if(edit?.classList.contains('zj-edit-here')){
        edit.setAttribute('aria-label','编辑正文 · '+part.title);edit.title='编辑正文'
        edit.innerHTML='<svg viewBox="0 0 24 24" width="16" height="16" fill="none" stroke="currentColor" stroke-width="1.7"><path d="M4 16L16 4l4 4L8 20l-5 1zM14 6l4 4"/></svg>'
        h.after(edit)
      }
      if(result.level&&part.startLine===result.startLine)continue
      while(links.length && links.at(-1).level>=part.level)links.pop()
      if(!links.length&&part.level>level){
        const b=document.createElement('button')
        b.type='button';b.textContent=part.title;b.title=part.title
        b.onclick=()=>{
          for(const entry of nav.children)entry.removeAttribute('aria-current')
          b.setAttribute('aria-current','location')
          scroller.scrollTop+=h.getBoundingClientRect().top-scroller.getBoundingClientRect().top-14
          h.tabIndex=-1;h.focus({preventScroll:true})
          b.scrollIntoView({inline:'nearest',block:'nearest'})
        }
        nav.append(b)
      }
      links.push(part)
    }
    if(nav.childElementCount)scroller.before(nav)
    scroller.scrollTop=0
  }
