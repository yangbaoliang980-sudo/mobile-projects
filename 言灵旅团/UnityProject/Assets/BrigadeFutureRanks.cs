using System;
using System.Linq;
using UnityEngine;

public partial class Brigade {
 Vector2 futureRankScroll,futureChoiceScroll;int futureRankTier,futureRankSlot,recipeReturnOverlay,recipeReturnSelection;
 void DrawFutureRanks(int rank){
  Type(new Rect(610,260,510,43),rank>=4?"已达最高 Rank 4，没有后续需求。":"查看未来 Rank 的六槽装备需求",19,navy,TextAnchor.MiddleLeft);
  if(rank>=4)return;
  inRecordList=true;futureRankScroll=GUI.BeginScrollView(new Rect(607,310,526,330),futureRankScroll,new Rect(0,0,500,(4-rank)*158));
  for(int target=rank+1;target<=4;target++){
   float y=(target-rank-1)*158;EquipmentSurface(new Rect(2,y,493,148),paper);
   Type(new Rect(12,y+7,285,29),"RANK "+target,21,sky,TextAnchor.MiddleLeft);
   if(target==rank+1&&Tile(new Rect(318,y+5,161,34),"Rank 详情"))equipmentPageOverlay=8;
   for(int slot=0;slot<6;slot++){
    string kind=slot%3==0?"weapon":slot%3==1?"armor":"accessory";
    var worn=equipmentLoadouts.FirstOrDefault(x=>x.character_id==equipmentCharacters[equipmentCharacter].character_id&&x.slot==EquipmentSlotKeys[slot]);
    var sample=target==rank+1?(worn==null?null:equipmentItems.FirstOrDefault(x=>x.item_id==worn.item_id)):equipmentItems.Where(x=>x.slot==kind).OrderBy(x=>x.rank).ThenBy(x=>x.item_id).FirstOrDefault();
    var rect=new Rect(12+slot*79,y+45,73,77);EquipmentPageIcon(rect,sample,slot,sample==null);
    if(UiButton(rect,new GUIContent("","查看可替代装备与获取方法"),GUIStyle.none)){futureRankTier=target-1;futureRankSlot=slot;futureChoiceScroll=Vector2.zero;equipmentPageOverlay=7;}
   }
   Type(new Rect(12,y+122,470,22),target==rank+1?"显示当前六槽；缺槽点图标查看获取方法":"装备类型示意；每次晋升重新准备六件",13,sky);
  }
  GUI.EndScrollView();inRecordList=false;
 }
 void DrawNextRankSummary(){
  var c=equipmentCharacters[equipmentCharacter];int rank=(int?)equipmentGrowth?[c.character_id]?["rank"]??1;
  var p=EquipmentPreviewFor("equipmentRankUp");
  int count=equipmentLoadouts.Count(x=>x.character_id==c.character_id);bool full=count==6;
  Fill(new Rect(0,0,1200,800),new Color(.025f,.04f,.09f,.70f));EquipmentSurface(new Rect(270,45,660,710),paper);
  EquipmentRibbon(new Rect(278,53,644,48));Type(new Rect(290,53,620,48),"Rank 晋升详情",27,Color.white);
  Type(new Rect(302,117,596,36),Skins[IdentityIndex(c.character_id)].name+"  RANK "+rank+" → "+(rank+1)+" · 装备 "+count+" / 6",23,navy,TextAnchor.MiddleLeft);
  for(int slot=0;slot<6;slot++){
   var worn=equipmentLoadouts.FirstOrDefault(x=>x.character_id==c.character_id&&x.slot==EquipmentSlotKeys[slot]);
   var item=worn==null?null:equipmentItems.FirstOrDefault(x=>x.item_id==worn.item_id);
   var r=new Rect(302+slot*99,170,89,99);EquipmentPageIcon(r,item,slot,item==null);
   if(UiButton(r,new GUIContent("","进入此槽装备与获取流程"),GUIStyle.none)){
    equipmentPageOverlay=0;SetEquipmentSection(0);SelectEquipmentPageSlot(slot);
   }
  }
  Type(new Rect(302,279,596,43),"点装备槽进入处理；晋升消耗六件，保留装备属性。",18,navy);
  if(full&&p!=null){
   Type(new Rect(302,338,596,39),"按当前装备晋升后的属性",23,navy,TextAnchor.MiddleLeft);
   DrawPreviewRows(p,390);
   Type(new Rect(302,553,596,55),"以当前装备强化等级计算，未假定强化满级。\n最终消耗仍需在晋升确认框核对。",17,sky);
  }else{
   Type(new Rect(302,350,596,40),rank>=4?"已达本版最高 Rank":"尚缺 "+(6-count)+" 个装备槽",25,rose);
   string missing=string.Join("、",Enumerable.Range(0,6).Where(i=>!equipmentLoadouts.Any(x=>x.character_id==c.character_id&&x.slot==EquipmentSlotKeys[i])).Select(i=>EquipmentSlotName(EquipmentSlotKeys[i])+(i/3+1)));
   Type(new Rect(302,410,596,80),missing,22,navy);
   Type(new Rect(302,510,596,75),"缺槽的装备尚未确定，暂不显示完整晋升结果。\n先补齐六槽，再返回核对属性与战力。",19,navy);
  }
  if(Tile(new Rect(302,666,270,58),"返回 Rank 列表")){equipmentPageOverlay=5;characterDetailTab=1;}
  if(Tile(new Rect(628,666,270,58),full?"前往晋升确认":"前往补齐装备",true,rank<4)){
   equipmentPageOverlay=0;SetEquipmentSection(full?1:0);
   if(!full)SelectEquipmentPageSlot(Enumerable.Range(0,6).First(i=>!equipmentLoadouts.Any(x=>x.character_id==c.character_id&&x.slot==EquipmentSlotKeys[i])));
  }
 }
 void DrawFutureRankChoices(){
  Fill(new Rect(0,0,1200,800),new Color(.025f,.04f,.09f,.70f));EquipmentSurface(new Rect(190,80,820,650),paper);
  EquipmentRibbon(new Rect(198,88,804,50));Type(new Rect(210,88,780,50),"RANK "+(futureRankTier+1)+" · 可选装备",26,Color.white);
  string kind=futureRankSlot%3==0?"weapon":futureRankSlot%3==1?"armor":"accessory";
  Type(new Rect(220,153,760,44),"本槽类型："+EquipmentSlotName(EquipmentSlotKeys[futureRankSlot])+"；同类两槽各需一件，无品级门槛",20,navy);
  var choices=equipmentItems.Select((item,index)=>new{item,index}).Where(x=>x.item.slot==kind).OrderBy(x=>x.item.rank).ThenBy(x=>x.item.item_id).ToArray();
  inRecordList=true;futureChoiceScroll=GUI.BeginScrollView(new Rect(218,210,764,400),futureChoiceScroll,new Rect(0,0,740,Mathf.Max(395,choices.Length*96)));
  for(int i=0;i<choices.Length;i++){
   var item=choices[i].item;float y=i*96;
   EquipmentPageIcon(new Rect(5,y+4,73,77),item,futureRankSlot);
   Type(new Rect(95,y+8,415,33),item.name+" · 品级 "+item.rank,21,navy,TextAnchor.MiddleLeft);
   Type(new Rect(95,y+45,415,27),"持有 "+item.owned+" / 空闲 "+item.available,18,sky,TextAnchor.MiddleLeft);
   if(Tile(new Rect(535,y+22,195,48),"入手方法")){
    recipeReturnSelection=equipmentSelection;equipmentSelection=choices[i].index;OpenEquipmentRecipe();recipeReturnOverlay=7;
   }
  }
  GUI.EndScrollView();inRecordList=false;
  if(Tile(new Rect(425,650,350,55),"返回 Rank 列表"))equipmentPageOverlay=5;
 }
 void ReturnFutureRecipe(){
  if(recipeReturnOverlay!=0){equipmentPageOverlay=recipeReturnOverlay;equipmentSelection=recipeReturnSelection;recipeReturnOverlay=0;}
  else equipmentPageOverlay=0;
 }
}
