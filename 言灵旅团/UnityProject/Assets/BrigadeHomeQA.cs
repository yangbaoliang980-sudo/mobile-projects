using System;
using System.Collections;
using System.IO;
using UnityEngine;

public partial class Brigade {
 IEnumerator RunHomeQA(){
  if(!qaDemoSource||session!=null){Application.Quit(2);yield break;}
  InitBattlePresentation();
  Directory.CreateDirectory(qaCaptureDirectory);
  if(Environment.GetEnvironmentVariable("YL_LOADING_QA")=="1"){
   foreach(var size in new[]{new Vector2Int(2560,1600),new Vector2Int(1024,768)}){
    Screen.SetResolution(size.x,size.y,size.x==2560);yield return new WaitForSecondsRealtime(.7f);
    foreach(string name in new[]{"词卡","手记","学习报告","存档"}){
     Visit("主页");while(busy)yield return null;
     Visit(name);configPage=0;
     if(!busy||view!=null){Application.Quit(24);yield break;}
     yield return CultureCapture(size.x,"loading-"+name);
     yield return CultureCapture(size.x,"loading-next-"+name);
     while(busy)yield return null;
     if(view==null||notice!=""){Application.Quit(25);yield break;}
     yield return CultureCapture(size.x,"ready-"+name);
    }
   }
  }
  if(Environment.GetEnvironmentVariable("YL_DECK_STATE_QA")=="1"){
   foreach(var size in new[]{new Vector2Int(2560,1600),new Vector2Int(1024,768)}){
    Screen.SetResolution(size.x,size.y,size.x==2560);yield return new WaitForSecondsRealtime(.7f);
    Visit("词卡");while(busy)yield return null;configPage=0;
    yield return CultureCapture(size.x,"deck-default");
    var original=cfg.DeepClone();
    foreach(var property in Catalog.Properties())if(((Newtonsoft.Json.Linq.JArray)property.Value["children"]).Count>0){
     string parent=property.Name,child=(string)property.Value["children"][0];
     if(!OwnDeck(parent))ToggleDeck(parent);cfg["children"]=true;ToggleBranch(parent);
     if(!InheritedDeck(child)){Application.Quit(21);yield break;}
     yield return CultureCapture(size.x,"deck-inherited");
     cfg["children"]=false;
     if(InheritedDeck(child)){Application.Quit(22);yield break;}
     yield return CultureCapture(size.x,"deck-parent-only");
     if(!OwnDeck(child))ToggleDeck(child);
     if(!OwnDeck(child)){Application.Quit(23);yield break;}
     yield return CultureCapture(size.x,"deck-child-selected");
     ToggleBranch(parent);break;
    }
    cfg=(Newtonsoft.Json.Linq.JObject)original;deskScroll=Vector2.zero;
   }
  }
  if(Environment.GetEnvironmentVariable("YL_DIVIDER_QA")=="1"){
   foreach(var size in new[]{new Vector2Int(2560,1600),new Vector2Int(1024,768)}){
    Screen.SetResolution(size.x,size.y,size.x==2560);yield return new WaitForSecondsRealtime(.7f);
    foreach(string name in new[]{"词卡","手记","学习报告","存档"}){
     Visit(name);while(busy)yield return null;configPage=0;
     yield return CultureCapture(size.x,"divider-"+name);
    }
   }
  }
  if(Environment.GetEnvironmentVariable("YL_CONFIG_ART_QA")=="1"){
   foreach(var size in new[]{new Vector2Int(2560,1600),new Vector2Int(1024,768)}){
    Screen.SetResolution(size.x,size.y,size.x==2560);yield return new WaitForSecondsRealtime(.7f);
    Visit("词卡");while(busy)yield return null;
    for(int page=0;page<4;page++){
     configPage=page;deskScroll=Vector2.zero;yield return CultureCapture(size.x,"config-"+page);
     if(Environment.GetEnvironmentVariable("YL_CONFIG_CHOICE_QA")=="1"){
      if(page==1){var old=cfg["back_seconds"]?.DeepClone();cfg["back_seconds"]=4;yield return CultureCapture(size.x,"choice-four");cfg["back_seconds"]=old;}
      if(page==3){var old=cfg["search_whole_collection"]?.DeepClone();cfg["search_whole_collection"]=true;yield return CultureCapture(size.x,"choice-whole");cfg["search_whole_collection"]=old;}
     }
     if(Environment.GetEnvironmentVariable("YL_CONFIG_INPUT_QA")=="1"){
      if(page==1){
       var field=BoundField((string)DisplayItems("front")[0]);openField="limit:"+field;
       limitInput="12";limitReplacement="[空] 未設定";
       yield return CultureCapture(size.x,"config-limit");openField=null;
      }
      if(page==3){
       cfg["battle_search"]="tag:N2* VocabDefSC:*旅行* 日本語";
       yield return CultureCapture(size.x,"config-query");cfg["battle_search"]="";
      }
     }
     if(page==1){deskScroll.y=10000;yield return CultureCapture(size.x,"config-bottom");deskScroll=Vector2.zero;}
    }
   }
  }
  if(Environment.GetEnvironmentVariable("YL_HUB_BACK_QA")=="1"){
   foreach(var size in new[]{new Vector2Int(2560,1600),new Vector2Int(1024,768)}){
    Screen.SetResolution(size.x,size.y,size.x==2560);yield return new WaitForSecondsRealtime(.7f);
    Visit("冒险");while(busy)yield return null;yield return CultureCapture(size.x,"hub-entry");
    if(Environment.GetEnvironmentVariable("YL_STAGE_BUTTON_QA")=="1"){
     OpenStageDetails(0);yield return CultureCapture(size.x,"stage-main");
     foreach(var panel in new[]{StagePanel.Party,StagePanel.Guide,StagePanel.Cleared,StagePanel.Enemy}){
      stagePanel=panel;yield return CultureCapture(size.x,"stage-"+panel);CloseQuestLayer();
      if(stagePanel!=StagePanel.Main){Application.Quit(10);yield break;}
     }
     CloseQuestLayer();OpenStageDetails(1);yield return CultureCapture(size.x,"stage-locked");CloseQuestLayer();
    }
    questPage=1;yield return CultureCapture(size.x,"hub-map");CloseQuestLayer();
    if(questPage!=0){Application.Quit(8);yield break;}
    yield return CultureCapture(size.x,"hub-return");CloseQuestLayer();while(busy)yield return null;
    if(desk){Application.Quit(9);yield break;}
    yield return CultureCapture(size.x,"hub-home");
   }
  }
  if(Environment.GetEnvironmentVariable("YL_ROSTER_STATE_QA")=="1"){
   foreach(var size in new[]{new Vector2Int(2560,1600),new Vector2Int(1024,768)}){
    Screen.SetResolution(size.x,size.y,size.x==2560);yield return new WaitForSecondsRealtime(.7f);
    Visit("角色");while(busy)yield return null;roleFilter=0;lastRoster=-1;
    yield return CultureCapture(size.x,"roster-fresh");
    OpenMember(1);yield return new WaitForSecondsRealtime(.7f);
    yield return CultureCapture(size.x,"roster-detail");
    statDetails=true;profilePage=0;yield return CultureCapture(size.x,"culture-profile");CultureBack();
    if(statDetails||rosterOpen){Application.Quit(7);yield break;}
    culturePage=1;yield return CultureCapture(size.x,"culture-upgrade");culturePage=0;
    CultureBack();
    if(!rosterOpen||lastRoster!=1){Application.Quit(4);yield break;}
    yield return CultureCapture(size.x,"roster-returned");
    OpenMember(0);CultureBack();
    if(!rosterOpen||lastRoster!=0){Application.Quit(5);yield break;}
    yield return CultureCapture(size.x,"roster-other");
    roleFilter=3;yield return CultureCapture(size.x,"roster-filtered");roleFilter=0;
    CultureBack();while(busy)yield return null;
    if(desk){Application.Quit(6);yield break;}
    yield return CultureCapture(size.x,"roster-back-home");
   }
  }
  if(Environment.GetEnvironmentVariable("YL_HOME_STATUS_QA")=="1"){
   foreach(var size in new[]{new Vector2Int(2560,1600),new Vector2Int(1024,768)}){
    Screen.SetResolution(size.x,size.y,size.x==2560);yield return new WaitForSecondsRealtime(.7f);
    Visit("主页");while(busy)yield return null;yield return ChooseHomeMember(2);
    yield return CultureCapture(size.x,"status-home");
    OpenHomePanel(HomePanel.Wallet);while(busy)yield return null;
    if(notice!=""){Application.Quit(4);yield break;}
    yield return CultureCapture(size.x,"status-wallet");homePanelKind=HomePanel.None;
    OpenHomePanel(HomePanel.Display);yield return CultureCapture(size.x,"status-display");
    yield return ChooseHomeMember(1);yield return CultureCapture(size.x,"status-selected");
   }
  }
  if(Environment.GetEnvironmentVariable("YL_HOME_ASPECT_QA")=="1"){
   foreach(var size in new[]{new Vector2Int(2560,1600),new Vector2Int(1024,768)}){
    Screen.SetResolution(size.x,size.y,size.x==2560);yield return new WaitForSecondsRealtime(.7f);
    foreach(int hero in new[]{0,1,2}){
     Visit("主页");while(busy)yield return null;
     yield return ChooseHomeMember(hero);
     yield return CultureCapture(size.x,"aspect-home-"+hero);
     viewingHome=true;yield return CultureCapture(size.x,"aspect-view-"+hero);viewingHome=false;
     Visit("角色");while(busy)yield return null;OpenMember(hero);
     showPainting=true;yield return new WaitForSecondsRealtime(.7f);
     yield return CultureCapture(size.x,"aspect-culture-"+hero);showPainting=false;
    }
   }
   Visit("主页");while(busy)yield return null;
   File.WriteAllText(Path.Combine(qaCaptureDirectory,"pages-ok.txt"),notice);
   Application.Quit();yield break;
  }
  if(Environment.GetEnvironmentVariable("YL_HOME_LABEL_QA")=="1"){
   yield return ChooseHomeMember(1);
   foreach(var size in new[]{new Vector2Int(2080,1300),new Vector2Int(1024,768)}){
    Screen.SetResolution(size.x,size.y,false);yield return new WaitForSecondsRealtime(.6f);
    CapturePresentation(size.x,"home-labels");yield return new WaitForSecondsRealtime(.3f);
   }
   OpenHomePanel(HomePanel.Calendar);yield return new WaitForSecondsRealtime(.2f);
   CapturePresentation(80,"calendar");yield return new WaitForSecondsRealtime(.2f);homePanelKind=HomePanel.None;
   OpenHomePanel(HomePanel.Missions);while(busy)yield return null;
   if(notice!=""||todayReport==null){Application.Quit(3);yield break;}
   CapturePresentation(81,"missions");yield return new WaitForSecondsRealtime(.2f);homePanelKind=HomePanel.None;
  }
  featured=2;
  int step=0;
  foreach(string name in new[]{"主页","角色","冒险","词卡","手记","学习报告","存档","主页"}){
   Visit(name);
   while(busy)yield return null;
   yield return new WaitForSecondsRealtime(.45f);
   if(notice!=""||((name=="主页")!=(!desk))||(desk&&tab!=(name=="角色"?"队伍":name))){Debug.LogError("Home navigation check failed "+name+" "+notice);Application.Quit(2);yield break;}
   if(name=="手记" && Environment.GetEnvironmentVariable("YL_JOURNAL_DETAIL_QA")=="1"){
    var id=(string)view["rows"][0]["id"];
    yield return JournalQuery(new Newtonsoft.Json.Linq.JObject{["op"]="historyDetail",["id"]=id},false);
    yield return new WaitForSecondsRealtime(.25f);
    CapturePresentation(80,"journal-detail");
    yield return new WaitForSecondsRealtime(.25f);
    detail=null;
   }
   if(name=="学习报告" && Environment.GetEnvironmentVariable("YL_REPORT_SCROLL_QA")=="1"){
    var timings=new System.Collections.Generic.List<string>();
    int count=((Newtonsoft.Json.Linq.JArray)view["items"]).Count;
    for(int n=0;n<90;n++){
     deskScroll.y=Mathf.Min(n*60,Mathf.Max(0,count*60-310));
     double start=Time.realtimeSinceStartupAsDouble;
     yield return null;
     timings.Add(((Time.realtimeSinceStartupAsDouble-start)*1000).ToString("F3",System.Globalization.CultureInfo.InvariantCulture));
    }
    File.WriteAllLines(Path.Combine(qaCaptureDirectory,"frames-"+count+".txt"),timings);
    deskScroll.y=count==0?0:Mathf.Max(0,rowOffsets[count]-310);
    yield return null;
   }
   CapturePresentation(step,"page");
   yield return new WaitForSecondsRealtime(.25f);step++;
  }
  File.WriteAllText(Path.Combine(qaCaptureDirectory,"pages-ok.txt"),"7 destinations + home return");
  Application.Quit();
 }
}
