"""Downloadable examples, file maps and import checks for the content manager."""
import argparse
import base64
from functools import lru_cache
from html import escape
from io import BytesIO
import json
import math
from pathlib import Path
import re
import struct
import wave
from zipfile import ZipFile, ZIP_DEFLATED
from urllib.parse import quote

from PIL import Image, ImageDraw

from content_runtime import ROOT, integer
from studio_asset_guide import SAMPLE, SLOTS, inspect_image, png, sample_image

DESTINATION = ROOT / "content-studio" / "制作模板"
COMPLETE_NAME = "言灵旅团全套素材导入模板.zip"
ACTIONS = {"idle":"待机", "run":"移动", "attack":"普通攻击", "hurt":"受击", "death":"倒地"}
UB_FILES = {"background":"ub/background.png","portrait":"ub/portrait.png",
            "effect":"ub/hit-effect.png","sound":"ub/hit.wav"}


def material(path, label, spec, required=False):
    return {"path":path,"label":label,"spec":spec,"required":required}


CATALOG = {
    "characters": {
        "title":"新建角色素材", "target":"characters", "entry":"角色 → 新建 → 立绘与战斗素材 → 选择角色或 Boss 整包",
        "preview":"每张图会显示分配位置，保存后在角色详情核对立绘、头像及战斗素材。",
        "files":[material(spec["aliases"][0]+".png",spec["label"],
                          "{} × {} 推荐，透明图，{}".format(*spec["size"],spec["purpose"]),spec["required"])
                 for spec in SLOTS["characters"].values()], "cover":"portrait.png",
    },
    "bosses": {
        "title":"新建 Boss 素材", "target":"bosses", "entry":"Boss → 新建 → 立绘与战斗素材 → 选择角色或 Boss 整包",
        "preview":"主图用于战斗小人等场景。立绘和头像是独立位置，分别检查草稿预览。",
        "files":[material(spec["aliases"][0]+".png",spec["label"],
                          "{} × {} 推荐，透明图，{}".format(*spec["size"],spec["purpose"]),spec["required"])
                 for spec in SLOTS["bosses"].values()], "cover":"art.png",
    },
    "live2d": {
        "title":"Live2D 模型", "target":"characters", "entry":"角色或 Boss → 模型与动作 → 选择模型运行包。已有条目也可从 Live2D 模型区导入。",
        "preview":"入口与引用通过后，现场试播动作和表情、拖动位置，再应用。模型摆放用于管理器预览。",
        "sequence":[["编辑原件","在 Cubism 打开自己的 .cmo3 或 .can3。"],["导出","导出模型、贴图和需要的动作。"],
                    ["按入口打包","把 .model3.json 和它引用的文件一起放进 ZIP。"],["试播","导入后分别播放动作和表情。"]],
        "files":[material("runtime/simple.model3.json","模型入口","用自己的 Cubism 导出入口代替；文件名由你的模型决定。",True),
                 material("runtime/simple.moc3","模型本体","与入口配套的导出文件。",True),
                 material("runtime/simple.1024/texture_00.png","贴图","用入口登记的贴图，完整保留包括子目录在内的相对路径。",True),
                 material("runtime/motion/Scene.motion3.json","动作","入口 Motions 有引用时一并提供。可在模型预览里播放。"),
                 material("runtime/expression/half-open.exp3.json","表情","入口 Expressions 有引用时一并提供。"),
                 material("runtime/simple.cdi3.json","参数显示文件","入口引用时一并提供。其他物理等配套引用同理。"),
                 material("source/simple_t01.cmo3 与 .can3","源工程","编辑原件，可随 ZIP 一起归档。需要先在 Cubism 导出运行文件。")],
        "cover":"runtime/simple.1024/texture_00.png",
    },
    "actions": {
        "title":"角色与 Boss 动作", "target":"characters",
        "entry":"新建或继续向导 → 模型与动作 → 导入动作模板包。已有条目也可在普通动作页批量导入。",
        "preview":"确认每组帧数、尺寸、节奏后应用。保存后打开普通动作选中该组，可逐帧或循环播放。",
        "sequence":[["拆帧","把每个动作拆成同大小的透明 PNG。"],["对齐","脚底放在同一位置，按顺序给每张图编号。"],
                    ["分组","待机放 idle，攻击放 attack。"],["验证","每张保持 6 帧就是每张显示 0.1 秒。"]],
        "files":[material("actions/"+slot+"/0001.png …",label,
                          "同一动作组使用同尺寸透明 PNG，数字顺序播放。示例 384 × 384，脚底中心 192、334。")
                 for slot,label in ACTIONS.items()]+[material("extras/sheet-4x2.png","精灵图集备选","普通动作 → 导入 PNG 序列或图集，填写 4 列、2 行。")],
        "cover":"actions/attack/0003.png",
    },
    "ub": {
        "title":"UB 大招素材", "target":"characters", "entry":"新建或继续向导 → 技能与 UB → 导入 UB 模板包。",
        "preview":"素材铺好后在向导填写释放条件、命中帧、目标和倍率。先预演，保存后再进详细 UB 时间轴逐轨调整。",
        "sequence":[["整段背景","背景覆盖演出。技能名和镜头由向导生成。"],["开头入场","立绘切入与施放者逐帧动作分开。"],
                    ["命中帧","例如第 42 帧，特效与音效随首个命中一起出现。"],["后续效果","例如第 66 帧加盾，可继续添加结算点。"]],
        "files":[material(UB_FILES["background"],"背景","推荐 1200 × 416 的 PNG，铺满演出舞台。"),
                 material(UB_FILES["portrait"],"立绘切入","推荐 768 × 1024 透明 PNG。"),
                 material("ub/caster/0001.png …","施放者姿势","同尺寸透明 PNG，按编号铺到施放者轨道。示例 384 × 384。"),
                 material(UB_FILES["effect"],"命中特效","推荐 256 × 256 透明 PNG。放在命中特效轨道。"),
                 material(UB_FILES["sound"],"命中音效","16 位 PCM WAV。跟随首个命中帧。")],
        "cover":"ub/background.png",
    },
    "spine": {
        "title":"Spine 骨骼工程", "target":"characters",
        "entry":"条目 → 普通动作 → 骨骼动画工程 → 导入 Spine 或 Live2D。源工程和运行包分别选择对应 ZIP。",
        "preview":"检查归档、贴图和识别动作。可把工程导出的透明 PNG 序列放进动作模板，在战斗里使用。",
        "files":[material("source/spineboy-ess.spine","编辑源工程","对应编辑器中打开，保留原贴图依赖。"),
                 material("source/images/*.png","源工程分件","源工程里引用的拆分图。保留相对目录，与运行图集分开放。"),
                 material("export/spineboy-ess.json","运行骨骼","导出的骨骼和动作数据，也可用支持的 .skel。",True),
                 material("export/spineboy.atlas","图集说明","与骨骼 JSON、页图一起提交。",True),
                 material("export/spineboy.png","图集页图","图集中列出的所有 PNG 必须随包。",True)],
        "cover":"export/spineboy.png",
    },
    "pages": {
        "title":"页面、弹窗图片与文案", "target":"home",
        "entry":"页面编辑器 → 选页面和状态 → 点画布或在目录选图层 → 规格、样例与替换。",
        "preview":"对照正式版和草稿，检查裁切、宽窄布局或业务状态。文本从文字面板试填、应用。",
        "files":[material("background.png","页面背景","推荐比例取自目标模板，示例 1200 × 800。"),
                 material("panel.png","底板","优先透明 PNG。打开目标位置查看实际建议尺寸。"),
                 material("button.png","按钮图层","透明 PNG。只换当前按钮的外观。"),
                 material("copy.txt","固定文案","把内容复制进文字框。绑定字段在页面编辑器选择。")],
        "cover":"background.png",
    },
    "items": {
        "title":"装备、道具与图集", "target":"items",
        "entry":"装备与道具 → 条目 → 使用位置和状态 → 选择图层 → 查看规格并导入此处。",
        "preview":"核对该处的新图，同时对照同一装备的其他位置。整图集替换时先核对全部受影响引用。",
        "files":[material("item-icon.png","独立图标","示例 256 × 256 透明 PNG，推荐尺寸以该使用位置为准。"),
                 material("atlas-2x2.png","整张图集示意","用自己的整图集替换时保持原文件尺寸、单格位置和裁片。该示例用于理解分格。")],
        "cover":"item-icon.png",
    },
    "scenes": {
        "title":"冒险与黎明界素材", "target":"adventure",
        "entry":"素材库 → 导入文件 → 冒险或黎明界 → 在路线背景、节点素材、敌人或波次上选对应图片。",
        "preview":"把路线背景、场景和战斗敌人的图分别放入各自位置，再查看对应关卡或事件。",
        "files":[material("map.png","路线背景","示例 1200 × 800 PNG。以目标页面比例为准。"),
                 material("stage.png","关卡舞台","示例 1200 × 416 PNG。"),
                 material("enemy.png","敌人／波次小人","示例 384 × 384 透明 PNG。"),
                 material("event.png","事件插图","示例 768 × 512，绑定事件节点图片。")],
        "cover":"stage.png",
    },
    "audio": {
        "title":"音效与技能特效", "target":"assets",
        "entry":"素材库 → 导入文件，或在技能／UB 的事件轨道直接导入 WAV 或透明 PNG。",
        "preview":"音频先播放试听，特效在命中点预演。绑定到结算靠的是时间轴事件及帧号。",
        "files":[material("hit.wav","命中音效","16 位 PCM WAV，单声道或双声道，8–96 kHz。示例 44.1 kHz。"),
                 material("spark.png","特效贴图","推荐 256 × 256 透明 PNG。")],
        "cover":"spark.png",
    },
    "boss-script": {
        "title":"Boss 机制脚本", "target":"bosses",
        "entry":"Boss → 数值与配置 → 触发规则 → 导入 Boss 脚本。",
        "preview":"检查机制语法，在隔离对战用指定血量或回合验证。可以用同组可视化表单配置。",
        "files":[material("boss-rules.boss","机制文本","每行写触发器、阈值、=>、效果、数值和持续回合。")],
    },
}


