using System;
using Newtonsoft.Json.Linq;
using UnityEngine;

public partial class Brigade {
 bool growthReceiptOpen;
 string growthReceiptTitle,growthReceiptCharacter,growthReceiptChange,growthReceiptBalance,growthReceiptPower;
 int growthReceiptHero;
 float growthReceiptAt;
 JToken pendingGrowthBefore;
 string pendingGrowthCharacter;
 int pendingGrowthShards,pendingGrowthStones,pendingGrowthSlots,pendingGrowthCrystals;
 void ArmGrowthReceipt(string cid){
  pendingGrowthCharacter=cid;pendingGrowthBefore=equipmentGrowth?[cid]?.DeepClone();pendingGrowthShards=equipmentMemoryShards;
  pendingGrowthCrystals=MaterialCount("远征强化晶石");pendingGrowthStones=MaterialCount("属性原石");pendingGrowthSlots=0;
  if(equipmentLoadouts!=null)foreach(var row in equipmentLoadouts)if(row.character_id==cid)pendingGrowthSlots++;
 }
 void CommitGrowthReceipt(string op){
  var after=equipmentGrowth?[pendingGrowthCharacter];
  if(after==null||pendingGrowthBefore==null)return;
  string change=null;
  if(op=="blossom")change="★ "+pendingGrowthBefore["star"]+"   →   ★ "+after["star"];
  else if(op=="equipmentRankUp")change="RANK "+pendingGrowthBefore["rank"]+"   →   RANK "+after["rank"];
  else if(op=="unlockUnique")change=(string)after["unique"]?["name"]+" · 已解锁";
  else if(op=="upgradeUniqueSP")change=(string)after["unique"]?["name"]+" · SP 强化完成";
  else return;
  growthReceiptHero=IdentityIndex(pendingGrowthCharacter);growthReceiptCharacter=Skins[growthReceiptHero].name;
  growthReceiptTitle=op=="blossom"?"才能开花完成":op=="equipmentRankUp"?"RANK 晋升完成":op=="upgradeUniqueSP"?"SP 强化完成":"专属装备解锁";
  growthReceiptChange=change;
  growthReceiptPower="战力 "+powerBefore+" → "+EquipmentPower();
  int spent=pendingGrowthShards-equipmentMemoryShards;
  growthReceiptBalance="当前记忆碎片 "+equipmentMemoryShards+(spent>0?"  ·  本次消耗 "+spent:"");
  if(op=="equipmentRankUp")growthReceiptBalance="已消耗穿戴装备 "+pendingGrowthSlots+" 件\n装备属性保留并获得晋升成长 · 六槽已清空\n属性原石未消耗，当前 "+MaterialCount("属性原石");
  else if(op=="unlockUnique")growthReceiptBalance="记忆碎片 "+pendingGrowthShards+" → "+equipmentMemoryShards+"（消耗 "+spent+"）\n属性原石 "+pendingGrowthStones+" → "+MaterialCount("属性原石")+"（消耗 "+(pendingGrowthStones-MaterialCount("属性原石"))+"）";
  if(op=="upgradeUniqueSP")growthReceiptBalance="记忆碎片 "+pendingGrowthShards+" → "+equipmentMemoryShards+"\n强化晶石 "+pendingGrowthCrystals+" → "+MaterialCount("远征强化晶石");
  growthReceiptAt=Now;growthReceiptOpen=true;
 }
 void DrawGrowthReceipt(){
  if(!growthReceiptOpen)return;
  Fill(new Rect(0,0,1200,800),new Color(.025f,.05f,.12f,.76f));
  var tint=GUI.color;
  float age=Now-growthReceiptAt;
  float alpha=presentationMotion=="none"||presentationMotion=="reduced"?1:Mathf.Clamp01(age/.22f);
  GUI.color=tint*new Color(1,1,1,alpha);
  Sheet(new Rect(220,104,760,586),paper);
  Fill(new Rect(228,112,744,57),sky);Type(new Rect(228,112,744,57),growthReceiptTitle,30,Color.white);
  DrawCultureCard(new Rect(244,194,280,334),growthReceiptHero);
  Type(new Rect(548,210,400,48),growthReceiptCharacter,29,navy);
  Type(new Rect(548,280,400,62),growthReceiptChange,27,new Color(.70f,.45f,.10f));
  Type(new Rect(548,353,400,35),growthReceiptPower,23,sky);
  Type(new Rect(548,397,400,56),"成长已保存\n下一场战斗使用更新后的角色状态",18,navy);
  Type(new Rect(548,456,400,98),growthReceiptBalance,18,sky);
  GUI.color=tint;
  if(Tile(new Rect(440,598,320,58),"继续培养",true))growthReceiptOpen=false;
 }
}

