    $('libraryList').addEventListener('click',event=>{
      const button=event.target.closest('[data-doc-branch]');
      if (!button || state.readOnly) return;
      const doc=state.documents.find(item=>item.id===button.dataset.docBranch);
      if (!doc || root.ZhijingJotFormat.isDraft(doc)) return;
      api.closeDialog('libraryDialog');
      openBranch({doc});
    });
