using System.Collections;
using System.Linq;
using Newtonsoft.Json.Linq;
using UnityEngine;

public partial class Brigade {
 JObject sampleInfo,sampleValues;
 string sampleDeck,sampleModel;
 bool sampleLoading,sampleMissing;
 bool sampleBack;
 IEnumerator ReadExample(JObject sourceInfo,string deck,string model){
  sampleLoading=true;sampleValues=null;sampleMissing=false;sampleInfo=sourceInfo;sampleDeck=deck;sampleModel=model;
  yield return Fetch("studyAdventure",new JObject{["op"]="displayPreview",["source_id"]=sourceId,["model"]=model,["deck"]=deck,["cfg"]=cfg.DeepClone(),["example_fields"]=true},result=>{
   if(info!=sourceInfo||fieldModel!=model||fieldDeck!=deck){sampleInfo=null;return;}
   sampleValues=result["field_values"] as JObject;sampleMissing=sampleValues==null;
  });
  sampleLoading=false;
 }
 string ExampleField(string key){
  string field=BoundField(key);
  string text=(string)sampleValues[field]??"";
  var rule=cfg["field_limits"]?[fieldModel]?[field];
  if(rule==null)return text;
  int count=0;
  for(int i=0;i<text.Length;i++){
   if(char.IsWhiteSpace(text[i])||(text[i]>=0x1c&&text[i]<=0x1f))continue;
   if(char.IsHighSurrogate(text[i])&&i+1<text.Length&&char.IsLowSurrogate(text[i+1]))i++;
   if(++count>(int)rule["max"])return (string)rule["replacement"]??"[空]";
  }
  return text;
 }
 string ExampleSide(string side){
  var values=DisplayItems(side).Values<string>().Select(ExampleField).Where(v=>!string.IsNullOrWhiteSpace(v));
  string text=string.Join("\n",values);return text.Length==0?"—":text;
 }
 void DrawLiveExample(){
  Sheet(new Rect(758,114,406,535),paper);
  Type(new Rect(780,132,360,48),"战斗示例",26,navy,TextAnchor.MiddleLeft);
  if(info==null||cfg==null||string.IsNullOrEmpty(fieldModel)||info["models"]?[fieldModel]==null||
     (fieldDeck!=null && !(Catalog?[fieldDeck]?["models"]?.Values<string>().Contains(fieldModel)??false))){
   Type(new Rect(778,230,364,60),"请选择有词卡的笔记类型",18,navy);return;
  }
  bool changed=info!=sampleInfo||sampleDeck!=fieldDeck||sampleModel!=fieldModel;
  if(changed&&!busy&&!sampleLoading&&Event.current.type==EventType.Repaint)StartCoroutine(ReadExample(info,fieldDeck,fieldModel));
  Type(new Rect(783,181,357,38),fieldModel,18,sky,TextAnchor.MiddleLeft);
  if(changed||sampleLoading||sampleValues==null){
   Type(new Rect(780,274,362,74),changed||sampleLoading?"正在读取示例词卡…":sampleMissing?"此范围内没有这种词卡":"示例读取失败",18,navy);
   if(!changed&&!sampleLoading&&!sampleMissing&&Tile(new Rect(866,397,178,45),"重试"))sampleInfo=null;
   return;
  }
  var scene=new Rect(770,238,382,292);var art=StageView(PlazaStage);
  if(art)UiTextureUV(scene,art,new Rect(.16f,.12f,.66f,.52f));
  Fill(scene,new Color(.14f,.12f,.15f,.14f));
  string side=sampleBack?"back":"front";
  if(Tile(new Rect(794,257,154,39),"正面",!sampleBack))sampleBack=false;
  if(Tile(new Rect(969,257,154,39),"反面",sampleBack))sampleBack=true;
  side=sampleBack?"back":"front";
  var shell=StudyLayoutRect;
  var size=scene.size-new Vector2(20,70);
  float scale=Mathf.Min(size.x/shell.width,size.y/shell.height);
  var matrix=GUI.matrix;
  GUI.matrix=matrix*Matrix4x4.TRS(new Vector3(scene.center.x-shell.width*scale/2-shell.x*scale,300-shell.y*scale,0),
                                  Quaternion.identity,new Vector3(scale,scale,1));
  Sheet(shell,ivory);
  var body=StudyCardBody(shell);Fill(body,new Color(.92f,.93f,.96f));
  DrawStudyFace(StudyCardContent(body,StudyLayout),ExampleSide(side),ExampleRichSide(side),StudyLayout.font);
  GUI.matrix=matrix;
  Type(new Rect(779,551,360,56),"同一张词卡 · 按战斗的行数、宽度和字号排版",17,navy);
 }
}

