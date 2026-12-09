using System.Collections;
using Newtonsoft.Json.Linq;
using UnityEngine;

public partial class Brigade {
 bool reviewDeskOpen, reviewDeskLoading;
 JObject reviewDeskState;
 string reviewDeskError;
 int reviewDeskRetryRating;
 string reviewDeskRetry;

 void OpenReviewDesk(){
  reviewDeskOpen=true;reviewDeskState=null;reviewDeskError=null;
  StartCoroutine(ReviewDeskCommand("open"));
 }

 IEnumerator ReviewDeskCommand(string action,int rating=0){
  if(reviewDeskLoading)yield break;
  reviewDeskLoading=true;reviewDeskError=null;
  string previous=notice;
  notice="";
  var request=Op("reviewDesk");
  request["action"]=action;
  if(reviewDeskState!=null){request["id"]=reviewDeskState["id"];request["request"]=reviewDeskState["request"];}
  if(rating!=0)request["rating"]=rating;
  yield return Fetch("studyAdventure",request,j=>reviewDeskState=j);
  reviewDeskLoading=false;reviewDeskError=notice;notice=previous;
  reviewDeskRetry=action;reviewDeskRetryRating=rating;
  if(reviewDeskError!="")yield break;
  if(action=="rate")PlaySwipeFeedback(rating);
  if(action=="flip")PlayStudyCue(turnCardClip,.36f);
  if(action=="stop"){
   reviewDeskOpen=false;
   if(desk&&tab=="学习报告")SetTab(tab);
  }
 }
 void HandleReviewDeskKey(Event e){
  if(reviewDeskLoading)return;
  if(BackShortcut(e)){
   if(reviewDeskState==null)reviewDeskOpen=false;
   else StartCoroutine(ReviewDeskCommand("stop"));
   e.Use();return;
  }
  if(!string.IsNullOrEmpty(reviewDeskError)||!(reviewDeskState?["card"] is JObject))return;
  bool flipped=reviewDeskState["face"] is JObject;
  if(e.keyCode==KeyCode.Space&&!e.control&&!e.shift&&!e.alt&&!flipped){
   StartCoroutine(ReviewDeskCommand("flip"));e.Use();return;
  }
  for(int i=0;i<8;i++){
   var key=shortcuts[i];
   if(e.keyCode!=key.key||e.control!=key.ctrl||e.shift!=key.shift||e.alt!=key.alt)continue;
   if(flipped)StartCoroutine(ReviewDeskCommand("rate",i<4?3:1));
   else StartCoroutine(ReviewDeskCommand("flip"));
   e.Use();return;
  }
 }

 void DrawReviewDesk(){
  LobbyArt();
  Fill(new Rect(0,0,1200,800),new Color(.05f,.11f,.2f,.75f));
  Sheet(new Rect(140,86,920,628),paper);
  Type(new Rect(165,105,870,56),"独立到期复习",30,navy);
  bool? demo=(bool?)reviewDeskState?["demo"];
  Type(new Rect(172,166,856,55),demo==true?"旅团示例牌组 · 评分记录在本次试玩":
   demo==false?"当前 Anki 资料库 · 核对评分凭据后计入本次复习":"正在确认当前复习牌组…",19,sky);
  var card=reviewDeskState?["card"] as JObject;
  var face=reviewDeskState?["face"] as JObject;
  if(reviewDeskState!=null){
   Type(new Rect(174,231,852,36),"本次完成 "+reviewDeskState["reviewed"]+" 张 · 忘记 "+reviewDeskState["forgotten"]+" 张",20,navy);
   var rect=new Rect(173,275,854,251);Sheet(rect,new Color(.92f,.94f,.98f));
   if(card!=null){
    string plain=(string)(face?["back_display"]??card["front_display"]);
    string rich=(string)(face?["back_rich"]??(face==null?card["front_rich"]:null));
    DrawSidebarContent(new Rect(196,294,808,212),rich??plain??"",rich!=null,24);
   }else{
    var forgotten=reviewDeskState["forgotten_cards"] as JArray;
    string detail=forgotten!=null&&forgotten.Count>0?"\n本次忘记  "+string.Join("、",forgotten.Values<string>()):"";
    Type(new Rect(193,290,814,220),"现在没有更多可复习的卡片。"+detail,20,sky);
   }
  }
  if(!string.IsNullOrEmpty(reviewDeskError)){
   Type(new Rect(174,530,852,52),reviewDeskError,17,rose);
   if(HudButton(new Rect(174,592,250,56),"重试原操作",!reviewDeskLoading))StartCoroutine(ReviewDeskCommand(reviewDeskRetry,reviewDeskRetryRating));
   if(reviewDeskState!=null&&reviewDeskRetry!="rate"&&HudButton(new Rect(475,592,250,56),"刷新可用卡",!reviewDeskLoading))StartCoroutine(ReviewDeskCommand("refresh"));
  }else if(card!=null){
   if(face==null){
    if(HudButton(new Rect(174,592,551,56),"翻面 · 空格",!reviewDeskLoading))StartCoroutine(ReviewDeskCommand("flip"));
   }else{
    if(HudButton(new Rect(174,592,250,56),"忘记 · "+RatingKeys(4),!reviewDeskLoading))StartCoroutine(ReviewDeskCommand("rate",1));
    if(HudButton(new Rect(475,592,250,56),"良好 · "+RatingKeys(0),!reviewDeskLoading))StartCoroutine(ReviewDeskCommand("rate",3));
   }
  }else if(reviewDeskState!=null&&HudButton(new Rect(174,592,250,56),"检查新到期卡",!reviewDeskLoading))StartCoroutine(ReviewDeskCommand("refresh"));
  if(reviewDeskLoading)Type(new Rect(174,655,852,34),demo==true?"正在核对示例牌组…":"正在核对复习记录…",17,sky);
  if(HudButton(new Rect(773,592,250,56),"返回上一页",!reviewDeskLoading)){
   if(reviewDeskState==null)reviewDeskOpen=false;
   else StartCoroutine(ReviewDeskCommand("stop"));
  }
 }
}
