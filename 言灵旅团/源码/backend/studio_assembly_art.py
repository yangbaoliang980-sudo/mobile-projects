"""Original, consistent illustration and motion for the offline assembly examples."""
from array import array
from io import BytesIO
import math
import wave

from PIL import Image, ImageColor, ImageDraw

from studio_asset_guide import png


def palette(value):
    base = ImageColor.getrgb(value)
    return base, tuple(min(255, v + 54) for v in base), tuple(max(18, v // 2) for v in base)


def sprite(size, colour, boss, action="idle", t=0, equipment=None):
    """Draw the same layered design in each pose, pivoting at the foot line."""
    base, light, shade = palette(colour)
    ink = "#14253e"
    trim = "#baf5ff" if boss else "#f8ca72"
    skin = "#a1d9eb" if boss else "#ffd5ae"
    stamp = Image.new("RGBA", (384, 384))
    d = ImageDraw.Draw(stamp)
    bounce = int(math.sin(t * math.tau) * (10 if action == "run" else 3))
    forward = int(math.sin(t * math.pi) * 38) if action in ("attack", "ub") else -int(16 * math.sin(t * math.pi)) if action == "hurt" else 0
    x, y = 192 + forward, 234 + bounce
    step = int(math.sin(t * math.tau) * 21) if action == "run" else 3
    d.ellipse((111, 322, 271, 351), fill=(16, 26, 54, 44))
    for sign in (-1, 1):
        knee = (x + sign * 26, y + 53)
        foot = (192 + sign * 36 + sign * step, 326)
        d.line([(x + sign * 19, y + 24), knee, foot], fill=ink, width=24, joint="curve")
        d.line([(x + sign * 19, y + 22), knee, foot], fill=shade, width=16, joint="curve")
        d.rounded_rectangle((foot[0] - 12, 314, foot[0] + 16, 334), radius=7, fill=base, outline=ink, width=4)
    d.polygon([(x-44, y-58), (x+22, y-52), (x+57, y+42), (x-64, y+49), (x-88-forward, y+15)],
              fill=shade, outline=ink, width=5)
    d.polygon([(x-38,y-50),(x+27,y-52),(x+34,y+29),(x-33,y+33)],fill=base,outline=ink,width=5)
    d.line([(x-31,y-39),(x,y+9),(x+25,y-38)],fill=trim,width=5)
    d.rounded_rectangle((x-34,y+15,x+36,y+30),radius=5,fill=ink)
    d.rectangle((x-5,y+14,x+7,y+29),fill=trim)
    d.ellipse((x-62, y-151, x+52, y-53), fill=ink)
    d.ellipse((x-56, y-147, x+46, y-57), fill=skin)
    d.polygon([(x-55,y-110),(x-37,y-147),(x+13,y-151),(x+48,y-119),
               (x+15,y-127),(x+2,y-109),(x-16,y-126)],fill=light,outline=ink,width=4)
    if boss:
        for sign in (-1,1):
            d.polygon([(x+sign*22,y-134),(x+sign*52,y-182),(x+sign*56,y-126)],fill=light,outline=ink,width=4)
        d.polygon([(x-38,y-106),(x+41,y-111),(x+27,y-75),(x-26,y-75)],fill=shade,outline=ink,width=4)
    for dx in (-24,15):
        d.ellipse((x+dx,y-103,x+dx+12,y-89),fill=ink)
        d.ellipse((x+dx+3,y-101,x+dx+8,y-96),fill=trim if boss else "#ffffff")
    if not boss:
        d.arc((x-7,y-87,x+14,y-70),0,160,fill=ink,width=3)
    reach = x+64+int(forward*.5)
    lift = 36 if action == "victory" else 0
    d.line([(x+24,y-39),(x+42,y-12),(reach,y-17-lift)],fill=ink,width=19,joint="curve")
    d.line([(x+25,y-38),(x+41,y-14),(reach,y-17-lift)],fill=light,width=12,joint="curve")
    if equipment == "shield":
        d.polygon([(reach-16,y-46),(reach+17,y-46),(reach+29,y-17),(reach,y+19),(reach-23,y-13)],
                  fill=shade,outline=trim,width=5)
        d.line([(reach+4,y-42),(reach-4,y-20),(reach+10,y-12),(reach+1,y+13)],fill=trim,width=4)
    elif equipment == "staff":
        d.line([(reach-25,y+61),(reach+19,y-78-lift)],fill=ink,width=11)
        d.line([(reach-25,y+61),(reach+19,y-78-lift)],fill=trim,width=5)
        d.ellipse((reach+4,y-94-lift,reach+34,y-64-lift),fill=light,outline=trim,width=4)
    else:
        d.line([(reach-39,y+28-lift),(reach+31,y-71-lift)],fill=ink,width=10)
        d.line([(reach-39,y+28-lift),(reach+31,y-71-lift)],fill=trim,width=5)
        d.polygon([(reach+23,y-78-lift),(reach+51,y-94-lift),(reach+41,y-64-lift)],fill="#e6f7ff",outline=ink,width=3)
    if action == "death":
        fallen = Image.new("RGBA", stamp.size)
        fallen.alpha_composite(stamp.rotate(int(t * 82),center=(192,319),resample=Image.Resampling.BICUBIC),(0,0))
        stamp = fallen
    if boss:
        stamp = stamp.transpose(Image.Transpose.FLIP_LEFT_RIGHT)
    return stamp.resize((size,size),Image.Resampling.LANCZOS)


def still(role, size, colour, boss, equipment):
    if role == "skill_icon":
        img = Image.new("RGBA",size)
        draw = ImageDraw.Draw(img)
        draw.ellipse((9,9,size[0]-10,size[1]-10),fill=palette(colour)[2],outline="#f8d491",width=5)
        x,y = size[0]//2,size[1]//2
        draw.polygon([(x,y-47),(x+14,y-14),(x+46,y),(x+14,y+13),(x,y+46),
                      (x-13,y+13),(x-45,y),(x-14,y-14)],fill="#ffe5a1")
        return png(img)
    img = sprite(768,colour,boss,"attack" if role=="attack" else "idle",.55,equipment)
    if role == "icon":
        return png(img.crop((225,151,529,455)).resize(size,Image.Resampling.LANCZOS))
    if role in ("portrait","ub-portrait"):
        portrait = Image.new("RGBA",size)
        img.thumbnail((size[0],size[1]))
        portrait.alpha_composite(img,((size[0]-img.width)//2,(size[1]-img.height)//2))
        return png(portrait)
    return png(img.resize(size,Image.Resampling.LANCZOS))


def stage_art(colour, boss):
    base, light, shade = palette(colour)
    img = Image.new("RGB",(1200,416))
    draw = ImageDraw.Draw(img)
    for y in range(img.height):
        fade = y / img.height
        draw.line((0,y,1200,y),fill=tuple(round(a+(b-a)*fade) for a,b in zip(shade,base)))
    for x in range(-40,1240,160):
        draw.polygon([(x,260),(x+18,98),(x+70,43),(x+118,116),(x+139,260)],
                     fill=shade,outline=light,width=3)
        draw.line([(x+30,232),(x+67,98),(x+110,218)],fill=light,width=4)
    draw.ellipse((45,255,1155,505),fill=base,outline=light,width=5)
    draw.ellipse((135,277,1065,466),outline=light,width=2)
    for x,y in ((94,51),(220,91),(314,40),(442,129),(665,58),(788,101),(966,33),(1098,132)):
        draw.polygon([(x,y-10),(x+4,y),(x,y+10),(x-4,y)],fill="#e8f6ff" if boss else "#ffe4aa")
    return png(img)


def flash(colour):
    img=Image.new("RGBA",(256,256))
    d=ImageDraw.Draw(img)
    for index in range(18):
        angle=index*math.tau/18
        p=[(128+math.cos(angle+shift)*radius,128+math.sin(angle+shift)*radius)
           for shift,radius in ((-.18,20),(0,115 if index%2==0 else 86),(.18,20))]
        d.polygon(p,fill=(*palette(colour)[1],220))
    d.ellipse((95,95,161,161),fill="#ffffff")
    return png(img)


def hit_audio(boss, style="hit"):
    output=BytesIO()
    rate=22050
    samples=array("h")
    frequency=140 if boss else 360
    if style=="chime":
        frequency *= 2
    for i in range(rate*2//5):
        t=i/rate
        value=(math.sin(t*math.tau*(frequency-90*t))*.60+math.sin(t*math.tau*(1260-700*t))*.21)
        samples.append(round(26000*value*math.exp(-14*t)*min(1,t*450)))
    with wave.open(output,"wb") as wav:
        wav.setparams((1,2,rate,len(samples),"NONE","not compressed"))
        wav.writeframes(samples.tobytes())
    return output.getvalue()
