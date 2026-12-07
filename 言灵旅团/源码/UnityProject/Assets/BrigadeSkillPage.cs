using System;
using System.Linq;
using UnityEngine;
using Newtonsoft.Json.Linq;

public partial class Brigade {
 Vector2 growthSkillScroll;
 Texture2D[] growthSkillIcons=new Texture2D[3];
 CharacterSkillPreview SkillPreview(EquipmentCharacter c,string key){if(c.skill_previews!=null)foreach(var p in c.skill_previews)if(p.key==key)return p;return null;}
 void DrawGrowthSkillIcon(Rect area,string effect,int index,string member=null){
  int role=effect=="heal"||effect=="self_heal"?2:effect=="party_shield"||effect=="self_shield"||index==3?1:0;
  if(!growthSkillIcons[role])growthSkillIcons[role]=ContentTexture("Culture/role-"+new[]{"attack","guard","support"}[role]);
  EquipmentItemSurface(area,1,false);
  var icon=index==1&&member!=null?ManagedMemberArt(IdentityIndex(member),"skill_icon"):null;
  if(!icon)icon=growthSkillIcons[role];
  if(icon)UiTexture(new Rect(area.x+9,area.y+5,area.width-18,area.height-24),icon,ScaleMode.ScaleToFit);
  string tag=index==0?"UB":index==3?"EX":index.ToString();
  var badge=new Rect(area.x+5,area.yMax-23,area.width-10,19);
  Fill(badge,index==0?new Color(.56f,.25f,.20f):index==1?new Color(.17f,.39f,.64f):index==2?new Color(.30f,.28f,.59f):new Color(.21f,.42f,.33f));
  Type(badge,tag,15,Color.white);
 }

 string SkillTargets(string effect,bool burst){
  switch(effect){
   case "self_heal":return burst?"敌方单体 · 自身治疗":"自身治疗";
   case "party_shield":return burst?"敌方单体 · 全队护盾":"全队护盾";
   case "self_shield":return burst?"敌方单体 · 自身护盾":"自身护盾";
   case "heal":return burst?"敌方单体 · 全队治疗":"治疗血量比例最低的队员";
   default:return "敌方单体";
  }
 }
 string SkillTiming(EquipmentCharacter c,int index){
  if(index==0)return "蓄满手动触发";
  if(index==3)return "战斗入场";
  var turns=(c.skill_steps??Array.Empty<int>()).Select((value,offset)=>new{value,turn=offset+1}).Where(row=>row.value==index).Select(row=>row.turn);
  string schedule=string.Join("、",turns);
  return schedule.Length==0?"按角色行动顺序":"循环第 "+schedule+" 回合";
 }
 bool DrawSkillUpgradeConfirmation(){
  if(equipmentConfirmOp!="equipmentSkillUp")return false;
  var character=equipmentCharacters?.ElementAtOrDefault(equipmentCharacter);
  if(character==null)return false;
  bool outer=GUI.enabled;GUI.enabled=!busy;
  try{DrawAuthoredTemplate("growth.confirm.skill",SkillConfirmTemplateData(character,equipmentGrowth?[character.character_id] as JObject,equipmentConfirmSlot));}
  finally{GUI.enabled=outer;}
  return true;
 }
 void SkillPageDescription(EquipmentCharacter c,JObject g,string key,string name,int lv,int cap){
  equipmentInfoTitle=name+" · 技能详情";
  string effect;
  if(key=="ex")effect=(string)g?["ex_skill"]?["description"]??"此角色尚未配置 EX 被动。";
  else effect=key=="ub"?"UB 就绪后手动释放，完成四张词卡后执行。":
   "行动循环："+SkillStepText(c.skill_steps,c.skill_names??new string[0]);
  var numeric=SkillPreview(c,key);
  string next=key=="ex"?((string)g?["ex_skill_next"]?["description"]??"暂无下一阶效果"):
   numeric==null?"暂无数值预览":numeric.label+" "+numeric.before+" → "+numeric.after+"\n按当前"+CharacterAttackLabel(c)+"、四题全对；未计目标减伤、属性克制和遗物";
  equipmentInfo="当前等级  Lv."+lv+" / "+cap+"\n\n"+effect+"\n\n"+
   (lv>=cap?(cap>=20?"已达本版最高等级。":"达到当前 Rank 上限；晋升 Rank 后可继续强化。"):
    "下一级："+next+"\n消耗强化晶石 "+lv*5+"（持有 "+MaterialCount("远征强化晶石")+"）")+"\n\n强化在下一场战斗生效。";
 }
 void DrawSkillCards(EquipmentCharacter character,JObject growth,bool canChange){DrawAuthoredTemplate("growth.skills",SkillsTrainingData(character,growth,canChange));}
}
