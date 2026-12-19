// Move the real controls so their handlers, counters, and accessibility state stay intact.
(()=>{
  const layout=matchMedia('(max-width:760px) and (orientation:portrait)');
  const $=id=>document.getElementById(id);
  const tools=document.querySelector('.inp-top-tools');
  const sidebar=document.querySelector('.sidebar');
  const dock=sidebar.querySelector('nav');
  const topbar=document.querySelector('.topbar');
  const header=document.createElement('div');
  header.className='ios-heading';
  const symbols={
    jotTop:'M12 5H5a2 2 0 0 0-2 2v12a2 2 0 0 0 2 2h12a2 2 0 0 0 2-2v-7M9 15l1-4 9-9 3 3-9 9z',
    phoneTop:'M3 7h17l-4-4M21 17H4l4 4',
    newFormalNote:'M13 3H5v18h14V9l-6-6v6h6M12 12v6m-3-3h6',
    importTop:'M3 10v10h18V10M12 3v12m-5-5 5 5 5-5',
    lanSyncTop:'M2 8q10-9 20 0M5 12q7-6.5 14 0M8.5 16q3.5-3.5 7 0M12 20h.01',
    inpNewTop:'M8 5H5v16h14V5h-3M9 3h6v4H9zM9 12l-2 2 2 2m6-4 2 2-2 2',
    inpPromptTop:'M10 4q1 9 8 10-7 1-8 8-1-7-8-8 7-1 8-10zM18 2v7m-3.5-3.5h7'
  };
  const anchors=new Map();
  function move(element,parent){
    const anchor=document.createComment('desktop');
    element.before(anchor);
    anchors.set(element,anchor);
    parent.append(element);
  }
  function align(){
    // Some full-size WKWebViews report no insets. Avoid extra padding in an already inset view.
    const edge=layout.matches&&innerHeight>=screen.height-2;
    document.documentElement.classList.toggle('ios-edge',edge&&screen.height/screen.width>2);
    document.documentElement.classList.toggle('ios-status',edge&&screen.height/screen.width<=2);
  }
  function render(){
    align();
    if(!layout.matches){
      for(const [element,anchor] of anchors)anchor.replaceWith(element);
      anchors.clear();
      document.querySelectorAll('svg[data-ios-icon]').forEach(icon=>icon.remove());
      header.remove();
      dock.classList.remove('ios-tabs');
      return;
    }
    if(anchors.size)return;
    sidebar.append(header);
    move(topbar.querySelector('.last-import-status'),header);
    move($('helpTop'),header);
    move(dock,document.body);
    dock.classList.add('ios-tabs');
    for(const id of ['jotTop','phoneTop','libraryTab'])move($(id),dock);
    for(const id of ['newFormalNote','importTop','updateLibraryTop','lanSyncTop','inpNewTop','inpPromptTop'])move($(id),tools);
    for(const [id,path] of Object.entries(symbols)){
      const button=$(id);
      if(!button.querySelector('svg'))button.insertAdjacentHTML('afterbegin','<svg data-ios-icon aria-hidden="true" viewBox="0 0 24 24"><path d="'+path+'"/></svg>');
    }
  }
  render();
  layout.addListener(render);
  window.addEventListener('resize',align);
})();
