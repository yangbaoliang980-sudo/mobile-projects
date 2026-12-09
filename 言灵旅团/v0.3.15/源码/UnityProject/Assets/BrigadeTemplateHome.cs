using System;
using System.Linq;
using Newtonsoft.Json.Linq;
using UnityEngine;

public partial class Brigade {
 JObject HomeTemplateData(){
  int level=(int?)playerProfile?["player_level"]??1;
  int xp=(int?)playerProfile?["exp"]??0,cap=(int?)playerProfile?["exp_to_next"]??100;
  int gacha=HomeCounter("gacha_tickets"),page=homeBannerPage%3;
  bool resume=HasExpedition(),first=stages?.Length>0&&!stages[0].valid_confirmed_clear;
  return new JObject{
   ["level"]=level,["experience"]="EXP "+xp+" / "+cap,["experienceRatio"]=xp/(float)Mathf.Max(1,cap),
   ["tokens"]=residenceState?["economy"]?["balance"]?.ToString()??"—",["gacha"]="扭蛋 "+gacha+" ›",
   ["gachaCount"]=gacha,["missions"]=HomeCounter("missions_claimable"),["growth"]=HomeCounter("growth_ready"),
   ["resumeTitle"]=resume?"继续已保存的战斗":quickReviewNotes==0?"检查牌组与复习安排":first?"开始第一次冒险":"开始复习 · 短战",
   ["resumeInfo"]=resume?ActiveStageLabel():quickReviewInfo,
   ["resumeHint"]=resume?"恢复原回合与词卡":quickReviewNotes<0?"正在检查首组":quickReviewNotes==0?"暂无可用词卡":"首组 "+quickReviewFirst+" 张 · 中央广场",
   ["bannerTitle"]=page==0?"主线地图":page==1?"记忆召唤":"学习记录",["bannerPage"]=page,
   ["bannerSubtitle"]=page==0?"浏览区域与通关进度":page==1?"持有 "+gacha+" 次冒险扭蛋机会":"查看评分与成长记录"
  };
 }
 void DrawTemplateHome(){
  managedHomeDrawn=true;
  if(HasManagedHome&&managedContent?["templates"]?["home.main"]==null){DrawManagedHome();DrawDuelHomeEntry();return;}
  var matrix=GUI.matrix;GUI.matrix=HomeMatrix();
  try{
   if(!homeGradient)homeGradient=ContentTexture("ArtV1/bg-home-v1");
   DrawAuthoredTemplate("home.main",HomeTemplateData());
   DrawPlayerProfile();
  }finally{GUI.matrix=matrix;}
  DrawDuelHomeEntry();
 }
 void DrawDuelHomeEntry(){HomeCapsule(new Rect(930,351,219,57),"book","卡牌对决","卡牌对决");}
 bool HomeTemplateAction(string action,JObject data){
  if(busy)return false;
  switch(action){
   case "home.train":Visit("角色");featured=homeHero;rosterOpen=false;return true;
   case "home.growth":Visit("角色");return true;
   case "home.missions":Visit("冒险");return true;
   case "home.stamina":staminaInfo=!staminaInfo;return true;
   case "home.wallet":OpenHomePanel(HomePanel.Wallet);return true;
   case "home.banner":
    ManagedHomeAction(homeBannerPage%3==0?"adventure":homeBannerPage%3==1?"gacha":"records");return true;
   case "home.banner-tab":homeBannerPage=Mathf.Clamp((int?)data["argument"]??0,0,2);return true;
   default:ManagedHomeAction(action.Substring("home.".Length));return true;
  }
 }
 bool TemplateHomeButton(TemplateControl control,string text){

  var prior=GUI.enabled;
  GUI.enabled=control.enabled;
  string icon=((string)control.node["resource"]??"").Replace("HomeDock/","");
  string asset=TemplateString(TemplateValue(control.node["asset"],control.data));
  managedStamp=ManagedTexture(asset);managedStampKey=icon==""?"content-custom":icon;
  try{
   if(control.style=="medallion")return Medallion(control.area,managedStampKey,text,(bool?)control.node["caption"]!=false);
   DrawTemplateHomeCapsule(control.area,managedStampKey,text);
   return HomeHit(control.area,text);
  }finally{
   managedStamp=null;managedStampKey=null;GUI.enabled=prior;
  }
 }
 void DrawTemplateHomeCapsule(Rect r,string icon,string title){
  if(homeCapsule){
   if(homeCapsuleStyle==null){homeCapsuleStyle=new GUIStyle{border=new RectOffset(16,16,16,16)};homeCapsuleStyle.normal.background=homeCapsule;}
   if(Event.current.type==EventType.Repaint)homeCapsuleStyle.Draw(r,GUIContent.none,false,false,false,false);
  }else Sheet(r,ivory);
  TopGlowFill(new Rect(r.x+8,r.y+4,r.width-16,Mathf.Max(6,r.height*.26f)));
  Stamp(new Rect(r.x+8,r.y+7,61,58),icon);
  Type(new Rect(r.x+72,r.y+8,r.width-85,r.height-16),title,title.Length>=12?16:title.Length>=8?19:22,navy);
 }
 bool DrawHomeTemplateNative(string kind,Rect rect,string text){
  switch(kind){
   case "home-standing":
    WithHomeRect(new Rect(260,110,740,550),rect,()=>{
     float ease=Mathf.Clamp01((Now-heroChanged)/.23f);
     if(ease<1)DrawHomeStanding(previousHero,1-ease,-24*ease);
     DrawHomeStanding(homeHero,ease,24*(1-ease));
    });
    return true;
   case "home-shade":
    WithHomeRect(new Rect(0,0,1280,660),rect,()=>{
     for(int t=0;t<12;t++){
      Fill(new Rect(t*25,0,25,660),new Color(.06f,.12f,.20f,.15f*(1f-t/11f)));
      Fill(new Rect(958+t*27,0,27,660),new Color(.06f,.12f,.20f,.18f*(t/11f)));
     }
    });return true;
   case "home-coin":DrawCoin(rect);return true;
   case "home-member":DrawCultureCard(rect,homeHero,true);return true;
   case "home-banner":
    if(homeBannerPage%3==0&&homeAdventure)UiTexture(rect,homeAdventure,ScaleMode.ScaleToFit);
    else Stamp(new Rect(rect.x+40,rect.y+10,rect.width-90,rect.height-21),homeBannerPage%3==1?"strength":"book");
    return true;
   case "home-page-dot":
    DrawCircle(rect,int.TryParse(text,out int selected)&&selected==homeBannerPage%3?new Color(.52f,.83f,1):new Color(.72f,.77f,.87f));return true;
   case "home-arrow":
    if(homeArrow){
     var glyph=new Rect(rect.x+7,rect.y,rect.width-15,rect.height-2);
     if(text=="previous")UiTexture(glyph,homeArrow);else UiTextureUV(glyph,homeArrow,new Rect(1,0,-1,1));
    }else Caption(rect,text=="previous"?"‹":"›",54);
    return true;
   case "home-round-art":WithHomeRect(new Rect(0,0,1280,660),rect,VisualRoundButtons);return true;
   case "home-counter":if(int.TryParse(text,out int count))RedDot(rect,count,rect.width>18);return true;
   case "home-greeting":WithHomeRect(new Rect(938,358,313,137),rect,DrawHomeGreeting);return true;
   case "home-motion-clip":
    GUI.BeginGroup(rect);
    try{DrawHomeMotion(IdentityIndex(text),new Rect(0,0,rect.width,rect.height*1.47f),false);}
    finally{GUI.EndGroup();}
    return true;
   default:return false;
  }
 }
 JObject HomeBoardTemplateData(bool picker,bool design=false){
  var draft=design?new[]{0,1,-1,-1,-1}:homeDraft;
  int selected=design?1:boardChoice;
  var result=new JObject{
   ["ready"]=!busy,["hasSelection"]=!busy&&selected>=0,["title"]="更换看板 · 槽位 "+(design?2:boardPick+1),
   ["status"]=design?"至少保留一个看板":boardMove>=0?"请选择要交换的位置":
    draft.SequenceEqual(SavedHomeSlots())?"至少保留一个看板":"看板更改待保存",
   ["saveLabel"]=busy?"正在保存…":"保存主页"
  };
  if(picker){
   result["candidates"]=new JArray(Enumerable.Range(0,7).Select(i=>new JObject{
    ["id"]=Skins[i].member,["character"]=Skins[i].member,["index"]=i,["selected"]=selected==i,
    ["name"]=heroNames[i]+(selected==i?" · 已选":"")
   }));
  }else{
   int count=draft.Count(i=>i>=0);
   result["slots"]=new JArray(draft.Select((hero,i)=>new JObject{
    ["id"]=i.ToString(),["index"]=i,["slotTitle"]="看板 "+(i+1),["occupied"]=hero>=0,
    ["character"]=hero>=0?Skins[hero].member:"",["name"]=hero>=0?heroNames[hero]:"—",
    ["moving"]=boardMove==i,["orderLabel"]=boardMove==i?"已选 · 选目标":"调整顺序",
    ["canRemove"]=!busy&&hero>=0&&count>1
   }));
  }
  return result;
 }
 bool BoardTemplateAction(string action,JObject data){
  if(busy||homeDraft==null)return false;
  int index=(int?)data["index"]??-1;
  switch(action){
   case "board.close":homePanelKind=HomePanel.None;return true;
   case "board.cancel-picker":boardPick=-1;return true;
   case "board.choose":if(index<0||index>=7)return false;boardChoice=index;return true;
   case "board.apply-choice":
    if(boardPick<0||boardChoice<0)return false;
    homeDraft[boardPick]=boardChoice;boardPick=-1;return true;
   case "board.save":if(!homeDraft.Any(i=>i>=0))return false;StartCoroutine(SaveHomeBoard());return true;
  }
  if(index<0||index>=homeDraft.Length)return false;
  switch(action){
   case "board.pick":boardPick=index;boardChoice=homeDraft[index];return true;
   case "board.remove":
    if(homeDraft[index]<0||homeDraft.Count(i=>i>=0)<=1)return false;
    homeDraft[index]=-1;return true;
   case "board.reorder":
    if(boardMove<0)boardMove=index;
    else{int prior=homeDraft[index];homeDraft[index]=homeDraft[boardMove];homeDraft[boardMove]=prior;boardMove=-1;}
    return true;
   default:return false;
  }
 }
}
