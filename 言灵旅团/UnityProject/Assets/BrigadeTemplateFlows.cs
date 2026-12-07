using System;
using System.Collections.Generic;
using Newtonsoft.Json.Linq;
using UnityEngine;

public partial class Brigade {
 sealed class TemplateOverlay {
  public string template,focus;
  public JObject data;
  public Action<string> finish;
 }
 readonly List<TemplateOverlay> templateStack=new List<TemplateOverlay>();
 Action<string> templateShopFlowResult;

 void DrawWithTemplateStack(){
  if(templateDesign!=null){DrawTemplateDesign();return;}
  if(templateStack.Count==0){DrawGameGUI();return;}
  var input=Event.current;
  var old=input.type;
  bool wantsInput=input.isMouse||input.isKey||old==EventType.ScrollWheel;
  bool prior=GUI.enabled;
  if(wantsInput)input.type=EventType.Ignore;
  GUI.enabled=false;
  try{
   DrawGameGUI();
   for(int i=0;i<templateStack.Count-1;i++)DrawAuthoredTemplate(templateStack[i].template,templateStack[i].data);
  }finally{
   GUI.enabled=prior;
   if(wantsInput)input.type=old;
  }
  var top=templateStack[templateStack.Count-1];
  GUI.matrix=Matrix4x4.Scale(new Vector3(Screen.width/1200f,Screen.height/800f,1));
  if((string)LoadAuthoredTemplate(top.template)?["presentation"]=="popup")
   Fill(new Rect(0,0,1200,800),new Color(0,0,0,.55f));
  DrawAuthoredTemplate(top.template,top.data);
  if(Event.current.type==EventType.KeyDown&&Event.current.keyCode==KeyCode.Escape){
   Event.current.Use();
   CloseTemplateOverlay("cancel");
  }
 }
 bool OpenTemplateOverlay(string id,JObject data,Action<string> result){
  var definition=LoadAuthoredTemplate(id);
  if(definition?["presentation"]==null||templateStack.Count>=12)return false;
  var viewData=(JObject)data.DeepClone();
  if(definition["fixed"] is JObject fixedData)
   foreach(var field in fixedData)viewData[field.Key]=field.Value.DeepClone();
  templateStack.Add(new TemplateOverlay{template=id,focus=templateFocus,data=viewData,finish=result});
  templateFocus=null;GUI.FocusControl(null);
  return true;
 }
 bool CloseTemplateOverlay(string result){
  if(templateStack.Count==0)return false;
  var top=templateStack[templateStack.Count-1];
  templateStack.RemoveAt(templateStack.Count-1);
  templateFocus=top.focus;templateRestoreFocus=true;
  top.finish?.Invoke(result);
  return true;
 }
 bool StartTemplateFlow(TemplateControl control){
  var name=(string)control.node["flow"];
  var flow=templateDefinition?["flows"]?[name]??managedContent?["template_flows"]?[name];
  if(!(flow is JObject graph))return false;
  var steps=graph["steps"] as JObject;
  var initial=(string)graph["entry"];
  if(initial==null||steps?[initial]==null)return false;
  RunTemplateFlowStep(steps,initial,control.data,0);
  return true;
 }
 void RunTemplateFlowStep(JObject steps,string id,JObject context,int depth){
  if(depth>=80||id==null||!(steps[id] is JObject stage))return;
  string action=(string)stage["action"];
  if(action==null)return;
  bool accepted=RunTemplateAction(action,context,result=>{
   RunTemplateFlowStep(steps,(string)stage[result],context,depth+1);
  });
  if(!accepted)RunTemplateFlowStep(steps,(string)stage["failure"],context,depth+1);
 }
 void CompleteTemplateShopFlow(string outcome){
  var waiting=templateShopFlowResult;
  templateShopFlowResult=null;
  waiting?.Invoke(outcome);
 }
}
