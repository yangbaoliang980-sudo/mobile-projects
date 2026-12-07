using System;
using System.Collections;
using System.Linq;
using Newtonsoft.Json.Linq;
using UnityEngine;

public partial class Brigade {
 static readonly string[] AutoOperations={"fills","upgrades","skills","level"};
 static readonly string[] AutoLabels={"装备空槽","强化装备","强化技能","角色升级"};
 readonly bool[] autoGrowthSelected={true,true,true,true};
 JObject autoGrowthPlan,autoGrowthRequest;Vector2 autoGrowthScroll;
 void OpenAutoGrowth(){
  equipmentPageOverlay=6;autoGrowthScroll=Vector2.zero;
  for(int i=0;i<autoGrowthSelected.Length;i++)autoGrowthSelected[i]=true;
  StartCoroutine(PreviewAutoGrowth());
 }
 IEnumerator PreviewAutoGrowth(){
  if(busy)yield break;busy=true;notice="";autoGrowthPlan=null;
  var selection=new JArray(AutoOperations.Where((_,index)=>autoGrowthSelected[index]));
  yield return Fetch("studyAdventure",new JObject{["op"]="autoGrowthPreview",["character_id"]=equipmentCharacters[equipmentCharacter].character_id,["selection"]=selection},j=>{
   autoGrowthPlan=j;
   var selected=j["selection"] as JArray;
   for(int i=0;i<autoGrowthSelected.Length;i++)
    autoGrowthSelected[i]=selected!=null?selected.Values<string>().Contains(AutoOperations[i]):(bool?)j["only_training"]!=true||i>=2;
   if(j["pending_request"]!=null){
    autoGrowthRequest=AutoBody((string)j["pending_request"]);
    int target=Array.FindIndex(equipmentCharacters,c=>c.character_id==(string)j["character_id"]);
    if(target>=0){equipmentCharacter=target;featured=IdentityIndex(equipmentCharacters[target].character_id);}
   }else autoGrowthRequest=null;
  });busy=false;
 }
 JObject AutoBody(string request){
  var body=new JObject{["op"]="autoGrowthExecute",["character_id"]=autoGrowthPlan["character_id"],["only_training"]=autoGrowthPlan["only_training"],["fingerprint"]=autoGrowthPlan["fingerprint"],["request_id"]=request};
  if(autoGrowthPlan["selection"]!=null)body["selection"]=autoGrowthPlan["selection"].DeepClone();
  return body;
 }
 IEnumerator ExecuteAutoGrowth(){
  if(busy||autoGrowthPlan==null)yield break;
  if(autoGrowthRequest==null)autoGrowthRequest=AutoBody("auto."+Guid.NewGuid().ToString("N"));
  busy=true;notice="";bool complete=false;
  yield return Fetch("studyAdventure",autoGrowthRequest,j=>complete=(bool?)j["complete"]==true);
  string error=notice;
  yield return LoadDesk();
  SelectEquipmentPageSlot(equipmentPageSlot);
  if(complete){autoGrowthRequest=null;equipmentPageOverlay=0;equipmentInfoTitle="综合强化完成";equipmentInfo="已完成预览中的强化项目。\n\n当前角色的等级、技能、装备与材料持有量已刷新。\n同一操作凭据重试不会重复扣除。";}
  else notice=(error!=""?error:"未收到完成回执")+"；请重试原操作，已完成项目不会重复执行。";
  busy=false;
 }
 void DrawAutoGrowth(){
  bool outer=GUI.enabled;GUI.enabled=outer&&!busy;
  Fill(new Rect(0,0,1200,800),new Color(.025f,.04f,.09f,.68f));EquipmentSurface(new Rect(285,40,630,720),paper);
  EquipmentRibbon(new Rect(293,48,614,48));Type(new Rect(305,48,590,48),"综合自动强化确认",27,Color.white);
  if(autoGrowthPlan==null){
   Type(new Rect(320,200,560,200),busy?"正在核对当前角色的强化计划…":notice,21,navy);
   if(Tile(new Rect(625,675,245,60),"重新预览",true))StartCoroutine(PreviewAutoGrowth());
  }else{
   string cid=(string)autoGrowthPlan["character_id"];var ep=autoGrowthPlan["equipment"];
   var level=autoGrowthPlan["level"] as JObject;
   Type(new Rect(320,108,560,40),Skins[IdentityIndex(cid)].name+" · "+(autoGrowthRequest==null?"确认后执行下列项目":"恢复未完成的强化"),22,navy);
   Type(new Rect(320,154,560,35),"训练代币  "+(level?["cost"]?.ToString()??"0")+" / 持有 "+autoGrowthPlan["token_have"],20,sky,TextAnchor.MiddleLeft);
   Type(new Rect(320,190,560,35),"强化晶石  "+ep["cost"]+" / 持有 "+autoGrowthPlan["crystal_have"],20,(bool?)autoGrowthPlan["can_execute"]==true?sky:rose,TextAnchor.MiddleLeft);
   int count=((JArray)ep["fills"]).Count+((JArray)ep["upgrades"]).Count+((JArray)ep["skills"]).Count;
   inRecordList=true;autoGrowthScroll=GUI.BeginScrollView(new Rect(315,238,570,310),autoGrowthScroll,new Rect(0,0,545,Mathf.Max(305,120+count*65)));
   float y=0;
   Type(new Rect(5,y,530,45),level!=null?"角色等级  Lv."+level["before"]+" → Lv."+level["after"]:"角色等级  "+autoGrowthPlan["level_note"],19,navy,TextAnchor.MiddleLeft);y+=53;
   foreach(var row in ep["fills"]){Type(new Rect(5,y,530,55),"装备空槽  "+EquipmentSlotName((string)row["slot"])+"："+row["name"],18,navy,TextAnchor.MiddleLeft);y+=65;}
   foreach(var row in ep["upgrades"]){Type(new Rect(5,y,530,55),row["name"]+"  Lv."+row["before"]+" → "+row["after"]+"  晶石 "+row["cost"],18,navy,TextAnchor.MiddleLeft);y+=65;}
   foreach(var row in ep["skills"]){Type(new Rect(5,y,530,55),"技能 "+row["slot"]+"  Lv."+row["before"]+" → "+row["after"]+"  晶石 "+row["cost"],18,navy,TextAnchor.MiddleLeft);y+=65;}
   GUI.EndScrollView();inRecordList=false;
   Type(new Rect(320,555,560,48),(string)autoGrowthPlan["note"],16,sky);
   for(int i=0;i<AutoOperations.Length;i++)
    if(Tile(new Rect(320+i*140,610,135,42),(autoGrowthSelected[i]?"☑ ":"□ ")+AutoLabels[i],autoGrowthSelected[i],autoGrowthRequest==null)){
     autoGrowthSelected[i]=!autoGrowthSelected[i];autoGrowthScroll=Vector2.zero;
     StartCoroutine(PreviewAutoGrowth());GUI.enabled=outer;return;
    }
   if(Tile(new Rect(625,675,245,60),autoGrowthRequest!=null?"重试原操作":(bool?)autoGrowthPlan["can_execute"]==true?"确认所选":"所选项目暂不可执行",true,autoGrowthRequest!=null||(bool?)autoGrowthPlan["can_execute"]==true))StartCoroutine(ExecuteAutoGrowth());
  }
  if(notice!="")Type(new Rect(315,652,570,23),notice,12,rose);
  if(Tile(new Rect(325,675,245,60),autoGrowthRequest==null?"取消":"稍后继续"))equipmentPageOverlay=0;
  GUI.enabled=outer;
 }
}
