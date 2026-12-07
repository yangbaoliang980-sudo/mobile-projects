using System;
using System.Linq;
using Newtonsoft.Json.Linq;
using UnityEngine;

public partial class Brigade {
 static readonly string[] SkillTrainingKeys={"ub","skill1","skill2","ex"};
 string SkillTrainingName(EquipmentCharacter character,JObject growth,int index){
  int identity=IdentityIndex(character?.character_id??Skins[0].member);
  if(index==0)return identity<7?BurstTitles[identity]:"Union Burst";
  if(index==3)return (string)(growth?["ex_skill"] as JObject)?["name"]??"EX 被动";
  return character?.skill_names?.ElementAtOrDefault(index-1)??"技能 "+index;
 }
 JObject SkillsTrainingData(EquipmentCharacter character,JObject growth,bool canChange){
  int rank=(int?)growth?["rank"]??1,cap=rank*5,owned=MaterialCount("远征强化晶石");
  string id=character?.character_id??Skins[0].member;
  float y=0;
  var rows=new JArray();
  for(int i=0;i<SkillTrainingKeys.Length;i++){
   bool header=i!=2;if(header)y+=36;
   string key=SkillTrainingKeys[i],effect=i==2?"strike":character?.skill_effect??"strike";
   int level=(int?)growth?["skills"]?[key]??1,cost=level*5;
   bool configured=i!=3||growth?["ex_skill"] is JObject,capped=level>=cap,rankRoute=capped&&rank<4;
   var numeric=character==null?null:SkillPreview(character,key);
   string visibleEffect=i==3?((string)(growth?["ex_skill"] as JObject)?["description"]??"尚未配置效果"):
    numeric==null?"暂无数值预览":numeric.label+"  "+numeric.before+(capped?"":" → "+numeric.after);
   rows.Add(new JObject{
    ["id"]=key,["skillKey"]=key,["index"]=i,["position"]=new JArray(0,y,1,1),["effect"]=effect,
    ["hasCategory"]=header,["category"]=i==0?"◆ UNION BURST":i==1?"◆ 技能":"◆ EX 被动",
    ["name"]=SkillTrainingName(character,growth,i),["level"]=level,["cap"]=cap,["amount"]=cost,
    ["targets"]=(i==3?"自身被动":SkillTargets(effect,i==0))+" · "+(character==null?"按角色行动顺序":SkillTiming(character,i)),
    ["description"]=visibleEffect,["cost"]=!configured||capped?"Lv."+level:"Lv."+level+" · 晶石 "+cost+(owned<cost?"（差 "+(cost-owned)+"）":""),
    ["insufficient"]=owned<cost&&!capped,["rankRoute"]=rankRoute,["canBoost"]=canChange&&configured&&(rankRoute||!capped),
    ["actionLabel"]=!configured?"暂未开放":capped?(rankRoute?"查看 Rank":"已达上限"):"强化"
   });
   y+=136;
  }
  return new JObject{["skills"]=rows,["character"]=id,["height"]=Mathf.Max(770,y)};
 }
 JObject SkillConfirmTemplateData(EquipmentCharacter character,JObject growth,string key){
  int i=Array.IndexOf(SkillTrainingKeys,key);if(i<0)i=0;
  int identity=IdentityIndex(character?.character_id??Skins[0].member);
  string category=i==0?"UB":i==3?"EX 被动":"技能 "+i;
  int level=(int?)growth?["skills"]?[key]??1,cap=((int?)growth?["rank"]??1)*5;
  int cost=level*5,owned=MaterialCount("远征强化晶石");
  var numeric=character==null?null:SkillPreview(character,key);
  string effect=numeric?.label??"技能效果",before=numeric?.before.ToString()??"—",after=numeric?.after.ToString()??"—";
  bool hasEffect=numeric!=null;
  if(i==3){
   var current=growth?["ex_skill"] as JObject;var next=growth?["ex_skill_next"] as JObject;
   hasEffect=current!=null&&next!=null;
   effect="开战"+((string)current?["label"]??"属性");
   before=current==null?"—":"+"+current["amount"];
   after=next==null?"—":"+"+next["amount"];
  }
  return new JObject{
   ["summary"]=Skins[identity].name+" · "+category+" · "+SkillTrainingName(character,growth,i),
   ["changes"]=new JArray(new JObject{["id"]="level",["label"]="技能等级",["before"]="Lv."+level,["after"]="Lv."+(level+1)},
    new JObject{["id"]="effect",["label"]=effect,["before"]=before,["after"]=after}),
   ["cost"]="消耗强化晶石 "+cost+"    持有 "+owned+"    剩余 "+(owned>=cost?(owned-cost).ToString():"—"),
   ["status"]=level>=cap?"已达当前 Rank 的技能上限":!hasEffect?"暂无可用的下一级效果":owned<cost?"强化晶石不足":"强化在下一场战斗生效",
   ["eligible"]=character!=null&&growth!=null&&level<cap&&hasEffect&&owned>=cost&&pendingEquipmentCommand==null&&!busy,
   ["ordinary"]=i!=3,["key"]=key
  };
 }
 string GrowthConfirmationTemplateId(string operation){
  switch(operation){
   case "equipmentRankUp":return "growth.confirm.rank";
   case "blossom":return "growth.confirm.blossom";
   case "unlockUnique":return "growth.confirm.unique-unlock";
   case "upgradeUnique":return "growth.confirm.unique-upgrade";
   case "upgradeUniqueSP":return "growth.confirm.sp";
   default:return null;
  }
 }
 bool TemplateGrowthConfirmationOpen(){
  return equipmentConfirm!=null&&(equipmentConfirmOp=="equipmentSkillUp"||GrowthConfirmationTemplateId(equipmentConfirmOp)!=null)||
   trainConfirm&&levelUsePlan!=null;
 }
 JObject GrowthConfirmTemplateData(string operation,EquipmentCharacter character,JObject g,JObject preview){
  string id=character?.character_id??Skins[0].member;
  int rank=(int?)g?["rank"]??1,star=(int?)g?["star"]??1,lv=(int?)(g?["unique"] as JObject)?["level"]??0;
  bool rankOp=operation=="equipmentRankUp",starOp=operation=="blossom",sp=operation=="upgradeUniqueSP";
  var slots=new JArray();
  if(rankOp)
   for(int i=0;i<EquipmentSlotKeys.Length;i++){
    string slot=EquipmentSlotKeys[i];var load=equipmentLoadouts?.FirstOrDefault(row=>row.character_id==id&&row.slot==slot);
    slots.Add(new JObject{["id"]=slot,["slotIndex"]=i,["itemId"]=load?.item_id??""});
   }
  var costs=(preview?["cost"] as JObject)?.Properties();
  string cost=costs==null?"":string.Join(" · ",costs.Select(row=>row.Name+" "+row.Value));
  return new JObject{
   ["character"]=id,["before"]=rankOp?"RANK "+rank:starOp?"★"+star:sp?"专武 Lv."+lv:lv==0?"未解锁":"Lv."+lv,
   ["after"]=rankOp?"RANK "+(rank+1):starOp?"★"+(star+1):sp?"SP 强化":"Lv."+(lv+1),
   ["cost"]="消耗："+(cost!=""?cost:"暂无消耗预览"),["summary"]=equipmentConfirm??"",
   ["slots"]=slots,["canApply"]=preview!=null&&!busy
  };
 }
 JObject ExperienceConfirmTemplateData(JObject plan){
  string character=(string)plan?["character_id"]??Skins[0].member,pack=(string)plan?["pack"]??"small";
  int qty=(int?)plan?["quantity"]??1;
  bool can=(bool?)plan?["can_use"]==true;
  var current=equipmentCharacters?.FirstOrDefault(item=>item.character_id==character);
  var stats=current?.combat_stats??current?.stats;
  string[] keys={"max_hp","attack","defense"};
  string[] names={"生命",current==null?"攻击":CharacterAttackLabel(current),"防御"};
  int[] baseline={stats?.max_hp??0,stats?.attack??0,stats?.defense??0};
  int balance=(int?)plan?["balance"]??0,cost=(int?)plan?["cost"]??0;
  return new JObject{
   ["summary"]=Skins[IdentityIndex(character)].name+"   Lv."+plan?["from_level"]+" → Lv."+plan?["to_level"],
   ["name"]=plan?["name"]+"   × "+qty,["quantity"]="使用份数  "+qty,["showQuantity"]=pack!="stored",
   ["canDecrease"]=qty>1&&!busy,["canIncrease"]=qty<99&&!busy,["ready"]=!busy,["canApply"]=can&&!busy,
   ["xp"]="EXP "+plan?["xp_before"]+" → "+plan?["xp_after"]+"  （获得 "+plan?["xp_added"]+"）",
   ["stats"]=new JArray(keys.Select((key,i)=>new JObject{
    ["id"]=key,["value"]=names[i]+" "+baseline[i]+" → "+(baseline[i]+((int?)(plan?["after"] as JObject)?[key]??0)-((int?)(plan?["before"] as JObject)?[key]??0))
   })),
   ["cost"]="兑换 "+plan?["conversion_cost"]+" ＋ 等级强化 "+plan?["level_cost"]+" ＝ "+cost+" 训练代币",
   ["balance"]="持有 "+balance+" → "+(balance-cost),
   ["hint"]=(int?)plan?["xp_unused"]>0?"超出等级上限的 "+plan["xp_unused"]+" 经验不会保留，请减少份数。":
    (int?)plan?["from_level"]==(int?)plan?["to_level"]?"本次只积累经验，尚未达到下一级。":"确认后一次完成所列等级的强化。",
   ["reason"]=(string)plan?["reason"]??""
  };
 }
 bool TrainingConfirmationTemplateAction(string action,JObject data){
  if(busy)return false;
  var character=equipmentCharacters?.ElementAtOrDefault(equipmentCharacter);
  var growth=character==null?null:equipmentGrowth?[character.character_id] as JObject;
  string key=(string)data["skillKey"];
  switch(action){
   case "skills.inspect":
    if(character==null||!SkillTrainingKeys.Contains(key))return false;
    SkillPageDescription(character,growth,key,(string)data["name"],(int)data["level"],(int)data["cap"]);return true;
   case "skills.ask":
    if(character==null||!SkillTrainingKeys.Contains(key)||(bool?)data["canBoost"]!=true)return false;
    if((bool?)data["rankRoute"]==true){SetEquipmentSection(1);return true;}
    int level=(int)data["level"];
    AskEquipment((string)data["name"]+" Lv."+level+" → Lv."+(level+1)+"。\n消耗强化晶石 "+data["amount"]+"。下一场战斗生效。",
     "equipmentSkillUp",null,key);return true;
   case "skills.cancel":case "growth-confirm.cancel":equipmentConfirm=null;return true;
   case "skills.apply":
    if(equipmentConfirm==null||equipmentConfirmOp!="equipmentSkillUp"||
       (bool?)SkillConfirmTemplateData(character,growth,equipmentConfirmSlot)["eligible"]!=true)return false;
    equipmentConfirm=null;EquipmentCommand("equipmentSkillUp",null,equipmentConfirmSlot);return true;
   case "growth-confirm.apply":
    if(equipmentConfirm==null||GrowthConfirmationTemplateId(equipmentConfirmOp)==null||EquipmentPreview()==null)return false;
    equipmentConfirm=null;EquipmentCommand(equipmentConfirmOp,equipmentConfirmItem,equipmentConfirmSlot);equipmentSlotSelect=-1;return true;
   case "experience.cancel":trainConfirm=false;levelUsePlan=null;return true;
   case "experience.quantity":
    if(levelUsePlan==null||(string)levelUsePlan["pack"]=="stored")return false;
    int qty=(int)levelUsePlan["quantity"]+((int?)data["argument"]??0);
    if(qty<1||qty>99)return false;
    StartCoroutine(LoadExperiencePlan((string)levelUsePlan["character_id"],(string)levelUsePlan["pack"],qty));return true;
   case "experience.apply":
    var plan=levelUsePlan;
    if(!trainConfirm||(bool?)plan?["can_use"]!=true)return false;
    trainConfirm=false;ArmTrainPower();
    Submit("train",new JObject{["character_id"]=plan["character_id"],["pack"]=plan["pack"],["quantity"]=plan["quantity"],
     ["fingerprint"]=plan["fingerprint"],["request_id"]="unity.exp."+plan["fingerprint"].ToString().Substring(0,48)});
    levelUsePlan=null;return true;
   default:return false;
  }
 }
 bool DrawTrainingConfirmNative(string kind,Rect rect,string text,JObject data){
  switch(kind){
   case "training-skill-icon":
    DrawGrowthSkillIcon(rect,text,(int?)data["index"]??0,(string)data["character"]);
    return true;
   case "growth-confirm-stat-preview":
    if(equipmentConfirm!=null&&EquipmentPreview() is JObject preview)
     WithHomeRect(new Rect(297,303,606,165),rect,()=>DrawPreviewRows(preview,303));
    return true;
   default:return false;
  }
 }
}
