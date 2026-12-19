"""Compose both mobile releases with the same peer UI. Keep previous versions immutable."""
from pathlib import Path
import argparse, importlib.util, sys
import ios
HERE=Path(__file__).resolve().parent
BASE=HERE.parent/'beta-20261218-0451'
VERSION=ios.VERSION
def text(name):
    return (HERE/name).read_text()

def swap(page, old, replacement):
    if page.count(old)!=1:
        raise ValueError('Expected one instance of '+old[:48])
    return page.replace(old,replacement)

def upgrade(page):
    old=lambda file:(BASE/file).read_text()
    page=swap(page,old('shared/dialog.html').replace('__BUILD__',VERSION),text('shared/dialog.html').replace('__BUILD__',VERSION))
    page=swap(page,old('shared/peer.js'),text('shared/peer.js').replace('  /* FILE_TRANSPORT */',text('shared/file.js')))
    ui=text('shared/ui.js').replace('    /* FILE_UI */',text('shared/files-ui.js'))
    # No persistent browser storage for the MQTT client (including file: origins).
    vendor=text('vendor/paho-mqtt-min.js').replace('t.localStorage||function()', 'null||function()')
    page=swap(page,old('shared/ui.js'),vendor+'\n;\n'+text('shared/relay.js')+'\n'+ui)
    page=swap(page,"connect-src 'none'",'connect-src wss://broker.emqx.io:8084/mqtt')
    page=swap(page,'</head>','<style>'+text('shared/style.css')+'</style></head>')
    return page

def build(out,cache,web_only):
    spec=importlib.util.spec_from_file_location('androidbase',BASE/'build.py')
    b=importlib.util.module_from_spec(spec)
    spec.loader.exec_module(b)
    b.BUILD=VERSION
    b.VERSION='测试版-'+VERSION
    b.CODE=11102
    b.HERE=HERE
    b.text=lambda f:(BASE/f).read_text()
    page=b.page
    b.page=lambda html,apple:page(html,apple) if apple else upgrade(page(html,False))
    b.build(out,cache,web_only)
    for filename in ['Zhijing.js','Zhijing-iPhone-beta-'+VERSION+'.scriptable','Zhijing-iPhone-beta-'+VERSION+'-JS.zip']:
        (out/filename).unlink()
    ios.build(out,upgrade)

if __name__=='__main__':
    p=argparse.ArgumentParser()
    p.add_argument('out',type=Path)
    p.add_argument('--cache',type=Path,default=Path.home()/'.cache/zhijing-build')
    p.add_argument('--web-only',action='store_true')
    args=p.parse_args()
    build(args.out.resolve(),args.cache.resolve(),args.web_only)
