"""Read-only item artwork contracts for the desktop content manager."""
from functools import lru_cache
from math import floor

from equipment_system import CATALOG, EQUIP_UPGRADE_MAX_LEVEL, MATERIALS, UNIQUE_IDENTITIES
from labyrinth import PERMANENT_SHOP, RELICS
from studio_template_media import marker


def state(key, title, **data):
    return {"id":key,"label":title,**data}


READY = (state("normal","常规"),)
SLOTS = (
    state("equipped","已穿戴"), state("empty","空槽",empty=True),
)
SHOP = (
    state("available","可购买"), state("sold-out","售罄",sold=True),
    state("insufficient","金币不足",insufficient=True),
)
BUY = (*SHOP, state("removed","商品已下架",blank=True))
REL_BOOK = (
    state("owned","已收集"), state("unowned","未获得",unowned=True),
    state("selected","当前选中",selected=True), state("stacked","本局叠加",count=2),
)


def usage(key, template, title, method, call, profile, states=READY, **data):
    site = marker(method, call)
    if not site:
        raise ValueError(f"物品素材引用未找到：{title} / {method}")
    return {"id":key,"template":template,"label":title,"site":site,"profile":profile,"states":states,**data}


@lru_cache(maxsize=1)
def contracts():
    level = (state("base","未强化",level=1),state("upgrade","可继续强化",level=2),
             state("max","强化满级",level=EQUIP_UPGRADE_MAX_LEVEL))
    locations = lambda *rows: [usage(*row) for row in rows]
    gear = locations(
        ("rank-slot","growth.rank","角色培养 · Rank 装备槽","DrawCharacterTrainingNative","EquipmentPageIcon","equipment",SLOTS),
        ("legacy-slot","growth.inventory","兵装 · 装备槽","DrawEquipmentPage","EquipmentPageIcon(box","equipment",SLOTS),
        ("backpack","growth.equipment-slot","装备库存 · 选择装备","DrawEquipmentPageOverlay","EquipmentPageIcon(new Rect(15","equipment-stock"),
        ("equipment-detail","growth.inventory","装备详情","DrawEquipmentPageDetail","EquipmentPageIcon","equipment",level),
        ("equipment-strengthen","growth.equipment-strengthen","装备强化 · 详情","DrawEquipmentPageOverlay","EquipmentPageIcon(new Rect(230","equipment",level),
        ("recipe","growth.recipe","获取方法 · 装备配方","DrawEquipmentRecipe","EquipmentPageIcon(rootBox","equipment"),
        ("craft-result","growth.craft-confirm","装备制作确认 · 产出","DrawEquipmentCraftConfirmation","EquipmentPageIcon(new Rect(281","equipment"),
        ("future-rank","growth.future-rank","未来 Rank 装备清单","DrawFutureRanks","EquipmentPageIcon","equipment",SLOTS),
        ("rank-summary","growth.next-rank-summary","晋升总览 · 装备需求","DrawNextRankSummary","EquipmentPageIcon","equipment",SLOTS),
        ("rank-choices","growth.future-rank-choice","未来 Rank · 装备选择","DrawFutureRankChoices","EquipmentPageIcon","equipment"),
    )
    consumed = locations(
        ("recipe-material","growth.recipe","装备配方 · 消耗装备","DrawEquipmentRecipe","EquipmentPageIcon(box,material","equipment"),
        ("craft-material","growth.craft-confirm","装备制作确认 · 消耗装备","DrawEquipmentCraftConfirmation","EquipmentPageIcon(new Rect(280","equipment"),
    )
    drops = locations(
        ("stage-reward","adventure.stage-detail","关卡详情 · 可能掉落","StageDialog","EquipmentPageIcon(r,drops[i]","equipment"),
        ("drop-detail","adventure.stage-detail","关卡详情 · 掉落说明","DrawStageInfo","EquipmentPageIcon","equipment"),
        ("battle-reward","battle.rewards","战斗结算 · 掉落","DrawReceiptItem","EquipmentPageIcon","receipt"),
    )
    materials = {
        "stat-stone":"属性原石","enhancement-crystal":"远征强化晶石","craft-fragment":"装备合成碎片",
        "memory-shard":"角色记忆碎片","gacha-ticket":"冒险扭蛋券",
    }
    rewards = usage("battle-reward","battle.rewards","战斗结算 · 材料奖励","DrawReceiptItem","drop.name","material-receipt")
    recipes = usage("recipe-cost","growth.recipe","装备配方 · 消耗材料","RecipeMaterialNode","GrowthMaterialArt","material-cost")
    crates = usage("dawn-chest","dawn.chests","黎明界 · 宝箱与获得物品","DrawMazeChests","loot[i]","loot")
    warehouse = usage("material-warehouse","dawn.inventory","黎明界 · 远征材料仓库","DrawMazeInventory","MazeRun","stock-text")
    material_uses = {
        "stat-stone":[rewards,recipes,crates,warehouse],
        "enhancement-crystal":[rewards,crates,warehouse],
        "craft-fragment":[rewards,recipes,crates,warehouse,
                          usage("craft-fragment","growth.craft-confirm","装备制作确认 · 锻造碎片","DrawEquipmentCraftConfirmation","GrowthMaterialArt","material-cost")],
        "memory-shard":[rewards,dict(recipes,states=tuple(state("member-"+str(index),name,character=index)
                        for index,name in enumerate(("佩可莉姆","可可萝","凯露","日和","优衣","怜","真步")))),crates,warehouse],
        "gacha-ticket":[usage("gacha-balance","home.gacha","记忆召唤 · 冒险扭蛋机会","DrawRecruitLobby","冒险扭蛋机会","stock-text")],
    }
    relic_cards = locations(
        ("relic-book","dawn.relic-book","遗物图鉴 · 网格","DrawMazeRelicBook","DawnRelicTile(r,key","relic-tile",REL_BOOK),
        ("relic-detail","dawn.relic-book","遗物图鉴 · 详情","DrawMazeRelicBook","DawnRelicTile(new Rect(764","relic-tile",REL_BOOK[:2]),
        ("relic-choice","dawn.relic-choice","遗物节点 · 选择卡片","DrawMazeRelicCard","DawnItem","relic-choice"),
    )
    relic_shop = locations(
        ("dawn-shop","dawn.shop","黎明界商店 · 货架","DrawTemplateDawnShop","TemplateRelicKey","relic-tile",SHOP),
        ("buy-confirm","dawn.buy","黎明界商店 · 购买确认","DrawTemplateDawnBuy","TemplateRelicKey","relic-tile",BUY),
    )
    permanent = locations(
        ("permanent-shop","dawn.permanent-shop","黎明界 · 永久商店","DrawTemplatePermanentShop","DrawAuthoredTemplate","permanent-icon",SHOP),
        ("permanent-buy","dawn.permanent-buy","黎明界 · 永久商店确认","DrawTemplatePermanentBuy","DrawAuthoredTemplate","stock-text",BUY),
    )
    records = {}
    for item in CATALOG.values():
        ident = item["item_id"]
        locations_for_item = [*gear]
        if item["rank"]<3:
            locations_for_item += consumed
        if item["rank"]==1:
            locations_for_item += drops
        records["gear:"+ident] = {"id":"gear:"+ident,"label":item["name"],"category":"装备","nativeId":ident,
                                 "glyph":item["glyph"],"rank":item["rank"],"slot":item["slot"],"uses":locations_for_item}
    for index,(character,(label,_,glyph)) in enumerate(UNIQUE_IDENTITIES.items()):
        ident = "unique:"+character
        records[ident] = {"id":ident,"label":label,"category":"专属装备","glyph":glyph,"uniqueIndex":index,
                          "rank":3,"nativeId":character,"uses":[
            usage("unique","growth.unique","培养 · 专属装备","DrawUniqueMarker","GrowthItemArt","unique",
                  (state("unlocked","已解锁"),state("locked","未解锁",empty=True))),
            usage("unique-sp","growth.sp","培养 · 专武 SP","DrawUniqueMarker","GrowthItemArt","unique",
                  (state("available","可强化"),state("applied","已强化",sp=True))),
        ]}
    sold_materials = {row["name"] for row in PERMANENT_SHOP}
    for key,label in materials.items():
        if label not in MATERIALS:
            raise ValueError(f"项目材料清单已变化：{label}")
        ident = "item:"+key
        index = next((i for i,row in enumerate(PERMANENT_SHOP) if row["name"]==label),None)
        records[ident] = {"id":ident,"nativeId":key,"label":label,"category":"道具材料",
                          "shopIcon":("training","strength","shield","journal")[min(index,3)] if index is not None else None,
                          "uses":[*material_uses[key],*(permanent if label in sold_materials else [])]}
    for key,row in RELICS.items():
        ident = "relic:"+key
        records[ident] = {"id":ident,"nativeId":key,"label":row["name"],"category":"黎明界遗物","stars":row["stars"],"description":row["description"],
                          "points":row["points"],"series":row["series"],"uses":[
                              *relic_cards[:2],*(relic_cards[2:]+relic_shop if row["price"] else [])]}
    records["item:connection-sign"] = {"id":"item:connection-sign","nativeId":"sign","label":"角色连接印记",
                                      "category":"道具材料","uses":[*relic_shop,
        usage("dawn-event","dawn.event","黎明界 · 连接印记事件","DrawDawnEvent","DawnItem","relic-choice")]}
    for key,title,template,method,call,profile in (
        ("training-token","训练代币","home.main","DrawTrainingToken","DrawCircle","training-token"),
        ("dawn-coins","远征金币","dawn.event","DawnReward","kind==","dawn-coins"),
        ("dawn-treasure","宝箱","dawn.challenge","DawnReward","chest","dawn-treasure"),
    ):
        ident = "item:"+key
        records[ident] = {"id":ident,"nativeId":key,"label":title,"category":"道具材料","uses":[
            usage("main-icon",template,title+" · 图标",method,call,profile)]}
    return records


