using UnityEngine;
using Newtonsoft.Json.Linq;

public partial class Brigade {
 bool equipmentSPOpen;
 void DrawUniqueSP(){
  var character=equipmentCharacters[equipmentCharacter];
  var g=equipmentGrowth?[character.character_id] as JObject;
  var u=g?["unique"] as JObject;
  var need=g?["sp_requirements"] as JObject;
  var cost=g?["sp_cost"] as JObject;
  bool configured=need!=null&&cost!=null&&(bool?)g?["sp_supported"]==true;
  bool done=(int?)u?["sp_level"]>0;
  int star=(int?)g?["star"]??0,rank=(int?)g?["rank"]??0,level=(int?)u?["level"]??0;
  int ns=(int?)need?["star"]??0,nr=(int?)need?["rank"]??0,nl=(int?)need?["unique_level"]??0;
  int crystals=(int?)cost?["远征强化晶石"]??0,shards=(int?)cost?["角色记忆碎片"]??0;
  bool[] ready={star>=ns,rank>=nr,level>=nl,MaterialCount("远征强化晶石")>=crystals,equipmentMemoryShards>=shards};
  Sheet(new Rect(190,80,820,640),paper);
  Fill(new Rect(198,88,804,56),sky);
  Type(new Rect(208,92,784,48),Skins[IdentityIndex(character.character_id)].name+" · 专武 SP 强化",27,Color.white);
  Type(new Rect(230,158,740,40),"学习版原创后续成长 · 每名角色一次 · 下一场战斗生效",18,sky);
  string[] lines={"星级 ★"+star+" / ★"+ns,"Rank "+rank+" / "+nr,"专武 Lv."+level+" / "+nl,
   "强化晶石 "+MaterialCount("远征强化晶石")+" / "+crystals,"记忆碎片 "+equipmentMemoryShards+" / "+shards};
  if(done){ready[3]=ready[4]=true;lines[3]="已消耗强化晶石 "+crystals+"（当前持有 "+MaterialCount("远征强化晶石")+"）";lines[4]="已消耗记忆碎片 "+shards+"（当前持有 "+equipmentMemoryShards+"）";}
  if(configured){
   for(int i=0;i<lines.Length;i++)Type(new Rect(240,210+i*40,720,36),(ready[i]?"✓ ":"✗ ")+lines[i],20,ready[i]?navy:rose,TextAnchor.MiddleLeft);
  }else Type(new Rect(240,210,720,160),"当前角色尚未配置 SP 强化，不会消耗材料。",21,navy);
  var pv=EquipmentPreviewFor("upgradeUniqueSP");
  string effect=done?(string)u?["skill_effect"]?["description"]:(string)pv?["unique_skill_after"]?["description"];
  Type(new Rect(240,423,720,36),done?"SP 强化已完成":configured?"属性收益："+((string)g?["unique_definition"]?["kind"]=="magic"?"魔攻":"物攻")+" +"+g?["sp_attack"]:"",21,navy,TextAnchor.MiddleLeft);
  Type(new Rect(240,466,720,74),(done?"当前技能：":"按当前专武等级预览：\n")+(effect??"解锁专武后可查看技能前后对照。"),19,navy,TextAnchor.UpperLeft);
  bool conditions=ready[0]&&ready[1]&&ready[2],materials=ready[3]&&ready[4];
  bool can=configured&&!done&&conditions&&materials&&!equipmentBattlePinned&&pendingEquipmentCommand==null&&!busy&&pv!=null;
  string label=done?"已完成 SP 强化":equipmentBattlePinned?"战斗结束后可强化":!configured?"暂未开放":!conditions?"前置条件不足":!materials?"材料不足":"查看强化确认";
  Type(new Rect(240,553,720,42),"已投入的专武等级保留；进行中的战斗继续使用原入场属性。",16,sky);
  if(Tile(new Rect(240,630,300,50),"返回",false,!busy))equipmentSPOpen=false;
  if(Tile(new Rect(600,630,360,50),label,true,can)){
   equipmentSPOpen=false;
   AskEquipment(((string)pv["unique_skill_before"]?["description"]??"")+"\n→ "+effect+"\n一次性强化；技能1效果增强，普通攻击与UB倍率不变。","upgradeUniqueSP");
  }
 }
}
