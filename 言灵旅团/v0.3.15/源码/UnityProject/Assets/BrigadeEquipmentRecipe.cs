using System;
using System.Linq;
using System.Collections.Generic;
using Newtonsoft.Json.Linq;
using UnityEngine;

public partial class Brigade {
 readonly List<string> equipmentRecipePath=new List<string>();
 bool equipmentRecipeForge,equipmentRecipeSources,equipmentRecipeUnique;
 string equipmentRecipeSourceMaterial;
 string recipeCreatedItem;
 void OpenEquipmentRecipe(){
  recipeCreatedItem=null;
  recipeReturnOverlay=0;
  equipmentRecipeUnique=false;equipmentRecipeSources=false;equipmentRecipeSourceMaterial=null;
  equipmentRecipePath.Clear();equipmentRecipePath.Add(equipmentItems[equipmentSelection].item_id);
  equipmentRecipeForge=string.IsNullOrEmpty(equipmentItems[equipmentSelection].material);equipmentPageOverlay=2;
 }
 void OpenUniqueRecipe(){equipmentRecipeUnique=true;equipmentRecipeSources=false;equipmentRecipeSourceMaterial=null;equipmentRecipePath.Clear();equipmentPageOverlay=2;}
 int RecipeSlot(EquipmentDrop item){return item.slot=="weapon"?0:item.slot=="armor"?1:2;}
 void RecipeMaterialNode(Rect box,string label,string glyph,int have,int need){
  bool ready=have>=need;Fill(box,ready?gold:new Color(.65f,.70f,.76f));Fill(new Rect(box.x+4,box.y+4,box.width-8,box.height-8),ivory);
  var icon=new Rect(box.x+8,box.y+7,box.width-16,box.height-44);
  GrowthMaterialArt(icon,label);
  Type(new Rect(box.x,box.yMax-36,box.width,30),have+" / "+need,18,ready?navy:rose);
  Type(new Rect(box.x-25,box.yMax+5,box.width+50,31),label,15,navy);
  if(UiButton(box,GUIContent.none,GUIStyle.none)){equipmentRecipeSources=true;equipmentRecipeSourceMaterial=label;}
 }
 void RecipeLink(float fromX,float toX,float y,bool ready){
  Color color=ready?gold:new Color(.40f,.47f,.54f);
  Fill(new Rect(fromX-3,y,6,25),color);Fill(new Rect(Mathf.Min(fromX,toX)-3,y+22,Mathf.Abs(fromX-toX)+6,6),color);Fill(new Rect(toX-3,y+22,6,25),color);
 }
 void DrawEquipmentRecipe(bool canChange){
  bool outer=GUI.enabled;GUI.enabled=outer&&!busy&&equipmentConfirm==null;
  Fill(new Rect(0,0,1200,800),new Color(.02f,.04f,.09f,.70f));EquipmentSurface(new Rect(55,45,1090,700),paper);
  EquipmentRibbon(new Rect(63,53,1074,52));Type(new Rect(75,57,1050,44),"装备入手",28,Color.white);
  var character=equipmentCharacters[equipmentCharacter];var g=equipmentGrowth?[character.character_id] as JObject;
  var unique=g?["unique"] as JObject;var def=g?["unique_definition"] as JObject;var unlock=g?["unique_unlock"] as JObject;
  if(!equipmentRecipeUnique&&equipmentRecipePath.Count==0){GUI.enabled=outer;equipmentPageOverlay=0;return;}
  var item=equipmentRecipeUnique?null:equipmentItems.FirstOrDefault(x=>x.item_id==equipmentRecipePath[equipmentRecipePath.Count-1]);
  if(!equipmentRecipeUnique&&item==null){GUI.enabled=outer;equipmentPageOverlay=0;return;}
  var material=item==null?null:equipmentItems.FirstOrDefault(x=>x.item_id==item.material);
  bool forge=!equipmentRecipeUnique&&(equipmentRecipeForge||material==null);
  int shardCost=item==null?0:item.rank==1?10:item.rank==2?30:90;
  int shardHave=MaterialCount("装备合成碎片");
  int uniqueShards=(int?)unlock?["shards"]??0,uniqueStones=(int?)unlock?["stones"]??0,uniqueStar=(int?)unlock?["star"]??3;
  string name=equipmentRecipeUnique?(string)def?["name"]??"专属装备":item.name;
  Type(new Rect(82,118,500,42),name,25,navy,TextAnchor.MiddleLeft);
  Fill(new Rect(83,163,498,1),new Color(.70f,.78f,.85f));
  if(equipmentRecipeUnique)DrawUniqueMarker(new Rect(267,181,122,130),g,false);
  else EquipmentPageIcon(new Rect(267,181,122,130),item,RecipeSlot(item));
  Type(new Rect(85,316,490,30),equipmentRecipeUnique?(unique==null?"尚未解锁":"已经解锁"):"持有 "+item.owned+" · 空闲 "+item.available,18,sky);
  Type(new Rect(85,357,490,30),"◆ 装备属性",21,navy,TextAnchor.MiddleLeft);
  Fill(new Rect(85,390,490,1),new Color(.70f,.78f,.85f));
  if(equipmentRecipeUnique){
   var pv=EquipmentPreviewFor("unlockUnique");
   UniquePropertyGrid(g,pv,85,402,490);
   Type(new Rect(85,478,490,48),(string)unique?["skill_effect"]?["description"]??(string)pv?["unique_skill_after"]?["description"]??"达到要求星级后，可查看专武增强效果。",17,sky,TextAnchor.UpperLeft);
   Fill(new Rect(85,534,490,1),new Color(.70f,.78f,.85f));
   Type(new Rect(85,544,490,31),"解锁要求：★"+uniqueStar+"（当前 ★"+g?["star"]+"）",18,navy,TextAnchor.MiddleLeft);
  }else{
   var b=item.bonuses5;
   string[] labels=b==null?new[]{"生命",CharacterAttackLabel(character),"防御"}:new[]{"生命",CharacterAttackLabel(character),"物理防御","魔法防御"};
   int[] vals=b==null?new[]{item.bonuses.max_hp,item.bonuses.attack,item.bonuses.defense}:new[]{item.bonuses.max_hp,item.bonuses.attack,b.def_phys,b.def_magic};
   for(int i=0;i<labels.Length;i++){
    float x=85+(i%2)*251,y=402+(i/2)*34;
    Fill(new Rect(x,y,137,28),sky);Type(new Rect(x+5,y,127,28),labels[i],17,Color.white,TextAnchor.MiddleLeft);
    Type(new Rect(x+143,y,90,28),vals[i].ToString(),20,navy,TextAnchor.MiddleRight);
   }
   Fill(new Rect(85,521,490,1),new Color(.70f,.78f,.85f));
   Type(new Rect(85,532,490,43),forge?"消耗碎片  "+shardCost+"    持有  "+shardHave:"消耗「"+material.name+"」×"+item.cost+"    空闲 "+material.available,17,sky,TextAnchor.MiddleLeft);
  }
  if(!equipmentRecipeUnique){
   for(int i=0;i<equipmentRecipePath.Count;i++){
    var ancestor=equipmentItems.First(x=>x.item_id==equipmentRecipePath[i]);
    var crumb=new Rect(630+i*91,114,65,65);
    if(i==equipmentRecipePath.Count-1)Fill(new Rect(crumb.x-3,crumb.y-3,crumb.width+6,crumb.height+6),gold);
    EquipmentPageIcon(crumb,ancestor,RecipeSlot(ancestor));
    if(i>0)Type(new Rect(crumb.x-24,crumb.y,22,65),"›",24,gold);
    if(UiButton(crumb,GUIContent.none,GUIStyle.none)){
     equipmentRecipePath.RemoveRange(i+1,equipmentRecipePath.Count-i-1);equipmentRecipeForge=string.IsNullOrEmpty(ancestor.material);equipmentRecipeSources=false;break;
    }
   }
  }else DrawUniqueMarker(new Rect(630,114,65,65),g,false);
  if(Tile(new Rect(968,132,150,42),equipmentRecipeSources?"返回配方":"入手方法")){equipmentRecipeSources=!equipmentRecipeSources;equipmentRecipeSourceMaterial=null;}
  EquipmentRecipeSeal(new Rect(613,190,510,391));
  if(equipmentRecipeSources){
   string source=equipmentRecipeSourceMaterial!=null?equipmentRecipeSourceMaterial+"\n\n":name+"\n\n";
   source+=equipmentRecipeUnique?"记忆碎片：普通关卡胜利、远征宝箱、永久商店兑换。\n\n属性原石：关卡掉落、远征结算与每日任务奖励。":equipmentRecipeSourceMaterial!=null?"装备合成碎片：普通战斗掉落或远征宝箱结算。":EquipmentSourceText(item);
   Type(new Rect(637,199,461,294),source,18,navy,TextAnchor.UpperLeft);
   var target=material??item;
   string targetName=equipmentRecipeUnique?"角色记忆碎片":equipmentRecipeSourceMaterial??target.name;
   string targetId=equipmentRecipeUnique||equipmentRecipeSourceMaterial!=null?"material:"+targetName:target.item_id;
   int stage=EquipmentSourceStage(targetId);
   string destination=stage<0?"尚无已解锁的掉落关卡":"前往 1-"+(stage+1)+" "+StageName(stage)+" · 已解锁";
   if(Tile(new Rect(641,512,456,48),destination,true,stage>=0))OpenEquipmentHunt(targetId,targetName,stage);
  }else{
   if(!equipmentRecipeUnique){
    if(Tile(new Rect(641,202,216,37),"材料合成",!forge,material!=null))equipmentRecipeForge=false;
    if(Tile(new Rect(872,202,216,37),"碎片锻造",forge))equipmentRecipeForge=true;
   }
   var rootBox=new Rect(815,247,112,119);
   if(equipmentRecipeUnique)DrawUniqueMarker(rootBox,g,false);else EquipmentPageIcon(rootBox,item,RecipeSlot(item));
   if(equipmentRecipeUnique){
    RecipeLink(871,785,366,equipmentMemoryShards>=uniqueShards);RecipeLink(871,979,366,MaterialCount("属性原石")>=uniqueStones);
    RecipeMaterialNode(new Rect(734,414,102,112),"记忆碎片","忆",equipmentMemoryShards,uniqueShards);
    RecipeMaterialNode(new Rect(928,414,102,112),"属性原石","石",MaterialCount("属性原石"),uniqueStones);
   }else if(forge){
    RecipeLink(871,871,366,shardHave>=shardCost);RecipeMaterialNode(new Rect(820,414,102,112),"装备合成碎片","晶",shardHave,shardCost);
   }else{
    RecipeLink(871,871,366,material.available>=item.cost);var box=new Rect(820,414,102,112);EquipmentPageIcon(box,material,RecipeSlot(material));
    Fill(new Rect(box.x,box.yMax-29,box.width,29),ivory);Type(new Rect(box.x,box.yMax-29,box.width,29),material.available+" / "+item.cost,18,material.available>=item.cost?navy:rose);
    Type(new Rect(665,535,417,30),material.name+" · 点击查看下级配方",16,navy);
    if(UiButton(box,GUIContent.none,GUIStyle.none)){equipmentRecipePath.Add(material.item_id);equipmentRecipeForge=string.IsNullOrEmpty(material.material);}
   }
  }
  bool ready=equipmentRecipeUnique?unique==null&&(int?)g?["star"]>=uniqueStar&&equipmentMemoryShards>=uniqueShards&&MaterialCount("属性原石")>=uniqueStones:forge?shardHave>=shardCost:material.available>=item.cost;
  string shortage=ready?"材料已满足":equipmentRecipeUnique?"需要 ★"+uniqueStar+" · 记忆碎片 "+equipmentMemoryShards+" / "+uniqueShards+" · 原石 "+MaterialCount("属性原石")+" / "+uniqueStones:forge?"缺少装备合成碎片 "+Mathf.Max(0,shardCost-shardHave):"缺少「"+material.name+"」×"+Mathf.Max(0,item.cost-material.available);
  if(equipmentRecipeUnique&&unique!=null)shortage="专属装备已经解锁";
  if(recipeReturnOverlay==0&&!equipmentRecipeUnique&&equipmentRecipePath.Count==1&&recipeCreatedItem==item.item_id&&item.available>0){
   bool retained=equipmentLoadouts.Any(load=>load.character_id==character.character_id&&load.slot==EquipmentSlotKeys[equipmentPageSlot]&&load.item_id==item.item_id);
   if(!retained){
    Type(new Rect(85,596,1028,43),"已制作「"+item.name+"」×1，可穿戴到原槽位或留在库存。",21,sky);
    if(Tile(new Rect(85,662,250,55),"留在库存")){recipeCreatedItem=null;ReturnFutureRecipe();}
    if(Tile(new Rect(863,662,250,55),"装备到原槽位",true,canChange)){
     string key=EquipmentSlotKeys[equipmentPageSlot];
     var previous=equipmentLoadouts.FirstOrDefault(load=>load.character_id==character.character_id&&load.slot==key);
     AskEquipmentPageEquip(item,key,previous);
    }
    GUI.enabled=outer;return;
   }
  }
  Type(new Rect(85,596,1028,43),shortage,21,ready?sky:rose);
  if(Tile(new Rect(85,662,250,55),"取消 / 返回"))ReturnFutureRecipe();
  if(!equipmentRecipeUnique&&equipmentRecipePath.Count>1&&Tile(new Rect(460,662,250,55),"返回上级配方")){
   equipmentRecipePath.RemoveAt(equipmentRecipePath.Count-1);equipmentRecipeForge=false;equipmentRecipeSources=false;
  }
  if(Tile(new Rect(863,662,250,55),equipmentRecipeUnique?"解锁专武":"制作",true,canChange&&ready)){
   if(equipmentRecipeUnique)AskEquipment("消耗记忆碎片 "+uniqueShards+"、属性原石 "+uniqueStones+"，解锁「"+name+"」。","unlockUnique");
   else if(forge)AskEquipment("消耗装备合成碎片 "+shardCost+"，获得「"+item.name+"」×1。","equipmentForge",item.item_id);
   else AskEquipment("消耗空闲「"+material.name+"」×"+item.cost+"，获得「"+item.name+"」×1。已穿戴装备不消耗。","equipmentCraft",item.item_id);
  }
  GUI.enabled=outer;
 }
}
