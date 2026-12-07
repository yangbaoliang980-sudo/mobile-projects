using System;
using System.Globalization;
using System.Linq;
using Newtonsoft.Json.Linq;
using UnityEngine;

public partial class Brigade {
 JObject BattleHudTemplateData(Frame frame,bool sample=false){
  var bossState=frame?.boss_pressure;
  var units=frame?.units??Array.Empty<Unit>();
  var enemy=units.FirstOrDefault(u=>u.side=="ENEMY");
  var traits=frame?.enemy_traits;
  var intentions=BattleIntents(frame);
  string progress=bossState!=null&&bossState.phase>0?"首领阶段 "+bossState.phase+(bossState.total>0?"/"+bossState.total:""):
   frame!=null&&frame.wave_total>0&&frame.wave>0?"波次 "+frame.wave+"/"+frame.wave_total:"";
  string intent=string.Join("\n",intentions.Select(item=>{
   string targets=item.IsSweep?"":string.Join("、",units.Where(unit=>(item.target_ids??Array.Empty<string>()).Contains(unit.unit_id)).Select(CharacterTitle));
   string scope=item.IsSweep?"全体攻击 · ":item.IsArea?"多目标攻击 · ":"";
   return scope+item.label+(targets!=""?" → "+targets:"")+(item.base_amount>0?" · 基础 "+item.base_amount+"×"+Mathf.Max(1,item.hit_count):"");
  }));
  var last=frame?.boss_turn;
  if(last!=null&&last.turn<frame.turn){
   var hits=last.hits??Array.Empty<EnemyHit>();
   int loss=hits.Sum(hit=>hit.hp_loss),absorbed=hits.Sum(hit=>hit.absorbed);
   string result=hits.Length>0?"扣血 "+loss+(absorbed>0?" · 护盾吸收 "+absorbed:""):
    last.action_kind=="ENTRY_WAIT"||last.skill_id=="MOCK_P06_SKILL_ENTRY_WAIT"?"转阶段整备":last.action_kind=="CHARGE"?"蓄势":"未造成伤害";
   if(hits.Length==1){
    var target=units.FirstOrDefault(unit=>unit.unit_id==hits[0].target_id);
    if(target!=null)result=CharacterTitle(target)+" "+result;
   }
   intent+=(intent.Length>0?"\n":"")+"上轮敌方 · "+result;
  }
  bool hp=bossState!=null&&enemy!=null;
  string pressure="";
  if(bossState!=null){
   string defense=bossState.frost_core_damage>0?"冰核暴露 · 下一击追加 "+bossState.frost_core_damage:
    bossState.fracture_bonus>0?"追击窗口 · 直击 +"+bossState.fracture_bonus+"%":
    bossState.armour>0?"护甲减伤 "+bossState.armour+"%":"护甲已破";
   int threshold=bossState.phase==1?60:bossState.phase==2?30:0;
   string phase=threshold>0?"下次转阶段 "+threshold+"%":"终章";
   string rage=frame.turn<bossState.enrage_turn?"狂暴倒计时 "+(bossState.enrage_turn-frame.turn)+" 回合":"攻击倍率 "+bossState.boost+"%";
   pressure=defense+"　·　"+phase+"　·　"+rage;
  }
  return new JObject{
   ["turn"]=frame?.turn??1,["stage"]=sample?"1-1 中央广场":ActiveStageLabel(),["progress"]=progress,["hasProgress"]=progress!="",
   ["hasTraits"]=traits?.Length>0,["traits"]="敌方特性 · "+string.Join("  ·  ",traits?.Select(t=>t.tag)??Enumerable.Empty<string>()),
   ["traitNotes"]=string.Join("；",traits?.Select(t=>t.note)??Enumerable.Empty<string>()),
   ["intent"]=sample&&string.IsNullOrEmpty(intent)?"普通攻击 → 当前前排":intent,
   ["relicLabel"]=relicPanel?"收起遗物":"遗物效果",["relicEnabled"]=!busy||relicPanel,["menuEnabled"]=!busy||undoWindow||fxBefore!=null,
   ["boss"]=bossState!=null,["bossHasHp"]=hp,["bossHp"]=hp?enemy.hp/(float)Mathf.Max(1,enemy.max_hp):0,
   ["bossFractured"]=bossState?.fracture_bonus>0,
   ["bossName"]=bossState==null?"":bossState.name+" · 第 "+bossState.phase+" 阶段"+(enemy!=null?"　HP "+enemy.hp+" / "+enemy.max_hp:""),
   ["bossState"]=pressure,
   ["speedEnabled"]=!busy&&presentationMotion!="none"&&presentationMotion!="reduced",["speedName"]=doubleSpeed?"2×":"1×"
  };
 }
 JObject BattleMenuTemplateData(bool sample=false){
  var units=new JArray((session?.frame?.units??Array.Empty<Unit>()).Where(unit=>unit.side=="PLAYER").Select(unit=>{
   int charge=session.charge!=null&&session.charge.TryGetValue(unit.unit_id,out var value)?value:0;
   return new JObject{["id"]=unit.unit_id,["character"]=unit.definition_id,["name"]=CharacterTitle(unit),
    ["position"]=new JArray(FormationColumn(BattleSlot(unit))*109,0,1,1),
    ["life"]=unit.hp/(float)Mathf.Max(1,unit.max_hp),["charge"]=charge/10f};
  }));
  if(sample&&units.Count==0)units.Add(new JObject{["id"]="sample",["character"]=Skins[0].member,
   ["name"]=heroNames[0],["position"]=new JArray(0,0,1,1),["life"]=1,["charge"]=.4f});
  return new JObject{["stage"]=sample?"1-1 中央广场":ActiveStageLabel(),["units"]=units,
   ["speed"]=doubleSpeed?"演出速度 · 2 倍":"演出速度 · 1 倍",["ready"]=!busy};
 }
 JObject BattleLeaveTemplateData(){
  return new JObject{["ready"]=!busy,["button"]=busy?"正在退出…":"确认退出",["error"]=notice!=""};
 }
 bool BattleTemplateAction(string action){
  switch(action){
   case "battle-relics.active":relicDetailTab=0;templateScroll.Remove("battle.relics/lines");return true;
   case "battle-relics.recent":relicDetailTab=1;templateScroll.Remove("battle.relics/lines");return true;
   case "battle-relics.close":relicPanel=false;return true;
   case "battle-hud.relics":if(busy&&!relicPanel)return false;relicPanel=!relicPanel;dragging=null;return true;
   case "battle-hud.menu":if(busy&&!undoWindow&&fxBefore==null)return false;battleMenu=true;dragging=null;return true;
   case "battle-hud.speed":if(busy||presentationMotion=="none"||presentationMotion=="reduced")return false;doubleSpeed=!doubleSpeed;return true;
   case "battle-menu.speed":doubleSpeed=!doubleSpeed;return true;
   case "battle-menu.settings":OpenSettingsHub();return true;
   case "battle-menu.resume":battleMenu=false;return true;
   case "battle-menu.save":if(busy)return false;SaveBattleToCamp(false);return true;
   case "battle-menu.request-exit":if(busy)return false;confirmLeaveBattle=true;return true;
   case "battle-menu.cancel-exit":if(busy)return false;confirmLeaveBattle=false;return true;
   case "battle-menu.confirm-exit":if(busy)return false;StartCoroutine(ExitBattleToMap());return true;
   default:return false;
  }
 }
 bool DrawBattleChromeTemplateNative(string component,Rect rect,string text){
  switch(component){
   case "battle-slice":Slice(rect,text);return true;
   case "battle-stage-plate":HudPlate(rect,hudEdge);return true;
   case "battle-companion":
    if(templateBattleFrame?.companion!=null)WithHomeRect(new Rect(0,0,1200,800),rect,()=>DrawCompanionTrigger(templateBattleFrame));
    return true;
   case "battle-intent":DrawEnemyIntent(text,rect);return true;
   case "battle-boss-panel":DawnSoftPanel(rect,new Color(.12f,.05f,.16f,.88f),12);return true;
   case "battle-speed-icon":
    bool available=GUI.enabled&&!busy&&presentationMotion!="none"&&presentationMotion!="reduced";
    bool hover=available&&rect.Contains(Event.current.mousePosition);
    bool held=hover&&Input.GetMouseButton(0);
    var color=GUI.color;
    GUI.color=color*(available?(held?new Color(.78f,.86f,.96f):Color.white):new Color(.70f,.72f,.76f,.65f));
    if(hover&&!held){rect.x-=1;rect.y-=1;rect.width+=2;rect.height+=2;}
    try{
     if(battleArt.TryGetValue(doubleSpeed?"battle_btn_main_speedup":"battle_btn_sub_speedup",out var badge))UiTexture(rect,badge,ScaleMode.ScaleToFit);
    }finally{GUI.color=color;}
    return true;
   case "battle-life-gauge":case "battle-energy-gauge":
    float.TryParse(text,NumberStyles.Float,CultureInfo.InvariantCulture,out float amount);
    PortraitGauge(rect,amount,component=="battle-life-gauge"?"battle_gauge_bar_hp":"battle_gauge_bar_energy");
    return true;
   default:return false;
  }
 }
}
