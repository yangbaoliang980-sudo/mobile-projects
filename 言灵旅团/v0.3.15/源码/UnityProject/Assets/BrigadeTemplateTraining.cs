using System;
using System.Linq;
using Newtonsoft.Json.Linq;
using UnityEngine;

public partial class Brigade {
 static readonly string[] TrainingExperienceKeys={"stored","small","medium","large"};
 JObject TrainingRows(string title,JObject preview,EquipmentCharacter character){
  var rows=preview?["rows"] as JArray;
  return new JObject{
   ["title"]=title,["hasRows"]=rows!=null,
   ["rows"]=new JArray((rows??new JArray()).Select((row,i)=>{
    int delta=(int?)row["delta"]??0;
    string label=(string)row["label"];
    if(label=="攻击"&&character!=null)label=CharacterAttackLabel(character);
    return new JObject{["id"]=i.ToString(),["label"]=label,["value"]=row["before"]+" → "+row["after"],
      ["delta"]=(delta>=0?"+":"")+delta,["positive"]=delta>0};
   }))
  };
 }
 JObject RankTrainingData(EquipmentCharacter character,JObject growth,bool canChange){
  int rank=(int?)growth?["rank"]??1;
  var worn=(equipmentLoadouts??Array.Empty<EquipmentLoadout>()).Where(row=>row.character_id==character?.character_id).ToArray();
  int good=EquipmentSlotKeys.Count(slot=>worn.Any(row=>row.slot==slot));
  bool capped=rank>=4,ready=!capped&&good==6;
  var preview=character==null?null:EquipmentPreviewFor("equipmentRankUp");
  var data=TrainingRows("RANK 提升",preview,character);
  data["current"]="RANK "+rank;data["next"]=capped?"MAX":"RANK "+(rank+1);
  data["slotCount"]="已穿戴 "+good+" / 6 · 穿齐六件即可晋升";
  var items=equipmentItems??Array.Empty<EquipmentDrop>();
  data["slots"]=new JArray(EquipmentSlotKeys.Select((slot,i)=>{
   var load=worn.FirstOrDefault(row=>row.slot==slot);
   var item=load==null?null:items.FirstOrDefault(row=>row.item_id==load.item_id);
   var candidate=item!=null?null:items.FirstOrDefault(row=>row.slot==slot.TrimEnd('2')&&row.available>0)??items.FirstOrDefault(row=>row.slot==slot.TrimEnd('2'));
   return new JObject{["id"]=slot,["slotIndex"]=i,["itemId"]=item?.item_id??"",["worn"]=item!=null,
    ["canInspect"]=item==null&&!capped,["label"]=item!=null?"已装备":candidate?.name??"未装备"};
  }));
  string status=capped?"已达本版最高 Rank 4":!ready?"还缺 "+(6-good)+" 槽。点击空槽可穿戴或查看入手路径。":
   preview==null?"已满足装备条件，晋升预览暂不可用。":"晋升消耗六件装备，属性永久保留，六槽清空。";
  data["status"]=notice!=""?notice:status;
  data["confirmLabel"]=capped?"已达上限":!ready?"装备条件未满足":preview==null?"晋升预览不可用":"查看晋升确认";
  data["canConfirm"]=canChange&&ready&&preview!=null;
  data["operation"]="equipmentRankUp";
  data["confirmation"]="晋升会消耗当前六件装备，永久保留装备属性，并清空六槽。技能上限提高；不额外消耗原石。";
  return data;
 }
 JObject BlossomTrainingData(EquipmentCharacter character,JObject growth,bool canChange){
  int star=(int?)growth?["star"]??1,max=(int?)growth?["star_max"]??6,cost=(int?)growth?["blossom_cost"]??0;
  bool capped=star>=max,ready=!capped&&equipmentMemoryShards>=cost;
  string id=character?.character_id??Skins[0].member;
  var preview=character==null?null:EquipmentPreviewFor("blossom");
  var data=TrainingRows(Skins[IdentityIndex(id)].name+" · 才能开花",preview,character);
  data["character"]=id;
  data["costLabel"]=capped?"已达满星 ★"+max:"记忆碎片  "+equipmentMemoryShards+" / "+cost;
  data["amount"]=capped?1:Mathf.Clamp01((float)equipmentMemoryShards/Mathf.Max(1,cost));
  data["status"]=capped?"当前星级成长已完成":ready?"★"+star+" → ★"+(star+1)+" · 可开花":"还需记忆碎片 "+(cost-equipmentMemoryShards);
  data["confirmLabel"]=capped?"已达满星":"才能开花";
  data["canConfirm"]=canChange&&ready&&preview!=null;
  data["operation"]="blossom";data["confirmation"]="消耗记忆碎片 "+cost+"，★"+star+" → ★"+(star+1)+"。";
  return data;
 }
 JObject UniqueTrainingData(EquipmentCharacter character,JObject growth,bool canChange){
  var owned=growth?["unique"] as JObject;var def=growth?["unique_definition"] as JObject;var need=growth?["unique_unlock"] as JObject;
  int star=(int?)growth?["star"]??1,lv=(int?)owned?["level"]??0,max=(int?)growth?["unique_max_level"]??10;
  string op=owned==null?"unlockUnique":"upgradeUnique";
  var preview=character==null?null:EquipmentPreviewFor(op);var next=owned?["next_cost"] as JObject;
  int shards=owned==null?((int?)need?["shards"]??0):((int?)next?["shards"]??0);
  int amount=owned==null?((int?)need?["stones"]??0):((int?)next?["crystal"]??0);
  string material=owned==null?"属性原石":"远征强化晶石";
  bool capped=owned!=null&&lv>=max,pre=owned!=null||star>=((int?)need?["star"]??3);
  bool ready=!capped&&pre&&equipmentMemoryShards>=shards&&MaterialCount(material)>=amount&&preview!=null;
  string effect=(string)owned?["skill_effect"]?["description"]??(string)preview?["unique_skill_after"]?["description"]??
   (string)growth?["unique_unlock_effect"]?["description"]??"解锁后可增强角色技能";
  if(owned==null&&growth?["unique_unlock_effect"]!=null)effect="解锁后："+effect;
  return new JObject{
   ["title"]=(string)def?["name"]??"专属装备",["character"]=character?.character_id??"",
   ["description"]=owned==null?"尚未解锁 · 需要 ★"+((int?)need?["star"]??3):"强化等级  "+lv+" / "+max,
   ["effect"]=effect,["status"]=capped?"当前专武已达等级上限，可查看 SP":
    !pre?"需先达到 ★"+need?["star"]+"（当前 ★"+star+"）":
    "碎片 "+equipmentMemoryShards+" / "+shards+" · "+(owned==null?"原石 ":"晶石 ")+MaterialCount(material)+" / "+amount,
   ["moreLabel"]=owned==null?"入手方法":"SP 强化",["hasUnique"]=owned!=null,
   ["confirmLabel"]=owned==null?"解锁专武":capped?"已达上限":"强化专武",
   ["canConfirm"]=canChange&&ready,["operation"]=op,["confirmation"]="消耗记忆碎片 "+shards+"、"+material+" "+amount+"。\n"+effect
  };
 }
 JObject SpTrainingData(EquipmentCharacter character,JObject growth,bool canChange){
  var owned=growth?["unique"] as JObject;var need=growth?["sp_requirements"] as JObject;var cost=growth?["sp_cost"] as JObject;
  bool configured=need!=null&&cost!=null&&(bool?)growth?["sp_supported"]==true,done=(int?)owned?["sp_level"]>0;
  int star=(int?)growth?["star"]??0,rank=(int?)growth?["rank"]??0,lv=(int?)owned?["level"]??0;
  int ns=(int?)need?["star"]??0,nr=(int?)need?["rank"]??0,nl=(int?)need?["unique_level"]??0;
  int crystals=(int?)cost?["远征强化晶石"]??0,shards=(int?)cost?["角色记忆碎片"]??0;
  int hasCrystals=MaterialCount("远征强化晶石");
  bool[] checkedItems={star>=ns,rank>=nr,lv>=nl,done||hasCrystals>=crystals,done||equipmentMemoryShards>=shards};
  string[] labels={"星级","RANK","专武等级","强化晶石","记忆碎片"};
  string[] values={star+" / "+ns,rank+" / "+nr,lv+" / "+nl,done?"已消耗 "+crystals:hasCrystals+" / "+crystals,
    done?"已消耗 "+shards:equipmentMemoryShards+" / "+shards};
  var preview=character==null?null:EquipmentPreviewFor("upgradeUniqueSP");
  string effect=done?(string)owned?["skill_effect"]?["description"]:(string)preview?["unique_skill_after"]?["description"];
  if(effect==null&&configured&&character!=null&&(int?)growth["sp_skill_increment"] is int increment)
   effect="达标后："+CharacterAttackLabel(character)+" +"+growth["sp_attack"]+"，技能 1 的强化额外增加 "+increment+" 个百分点。";
  bool can=canChange&&configured&&!done&&checkedItems.All(x=>x)&&!equipmentBattlePinned&&preview!=null;
  return new JObject{
   ["title"]="专武 SP 强化",["character"]=character?.character_id??"",
   ["conditions"]=new JArray(labels.Select((label,i)=>new JObject{
    ["id"]=i.ToString(),["label"]=label,["value"]=(checkedItems[i]?"✓ ":"✗ ")+values[i],["passed"]=checkedItems[i]
   })),
   ["effect"]=effect??"此角色暂无 SP 效果预览。",
   ["confirmLabel"]=done?"SP 已完成":!configured?"暂未开放":equipmentBattlePinned?"战斗结束后可强化":
    !checkedItems.Take(3).All(x=>x)?"前置条件不足":!checkedItems.Skip(3).All(x=>x)?"材料不足":"SP 强化",
   ["canConfirm"]=can,["operation"]="upgradeUniqueSP",["confirmation"]="一次性 SP 强化。已投入专武等级保留；下一场战斗生效。\n"+effect
  };
 }
 JObject LevelTrainingData(EquipmentCharacter character,bool canChange){
  string id=character?.character_id??Skins[0].member;
  var up=view?["nav"]?["upgrades"]?[id];
  bool capped=up?["amount"]==null||up["amount"].Type==JTokenType.Null;
  bool ready=(bool?)up?["eligible"]==true;
  int balance=(int?)view?["economy"]?["balance"]??0;
  string[] names={"已积累经验","小份训练经验","中份训练经验","大份训练经验"};
  int[] experience={0,10,30,100},prices={0,1,3,10};
  return new JObject{
   ["canUse"]=canChange&&!capped,["character"]=id,
   ["options"]=new JArray(TrainingExperienceKeys.Select((key,i)=>new JObject{
    ["id"]=key,["kind"]=key,["label"]=names[i],["button"]=up==null?"等待读取":capped?"等级上限":i==0?(ready?"查看升级":"经验不足"):"使用",
    ["canUse"]=canChange&&!capped&&(i>0||ready),
    ["value"]=i==0?"累计 EXP  "+(up?["xp_total"]?.ToString()??"—"):"获得 EXP  "+experience[i],
    ["price"]=i==0?"用于提升已满足经验的等级":"兑换消耗 "+prices[i]+" 训练代币 / 份"
   })),
   ["footer"]=up==null?"正在读取成长记录":capped?(up["note"]?.ToString()??"已达玩家等级上限"):
     (ready?"经验已满足":"当前经验不足，可使用训练经验")+" · 持有训练代币 "+balance
  };
 }
 bool CharacterTrainingTemplateAction(string action,JObject data){
  if(busy||pendingEquipmentCommand!=null)return false;
  switch(action){
   case "training.rank-slot":
    int slot=(int?)data["slotIndex"]??-1;if(slot<0||slot>=EquipmentSlotKeys.Length||equipmentItems==null)return false;
    string key=EquipmentSlotKeys[slot].TrimEnd('2');
    var candidate=equipmentItems.FirstOrDefault(item=>item.slot==key&&item.available>0)??equipmentItems.FirstOrDefault(item=>item.slot==key);
    SelectEquipmentPageSlot(slot);SetEquipmentSection(0);
    if(candidate!=null&&candidate.available==0){
     equipmentSelection=Array.IndexOf(equipmentItems,candidate);OpenEquipmentRecipe();equipmentRecipeSources=true;
    }else equipmentPageOverlay=1;
    return true;
   case "training.equipment":SetEquipmentSection(0);return true;
   case "training.sources":GrowthSource();return true;
   case "training.unique-tab":SetEquipmentSection(3);return true;
   case "training.unique-more":if((bool?)data["hasUnique"]==true)SetEquipmentSection(4);else OpenUniqueRecipe();return true;
   case "training.confirm":
    if((bool?)data["canConfirm"]!=true)return false;
    string operation=(string)data["operation"];
    if(EquipmentPreviewFor(operation)==null)return false;
    AskEquipment((string)data["confirmation"],operation);return true;
   case "training.use-experience":
    string kind=(string)data["kind"];
    if((bool?)data["canUse"]!=true||!TrainingExperienceKeys.Contains(kind))return false;
    levelUsePlan=null;StartCoroutine(LoadExperiencePlan((string)data["character"],kind,1));return true;
   default:return false;
  }
 }
 bool DrawCharacterTrainingNative(string component,Rect rect,string text,JObject data){
  switch(component){
   case "training-slot":
    int index=Mathf.Clamp((int?)data["slotIndex"]??0,0,EquipmentSlotKeys.Length-1);
    var item=equipmentItems?.FirstOrDefault(row=>row.item_id==text);
    EquipmentPageIcon(rect,item,index,item==null);return true;
   case "training-unique":case "training-unique-sp":
    var growth=equipmentGrowth?[text] as JObject;
    DrawUniqueMarker(rect,growth,component=="training-unique-sp");return true;
   case "training-unique-properties":
    var properties=equipmentGrowth?[text] as JObject;string operation=(string)data["operation"]??"unlockUnique";
    UniquePropertyGrid(properties,equipmentCharacters==null?null:EquipmentPreviewFor(operation),rect.x,rect.y,rect.width);return true;
   default:return false;
  }
 }
}