def file_name(kind):
    return CATALOG[kind]["title"]+"模板.zip"


def instructions(kind):
    kit=CATALOG[kind]
    rows=["制作模板 · "+kit["title"],"",
          "① 解压 ZIP，按下列路径换入自己的资源。Live2D 与 Spine 工程保留导出时的相对路径。",
          "② "+kit["entry"],"③ "+kit["preview"],
          "④ 确认应用到草稿。由你在管理器确认正式发布。","",
          "文件 → 位置 → 规格"]
    rows.extend(f'{item["path"]} → {item["label"]} → {item["spec"]}' for item in kit["files"])
    if kind=="live2d":
        rows.extend(["","把自己的模型运行目录完整放进 ZIP，替换示例 runtime。源工程可选放在 source。",
                     "Cubism 导出说明 https://docs.live2d.com/en/cubism-editor-manual/export-moc3-motion3-files/"])
    if kind=="spine":
        rows.extend(["","示例源工程及分件取自 Esoteric Software。许可文件随包。正式制作请换成自己的资源。",
                     "官方示例 https://github.com/EsotericSoftware/spine-runtimes/tree/4.2/examples/spineboy"])
    if kit.get("sequence"):
        rows.extend(["","示例怎么跑",*(label+" → "+description for label,description in kit["sequence"])])
    return "\n".join(rows)


