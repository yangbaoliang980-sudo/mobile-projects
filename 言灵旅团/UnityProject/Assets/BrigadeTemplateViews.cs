using System;
using System.Collections.Generic;
using System.Globalization;
using System.IO;
using System.Linq;
using Newtonsoft.Json;
using Newtonsoft.Json.Linq;
using UnityEngine;

public partial class Brigade {
 string templatePurchaseError="";
 string TemplateRelicName(JToken item){
  if(item==null)return "商品已下架";
  return (string)item["kind"]=="sign"?"角色连接印记":(string)maze?["relic_catalog"]?[(string)item["relic"]]?["name"]??"遗物";
 }
 string TemplateRelicKey(JToken item){
  return item==null?"":(string)item["kind"]=="sign"?"sign":(string)item["relic"]??"";
 }
 string TemplateRelicDescription(JToken item,bool detail){
  if(item==null)return "商品已从货架移除。";
  if((bool?)item["sold"]==true&&!detail)return "已购买";
  if((string)item["kind"]!="sign")return (string)maze?["relic_catalog"]?[TemplateRelicKey(item)]?["description"]??"";
  return detail&&(MazeRun?["members"]?.Count()??0)>=MazeRoster.Length?
   "名册已满，仅返还100金币，不会加入新伙伴。":"随机招募 1 名未加入的伙伴";
 }
 void DrawTemplateDawnShop(){
  var stock=(MazeRun?["stock"] as JArray??new JArray()).OrderBy(item=>(bool?)item["sold"]??false).ToArray();
  int balance=(int?)MazeRun?["money"]??0;
  int sold=stock.Count(item=>(bool?)item["sold"]==true);
  var items=new JArray(stock.Select(item=>new JObject{
   ["id"]=item["id"],["name"]=TemplateRelicName(item),["description"]=TemplateRelicDescription(item,false),
   ["icon"]=TemplateRelicKey(item),["price"]=item["price"],["buyLabel"]="金币 "+item["price"]+"　查看",
   ["sold"]=(bool?)item["sold"]==true,["canInspect"]=(bool?)item["sold"]!=true,
   ["state"]=(bool?)item["sold"]==true?"sold-out":balance>=((int?)item["price"]??0)?"available":"insufficient"
  }));
  var area="AREA "+(((int?)MazeRun?["area"]??0)+1)+"/3 · 金币 "+balance+" · 宝箱 "+MazeRun?["chests"];
  var data=new JObject{
   ["money"]=balance,["heading"]="选择商品查看效果与价格　·　远征金币 "+balance,
   ["stock"]=items,["stockState"]=sold==0?"available":sold==stock.Length?"sold-out":"partial",
   ["refreshLabel"]=balance<300?"刷新还差 "+(300-balance)+" · 来源":"刷新货架 · 300",
   ["refreshCount"]="已刷新 "+MazeRun?["refreshes"]+" 次",["canReturn"]=(bool?)MazeRun?["paid"]!=true,
   ["title"]=demoLabel==""?"黎明界 · 学习远征":"黎明界 · 隔离演示",
   ["area"]=((bool?)MazeRun?["practice"]==true?"练习 · ":"")+area
  };
  DrawAuthoredTemplate("dawn.shop",data);
 }
 void DrawTemplateDawnBuy(){
  var item=MazeRun?["stock"]?.FirstOrDefault(entry=>(string)entry["id"]==mazeConfirmChoice);
  bool exists=item!=null,sold=(bool?)item?["sold"]==true;
  int price=(int?)item?["price"]??0,money=(int?)MazeRun?["money"]??0;
  bool canPay=exists&&money>=price;
  string message=!exists?"该商品已下架，可返回商店。":sold?"该商品已购买":!canPay?"金币不足，还需要 "+(price-money):"购买后立即加入本局";
  var data=new JObject{
   ["id"]=mazeConfirmChoice,["name"]=TemplateRelicName(item),["icon"]=TemplateRelicKey(item),
   ["effect"]=exists?TemplateRelicDescription(item,true):"",
   ["balance"]=!exists?"":canPay?"远征金币　"+money+" → "+(money-price):"持有金币 "+money+"　需要 "+price,
   ["notice"]=templatePurchaseError==""?message:templatePurchaseError,["shopResult"]=templatePurchaseError==""?"":"failed",
   ["canBuy"]=canPay&&!sold&&!busy,["affordable"]=canPay,["exists"]=exists,["sold"]=sold
  };
  DrawAuthoredTemplate("dawn.buy",data);
 }
 bool TemplateDawnAction(string action,JObject data,Action<string> result=null){
  bool applied=TemplateDawnCommand(action,data,result);
  if(applied&&action!="shop.inspect"&&action!="buy.execute"&&action!="permanent.buy")result?.Invoke("success");
  return applied;
 }
 bool TemplateDawnCommand(string action,JObject data,Action<string> result){
  switch(action){
   case "shop.inspect":
    var item=MazeRun?["stock"]?.FirstOrDefault(entry=>(string)entry["id"]==(string)data["id"]);
    if(item==null||(bool?)item["sold"]==true)return false;
    templatePurchaseError="";
    templateShopFlowResult=result;
    MazeConfirm(TemplateRelicDescription(item,true),"buy",(string)item["id"]);return true;
   case "shop.back":MazeBack();return true;
   case "shop.map":mazePage="route_preview";return true;
   case "shop.members":mazePage="members";return true;
   case "shop.relics":mazePage="relics";mazeScroll=Vector2.zero;return true;
   case "shop.overview":mazePage="overview";return true;
   case "shop.return":MazeConfirm(MazeReturnPreview(),"return");return true;
   case "shop.info":mazeInfo="沿三区域的分支路线招募伙伴、收集遗物并挑战首领。已走过的选择不能反悔。";return true;
   case "shop.refresh":
    int balance=(int?)MazeRun?["money"]??0;
    if(balance<300)mazeInfo="需要 300 局内金币，当前持有 "+balance+"。\n沿路线完成战斗或有金币奖励的事件可增加本局金币，离店后本节点不可返回。";
    else MazeConfirm("刷新将替换全部货架。\n金币 "+balance+" → "+(balance-300)+"\n未购买商品也会消失。","refresh");
    return true;
   case "shop.leave":
    int stock=MazeRun["stock"].Count(item=>(bool?)item["sold"]!=true);
    MazeConfirm("离开后不能返回这家商店。\n未购买 "+stock+" 件 · 金币 "+MazeRun["money"],"exit_shop");return true;
   case "buy.cancel":templatePurchaseError="";mazeModal=null;CompleteTemplateShopFlow("cancel");return true;
   case "permanent.inspect":
    if(!(maze?["permanent_shop"]?.Any(item=>(string)item["id"]==(string)data["id"])??false))return false;
    MazeConfirm("购买确认","permanent_buy",(string)data["id"]);return true;
   case "permanent.cancel":case "node.cancel":mazeModal=null;return true;
   case "permanent.buy":
    if((bool?)data["available"]!=true)return false;
    MazeRequest("permanent_buy",mazeConfirmChoice,finished:succeeded=>{
     if(succeeded)mazeModal=null;
     result?.Invoke(succeeded?"success":"failure");
    });
    return true;
   case "permanent.source":
    mazeModal=null;mazeInfo="奖励远征归还时按本局战果发放永久远征金币。\n局内金币用于遗迹商店和事件，练习结算没有永久金币。";return true;
   case "guide.close":dawnGuideOpen=false;return true;
   case "guide.next":MazeRequest("guide_next");return true;
   case "guide.skip":dawnGuideOpen=false;MazeRequest("guide_skip");return true;
   case "event.cancel":case "return.cancel":mazeModal=null;return true;
   case "event.apply":
    if((bool?)data["affordable"]!=true)return false;
    var eventAction=mazeConfirmAction;
    var eventChoice=mazeConfirmChoice;
    mazeModal=null;MazeRequest(eventAction,eventChoice);return true;
   case "return.apply":mazeModal=null;MazeRequest("return");return true;
   case "node.move":
    if((bool?)data["available"]!=true)return false;
    mazeModal=null;MazeRequest("node",mazeConfirmChoice);return true;
   case "receipt.next":mazeScroll=Vector2.zero;MazeRequest("next");return true;
   case "receipt.report":OpenCombatReport();return true;
   case "receipt.replay":StartCoroutine(WatchLastBattle());return true;
   case "receipt.study":StartCoroutine(OpenBattleStudyReceipt());return true;
   case "buy.execute":
    if(!(bool)data["canBuy"])return false;
    templatePurchaseError="";
    MazeRequest("buy",mazeConfirmChoice,finished:succeeded=>{
     if(succeeded)mazeModal=null;
     else {templatePurchaseError=notice;notice="";}
     string outcome=succeeded?"success":"failure";
     result?.Invoke(outcome);
     CompleteTemplateShopFlow(outcome);
    });
    return true;
   default:return false;
  }
 }
 void DrawTemplatePermanentShop(){
  var items=(maze?["permanent_shop"] as JArray??new JArray()).Where(item=>growthSourceCharacter<0||
   (string)item["id"]=="memory_shard"||growthSourceSection==4&&(string)item["id"]=="crystal").ToArray();
  string[] icons={"training","strength","shield","journal"};
  var stock=new JArray(items.Select((item,index)=>new JObject{
   ["id"]=item["id"],["icon"]=icons[Mathf.Min(index,3)],["name"]=item["name"]+"\n×"+item["amount"],
   ["held"]="累计获得\n"+((int?)maze["inventory"]?[(string)item["name"]]??0),["costLabel"]="金币 "+item["cost"]
  }));
  DrawAuthoredTemplate("dawn.permanent-shop",new JObject{["title"]="迷宫商店　·　远征金币 "+maze["coins"],["items"]=stock});
 }
 void DrawTemplatePermanentBuy(){
  var item=maze?["permanent_shop"]?.FirstOrDefault(row=>(string)row["id"]==mazeConfirmChoice);
  bool exists=item!=null;
  int balance=(int?)maze?["coins"]??0,cost=(int?)item?["cost"]??0,amount=(int?)item?["amount"]??0;
  int held=exists?((int?)maze?["inventory"]?[(string)item["name"]]??0):0;
  bool available=exists&&balance>=cost&&MazeRun==null;
  DrawAuthoredTemplate("dawn.permanent-buy",new JObject{
   ["exists"]=exists,["available"]=available,["title"]=exists?item["name"]+" ×"+amount+"\n消耗远征金币 "+cost:"该兑换项已下架",
   ["balance"]=exists?"累计获得　"+held+(available?" → "+(held+amount):"")+"\n持有金币　"+balance+(available?" → "+(balance-cost):""):"",
   ["notice"]=!exists?"可返回兑换列表":MazeRun!=null?"请结束远征后使用永久商店":balance<cost?"还差 "+(cost-balance)+" 远征金币":"购买后材料自动进入成长仓库"
  });
 }
 void DrawTemplateDawnNode(){
  var node=MazeRun?["areas"]?.SelectMany(area=>area).FirstOrDefault(item=>(string)item["id"]==mazeConfirmChoice);
  string kind=(string)node?["kind"]??"";
  DrawAuthoredTemplate("dawn.route-confirm",new JObject{
   ["picture"]=kind,["available"]=node!=null,["enemyArt"]=(int?)node?["enemy_art"]??-1,
   ["title"]=node!=null?"前往「"+MazeKind(kind)+"」":"该节点已不可用",
   ["reward"]=node!=null?MazeNodeReward(kind,node["victory_rewards"]):"可返回路线图"
  });
 }
 void DrawTemplateDawnReceipt(){
  var receipt=MazeRun["receipt"];
  var lines=receipt["lines"].Values<string>().Where(line=>!line.StartsWith("路线种子")).ToArray();
  var rendered=new JArray();
  for(int i=0;i<lines.Length;i++){
   string text=lines[i];
   var relic=((JObject)maze["relic_catalog"]).Properties().FirstOrDefault(p=>text.Contains((string)p.Value["name"]));
   var member=MazeRoster.FirstOrDefault(m=>text.Contains(MazeName((string)m["character_id"])));
   if(member==null&&i==0&&MazeRun["joined"] is JArray joined&&joined.Count>0)member=MazeMember((string)joined[0]);
   bool illustrated=relic!=null||member!=null;
   rendered.Add(new JObject{["id"]="line-"+i,["line"]=text,["icon"]=relic?.Name??"",
    ["member"]=relic==null?(string)member?["character_id"]??"":"",
    ["textRect"]=TemplateRectData(new Rect(illustrated?96:15,9,illustrated?445:528,70))});
  }
  bool combat=(string)receipt["battle_id"]==session?.id&&session?.final_damage!=null;
  DrawAuthoredTemplate("dawn.receipt",new JObject{["title"]=receipt["title"],["lines"]=rendered,
    ["battleReceipt"]=combat,["confirmRect"]=TemplateRectData(combat?new Rect(747,638,139,55):new Rect(440,650,320,58))});
 }

