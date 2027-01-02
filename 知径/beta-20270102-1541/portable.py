from pathlib import Path
here=Path(__file__).resolve().parent
def patch(html):
    if 'async function readNotebookZip(' in html:return html
    lib=(here/'vendor/umd/index.js').read_text()
    license=(here/'vendor/LICENSE').read_text()
    src=(here/'shared/zip.js').read_text()
    marker='function extract(bytes,name,onProgress,signal){'
    assert html.count(marker)==1
    html=html.replace(marker,'/* fflate 0.8.2\n'+license+'*/\n'+lib+';\n'+src+marker+"""
 if(/[.]zip$/i.test(name)&&bytes.length<=MAX)return readNotebookZip(bytes,onProgress,signal);
""")
    html=html.replace('if(!root.ZHIJING_ARCHIVE_SOURCE)root.ZHIJING_ARCHIVE_SOURCE=await Native.request', 'if(/[.]7z$/i.test(name)&&!root.ZHIJING_ARCHIVE_SOURCE)root.ZHIJING_ARCHIVE_SOURCE=await Native.request')
    marker="return new Blob([...local,...central,tail],{type:'application/zip'});"
    assert html.count(marker)==1
    return html.replace(marker,"""const result=new Blob([...local,...central,tail],{type:'application/zip'});
    if(result.size>root.ZhijingArchive.maxBytes)throw Error('ZIP 超过 16 MB，请分批导出');
    const checked=await root.ZhijingArchive.extract(new Uint8Array(await result.arrayBuffer()),'check.zip');
    if(checked.files.length!==files.length)throw Error('部分文件无法重新导入，请检查文件名');
    return result;""")
if __name__=='__main__':
    import zipfile
    folder=here.parent/'Windows'
    page=next(folder.glob('*.html'))
    from upgrade import upgrade
    if "root.zjPaste=" not in page.read_text():page.write_text(upgrade(patch(page.read_text())))
    from htmlpatch import add
    page.write_text(add(page.read_text()))
    import treepatch
    page.write_text(treepatch.add(page.read_text()))
    import article
    page.write_text(article.add(page.read_text()))
    import compat
    page.write_text(compat.apply(page.read_text()))
    pack=next(folder.glob('*.zip'))
    with zipfile.ZipFile(pack) as old,zipfile.ZipFile(pack.with_suffix('.tmp'),'w') as new:
        for n in old.infolist():new.writestr(n,page.read_bytes() if n.filename==page.name else old.read(n))
    pack.with_suffix('.tmp').replace(pack)
