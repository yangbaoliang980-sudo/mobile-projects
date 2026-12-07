using System;
using System.Linq;
using Newtonsoft.Json.Linq;
using UnityEngine;

public partial class Brigade {
 bool equipmentUniquePage,equipmentSkillsPage,equipmentLevelPage;
 int EquipmentSection => equipmentLevelPage?6:equipmentSPOpen?4:equipmentSkillsPage?5:equipmentGrowthPage?1:equipmentBlossomPage?(equipmentUniquePage?3:2):0;
 void SetEquipmentSection(int section){
  equipmentLevelPage=section==6;
  equipmentGrowthPage=section==1;equipmentBlossomPage=section==2||section==3||section==4;
  equipmentUniquePage=section==3||section==4;equipmentSPOpen=section==4;equipmentSkillsPage=section==5;
  equipmentLedgerPage=equipmentActivityPage=false;equipmentPageOverlay=0;equipmentInfo=null;
 }
 void DrawUniqueMarker(Rect area,JObject g,bool sp){
  var u=g?["unique"] as JObject;var def=g?["unique_definition"] as JObject;
  EquipmentItemSurface(area,3,u==null);
  int art=UniqueArtIndex(def);
  if(art<0||!GrowthItemArt(new Rect(area.x+4,area.y+2,area.width-8,area.height-25),art))
   Type(new Rect(area.x,area.y+4,area.width,area.height-28),(string)def?["glyph"]??"装",38,navy);
  Type(new Rect(area.x,area.yMax-27,area.width,25),sp?((int?)u?["sp_level"]>0?"SP 完成":"SP"):u==null?"未解锁":"Lv."+u["level"],16,sky);
 }
 void GrowthHeading(string name){
  EquipmentSurface(new Rect(582,145,592,545),paper);
  Type(new Rect(609,162,535,38),name,25,navy,TextAnchor.MiddleLeft);
  Fill(new Rect(609,207,535,1),new Color(.70f,.78f,.85f));
 }
 void GrowthRows(JObject preview,float y){
  var rows=preview?["rows"] as JArray;
  if(rows==null){Type(new Rect(610,y,535,32),"当前状态没有下一阶属性预览",17,sky);return;}
  foreach(var row in rows){
   string label=(string)row["label"];if(label=="攻击")label=CharacterAttackLabel(equipmentCharacters[equipmentCharacter]);
   Fill(new Rect(610,y,145,29),sky);Type(new Rect(617,y,131,29),label,17,Color.white,TextAnchor.MiddleLeft);
   Type(new Rect(762,y,263,29),row["before"]+" → "+row["after"],20,navy,TextAnchor.MiddleRight);
   int delta=(int?)row["delta"]??0;Type(new Rect(1030,y,112,29),(delta>=0?"+":"")+delta,19,delta>0?new Color(.15f,.52f,.3f):sky,TextAnchor.MiddleRight);y+=34;
  }
 }
 void GrowthSource(){equipmentPageOverlay=9;}
 void UniquePropertyGrid(JObject g,JObject preview,float x,float y,float width){
  var u=g?["unique"] as JObject;
  bool magic=(string)g?["unique_definition"]?["kind"]=="magic";
  string[] labels={magic?"魔法攻击":"物理攻击","生命","防御"};
  string[] keys={"attack","max_hp","defense"};
  for(int i=0;i<3;i++){
   float col=x+(i%2)*(width/2+4),row=y+(i/2)*34,half=width/2-8;
   Fill(new Rect(col,row,half*.53f,28),sky);
   Type(new Rect(col+5,row,half*.53f-10,28),labels[i],17,Color.white,TextAnchor.MiddleLeft);
   // A locked recipe shows the real first-level bonus; an unlocked one shows its current bonus.
   int? value=(int?)u?["bonuses"]?[keys[i]];
   if(value==null&&preview?["after"]!=null&&preview?["before"]!=null)
    value=(int)preview["after"][keys[i]]-(int)preview["before"][keys[i]];
   Type(new Rect(col+half*.55f,row,half*.45f,28),value.HasValue?"+"+value.Value:"—",20,navy,TextAnchor.MiddleRight);
  }
 }
 void DrawGrowthPageDetail(EquipmentCharacter character,JObject g,int section,bool canChange){
  if(section==6){DrawCharacterLevelPage(character,canChange);return;}
  if(section==1){DrawRankPage(character,g,canChange);return;}
  if(section==2){DrawBlossomPage(character,g,canChange);return;}
  if(section==3){DrawUniquePage(character,g,canChange);return;}
  if(section==4){DrawSPPage(character,g,canChange);return;}
  DrawGrowthSkillsPage(character,g,canChange);
 }
 void DrawRankPage(EquipmentCharacter character,JObject growth,bool canChange){DrawAuthoredTemplate("growth.rank",RankTrainingData(character,growth,canChange));}
 void DrawBlossomPage(EquipmentCharacter character,JObject growth,bool canChange){DrawAuthoredTemplate("growth.blossom",BlossomTrainingData(character,growth,canChange));}
 void DrawUniquePage(EquipmentCharacter character,JObject growth,bool canChange){DrawAuthoredTemplate("growth.unique",UniqueTrainingData(character,growth,canChange));}
 void DrawSPPage(EquipmentCharacter character,JObject growth,bool canChange){DrawAuthoredTemplate("growth.sp",SpTrainingData(character,growth,canChange));}
 void DrawGrowthSkillsPage(EquipmentCharacter c,JObject g,bool canChange){DrawSkillCards(c,g,canChange);}
 bool DrawGrowthPageConfirmation(){
  string template=GrowthConfirmationTemplateId(equipmentConfirmOp);
  var character=equipmentCharacters?.ElementAtOrDefault(equipmentCharacter);
  if(template==null||character==null)return false;
  bool outer=GUI.enabled;GUI.enabled=!busy;
  try{DrawAuthoredTemplate(template,GrowthConfirmTemplateData(equipmentConfirmOp,character,equipmentGrowth?[character.character_id] as JObject,EquipmentPreview()));}
  finally{GUI.enabled=outer;}
  return true;
 }
}