 Unit templateStudyActor;
 string templateStudyPlain="",templateStudyRich,templateStudyKey,templateStudyMemoryKey;
 string templateStudyPageText="";
 int templateStudyOffset,templateStudyPage,templateStudyCount;
 string templateStudyPaginatedText;
 Rect templateStudyPaginatedRect;
 int templateStudyPaginatedFont;
 readonly List<int> templateStudyOffsets=new List<int>();
 string TemplateStudyReadingPath=>Path.Combine(templateTrialDirectory??StudyAcceptanceDirectory??Application.persistentDataPath,"template-reading.json");

 void DrawTemplateStudy(Frame frame,bool open){
  if(!open&&NativeBurstActive&&session.pending_action==null)return;
  var action=fxAction??session.action;
  templateStudyActor=action==null?null:frame.units.FirstOrDefault(unit=>unit.unit_id==action.actor);
  var card=VisibleStudyCard();
  var shell=StudyLayoutRect;
  var body=StudyCardBody(shell);
  var content=StudyCardContent(body,StudyLayout);
  bool back=!string.IsNullOrEmpty(answer),receipt=session.pending_action!=null||fxBefore!=null;
  if(back){body.height+=29;content.height+=29;}
  bool sentry=session.sentry_wait&&!HasOverlay&&frame.outcome=="ONGOING";
  bool stalled=card==null&&!receipt&&!sentry&&action!=null&&!string.IsNullOrEmpty(session.draw_issue);
  int rated=action?.ratings.Length??0,revealed=Mathf.Min(action?.Required??0,rated+(selected?.flipped==true?1:0));
  string title=(templateStudyActor==null?"当前队伍":CharacterTitle(templateStudyActor))+
   (action==null?"":stalled?" · 等待可用卡":(action.kind=="ub"?" · UB":"")+" · 翻面 "+revealed+"/"+action.Required+"  评分 "+rated+"/"+action.Required);
  templateStudyPlain=(receipt?"本组完成":sentry?"哨兵蓄力 · 下次行动后冲撞前排\n点亮起头像：突击必杀可打断，守护必杀可挡。":BossDecisionPoint?"敌方即将行动\n可先点就绪队员释放 UB，或继续交锋。":back?answer:card?.Face??(stalled?session.draw_issue:"等待下一次行动"))??"";
  templateStudyRich=receipt?null:back?answerRich:card?.front_rich;
  bool eligible=StudyCanInput&&card!=null;
  var font=TemplateStudyTextStyle(templateStudyPlain,false);
  bool longCard=card!=null&&font.CalcHeight(new GUIContent(templateStudyPlain),content.width)>content.height;
  if(open){
   var id=session.id+"/"+card?.token+"/"+(back?"back":"front");
   if(templateStudyKey!=id){
    templateStudyKey=id;templateStudyOffset=0;
    if(templateStudyMemoryKey==null){
     try{
      var saved=JObject.Parse(File.ReadAllText(TemplateStudyReadingPath));
      templateStudyMemoryKey=(string)saved["key"]??"";
      if(templateStudyMemoryKey==id)templateStudyOffset=(int?)saved["offset"]??0;
     }catch(IOException){}catch(JsonException){}
    }else if(templateStudyMemoryKey==id)templateStudyOffset=templateStudyResumeOffset;
    templateStudyPaginatedText=null;
   }
  }
  float y=shell.yMax-63,width=(shell.width-44)/2;
  var data=new JObject{
   ["open"]=open,["long"]=longCard&&!busy&&!open,["canFlip"]=eligible&&!back,["canRate"]=false,["canSwipe"]=eligible,
   ["shortAction"]=eligible&&session.short_finish_available,["sentry"]=sentry&&!busy,
   ["stalled"]=!busy&&!receipt&&card==null&&action!=null&&!sentry,
   ["canUndo"]=undoWindow||CanUndoReview||eligible&&back,
   ["canRecover"]=!busy&&(session.pending!=null||session.pending_end!=null||session.pending_action!=null||notice!=""),
   ["showSkip"]=busy&&fxBefore!=null,["actor"]=templateStudyActor!=null,["cardTitle"]=title,
   ["faceLabel"]=back?"词卡反面":"词卡正面",
   ["hint"]=notice!=""?notice:stalled?"到期卡出现后，可检查并继续原行动":fxBefore!=null?caption:
       !string.IsNullOrEmpty(session.ub_notice)?session.ub_notice:back?"核对后评分 · "+RatingKeys(4)+" 忘记 / "+RatingKeys(0)+" 良好":
       studyFeedback!=""?studyFeedback:eligible?"空格或评分快捷键可先翻面":"",
   ["recoverLabel"]=BossDecisionPoint?"让敌方行动":session.pending!=null||session.pending_end!=null||session.pending_action!=null?"核对战况 · 继续行动":"刷新战况",
   ["shell"]=TemplateRectData(shell),["actorRect"]=TemplateRectData(new Rect(shell.x+14,shell.y+8,34,34)),
   ["headRect"]=TemplateRectData(new Rect(shell.x+56,shell.y+8,shell.width-72,33)),
   ["bodyRect"]=TemplateRectData(body),["contentRect"]=TemplateRectData(content),
   ["leftRect"]=TemplateRectData(new Rect(shell.x+16,y,width,30)),["rightRect"]=TemplateRectData(new Rect(shell.x+28+width,y,width,30)),
   ["flipRect"]=TemplateRectData(new Rect(shell.x+16,y,shell.width-32,30)),
   ["expandRect"]=TemplateRectData(new Rect(shell.xMax-106,shell.y-36,104,32)),
   ["hintRect"]=TemplateRectData(new Rect(shell.x+12,shell.yMax-30,shell.width-24,28)),
   ["shortRect"]=TemplateRectData(new Rect(shell.x+16,shell.y-39,180,33)),
   ["recoverRect"]=TemplateRectData(BossDecisionPoint?new Rect(shell.x+16,y,shell.width-32,30):new Rect(390,530,260,34))
  };
  if(open){
   PrepareTemplateStudyPages(new Rect(217,191,766,414));
   UpdateTemplateStudyPageData(data);
  }
  DrawAuthoredTemplate("battle.study",data);
 }
 int templateStudyResumeOffset;
 GUIStyle TemplateStudyTextStyle(string text,bool rich){
  return new GUIStyle(label){font=UiFontFor(text),fontSize=StudyLayout.font,wordWrap=true,
   alignment=TextAnchor.UpperLeft,clipping=TextClipping.Clip,richText=rich,normal={textColor=navy}};
 }
 void PrepareTemplateStudyPages(Rect rect){
  if(templateStudyPlain!=templateStudyPaginatedText||rect.size!=templateStudyPaginatedRect.size||templateStudyPaginatedFont!=StudyLayout.font){
   templateStudyPaginatedText=templateStudyPlain;
   templateStudyPaginatedRect=rect;templateStudyPaginatedFont=StudyLayout.font;
   templateStudyOffsets.Clear();templateStudyOffsets.Add(0);
   var text=templateStudyPlain;
   var boundaries=StringInfo.ParseCombiningCharacters(text).Concat(new[]{text.Length}).ToArray();
   var style=TemplateStudyTextStyle(text,false);
   for(int start=0;start<boundaries.Length-1;){
    int low=start+1,high=boundaries.Length-1,fit=low;
    while(low<=high){
     int mid=(low+high)/2;
     var segment=text.Substring(boundaries[start],boundaries[mid]-boundaries[start]);
     if(style.CalcHeight(new GUIContent(segment),rect.width)<=rect.height){fit=mid;low=mid+1;}else high=mid-1;
    }
    if(fit<boundaries.Length-1)templateStudyOffsets.Add(boundaries[fit]);
    start=fit;
   }
  }
  templateStudyCount=templateStudyOffsets.Count;
  templateStudyPage=Math.Max(0,templateStudyOffsets.FindLastIndex(offset=>offset<=templateStudyOffset));
  int first=templateStudyOffsets[templateStudyPage];
  int end=templateStudyPage+1<templateStudyCount?templateStudyOffsets[templateStudyPage+1]:templateStudyPlain.Length;
  templateStudyPageText=templateStudyPlain.Substring(first,end-first);
 }
 void UpdateTemplateStudyPageData(JObject data){
  data["pageLabel"]=(templateStudyPage+1)+" / "+templateStudyCount;
  data["previousPage"]=templateStudyPage>0;data["nextPage"]=templateStudyPage+1<templateStudyCount;
 }
 void ChangeTemplateStudyPage(int amount){
  int next=templateStudyPage+amount;
  if(next<0||next>=templateStudyCount)return;
  templateStudyOffset=templateStudyOffsets[next];
  templateStudyMemoryKey=templateStudyKey;templateStudyResumeOffset=templateStudyOffset;
  try{
   WritePageStudio(TemplateStudyReadingPath,System.Text.Encoding.UTF8.GetBytes(
    new JObject{["key"]=templateStudyKey,["offset"]=templateStudyOffset}.ToString(Formatting.None)));
  }catch(IOException){}
 }
 bool TemplateStudyAction(string action){
  if(studyCardExpanded&&action!="study.close"&&action!="study.previous"&&action!="study.next")return false;
  switch(action){
   case "study.flip":FlipVisibleStudyCard();return true;
   case "study.open":studyCardExpanded=true;dragging=null;return true;
   case "study.close":studyCardExpanded=false;return true;
   case "study.previous":ChangeTemplateStudyPage(-1);return true;
   case "study.next":ChangeTemplateStudyPage(1);return true;
   case "study.good":RateVisibleStudyCard(3);return true;
   case "study.forget":RateVisibleStudyCard(1);return true;
   case "study.undo":RequestReviewUndo();return true;
   case "study.short":Act("shortFinish");return true;
   case "study.recover":Act(session.pending!=null||session.pending_end!=null||session.pending_action!=null||session.sentry_wait?"recover":"status");return true;
   case "study.refresh":Act("refreshEmpty");return true;
   case "study.settings":SaveBattleToCamp(true);return true;
   case "study.skip":SkipSettlementNow();return true;
   default:return false;
  }
 }
 void DrawTemplateNative(string kind,Rect rect,string text,JObject data){
  if(DrawMigratedTemplateNative(kind,rect,text)||DrawDawnRouteTemplateNative(kind,rect,text,data)||DrawCharacterTrainingNative(kind,rect,text,data)||DrawBattleChromeTemplateNative(kind,rect,text)||DrawTrainingConfirmNative(kind,rect,text,data))return;
  switch(kind){
   case "settings-slider":DrawSettingsTemplateSlider(rect,text);break;
   case "dawn-window":DawnWindow(rect,text);break;
   case "dawn-relic":if(text!="")DawnRelicTile(rect,text);break;
   case "dawn-member":if(text!="")FaceBox(rect,IdentityIndex(text));break;
   case "home-motion":DrawHomeMotion(homeHero,rect,true);break;
   case "home-stamp":if(text!="")Stamp(rect,text);break;
   case "dawn-navigation":Dock();break;
   case "dawn-node":
    if(text!="")DawnNodeArt(new Vector2(rect.center.x,rect.yMax),text,false,false,(int?)templateContext?["enemyArt"]??-1);
    break;
   case "study-shell":
    if(bottomStudyShell==null){bottomStudyShell=new GUIStyle();bottomStudyShell.normal.background=PriconnePanel;bottomStudyShell.border=new RectOffset(36,36,36,36);}
    if(PriconnePanel)GUI.Box(rect,GUIContent.none,bottomStudyShell);else Sheet(rect,ivory);
    break;
   case "study-actor":if(templateStudyActor!=null)FaceBox(rect,IdentityIndex(templateStudyActor.definition_id));break;
   case "study-face":
    GUI.Label(rect,templateStudyRich??templateStudyPlain,TemplateStudyTextStyle(templateStudyPlain,templateStudyRich!=null));
    break;
   case "study-plate":HudPlate(rect,gold);break;
   case "study-page":
    PrepareTemplateStudyPages(new Rect(rect.x,rect.y,rect.width*Mathf.Min(1f,Screen.width/1200f),rect.height));
    UpdateTemplateStudyPageData(templateContext);
    GUI.Label(rect,templateStudyPageText,TemplateStudyTextStyle(templateStudyPageText,false));
    break;
  }
 }
}
