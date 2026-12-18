"""Build both offline packages from the pinned Android release. Sign the APK separately."""
import argparse
from hashlib import sha256
import json
from pathlib import Path
import struct
import subprocess
import tempfile
import zipfile

HERE = Path(__file__).resolve().parent
BASE = HERE.parent / 'Android/Zhijing-Android-1.11.0.apk'
BUILD = '20261218-0451'
VERSION = '测试版-' + BUILD
CODE = 11101


def text(file):
    return (HERE / file).read_text(encoding='utf-8')


def once(data, source, target):
    if data.count(source) != 1:
        raise ValueError('Unexpected 1.11.0 shell: ' + str(source)[:90])
    return data.replace(source, target)


def page(original, ios):
    page = once(original, '星光里的知识手账', '测试版 · ' + BUILD)
    page = once(page, '</head>', '<style>' + text('shared/style.css') + '</style></head>')
    lan = '<button type="button" class="button button-outline button-small" id="lanSyncTop">'
    page = once(page, lan, '<button type="button" class="button button-primary button-small" id="phoneTop">手机互传</button>\n        ' + lan)
    page = once(page, '<dialog id="lanSyncDialog"', text('shared/dialog.html').replace('__BUILD__', BUILD) + '<dialog id="lanSyncDialog"')
    page = once(page, '<p id="lanSyncEntry"', '<button type="button" class="button button-outline" id="phoneFromLan">手机互传 · 无需电脑</button>\n  <p id="lanSyncEntry"')
    export_button = '<button class="icon-button" data-doc-export="'
    shortcut = """'+(state.readOnly||root.ZhijingJotFormat.isDraft(doc)?'':'<button type="button" class="button button-outline" data-doc-branch="'+esc(doc.id)+'">追加子标题</button>')+'"""
    page = once(page, export_button, shortcut + export_button)
    actions = "    $('readerNoteActions').onclick=()=>open(api.readerResult());"
    page = once(page, actions, text('shared/library.js') + actions)
    scripts = ['shared/peer.js', 'shared/ui.js']
    if ios:
        scripts[:0] = ['ios/queue.js','ios/vendor/jsQR-1.4.0.js','ios/scan.js']
        page = page.replace("root.ZhijingMobileShell?'Android':'iPhone'", "'iPhone'")
        page = once(page, "case 'sync.load': case 'sync.configure':", "case 'sync.join': case 'peer.load': case 'peer.save': case 'peer.post': case 'sync.load': case 'sync.configure':")
    else:
        scripts.insert(0, '../Windows/src/vendor/qrcode-generator-2.0.4.js')
        page = page.replace('已写入 iPhone 本地文件', '已写入安卓本地文件')
    extra = ''.join('<script>\n'+text(s)+'\n</script>\n' for s in scripts)
    license_path = 'ios/vendor/jsQR-LICENSE.txt' if ios else '../Windows/src/vendor/qrcode-generator-LICENSE.txt'
    extra += '<!-- ' + ('jsQR 1.4.0' if ios else 'QR Code Generator 2.0.4') + '\n' + text(license_path) + '\n-->\n'
    start = "  const platform = root.ZhijingPlatform || root.webkit?.messageHandlers?.zhijing;"
    marker = "<script>\n(function (root) {\n  'use strict';\n" + start
    page = once(page, marker, extra + marker)
    page = once(page, "  const ready=init().catch", """  window.ZhijingPeerUI.install({$,state,Native,libraryWrite,persistDocuments,setLibrary,showDialog,closeDialog,
    refresh(){jot.refresh();void renderResults();}});
  const ready=init().catch""")
    return page


def manifest(data):
    # Keep the same package, activity and data directory as the 1.11.0 signing line.
    _, size, count, styles, flags, start, _ = struct.unpack_from('<7I', data, 8)
    assert not (styles or flags)
    out = bytearray(data[:8+start])
    for index in range(count):
        entry = 36 + 4 * index
        pos = 8 + start + struct.unpack_from('<I', data, entry)[0]
        length = struct.unpack_from('<H', data, pos)[0]
        value = data[pos+2:pos+2+2*length].decode('utf-16le')
        value = {'知径 1.11': '知径测试版', '1.11.0': VERSION}.get(value, value)
        struct.pack_into('<I', out, entry, len(out) - 8 - start)
        out.extend(struct.pack('<H',len(value)) + value.encode('utf-16le') + bytes(2))
    out.extend(bytes(-len(out) % 4))
    struct.pack_into('<I', out, 12, len(out)-8)
    out.extend(once(data[8+size:], struct.pack('<II',0x10000008,11100),
                    struct.pack('<II',0x10000008,CODE)))
    struct.pack_into('<I',out,4,len(out))
    return out


