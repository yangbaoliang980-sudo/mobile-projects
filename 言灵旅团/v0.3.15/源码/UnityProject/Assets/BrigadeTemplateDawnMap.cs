using System;
using System.Collections.Generic;
using System.Globalization;
using System.Linq;
using Newtonsoft.Json.Linq;
using UnityEngine;

public partial class Brigade {
 readonly Dictionary<string,string> templatePanFocus=new Dictionary<string,string>();
 string templatePanTarget;
 Vector2 templatePanDown;
 float templatePanStart;
 bool templatePanMoved;

 void DrawTemplatePan(JObject node,JObject data,Rect rect,List<JObject> patches,string instance,string target){
  var extent=TemplateRect(node["extent"],data,Vector2.zero);
  var inner=new Rect(0,0,Mathf.Max(rect.width,extent.width),Mathf.Max(rect.height,extent.height));
  float limit=inner.width-rect.width;
  string focus=TemplateString(TemplateValue(node["focusKey"],data));
  templateScroll.TryGetValue(target,out var current);
  if(!templatePanFocus.TryGetValue(target,out string prior)||prior!=focus){
   templatePanFocus[target]=focus;
   float initial=(float)TemplateNumber(TemplateValue(node["initialPan"],data));
   if(target=="dawn.route/map-canvas"&&restoredDawnRoutePan.HasValue){initial=restoredDawnRoutePan.Value;restoredDawnRoutePan=null;}
   current.x=Mathf.Clamp(initial,0,limit);
  }
  templateControls.Add(new TemplateControl{target=target,id=(string)node["id"],kind="scroll-x",area=rect,enabled=GUI.enabled,data=data,node=node});
  var e=Event.current;
  if(GUI.enabled){
   if(e.type==EventType.MouseDown&&e.button==0&&rect.Contains(e.mousePosition)){
    templatePanTarget=target;templatePanDown=e.mousePosition;templatePanStart=current.x;templatePanMoved=false;
   }else if(e.type==EventType.MouseDrag&&templatePanTarget==target){
    if((e.mousePosition-templatePanDown).sqrMagnitude>64)templatePanMoved=true;
    if(templatePanMoved){
     current.x=Mathf.Clamp(templatePanStart+templatePanDown.x-e.mousePosition.x,0,limit);
     GUIUtility.hotControl=0;e.Use();
    }
   }else if(e.type==EventType.MouseUp&&templatePanTarget==target){
    templatePanTarget=null;
    if(templatePanMoved){GUIUtility.hotControl=0;RecordTemplateInput("scroll",target,current.x.ToString(CultureInfo.InvariantCulture));e.Use();}
   }else if(e.type==EventType.ScrollWheel&&rect.Contains(e.mousePosition)){
    float previous=current.x;
    current.x=Mathf.Clamp(current.x+(e.delta.x+e.delta.y)*45,0,limit);
    if(previous!=current.x)RecordTemplateInput("scroll",target,current.x.ToString(CultureInfo.InvariantCulture));
    e.Use();
   }
  }else if(templatePanTarget==target)templatePanTarget=null;
  current.x=Mathf.Clamp(current.x,0,limit);
  bool withinList=inRecordList;inRecordList=true;
  var actual=GUI.BeginScrollView(rect,current,inner,false,false,GUIStyle.none,GUIStyle.none);
  try{DrawTemplateNodes(node["children"] as JArray,data,Vector2.zero,patches,instance,null);}
  finally{GUI.EndScrollView();inRecordList=withinList;}
  templateScroll[target]=actual;
 }
 static Vector2 DawnRouteTemplatePoint(JToken entry){
  return new Vector2(270+(int)entry["col"]*350,300+((int)entry["row"]-((int)entry["rows"]-1)/2f)*200);
 }
 JObject DawnRouteTemplateData(bool interactive,bool preview,bool canvasOnly=false,bool sample=false){
  int area=(int?)MazeRun?["area"]??0;
  var actual=MazeRun?["areas"]?[area] as JArray;
  var source=actual??new JArray(
   new JObject{["id"]="0:0:0",["col"]=0,["row"]=0,["rows"]=1,["kind"]="normal",["status"]="clear",["next"]=new JArray("0:1:0","0:1:1")},
   new JObject{["id"]="0:1:0",["col"]=1,["row"]=0,["rows"]=2,["kind"]="event",["status"]="open",["next"]=new JArray()},
   new JObject{["id"]="0:1:1",["col"]=1,["row"]=1,["rows"]=2,["kind"]="shop",["status"]="open",["next"]=new JArray()});
  var available=new HashSet<string>((MazeRun?["available"] as JArray)?.Values<string>()??Enumerable.Empty<string>());
  string currentId=(string)MazeRun?["node"];
  if(sample&&actual==null){currentId="0:0:0";available.Add("0:1:0");}
  var edges=new JArray();var nodes=new JArray();
  var byId=source.ToDictionary(entry=>(string)entry["id"],entry=>entry);
  foreach(var entry in source){
   string id=(string)entry["id"],kind=(string)entry["kind"],state=(string)entry["status"];
   bool isCombat=kind=="normal"||kind=="extreme"||kind=="hell"||kind=="boss";
   bool isCurrent=id==currentId,can=available.Contains(id),cleared=state=="clear",passed=state=="pass";
   var point=DawnRouteTemplatePoint(entry);
   foreach(string next in entry["next"].Values<string>()){
    if(!byId.TryGetValue(next,out JToken target))continue;
    var offset=DawnRouteTemplatePoint(target)-point;
    bool lit=isCurrent&&available.Contains(next)||(cleared||passed)&&((string)target["status"]=="clear"||(string)target["status"]=="pass"||next==currentId);
    edges.Add(new JObject{["id"]=id+"/"+next,["origin"]=new JArray(point.x,point.y,1,1),
     ["line"]=new JArray(0,0,offset.x,offset.y),["highlight"]=lit?"active":"inactive"});
   }
   var authored=entry["managed"] as JObject;
   string label=(string)authored?["name"]??MazeKind(kind);
   string reward=kind=="relic"?"遗物三选一":kind=="sign"?"伙伴 / 金币":kind=="shop"?"金币购买":"事件选择";
   nodes.Add(new JObject{
    ["id"]=id.Replace(':','-'),["nodeId"]=id,["anchor"]=new JArray(point.x,point.y,1,1),["kind"]=kind,
    ["caption"]=string.IsNullOrEmpty(label)?kind:label,["statusLabel"]=isCurrent?"当前位置":cleared?"CLEAR":"PASS",["namedStatus"]=isCurrent||cleared||passed,
    ["isCombat"]=isCombat,["nodeClosed"]=state=="closed",["nodeCurrent"]=isCurrent,["reachable"]=can,["area"]=area,
    ["combatRewards"]=isCombat&&entry["victory_rewards"]!=null,["hasAuthoredReward"]=false,["authoredReward"]="",
    ["victoryRewards"]=entry["victory_rewards"]?.DeepClone(),
    ["unitArt"]=(int?)entry["enemy_art"]??-1,["managedNodeArt"]=(string)authored?["art"]??"",
    ["canSelect"]=interactive||isCurrent&&preview,
    ["hint"]=isCurrent?"返回当前地点":can?"前往此节点":"查看路线条件",
    ["supportLine"]=isCurrent?"当前位置 · 点击查看":cleared?"已完成":passed?"已跳过":reward
   });
  }
  bool practice=(bool?)MazeRun?["practice"]==true;
  float width=Mathf.Max(1180,620+(source.Count==0?0:source.Max(entry=>(int)entry["col"]))*350);
  return new JObject{
   ["nodes"]=nodes,["edges"]=edges,["size"]=new JArray(0,0,width,610),
   ["camera"]=Mathf.Max(0,((int?)MazeNode?["col"]??0)*350),
   ["cameraId"]=MazeRun?["id"]+":"+area+":"+currentId+":"+MazePhase+":"+dawnRouteReset,
   ["interactive"]=interactive,["preview"]=preview,["showFooter"]=interactive&&!canvasOnly,
   ["memberCount"]="角色 "+(MazeRun?["members"]?.Count()??0),["relicCount"]="遗物 "+(MazeRun?["relics"]?.Count()??0),
   ["departure"]=interactive&&MazeRun?["departure_receipt"] is JObject,["practice"]=practice,["practiceBadge"]=interactive&&practice,
   ["retreatLabel"]=practice?"退出练习":"撤退（无奖励）",["returnLabel"]=practice?"结束练习":"归还（有奖励）",
   ["mapArt"]=(string)MazeRun?["authored_route"]?["art"],["showManagedArt"]=interactive&&MazeRun?["authored_route"]?["art"]!=null,
   ["showBackdrop"]=sample
  };
 }
 int dawnRouteReset;
 float? restoredDawnRoutePan;
 bool DawnRouteTemplateAction(string action,JObject data){
  if(busy||MazeRun==null)return false;
  switch(action){
   case "route.members":mazePage="members";return true;
   case "route.relics":mazePage="relics";mazeScroll=Vector2.zero;return true;
   case "route.build":ShowMazeBuild();return true;
   case "route.departure":
    if(!(MazeRun["departure_receipt"] is JObject departure))return false;
    mazeInfo="出发奖励\n\n"+string.Join("\n",departure["lines"].Values<string>());return true;
   case "route.retreat":
    MazeConfirm((bool?)MazeRun["practice"]==true?"退出练习？本场已提交的评分保留，局内收益清除。":"放弃本局奖励并返还实际消耗的护照？学习记录保留。","retreat");return true;
   case "route.return":MazeConfirm(MazeReturnPreview(),"return");return true;
   case "route.close-preview":mazePage="";return true;
   case "route.select-node":return SelectDawnRouteTemplateNode((string)data["nodeId"],(bool?)data["interactive"]==true);
   default:return false;
  }
 }
 bool SelectDawnRouteTemplateNode(string id,bool interactive){
  var nodes=(JArray)MazeRun["areas"][(int)MazeRun["area"]];
  var choice=nodes.FirstOrDefault(entry=>(string)entry["id"]==id);
  if(choice==null)return false;
  string kind=(string)choice["kind"],status=(string)choice["status"];
  if(id==(string)MazeRun["node"]){
   if(!interactive)mazePage="";
   else mazeInfo=MazeNodeReward(kind,choice["victory_rewards"])+"\n当前地点已完成，请沿亮起的路线选择下一个地点。";
   return true;
  }
  if(!interactive)return false;
  if(MazeRun["available"].Values<string>().Contains(id)){
   MazeConfirm("前往「"+MazeKind(kind)+"」\n"+MazeNodeReward(kind,choice["victory_rewards"])+"\n确认后同列其他路线关闭。","node",id);
   return true;
  }
  var parents=nodes.Where(previous=>previous["next"].Values<string>().Contains(id));
  string prerequisites=string.Join("、",parents.Select(previous=>"第 "+((int)previous["col"]+1)+" 列「"+MazeKind((string)previous["kind"])+"」").Distinct());
  string reach=status=="clear"||status=="pass"||((int?)MazeNode?["col"]??0)>=(int)choice["col"]?
   "此分支已走过或已随路线锁定。":string.IsNullOrEmpty(prerequisites)?"请先完成当前位置。":"先到达并完成 "+prerequisites+"，再选择通往这里的连线。";
  mazeInfo=MazeKind(kind)+"\n"+reach+"\n可前进的路线在地图上以亮色标出。";
  return true;
 }
 bool DrawDawnRouteTemplateNative(string component,Rect rect,string text,JObject data){
  switch(component){
   case "dawn-route-background":WithHomeRect(new Rect(0,0,1200,800),rect,PaintDawnRouteBackground);return true;
   case "dawn-route-custom-background":
    var asset=ManagedTexture(text);if(asset)UiTexture(rect,asset,ScaleMode.ScaleAndCrop);return true;
   case "dawn-route-edge":
    var from=rect.position;var to=rect.position+rect.size;bool active=text=="active";
    DawnRouteStroke(from,to,12,new Color(.12f,.13f,.27f));
    DawnRouteStroke(from,to,8,active?new Color(.43f,.68f,1):new Color(.35f,.38f,.53f));
    DawnRouteStroke(from,to,3,active?Color.white:new Color(.53f,.55f,.66f));return true;
   case "dawn-route-node":
    var tint=GUI.color;
    if((bool?)data["nodeClosed"]==true)GUI.color=new Color(.6f,.6f,.7f,.6f);
    try{
     var authored=ManagedTexture((string)data["managedNodeArt"]);
     if(authored)UiTexture(new Rect(rect.center.x-90,rect.y+15,180,108),authored,ScaleMode.ScaleToFit);
     else DawnNodeArt(new Vector2(rect.center.x,rect.y+rect.height*105/174),text,(bool?)data["nodeCurrent"]==true&&MazeRun!=null,
      (bool?)data["reachable"]==true,(int?)data["unitArt"]??-1);
    }finally{GUI.color=tint;}
    return true;
   case "dawn-route-rewards":
    DawnMapRewards(new Vector2(rect.center.x,rect.y-48),data["victoryRewards"]);
    return true;
   default:return false;
  }
 }
}
