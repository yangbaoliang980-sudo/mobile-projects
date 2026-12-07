using System;
using System.Linq;
using Newtonsoft.Json.Linq;
using UnityEngine;

public partial class Brigade {
 // 蓝图 §1（P0 战力值系统）：养成操作完成后展示「+N / -N」飘字。
 // 红涨绿跌遵循 A 股 / 国内游戏惯例；数值来自 CharacterPower 的真实重算，不写死、不伪造。
 float powerFloatUntil;
 int powerFloatDelta;
 string powerFloatNote="";
 int powerBefore;
 bool powerArmed;

 // 当前装备页角色的战力。装备操作后 ReadEquipment 会刷新 equipmentGrowth / equipmentLoadouts，
 // 因此前后两次调用可以真实反映穿戴、卸下、锻造、Rank、技能、一键装备带来的变化。
 int EquipmentPower(){
  if(equipmentCharacters==null||equipmentCharacters.Length==0)return 0;
  var c=equipmentCharacters[Mathf.Clamp(equipmentCharacter,0,equipmentCharacters.Length-1)];
  return c.power;
 }
 void ArmPower(){powerBefore=EquipmentPower();powerArmed=true;}
 void CommitPower(string note){
  if(!powerArmed)return;
  powerArmed=false;
  int delta=EquipmentPower()-powerBefore;
  if(delta==0)return;
  powerFloatDelta=delta;powerFloatNote=note;powerFloatUntil=Now+2.4f;
 }
 // 等级强化走 Submit("train") → SaveDesk → LoadDesk 刷新 view，用独立的快照对覆盖。
 int trainBefore;bool trainArmed;
 void ArmTrainPower(){
  var m=Roster().FirstOrDefault(x=>HeroIndex(x)==featured);
  trainBefore=m==null?0:CharacterPower(m,equipmentGrowth?[(string)m["character_id"]]);
  trainArmed=m!=null;
 }
 void CommitTrainPower(string note){
  if(!trainArmed)return;trainArmed=false;
  var m=Roster().FirstOrDefault(x=>HeroIndex(x)==featured);
  if(m==null)return;
  int delta=CharacterPower(m,equipmentGrowth?[(string)m["character_id"]])-trainBefore;
  if(delta==0)return;
  powerFloatDelta=delta;powerFloatNote=note;powerFloatUntil=Now+2.4f;
 }
 void DrawPowerFloat(){
  if(Now>=powerFloatUntil)return;
  float left=powerFloatUntil-Now;
  float rise=1-Mathf.Clamp01(left/2.4f);
  float alpha=Mathf.Clamp01(left/.55f)*Mathf.Clamp01((2.4f-left)/.15f);
  // 落点选在装备页中央立绘区：避开顶部角色标签/战力数字、两侧装备槽与底部状态行。
  var r=new Rect(430,250-rise*26,340,52);
  var saved=GUI.color;
  GUI.color=saved*new Color(1,1,1,alpha);
  Fill(r,new Color(.05f,.09f,.16f,.88f));
  Fill(new Rect(r.x,r.y,r.width,2),powerFloatDelta>0?new Color(.92f,.28f,.28f):new Color(.24f,.74f,.42f));
  Type(new Rect(r.x+10,r.y,120,r.height),powerFloatNote,15,new Color(.78f,.86f,.96f),TextAnchor.MiddleLeft);
  string text=(powerFloatDelta>0?"+":"")+powerFloatDelta.ToString("N0");
  Type(new Rect(r.x+124,r.y,196,r.height),text,30,
   powerFloatDelta>0?new Color(1,.38f,.36f):new Color(.36f,.88f,.54f),TextAnchor.MiddleRight);
  GUI.color=saved;
 }
}