def tools(cache):
    for line in text('tools.lock').splitlines():
        checksum, name, url = line.split()
        dest = cache / name
        dest.parent.mkdir(parents=True, exist_ok=True)
        if not dest.exists():
            subprocess.run(['curl','-fsSL','--retry','2',url,'-o',dest],check=True)
        if sha256(dest.read_bytes()).hexdigest() != checksum:
            raise ValueError('Tool checksum failed: '+name)


def android_dex(raw, cache, tmp):
    tools(cache)
    def java(*args):
        subprocess.run(['java',*args],cwd=tmp,check=True)
    cp = str(cache/'sm/*')
    (tmp/'original.dex').write_bytes(raw)
    java('-cp',cp,'org.jf.baksmali.Main','d','original.dex','-o','smali')
    activity = tmp/'smali/app/zhijing/offline/MainActivity.smali'
    marker = '    invoke-virtual {v0, v2, v3}, Landroid/webkit/WebView;->addJavascriptInterface(Ljava/lang/Object;Ljava/lang/String;)V'
    activity.write_text(once(activity.read_text(), marker, marker +
        '\n\n    invoke-static {v0}, Lapp/zhijing/offline/PeerBridge;->install(Landroid/webkit/WebView;)V'))
    java('-cp',cp,'org.jf.smali.Main','a','--api','26','smali','-o','shell.dex')
    jar = cache/'android.jar'
    java('-jar',cache/'ecj-3.40.0.jar','-8','-proc:none','-cp',jar,'-d','classes',*sorted((HERE/'android').glob('*.java')))
    java('-cp',cache/'r8.jar','com.android.tools.r8.D8','--min-api','26','--lib',jar,
         '--output','.', 'shell.dex', *sorted((tmp/'classes').rglob('*.class')))
    return (tmp/'classes.dex').read_bytes()


def build(dest, cache, web_only=False):
    if sha256(BASE.read_bytes()).hexdigest() != '4f2843bf0d833c3aa09bdb9b485c7ba080e3bf7a70555a83462eb4a7cfd342be':
        raise ValueError('Expected Zhijing-Android-1.11.0.apk')
    dest.mkdir(parents=True,exist_ok=True)
    with zipfile.ZipFile(BASE) as src:
        original = src.read('assets/index.html').decode()
        android = page(original,False)
        ios = page(original,True)
        (dest/'android.html').write_text(android)
        (dest/'ios.html').write_text(ios)
        script = text('ios/shell.js').replace('__BUILD__',BUILD).replace('__PAGE__',json.dumps(ios,ensure_ascii=False))
        (dest/'Zhijing.js').write_text(script)
        package = {'name':'知径'+VERSION, 'script':script, 'icon':{'color':'deep-blue','glyph':'book-open'},
                   'always_run_in_app':True,'share_sheet_inputs':[],'debug':False}
        (dest/f'Zhijing-iPhone-beta-{BUILD}.scriptable').write_text(json.dumps(package,ensure_ascii=False))
        with zipfile.ZipFile(dest/f'Zhijing-iPhone-beta-{BUILD}-JS.zip','w') as fallback:
            entry = zipfile.ZipInfo('知径'+VERSION+'.js')
            entry.compress_type = zipfile.ZIP_DEFLATED
            fallback.writestr(entry,script.encode())
        if web_only:
            return
        with tempfile.TemporaryDirectory() as folder:
            dex = android_dex(src.read('classes.dex'),cache,Path(folder))
        with zipfile.ZipFile(dest/'unsigned.apk','w') as apk:
            for name in src.namelist():
                if name.startswith('META-INF/'):
                    continue
                item = zipfile.ZipInfo(name)
                item.compress_type = src.getinfo(name).compress_type
                data = src.read(name)
                if name == 'AndroidManifest.xml':
                    data = manifest(data)
                elif name == 'assets/index.html':
                    data = android.encode()
                elif name == 'classes.dex':
                    data = dex
                elif name == 'resources.arsc':
                    padding = -(apk.fp.tell()+30+len(name))%4
                    item.extra = struct.pack('<HH', 0xffff, padding)+bytes(padding)
                apk.writestr(item,data)


if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('destination', type=Path)
    parser.add_argument('--cache',type=Path,default=Path.home()/'.cache/zhijing-build')
    parser.add_argument('--web-only',action='store_true')
    args=parser.parse_args()
    build(args.destination.resolve(),args.cache.resolve(),args.web_only)
