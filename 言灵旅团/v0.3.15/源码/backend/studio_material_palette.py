"""Recolor a sampled material while retaining the drawing's original alpha and shading."""
from base64 import b64encode
from colorsys import hsv_to_rgb, rgb_to_hsv
import re

from PIL import Image

from content_runtime import integer
from studio_rig2d import encode


def color(value):
    if not isinstance(value,str) or not re.fullmatch('#[0-9a-fA-F]{6}',value):
        raise ValueError("请使用六位十六进制颜色")
    return [int(value[i:i+2],16)/255 for i in (1,3,5)]


def paint(raw, *, rect, sample, target, tolerance, strength):
    rgb = raw.convert('RGBA')
    if rgb.width*rgb.height>4_000_000:
        raise ValueError("请先选一张 400 万像素以内的分件 PNG")
    if not isinstance(rect,list) or len(rect)!=4:
        raise ValueError("请给出本次改色的范围")
    left=integer(rect[0],0,rgb.width-1,"左边界")
    top=integer(rect[1],0,rgb.height-1,"上边界")
    right=integer(rect[2],left+1,rgb.width,"右边界")
    bottom=integer(rect[3],top+1,rgb.height,"下边界")
    band=integer(tolerance,5,80,"取色范围")/360
    opacity=integer(strength,1,100,"换色强度")/100
    base_h,base_s,base_v=rgb_to_hsv(*color(sample))
    new_h,new_s,new_v=rgb_to_hsv(*color(target))
    if base_s<.06:
        raise ValueError("请在要调整的材质上取一个带色样本")
    mapped={}
    pixels=rgb.load()
    changed=0
    for y in range(top,bottom):
        for x in range(left,right):
            r,g,b,alpha=pixels[x,y]
            if not alpha:
                continue
            key=(r,g,b)
            if key not in mapped:
                h,s,v=rgb_to_hsv(r/255,g/255,b/255)
                delta=(h-base_h+.5)%1-.5
                distance=abs(delta)
                rgb_match=s>=max(.055,base_s*.32) and distance<band
                if rgb_match:
                    weight=opacity if distance<band*.55 else opacity*(band-distance)/(band*.45)
                    hue=(new_h+delta*.68)%1
                    sat=max(0.,min(1.,new_s+s-base_s))
                    val=max(0.,min(1.,v*new_v/max(.12,base_v)))
                    tinted=hsv_to_rgb(hue,sat,val)
                    mapped[key]=tuple(round(value+(dest*255-value)*weight) for value,dest in zip(key,tinted))
                else:
                    mapped[key]=key
            candidate=mapped[key]
            if candidate!=key:
                changed+=1
                pixels[x,y]=(*candidate,alpha)
    return rgb,changed


def preview(local,doc,body):
    name=body.get('asset')
    item=doc['assets'].get(name,{})
    if not item.get("file","").endswith(".png"):
        raise ValueError("请选择这份制作稿内的一张透明 PNG")
    with Image.open(local.draft.parent/'blobs'/item['file'],formats=('PNG',)) as raw:
        drawn,count=paint(raw,rect=body.get('rect'),sample=body.get('sample'),target=body.get('target'),
                          tolerance=body.get('tolerance'),strength=body.get('strength'))
    return dict(image=b64encode(encode(drawn)).decode(),amount=count,asset=name,width=drawn.width,height=drawn.height)