def art_parts(item, where, variant, media):
    """Build the visible tile from the same drawing inputs as its source method."""
    parts = []

    def layer(key, title, kind, rect, method=None, **data):
        parts.append({"id":key,"label":title,"kind":kind,"rect":rect,
                      "site":marker(method) if method else where["site"],**data})

    def text(key,title,value,rect,size=17,color="#1d395c"):
        layer(key,title,"text",rect,text=value,size=size,color=color)

    def color(key,title,rect,value,method=None,radius=0):
        layer(key,title,"color",rect,method,color=value,radius=radius)

    def sprite(key,title,rect,asset,method=None,fallback=None):
        layer(key,title,"image",rect,method,asset=asset,fallback=fallback)

    def frame(rank=1,empty=False):
        palette = ("#8c99ad","#d19459","#c2d4e6","#f2c247")
        layer("frame","装备品级框","equipment-frame",[0,0,120,120],"MakeEquipmentFrame",
              color="#d9e0eb" if empty else "#fffaeb",border=palette[0 if empty else rank])

    def equip_icon(item_glyph, empty, slot):
        choice = {"剑":1,"杖":2,"甲":4,"戒":5,"符":6}
        if empty:
            item_glyph = {"weapon":"剑","armor":"甲","accessory":"符"}[slot]
        fallback = {"kind":"text","value":item_glyph,"size":38}
        if item_glyph in choice:
            sprite("art","装备图标",[10,9,100,86],
                   media.file(f"Equipment/equip-{choice[item_glyph]:02d}",marker("VisualEquipIcon")),
                   "EquipmentPageIcon",fallback)
        elif item_glyph in ("靴","券"):
            layer("art","装备图形","boot" if item_glyph=="靴" else "voucher",[10,9,100,86],
                  "DrawBootItemArt" if item_glyph=="靴" else "DrawVoucherItemArt")
        else:
            text("art","装备字形",item_glyph,[10,9,100,86],38)

    def growth_art(index,rect, fallback=None):
        sprite("art","成长道具图集切片",rect,media.file("Equipment/growth-items-v1",marker("GrowthItemArt"),
               uv=[(index%4)/4,1-(floor(index/4)+1)/3,.25,1/3]),"GrowthItemArt",fallback)

    def relic_art(rect):
        art = media.variants["relics"].get(item["nativeId"],media.variants["relics"]["sign"])
        sprite("art","遗物图集切片",rect,art,"DawnItem")

    profile, key = where["profile"], item["nativeId"]
    if variant.get("blank"):
        text("caption","下架文字","商品已下架",[0,0,120,120],16)
    elif profile=="equipment-stock":
        sprite("button","库存按钮底板",[0,32,120,56],media.file("LiveBattle/common_btn_middle_sub",marker("Tile")))
        first = len(parts)
        frame(item["rank"]);equip_icon(item["glyph"],False,item["slot"])
        text("rank","品级","★"*item["rank"],[4,93,112,22],16)
        for part in parts[first:]:
            x,y,w,h = part["rect"]
            part["rect"] = [4+x*.42,35+y*.42,w*.42,h*.42]
        text("caption","库存名称",item["label"]+" · 品级 "+str(item["rank"]),[57,37,62,24],12)
        text("quantity","库存数量","空闲 1 / 持有 1",[57,62,62,16],10)
    elif profile in ("equipment","receipt","unique"):
        empty = variant.get("empty",False)
        frame(item["rank"],empty)
        if profile=="unique":
            growth_art(item["uniqueIndex"],[4,2,112,95],{"kind":"text","value":item["glyph"],"size":38})
        else:
            equip_icon(item["glyph"],empty,item["slot"])
        label = ("SP 完成" if variant.get("sp") else "SP") if where["id"]=="unique-sp" else (
            "未解锁" if empty else "Lv.1") if profile=="unique" else ("未装备" if empty else "★"*item["rank"])
        text("rank","槽位与等级",label,[4,93,112,22],16)
        if profile=="receipt":
            text("amount","掉落数量","×1",[70,89,40,25],17)
    elif profile in ("material-receipt","material-cost"):
        frame()
        atlas = {"stat-stone":7,"enhancement-crystal":8,"craft-fragment":9}
        if key in atlas:
            fallback = None if profile=="material-receipt" else {"kind":"text","value":"石" if key=="stat-stone" else "晶","size":30}
            growth_art(atlas[key],[8,8,104,89],fallback)
        elif profile=="material-cost":
            face=media.variants["home"][variant.get("character",2)]["face"]
            sprite("art","当前角色头像",[8,8,104,89],face,"GrowthMaterialArt")
        else:
            layer("art","记忆碎片圆形图案","memory-orb",[8,8,104,89],"DrawReceiptItem")
        if profile=="material-receipt":
            text("amount","掉落数量","×1",[72,89,35,25],17)
        else:
            text("caption","材料名称",item["label"],[0,101,120,19],13)
    elif profile in ("relic-tile","relic-choice"):
        if profile=="relic-tile":
            color("frame","遗物图标外框",[0,0,120,120],"#dcae53" if variant.get("selected") else "#bdc9e0","DawnRelicTile",6)
            color("surface","遗物图标底色",[5,5,110,110],"#2b3b78","DawnRelicTile")
            relic_art([7,7,106,106])
            if item.get("stars"):
                text("stars","遗物星级","★"*item["stars"],[7,4,106,22],16,"#e5bd55")
                color("series-badge","系列点数底色",[4,95,32,22],
                      {"guard":"#8ddac3","acceleration":"#6ab4dc","critical":"#d67997"}.get(item["series"],"#e1ba5a"))
                text("series","系列点数",f"+{item['points']}",[4,95,32,22],15)
            if variant.get("sold") and where["id"]!="dawn-shop":
                text("status","售罄状态","SOLD OUT",[3,94,114,23],14,"#fff")
            if variant.get("unowned"):
                text("status","图鉴状态","未获得",[62,96,55,22],12,"#fff")
            if variant.get("count"):
                text("quantity","叠加数量",f"×{variant['count']}",[78,5,36,22],14,"#fff")
            if where["id"]=="dawn-shop":
                for part in parts:
                    x,y,w,h = part["rect"]
                    part["rect"] = [4+x*.36,10+y*.54,w*.36,h*.54]
                parts.insert(0,{"id":"shelf","label":"商品卡底板","kind":"color","rect":[0,0,120,120],
                                "site":where["site"],"color":"#d2d9e3" if variant.get("sold") else "#fafafa","radius":7})
                text("title","商品名",item["label"],[48,8,68,26],13)
                text("description","商品说明","已购买" if variant.get("sold") else item.get("description","随机招募一名伙伴"),
                     [48,34,68,45],10)
                sprite("button","购买按钮底板",[6,83,108,28],media.file("LiveBattle/common_btn_middle_sub",marker("Tile")))
                text("status","购买状态","SOLD OUT" if variant.get("sold") else "查看商品",[6,83,108,28],12)
        else:
            relic_art([0,0,120,110])
    elif profile=="permanent-icon":
        sprite("art","商店商品图标",[12,7,96,80],media.file("HomeDock/"+item["shopIcon"],marker("Stamp")))
        text("caption","商店商品名称",item["label"],[6,87,108,29],14)
    elif profile in ("stock-text","loot"):
        if profile=="stock-text":
            sprite("surface","条目底板",[0,31,120,58],media.file("LiveBattle/common_btn_middle_sub",marker("Tile")))
            caption = ("售罄" if variant.get("sold") else "资源不足" if variant.get("insufficient") else item["label"])
            text("caption","条目文字",caption,[5,35,110,50],14)
        else:
            color("frame","奖励底板",[0,0,120,120],"#fcf6e8",radius=8)
            sprite("trim","奖励金边",[0,0,120,120],media.file("Lobby/gilt",marker("Sheet")))
            text("art","宝箱汇总的菱形字形","◆",[6,7,108,53],38,"#d9ab4d")
            text("caption","奖励名称",item["label"],[6,61,108,43],16)
    elif profile=="dawn-treasure":
        color("panel","宝箱图案",[8,26,104,49],"#334f8a",radius=7)
        color("lid","宝箱箱盖",[8,26,104,6],"#e3b55a")
        color("lock","宝箱束带",[54,26,12,49],"#e3b55a")
    elif profile in ("dawn-coins","training-token"):
        layer("art","金币图案" if profile=="dawn-coins" else "训练代币图案",
              "coin" if profile=="dawn-coins" else "training-token",[8,8,104,104])
    if variant.get("empty") and profile=="equipment":
        return [dict(part,itemBound=False) for part in parts]
    return parts


def identity(item, use, layer):
    return f"{item}/{use}/{layer}"
