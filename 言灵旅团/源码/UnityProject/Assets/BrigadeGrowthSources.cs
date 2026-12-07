using System;
using System.Collections;
using System.Linq;
using Newtonsoft.Json.Linq;
using UnityEngine;

public partial class Brigade {
 int growthSourceCharacter=-1,growthSourceSection=2;
 int huntCharacter=-1,huntSlot;
 string huntItem,huntName,huntStage;
 bool EquipmentHuntActive=>huntCharacter>=0;
 bool EquipmentHuntResult=>EquipmentHuntActive&&huntStage==ActiveStageId;
 string HuntResultText(){
  int amount=(session?.settlement?.drops??Array.Empty<EquipmentDrop>()).Where(drop=>drop.item_id==huntItem).Sum(drop=>drop.amount);
  return amount>0?"目标 "+huntName+" ×"+amount+" · 已到账":"本场未掉落目标 "+huntName;
 }
 int EquipmentSourceStage(string item){
  if(stages==null)return -1;
  return Array.FindIndex(stages,stage=>stage.unlocked&&(item.StartsWith("material:")||stage.possible_drops?.Any(drop=>drop.item_id==item)==true));
 }
 void OpenEquipmentHunt(string item,string name,int index){
  huntCharacter=IdentityIndex(equipmentCharacters[equipmentCharacter].character_id);
  huntSlot=equipmentPageSlot;huntItem=item;huntName=name;huntStage=stages[index].stage_id;
  equipmentPageOverlay=0;equipmentOpen=labyrinthOpen=false;
  Visit("冒险");questPage=1;mapRegion=index/5;OpenStageDetails(index);
 }
 bool ReturnFromEquipmentHunt(){
  if(!EquipmentHuntActive)return false;
  int identity=huntCharacter,slot=huntSlot;
  huntCharacter=-1;huntItem=huntName=huntStage=null;
  camp=true;desk=true;stageDetails=false;
  StartCoroutine(ReloadHuntEquipment(identity,slot));return true;
 }
 IEnumerator ReloadHuntEquipment(int identity,int slot){
  Visit("角色");
  while(busy)yield return null;
  yield return LoadEquipmentInventory();
  OpenCharacterGrowth(identity,0);SelectEquipmentPageSlot(slot);
 }
 void DrawGrowthSources(){
  var c=equipmentCharacters[equipmentCharacter];var g=equipmentGrowth?[c.character_id] as JObject;
  var spCost=g?["sp_cost"] as JObject;
  var unique=g?["unique"] as JObject;
  bool sp=equipmentSPOpen;
  int cost=sp?(int?)spCost?["角色记忆碎片"]??0:(int?)g?["blossom_cost"]??0;
  int crystals=(int?)spCost?["远征强化晶石"]??0;
  bool capped=sp?(int?)unique?["sp_level"]>0:(int?)g?["star"]>=(int?)g?["star_max"];
  Fill(new Rect(0,0,1200,800),new Color(0,0,0,.65f));
  EquipmentSurface(new Rect(285,40,630,720),paper);EquipmentRibbon(new Rect(293,48,614,48));
  Type(new Rect(305,48,590,48),sp?"专武 SP · 材料来源":"记忆碎片 · 入手方法",26,Color.white);
  FaceBox(new Rect(310,116,87,92),IdentityIndex(c.character_id));
  Type(new Rect(414,116,470,35),Skins[IdentityIndex(c.character_id)].name+" · "+(sp?"专武 SP":"才能开花"),23,navy,TextAnchor.MiddleLeft);
  Type(new Rect(414,157,470,33),"记忆碎片  "+equipmentMemoryShards+" / "+(capped?"已满":cost.ToString()),21,navy,TextAnchor.MiddleLeft);
  if(sp)Type(new Rect(414,190,470,27),"强化晶石  "+MaterialCount("远征强化晶石")+" / "+(capped?"已满":crystals.ToString()),18,navy,TextAnchor.MiddleLeft);
  string summary=capped?"已完成此项成长":sp?"参照下方来源获得记忆碎片与晶石":
    equipmentMemoryShards>=cost?"碎片已满足 · 可返回角色继续开花":"还需记忆碎片 "+(cost-equipmentMemoryShards);
  Type(new Rect(312,219,576,32),summary,17,navy);
  string[] names={"普通关卡","学习远征 · 宝箱结算","永久商店 · 远征金币兑换"};
  string[] notes={"查看关卡与掉落，胜利后按实际奖励入账。",sp?"可通过奖励远征获得成长材料，以实际结算为准。":"宝箱可能产出记忆碎片；不保证每箱获得。","查看实际价格和持有金币，兑换前另行确认。"};
  for(int i=0;i<3;i++){
   float y=260+i*125;EquipmentSurface(new Rect(307,y,586,113),paper,true);
   Type(new Rect(326,y+13,385,32),names[i],22,navy,TextAnchor.MiddleLeft);
   Type(new Rect(326,y+53,385,49),notes[i],16,sky,TextAnchor.UpperLeft);
   if(Tile(new Rect(737,y+28,139,58),"前往 ›",true,!busy))OpenGrowthSource(i);
  }
  Type(new Rect(314,640,572,29),"使用本项目通用记忆碎片；前往来源不会自动消耗材料。",15,sky);
  if(Tile(new Rect(425,687,350,50),sp?"返回专武 SP":"返回开花"))equipmentPageOverlay=0;
 }
 void OpenGrowthSource(int source){
  growthSourceCharacter=IdentityIndex(equipmentCharacters[equipmentCharacter].character_id);
  growthSourceSection=equipmentSPOpen?4:2;
  equipmentPageOverlay=0;equipmentInfo=null;equipmentOpen=false;
  if(source==0){labyrinthOpen=false;Visit("冒险");questPage=1;}
  else{OpenLabyrinth();mazePage=source==2?"permanent_shop":"";}
 }
 bool ReturnToGrowthSource(){
  if(ReturnFromEquipmentHunt())return true;
  if(growthSourceCharacter<0)return false;
  int identity=growthSourceCharacter;growthSourceCharacter=-1;
  labyrinthOpen=false;stageDetails=false;mazeModal=mazeInfo=null;
  StartCoroutine(ReloadGrowthSource(identity,growthSourceSection));return true;
 }
 IEnumerator ReloadGrowthSource(int identity,int section){
  tab="队伍";
  yield return LoadDesk();OpenCharacterGrowth(identity,section);equipmentPageOverlay=9;
 }
}