def sprite(slot, index):
    canvas=Image.new("RGBA",(384,384))
    draw=ImageDraw.Draw(canvas)
    bob=(0,-7,-12,-5,0,4,3,0)[index]
    y=274+bob
    left=192-(index%3-1)*6
    draw.ellipse((121,327,263,341),fill=(51,75,113,78))
    if slot=="death":
        draw.rounded_rectangle((106,274,259,333),20,fill="#416d9b",outline="#abcfe8",width=8)
        draw.ellipse((216,255,273,312),fill="#ecddab",outline="#204569",width=8)
    else:
        draw.line((left-25,y+21,164+(index%3)*6,334),fill="#2a4e73",width=19)
        draw.line((left+24,y+21,223-(index%3)*6,334),fill="#2a4e73",width=19)
        draw.rounded_rectangle((left-55,y-61,left+55,y+36),21,fill="#598ab8" if slot!="hurt" else "#ad6c85",
                               outline="#284865",width=7)
        draw.ellipse((left-47,y-125,left+47,y-42),fill="#ecddab",outline="#204569",width=7)
        draw.ellipse((left+9,y-94,left+21,y-82),fill="#253b58")
        if slot in ("attack","ub"):
            x=left+66+index*15
            draw.line((left+31,y-19,x+35,y-78+index*9),fill="#efc871",width=16)
            draw.ellipse((x+22,y-84+index*9,x+48,y-58+index*9),fill="#fbefb0")
    return canvas


