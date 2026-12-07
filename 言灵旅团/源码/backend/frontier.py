"""Encounter parameters, copied into each admission for deterministic replay."""
import json
from pathlib import Path
STAGES = {
    "MOCK_P07_STAGE_002": ("观测塔", "失序校勘者", 185, 2, 0, "三阶段首领；留意蓄力，转阶段时可趁机释放 UB。"),
    "MOCK_P07_STAGE_003": ("回廊哨站", "回廊守卫", 112, 0, 0, "首轮第二次友方行动后蓄力，第三次结束时冲撞前排。突击必杀可打断，守护可挡。"),
    "MOCK_P07_STAGE_004": ("封印书库", "封印看守", 260, 3, 4, "每进入一个新阶段，首领每段攻击追加 4 点伤害。"),
    "MOCK_P07_STAGE_005": ("暮钟塔顶", "暮钟裁定者", 330, 4, 2, "转阶段提高伤害；第 5 回合起每段攻击另加 9 点。"),
}

# Keep the original catalogue address available to existing admission receipts.
LEGACY_STAGES = dict(STAGES)
EXPANSION = [
    ("苔径入口", "苔径巡卫", 290, 0, 0, False),
    ("溪谷石桥", "石桥守卫", 340, 0, 0, False),
    ("风铃林道", "林道巡卫", 390, 0, 0, False),
    ("古树前庭", "古树看守", 520, 4, 2, True),
    ("森境祭坛", "森境裁定者", 680, 5, 3, True),
    ("旧都外街", "外街守卫", 440, 0, 0, False),
    ("白石回廊", "回廊巡卫", 490, 0, 0, False),
    ("沉钟庭院", "庭院守卫", 550, 0, 0, False),
    ("王城门楼", "门楼看守", 760, 6, 3, True),
    ("星灯王座", "星灯裁定者", 940, 6, 4, True),
    ("月影栈道", "栈道巡卫", 600, 0, 0, False),
    ("残页长廊", "残页守卫", 660, 0, 0, False),
    ("镜湖阶庭", "镜湖巡卫", 720, 0, 0, False),
    ("霜纹门扉", "霜纹看守", 1020, 7, 4, True),
    ("月冠高台", "月冠裁定者", 1240, 8, 4, True),
    ("天穹阶梯", "阶梯守卫", 790, 0, 0, False),
    ("星尘回廊", "星尘巡卫", 860, 0, 0, False),
    ("终章前庭", "前庭守卫", 930, 0, 0, False),
    ("终界封门", "终界看守", 1420, 9, 5, True),
    ("天穹书座", "终章裁定者", 1700, 10, 5, True),
]
BOSS_IDS = {"MOCK_P07_STAGE_002", "MOCK_P07_STAGE_004", "MOCK_P07_STAGE_005"}
for index,(name,enemy,hp,bonus,phase,boss) in enumerate(EXPANSION,6):
    sid=f"MOCK_P07_STAGE_{index:03d}"
    if boss:BOSS_IDS.add(sid)
    guide=(f"三阶段首领；基础追加 {bonus} 点，每转阶段追加 {phase} 点。"
           +(f"第 5 回合起每段另加 {6+index//5} 点。" if index%5==0 else "")
           if boss else "普通守卫；首轮攻击较重，按编队顺序轮流完成词卡行动。")
    STAGES[sid]=(name,enemy,hp,bonus,phase,guide)

# --- A1 真实波次（官方对应 #30）------------------------------------------------
# 波数只来自真实关卡配置：首领关读 P06 首领阶段图的阶段数（真实 3 阶段：
# 校勘 / 散页 / 终句）；普通关的真实配置里没有波次字段，返回 None，
# 前端据此不显示 wave，仍只显示「回合 N」。绝不写死 wave 1/1。
BOSS_GRAPH_FILE=Path(__file__).resolve().parent/'economy'/'P21_LocalSave_V0.1'/'sources'/'P18'/'upstream'/'P06'/'content'/'enemies'/'boss_phase_graph.json'
def boss_phase_total():
    """真实 P06 首领阶段图里的阶段数；文件缺失或损坏时返回 0（视为没有真实配置）。"""
    try:
        graph=json.loads(BOSS_GRAPH_FILE.read_text(encoding='utf-8'))
    except (OSError,ValueError):
        return 0
    phases=graph.get('phases') if isinstance(graph,dict) else None
    return len(phases) if isinstance(phases,list) else 0
def wave_total(stage_id):
    """The current campaign has no sequential enemy waves."""
    return None

def encounter(stage_id):
    name, enemy, hp, bonus, phase, guide = STAGES[stage_id]
    total=boss_phase_total() if stage_id in BOSS_IDS else 0
    result=dict(name=name, enemy=enemy, hp=hp, bonus=bonus, phase_bonus=phase, stage_id=stage_id,
                phase_total=total,wave_total=0,
                late_bonus=(9 if stage_id.endswith("005") else 6+int(stage_id[-3:])//5 if int(stage_id[-3:])>=10 and int(stage_id[-3:])%5==0 else 0), guide=guide)

    from boss_pressure import campaign_profile
    result.update(campaign_profile(stage_id))
    from builtin_content import campaign_encounter
    return campaign_encounter(result, stage_id)
