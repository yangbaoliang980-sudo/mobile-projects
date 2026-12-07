using System;
using System.Linq;
using Newtonsoft.Json.Linq;
using UnityEngine;

public partial class Brigade {
 void DrawTemplateDesign(){
  if(heroes==null)return;
  Styles();LobbyArt();
  GUI.matrix=Matrix4x4.Scale(new Vector3(Screen.width/1200f,Screen.height/800f,1));
  Fill(new Rect(0,0,1200,800),new Color(.09f,.13f,.22f));
  string id=(string)templateDesign["template"];
  string state=(string)templateDesign["state"];
  if(id=="home.main")GUI.matrix=HomeMatrix();
  if(id=="dawn.buy"&&templateDesignOutcome=="success")id="dawn.receipt";
  else if(id=="dawn.buy"&&templateDesignOutcome=="cancel")id="dawn.shop";
  JObject data=ReadTemplateDesignData(id,state);
  if(templateDesign["values"] is JObject overrides)
   foreach(var field in overrides)data[field.Key]=field.Value.DeepClone();
  DrawAuthoredTemplate(id,data);
 }
 JObject ReadTemplateDesignData(string id,string state){
  switch(id){
   case "home.main":return HomeTemplateData();
   case "home.board":return HomeBoardTemplateData(false,true);
   case "home.board-picker":return HomeBoardTemplateData(true,true);
   case "growth.details":return GrowthDetailsTemplateData(true);
   case "growth.rank":return RankTrainingData(null,null,false);
   case "growth.blossom":return BlossomTrainingData(null,null,false);
   case "growth.unique":return UniqueTrainingData(null,null,false);
   case "growth.sp":return SpTrainingData(null,null,false);
   case "growth.level":return LevelTrainingData(null,false);
   case "growth.skills":return SkillsTrainingData(null,null,false);
   case "growth.confirm.skill":return SkillConfirmTemplateData(null,null,"skill1");
   case "growth.confirm.level":return ExperienceConfirmTemplateData(null);
   case "growth.confirm.rank":return GrowthConfirmTemplateData("equipmentRankUp",null,null,null);
   case "growth.confirm.blossom":return GrowthConfirmTemplateData("blossom",null,null,null);
   case "growth.confirm.unique-unlock":return GrowthConfirmTemplateData("unlockUnique",null,null,null);
   case "growth.confirm.unique-upgrade":return GrowthConfirmTemplateData("upgradeUnique",null,null,null);
   case "growth.confirm.sp":return GrowthConfirmTemplateData("upgradeUniqueSP",null,null,null);
   case "adventure.hub":return AdventureHubTemplateData(true);
   case "adventure.regions":return AdventureRegionsTemplateData(true);
   case "adventure.stage-list":return AdventureListTemplateData(true);
   case "battle.relics":return BattleRelicTemplateData(true);
   case "battle.hud":return BattleHudTemplateData(session?.frame,true);
   case "battle.menu":return BattleMenuTemplateData(true);
   case "battle.leave-confirm":return BattleLeaveTemplateData();
   case "battle.background":return new JObject{["stage"]=PlazaStage};
   case "settings.study-layout":return StudyLayoutTemplateData(true);
   case "dawn.route-background":return new JObject();
   case "dawn.route":return DawnRouteTemplateData(state!="preview",state=="preview",sample:true);
   case "dawn.landing":return DawnLandingTemplateData(true);
   case "dawn.departure":return DawnDepartureTemplateData(true,state=="no-passport");
   case "settings.hub":
    int category=Array.IndexOf(new[]{"anki","hotkeys","audio","timing","board","storage"},state);
    return SettingsTemplateData(Math.Max(0,category),false);
   case "settings.hotkeys":return ShortcutsTemplateData(true);
   case "dawn.shop":
    JArray stock=new JArray();
    for(int i=0;i<6;i++){
     bool sold=state=="sold-out"||state=="partial"&&i==0;
     int cost=150+i*50;
     stock.Add(new JObject{["id"]="sample-"+i,["name"]=i==0?"限定商品":"商店商品 "+(i+1),["icon"]="sign",
      ["description"]=sold?"已购买":"示例效果",["price"]=cost,["buyLabel"]="金币 "+cost+"　查看",
      ["sold"]=sold,["canInspect"]=!sold});
    }
    return new JObject{["title"]="黎明界 · 模板预览",["area"]="AREA 3/3 · 金币 120",["canReturn"]=true,
     ["heading"]="选择商品查看效果与价格　·　远征金币 120",["money"]=120,["stock"]=stock,
     ["stockState"]=string.IsNullOrEmpty(state)?"available":state,["refreshCount"]="已刷新 0 次",["refreshLabel"]="刷新货架 · 300"};
   case "dawn.buy":
    bool affordable=state!="insufficient",exists=state!="missing",soldItem=state=="sold-out";
    bool failed=state=="failed"||templateDesignOutcome=="failure";
    return new JObject{["id"]="sample-0",["name"]=exists?"示例商品":"商品已下架",["effect"]="示例商品效果",
     ["icon"]="sign",["exists"]=exists,["sold"]=soldItem,["affordable"]=affordable,["canBuy"]=affordable&&exists&&!soldItem,
     ["balance"]=affordable?"远征金币　930 → 780":"持有金币 120　需要 150",
     ["shopResult"]=failed?"failed":"",["notice"]=failed?"预览：购买提交失败":!exists?"该商品已下架，可返回商店。":
       soldItem?"该商品已购买":affordable?"购买后立即加入本局":"金币不足，还需要 30"};
   case "dawn.receipt":
    return new JObject{["title"]="购买完成",["battleReceipt"]=false,["confirmRect"]=new JArray(440,650,320,58),
     ["lines"]=new JArray(new JObject{["id"]="0",["line"]="示例商品",["textRect"]=new JArray(15,9,528,70)},
                          new JObject{["id"]="1",["line"]="剩余远征金币：780",["textRect"]=new JArray(15,9,528,70)})};
   case "dawn.permanent-shop":
    var costs=new[]{"角色记忆碎片","远征强化晶石","属性原石","装备合成碎片"};
    var icons=new[]{"training","strength","shield","journal"};
    return new JObject{["title"]="迷宫商店　·　远征金币 930",
     ["items"]=new JArray(costs.Select((name,index)=>new JObject{["id"]="offer-"+index,["name"]=name+"\n×3",
      ["icon"]=icons[index],["held"]="累计获得\n8",["costLabel"]="金币 150"}))};
   case "dawn.permanent-buy":
    bool denied=state=="denied",missing=state=="missing";
    return new JObject{["exists"]=!missing,["available"]=!denied&&!missing,
     ["title"]=missing?"该兑换项已下架":"角色记忆碎片 ×3\n消耗远征金币 150",
     ["balance"]=missing?"":denied?"持有金币 120":"累计获得 8 → 11\n持有金币　930 → 780",
     ["notice"]=missing?"可返回兑换列表":denied?"还差 30 远征金币":"购买后材料自动进入成长仓库"};
   case "dawn.guide":
    return new JObject{["guide"]="分支路线\n\n沿亮起的路标出发，完成路线中标记的挑战。",["hasSteps"]=true};
   case "dawn.event-confirm":
    bool paid=state!="insufficient";
    return new JObject{["summary"]="触碰神秘石板\n\n获得远征遗物，消耗 300 金币",["affordable"]=paid,
     ["confirmLabel"]=paid?"确认选择":"金币不足",["notice"]=paid?"确认后执行该选项，其他选项将关闭":"金币不足，可返回选择免费选项"};
   case "dawn.return-confirm":
    return new JObject{["summary"]="结束当前探索，将已获得的奖励带回。",["showReward"]=true,
     ["reward"]="积分 400　　宝箱 3\n强化碎片 +20　　金币 +150",["notice"]="护照不返还；剩余路线不能继续。"};
   case "dawn.route-confirm":
    return new JObject{["picture"]="shop",["available"]=true,["enemyArt"]=-1,
     ["title"]="前往「遗迹商店」",["reward"]="使用远征金币选购遗物或招募印记。"};
   case "battle.study":
    templateStudyPlain=string.Join("\n",Enumerable.Range(1,18).Select(i=>"第 "+i+" 段　今天与旅团伙伴一起沿山路前进。"));
    templateStudyRich=null;templateStudyActor=null;
    Rect shell=StudyLayoutRect,body=StudyCardBody(shell),contents=StudyCardContent(body,StudyLayout);
    bool open=state=="expanded";
    var data=new JObject{
     ["open"]=open,["long"]=!open,["canFlip"]=!open,["canRate"]=false,["canSwipe"]=!open,
     ["cardTitle"]="旅团 · 翻面 0/4  评分 0/4",["faceLabel"]="词卡正面",["hint"]="模板样例",
     ["shell"]=TemplateRectData(shell),["bodyRect"]=TemplateRectData(body),["contentRect"]=TemplateRectData(contents),
     ["headRect"]=new JArray(shell.x+56,shell.y+8,shell.width-72,33),
     ["flipRect"]=new JArray(shell.x+16,shell.yMax-63,shell.width-32,30),
     ["expandRect"]=new JArray(shell.xMax-106,shell.y-36,104,32),
     ["hintRect"]=new JArray(shell.x+12,shell.yMax-30,shell.width-24,28)
    };
    if(open){PrepareTemplateStudyPages(new Rect(217,191,766,414));UpdateTemplateStudyPageData(data);}
    return data;
   default:return new JObject();
  }
 }
}