def effect_image():
    canvas=Image.new("RGBA",(256,256))
    draw=ImageDraw.Draw(canvas)
    for radius,alpha in ((108,50),(77,90),(47,160)):
        draw.ellipse((128-radius,128-radius,128+radius,128+radius),outline=(255,203,95,alpha),width=10)
    draw.polygon([(128,10),(146,100),(242,128),(146,146),(128,246),(107,146),(12,128),(107,105)],fill="#fff4be")
    return png(canvas)


def hit_wav():
    output=BytesIO()
    with wave.open(output,"wb") as file:
        file.setparams((1,2,44100,0,"NONE","not compressed"))
        frames=(int(8000*math.exp(-index/3100)*math.sin(index*(.092-.0000035*index))) for index in range(12000))
        file.writeframes(b"".join(struct.pack("<h",sample) for sample in frames))
    return output.getvalue()


@lru_cache(maxsize=12)
def kit_files(kind):
    kit=CATALOG[kind]
    result={"从这里开始.txt":instructions(kind).encode("utf-8-sig")}
    if kind in SLOTS:
        for key, spec in SLOTS[kind].items():
            result[spec["aliases"][0]+".png"]=sample_image(spec["size"],key.upper())
    elif kind=="live2d":
        with ZipFile(SAMPLE) as file:
            result.update({name:file.read(name) for name in file.namelist() if not name.endswith("/")})
        source=ROOT/"content-studio/ub-acceptance/vendor-samples/simple_ja.zip"
        if source.is_file():
            with ZipFile(source) as file:
                result.update({"source/"+name:file.read(name) for name in file.namelist()
                               if Path(name).suffix in (".cmo3",".can3")})
    elif kind=="spine":
        sample=ROOT/"content-studio/ub-acceptance/vendor-samples/spineboy"
        for file in sample.rglob("*"):
            if not file.is_file():
                continue
            relative=file.relative_to(sample).as_posix()
            result[("source/" if file.suffix==".spine" else "")+relative]=file.read_bytes()
        pieces=ROOT/"studio-ui/vendor/spine-source-images"
        result.update({"source/images/"+file.name:file.read_bytes() for file in sorted(pieces.glob("*.png"))})
    elif kind=="actions":
        for slot in ACTIONS:
            for index in range(8):
                result[f"actions/{slot}/{index+1:04}.png"]=png(sprite(slot,index))
        sheet=Image.new("RGBA",(1536,768))
        for index in range(8):
            sheet.paste(sprite("attack",index),(index%4*384,index//4*384))
        result["extras/sheet-4x2.png"]=png(sheet)
    elif kind=="ub":
        result.update({UB_FILES["background"]:sample_image([1200,416],"UB STAGE"),
                       UB_FILES["portrait"]:sample_image([768,1024],"CUT-IN"),
                       UB_FILES["effect"]:effect_image(),UB_FILES["sound"]:hit_wav()})
        for index in range(8):
            result[f"ub/caster/{index+1:04}.png"]=png(sprite("ub",index))
    elif kind=="audio":
        result.update({"hit.wav":hit_wav(),"spark.png":effect_image()})
    elif kind=="boss-script":
        result["boss-rules.boss"]=b"# FORMAT: trigger threshold => effect amount turns\nhp_below 60 => shield 55 2\nturn 5 => attack_bonus 30 2\n"
    else:
        sizes={"background.png":[1200,800],"panel.png":[480,180],"button.png":[220,84],
               "item-icon.png":[256,256],"atlas-2x2.png":[512,512],"map.png":[1200,800],
               "stage.png":[1200,416],"enemy.png":[384,384],"event.png":[768,512]}
        for item in kit["files"]:
            name=item["path"]
            if name in sizes:
                result[name]=sample_image(sizes[name],Path(name).stem.upper())
        if kind=="pages":
            result["copy.txt"]="欢迎来到旅团。\n选择一个任务，或查看当前队伍。\n".encode()
        if kind=="items":
            sheet=Image.new("RGBA",(512,512))
            for i in range(4):
                square=Image.open(BytesIO(sample_image([256,256],"CELL "+str(i+1))))
                sheet.paste(square,(i%2*256,i//2*256))
            result["atlas-2x2.png"]=png(sheet)
    return result


@lru_cache(maxsize=12)
def zip_bytes(kind):
    stream=BytesIO()
    with ZipFile(stream,"w",ZIP_DEFLATED) as archive:
        for filename,raw in kit_files(kind).items():
            archive.writestr(filename,raw)
    return stream.getvalue()


def offline_book():
    nav="".join(f'<a href="#{kind}">{escape(kit["title"])}</a>' for kind,kit in CATALOG.items())
    sections=[]
    for kind,kit in CATALOG.items():
        rows="".join(
            f'<tr><td><code>{escape(file["path"])}</code></td><td>{escape(file["label"])}'
            f'{" · 必需" if file["required"] else ""}</td><td>{escape(file["spec"])}</td></tr>'
            for file in kit["files"])
        graphics=[]
        paths={"actions":["actions/idle/0001.png","actions/attack/0003.png","extras/sheet-4x2.png"],
               "ub":["ub/background.png","ub/caster/0003.png","ub/hit-effect.png"]}.get(kind,[kit.get("cover")])
        for path in paths:
            if not path or path not in kit_files(kind):
                continue
            image=Image.open(BytesIO(kit_files(kind)[path])).convert("RGBA")
            image.thumbnail((300,220),Image.Resampling.LANCZOS)
            data=base64.b64encode(png(image)).decode("ascii")
            graphics.append(f'<figure><img alt="{escape(path)}" src="data:image/png;base64,{data}"><figcaption>{escape(path)}</figcaption></figure>')
        journey=[
            ("准备","打开 ZIP，参考示例文件和下面的放置对照。"),
            ("导入",kit["entry"]),("预览",kit["preview"]),("应用","确认应用到草稿。正式游戏内容由你发布。"),
        ]
        flow="".join(f'<li><b>{index}　{label}</b><p>{escape(text)}</p></li>'
                     for index,(label,text) in enumerate(journey,1))
        sequence="".join(f'<li><b>{escape(label)}</b><p>{escape(text)}</p></li>' for label,text in kit.get("sequence",[]))
        timing="<h3>示例怎么跑</h3><ol class='example-flow'>"+sequence+"</ol>" if sequence else ""
        sections.append(f'<section id="{kind}"><h2>{escape(kit["title"])}</h2>'
                        f'<a class="button" download href="{quote(file_name(kind))}">下载此模板 ZIP</a>'
                        f'<ol>{flow}</ol><div class="figures">{"".join(graphics)}</div>{timing}'
                        f'<table><thead><tr><th>文件或目录</th><th>用在哪</th><th>规格</th></tr></thead>'
                        f'<tbody>{rows}</tbody></table></section>')
    return """<!doctype html><html lang="zh-CN"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>言灵旅团 · 素材导入手册</title>
<style>
body{margin:0;background:#edf4fa;color:#183552;font:16px/1.6 system-ui,sans-serif}
main{max-width:1080px;margin:auto;padding:24px}nav,.figures{display:flex;flex-wrap:wrap;gap:12px}
h1,h2{line-height:1.2}section{margin:24px 0;background:white;border:1px solid #cfdeeb;border-radius:12px;padding:20px}
a{color:#17568e}.button{display:inline-block;color:white;background:#255d93;text-decoration:none;border-radius:8px;padding:7px 14px}
ol{display:grid;grid-template-columns:repeat(4,minmax(0,1fr));padding:0;list-style:none;gap:10px}
ol li{position:relative;border:1px solid #d3e1ef;padding:12px;background:#f2f8fd;border-radius:8px}ol p{margin:4px 0}
ol li:not(:last-child):after{content:"→";position:absolute;right:-12px;top:12px;background:#fff;color:#265b8b;z-index:1}
figure{width:min(100%,300px);margin:0 0 12px}img{display:block;width:100%;height:170px;object-fit:contain;background:#e9f2fa}
figcaption,code{overflow-wrap:anywhere}table{width:100%;border-collapse:collapse}th,td{text-align:left;padding:8px;border-bottom:1px solid #d8e4ee;vertical-align:top}
@media(max-width:800px){main{padding:12px}ol{grid-template-columns:1fr}ol li:not(:last-child):after{content:"↓";top:auto;right:12px;bottom:-15px}}
</style></head><body><main><h1>言灵旅团 · 素材导入手册</h1><nav>""" + nav + "</nav>" + "".join(sections) + "</main></body></html>"


@lru_cache(maxsize=1)
def complete_archive():
    stream=BytesIO()
    with ZipFile(stream,"w",ZIP_DEFLATED) as archive:
        archive.writestr("从这里开始.html",offline_book())
        for key in CATALOG:
            archive.writestr(file_name(key),zip_bytes(key))
    return stream.getvalue()


def frame_list(files, folder):
    picks=[]
    marker="/"+folder+"/"
    for path in files:
        if marker not in "/"+path:
            continue
        split=("/"+path).split(marker,1)[-1]
        if "/" not in split and split.lower().endswith(".png"):
            match=re.fullmatch(r"(\d{1,4})\.png",split,re.I)
            if not match:
                raise ValueError("请用数字给动作帧编号 · "+path)
            picks.append((int(match[1]),path))
    picks.sort()
    if len({i for i,_ in picks})!=len(picks):
        raise ValueError("同一个动作里出现重复帧号 · "+folder)
    if len(picks)>180:
        raise ValueError("整包模板的同一动作最多 180 帧 · "+folder)
    frames=[path for _,path in picks]
    sizes={}
    for path in frames:
        try:
            sizes[path] = tuple(inspect_image(files[path])[1]["size"])
        except ValueError as error:
            raise ValueError(path + " · " + str(error)) from error
    if len(set(sizes.values()))>1:
        first = sizes[frames[0]]
        bad = [f"{path}（{size[0]} × {size[1]}）" for path,size in sizes.items() if size != first]
        raise ValueError(f"同一动作组要求 {first[0]} × {first[1]} px · {folder}；调整后重试：" + "、".join(bad))
    return frames,list(sizes[frames[0]]) if frames else []


def matching_file(files, name):
    matches=[path for path in files if path==name or path.endswith("/"+name)]
    if len(matches)>1:
        raise ValueError("包内有多个对应文件 · "+name)
    return matches[0] if matches else ""


def kit_plan(guide, stage, kind):
    files=guide.get_stage(stage)
    slots=[]
    if kind=="actions":
        for key,label in ACTIONS.items():
            frames,size=frame_list(files,"actions/"+key)
            slots.append({"key":key,"label":label,"files":frames,"size":size,"ticks":6})
    elif kind=="ub":
        for key,name in UB_FILES.items():
            path=matching_file(files,name)
            size=[]
            if path and key=="sound":
                try:
                    with wave.open(BytesIO(files[path]),"rb") as raw:
                        if raw.getsampwidth()!=2 or raw.getnchannels() not in (1,2) or not 8000<=raw.getframerate()<=96000 or not raw.getnframes():
                            raise ValueError("命中音效须为 16 位 PCM WAV，单声道或双声道，8–96 kHz")
                except (wave.Error,EOFError) as error:
                    raise ValueError("无法读取 ub/hit.wav") from error
            elif path:
                size=inspect_image(files[path])[1]["size"]
            slots.append({"key":key,"label":{"background":"背景","portrait":"立绘切入","effect":"命中特效","sound":"命中音效"}[key],
                          "files":[path] if path else [],"size":size})
        frames,size=frame_list(files,"ub/caster")
        slots.append({"key":"caster","label":"施放者姿势","files":frames,"size":size})
    else:
        raise ValueError("请选择动作包或 UB 素材包")
    if not any(slot["files"] for slot in slots):
        raise ValueError("没有找到模板文件，请按「文件 → 位置」检查目录和文件名")
    used = {file for slot in slots for file in slot["files"]}
    return {"stage":stage,"kind":kind,"slots":slots,"unassigned":[file for file in files if file not in used]}


def apply_actions(guide, doc, owner, body):
    certificate=kit_plan(guide,body["stage"],"actions")
    enabled=body["slots"]
    if not isinstance(enabled,dict) or not enabled or not set(enabled)<=ACTIONS.keys():
        raise ValueError("请选择要应用的动作")
    entry=doc.setdefault("motion",{}).setdefault(owner,{"clips":{},"skills":[]})
    for slot in certificate["slots"]:
        if slot["key"] not in enabled:
            continue
        if not slot["files"]:
            raise ValueError("该动作没有可用帧 · "+slot["label"])
        ticks=integer(enabled[slot["key"]],1,600,"每帧时长")
        width,height=slot["size"]
        tag="kit-"+slot["key"]
        frames=[{"asset":guide.load_asset(doc,{"stage":body["stage"],"file":file}),
                 "ticks":ticks,"pivotX":width//2,"pivotY":round(height*334/384)} for file in slot["files"]]
        entry["clips"][tag]={"frames":frames}
        entry.setdefault("slots",{})[slot["key"]]=tag


def load_ub_kit(guide,doc,stage):
    result={}
    for slot in kit_plan(guide,stage,"ub")["slots"]:
        if slot["files"]:
            assets=[guide.load_asset(doc,{"stage":stage,"file":file},audio=slot["key"]=="sound") for file in slot["files"]]
            result[slot["key"]]=assets if slot["key"]=="caster" else assets[0]
    return result


class ProductionKits:
    def __init__(self, guide):
        self.guide=guide

    def starter(self, body):
        kind=body["kind"]
        filename=file_name(kind)
        return self.guide.upload({"files":[{"name":filename,"data":base64.b64encode(zip_bytes(kind)).decode("ascii")}]})

    def inspect(self, body):
        return kit_plan(self.guide,body["stage"],body["kind"])

    def apply(self, body):
        from motion_rules import validate_motion
        from studio_motions import actor_details
        studio=self.guide.studio
        doc=studio.draft_doc()
        actor_details(body["owner"],doc)
        current = doc.get("motion",{}).get(body["owner"])
        if studio.reliable and "base" in body and body["base"] != current:
            from studio_reliable import merge_edit
            resolution=merge_edit({"动作":body["base"]},{"动作":body["slots"]},{"动作":current},body.get("decisions"))
            if resolution["动作"] == current:
                return doc
        apply_actions(self.guide,doc,body["owner"],body)
        validate_motion(doc["motion"],doc["assets"])
        return studio.save(doc)


if __name__=="__main__":
    parser=argparse.ArgumentParser()
    parser.add_argument("--output",type=Path,default=DESTINATION)
    output=parser.parse_args().output
    output.mkdir(parents=True,exist_ok=True)
    for key in CATALOG:
        (output/file_name(key)).write_bytes(zip_bytes(key))
    (output/"从这里开始.html").write_text(offline_book(),encoding="utf-8")
    (output/COMPLETE_NAME).write_bytes(complete_archive())
