using System;
using System.Linq;
using System.Collections.Generic;
using Newtonsoft.Json.Linq;
using UnityEngine;

public partial class Brigade {
 string dawnAlpha;
 int dawnMissionFilter;
 string DawnNodeIcon(string kind){return kind=="shop"?"strength":kind=="relic"?"book":kind=="sign"?"journal":kind=="event"?"quest":"shield";}
 void DawnRoute(bool interactive){DrawAuthoredTemplate("dawn.route",DawnRouteTemplateData(interactive,false,true));}
 void DrawDawnMap(){DrawAuthoredTemplate("dawn.route",DawnRouteTemplateData(true,false));}
 void DrawDawnEncounter(){DawnEncounterStage();}
 void DawnWindow(Rect r,string title){
  Sheet(r,paper);Fill(new Rect(r.x+8,r.y+8,r.width-16,48),sky);
  Type(new Rect(r.x+18,r.y+8,r.width-36,48),title,28,Color.white);
 }
 void DrawDawnAlpha(){
  bool input=GUI.enabled;GUI.enabled=input&&dawnAlpha==null;
  Type(new Rect(150,98,900,45),"阿尔法强化",30,Color.white);
  Sheet(new Rect(35,155,1130,510),new Color(.83f,.9f,.97f));
  var nodes=maze["alpha_catalog"].ToArray();var owned=new HashSet<string>(maze["alpha"].Values<string>());
  var positions=new Dictionary<string,Vector2>{
   {"vitality",new Vector2(135,398)},{"bulwark",new Vector2(365,240)},{"mending",new Vector2(600,240)},
   {"attack",new Vector2(365,398)},{"discount",new Vector2(600,398)},{"bounty",new Vector2(835,398)},
   {"swift",new Vector2(835,240)},{"recruit",new Vector2(365,560)},{"bond",new Vector2(600,560)}};
  foreach(var n in nodes){string parent=(string)n["requires"];if(parent!=null)Stroke(positions[parent],positions[(string)n["id"]],6,owned.Contains(parent)?sky:new Color(.57f,.6f,.7f));}
  foreach(var n in nodes){string id=(string)n["id"],parent=(string)n["requires"];var p=positions[id];bool done=owned.Contains(id),ready=parent==null||owned.Contains(parent);
   var r=new Rect(p.x-88,p.y-54,176,108);Sheet(r,done?new Color(.65f,.9f,.83f):ready?Color.white:new Color(.73f,.77f,.85f));
   Type(new Rect(r.x+5,r.y+5,166,50),(string)n["name"],23,navy);
   Type(new Rect(r.x+5,r.y+58,166,35),done?"已解锁":ready?"碎片 "+n["cost"]:"前置未解锁",18,done?navy:sky);
   if(HubHit(r,"节点详情"))dawnAlpha=id;
  }
  Type(new Rect(60,621,1080,35),"选择节点查看效果、前置与费用",19,navy);
  Dock();
  GUI.enabled=input;if(dawnAlpha==null)return;
  var node=nodes.First(n=>(string)n["id"]==dawnAlpha);string req=(string)node["requires"];
  bool unlocked=owned.Contains(dawnAlpha),available=req==null||owned.Contains(req);int balance=(int)maze["shards"],cost=(int)node["cost"];
  Fill(new Rect(0,0,1200,800),new Color(0,0,0,.65f));DawnWindow(new Rect(280,140,640,520),"节点详情");
  Type(new Rect(315,211,570,48),(string)node["name"],28,navy);
  Sheet(new Rect(315,270,570,125),Color.white);Type(new Rect(332,282,536,100),(string)node["description"],24,navy,TextAnchor.UpperLeft);
  string reason=unlocked?"此节点已解锁":!available?"前置："+nodes.First(n=>(string)n["id"]==req)["name"]:MazeRun!=null?"请先结束当前远征":balance<cost?"强化碎片不足":"解锁后永久生效";
  Type(new Rect(315,405,570,42),reason,21,!unlocked&&(!available||balance<cost||MazeRun!=null)?rose:sky);
  Type(new Rect(315,454,570,58),"消耗碎片 "+cost+"\n持有碎片 "+balance+" → "+Mathf.Max(0,balance-cost),23,navy);
  if(Tile(new Rect(320,566,250,57),"关闭"))dawnAlpha=null;
  if(Tile(new Rect(630,566,250,57),"解锁",true,!unlocked&&available&&balance>=cost&&MazeRun==null)){string id=dawnAlpha;dawnAlpha=null;MazeRequest("alpha",id);}
 }
 void DrawDawnMissions(){
  bool input=GUI.enabled;GUI.enabled=false;DrawDawnLanding();GUI.enabled=input;
  Fill(new Rect(0,0,1200,800),new Color(0,0,0,.6f));DawnWindow(new Rect(55,70,1090,670),"远征任务");
  string[] labels={"全部","遗物收集","远征通关"};
  for(int i=0;i<3;i++)if(Tile(new Rect(78+i*348,135,348,43),labels[i],dawnMissionFilter==i)){dawnMissionFilter=i;mazeScroll=Vector2.zero;}
  var entries=maze["objectives"].Where(e=>(string)e["kind"]!="score"&&(dawnMissionFilter==0||(string)e["kind"]==(dawnMissionFilter==1?"collection":"clear"))).ToArray();
  inRecordList=true;mazeScroll=GUI.BeginScrollView(new Rect(77,194,1046,405),mazeScroll,new Rect(0,0,1020,Mathf.Max(399,entries.Length*170)));
  for(int i=0;i<entries.Length;i++){var e=entries[i];float y=i*170;Sheet(new Rect(0,y,1008,157),Color.white);
   Type(new Rect(20,y+8,960,38),(string)e["name"],24,navy,TextAnchor.MiddleLeft);
   Type(new Rect(22,y+50,300,36),"进度　"+e["progress"]+" / "+e["target"],21,sky,TextAnchor.MiddleLeft);
   Fill(new Rect(23,y+103,292,14),new Color(.7f,.74f,.8f));Fill(new Rect(23,y+103,292*Mathf.Clamp01((float)e["progress"]/(float)e["target"]),14),gold);
   Type(new Rect(370,y+54,350,75),"奖励\n金币 +"+e["coins"]+"　碎片 +"+e["shards"],21,navy,TextAnchor.MiddleLeft);
   bool ready=(bool)e["ready"],claimed=(bool)e["claimed"];
   if(Tile(new Rect(790,y+67,190,58),claimed?"已领取":ready?"领取":"前往挑战",ready,!claimed)){if(ready)MazeRequest("claim_objective",(string)e["id"]);else{mazePage="";if(MazeRun==null)mazePage="guild";}}
  }GUI.EndScrollView();inRecordList=false;
  Type(new Rect(90,606,1020,36),"每项奖励只领取一次；练习不推进永久任务",19,sky);
  if(Tile(new Rect(440,659,320,57),"关闭"))mazePage="";
 }
 void DrawDawnShop(){
  DrawTemplatePermanentShop();
 }
 void DrawDawnPurchase(){
  DrawTemplatePermanentBuy();
 }
 void DrawDawnInitial(){
  var allowed=new HashSet<string>(MazeRun["initial_allowed"]?.Values<string>()??Enumerable.Empty<string>());
  var list=MazeRoster.Where(m=>allowed.Count==0||allowed.Contains((string)m["character_id"])).ToArray();
  mazeInitial.RemoveAll(id=>!list.Any(m=>(string)m["character_id"]==id));int required=Mathf.Min(3,list.Length);
  DawnWindow(new Rect(55,70,1090,670),"角色选择");
  Type(new Rect(80,135,780,45),"选择加入本次远征的伙伴 · "+MazeRun["guild_name"],24,navy,TextAnchor.MiddleLeft);
  Type(new Rect(865,135,245,45),"已选择 "+mazeInitial.Count+" / "+required,24,sky);
  Sheet(new Rect(78,195,1045,398),Color.white);
  for(int i=0;i<list.Length;i++){var m=list[i];string id=(string)m["character_id"];var r=new Rect(96+i%8*125,212+i/8*143,114,114);bool picked=mazeInitial.Contains(id);
   FormationPortrait(r,m,picked,picked||mazeInitial.Count<required);
   if(picked)Type(new Rect(r.x+78,r.y,35,35),(mazeInitial.IndexOf(id)+1).ToString(),24,Color.white);
   if(HubHit(r,"选择伙伴")){if(picked)mazeInitial.Remove(id);else if(mazeInitial.Count<required)mazeInitial.Add(id);}
  }
  Type(new Rect(85,611,670,65),"本次选择只影响远征名册\n角色成长与装备保持不变",20,sky,TextAnchor.MiddleLeft);
  if(Tile(new Rect(850,644,260,65),"招募并进入路线",true,mazeInitial.Count==required))
   MazeRequest("initial",null,new JObject{["members"]=new JArray(mazeInitial),["direct_map"]=true});
 }
 void DrawDawnFormation(){
  EnsureMazeTeams();bool boss=(string)MazeNode["kind"]=="boss";int first=(int)MazeRun["team_index"];mazeTeam=Mathf.Max(first,mazeTeam);
  DawnWindow(new Rect(55,70,1090,670),"队伍编成 · "+MazeKind((string)MazeNode["kind"]));
  for(int i=0;i<(boss?3:1);i++)if(Tile(new Rect(80+i*200,135,185,43),(i+1)+" 队 · "+mazeTeams[i].Count+"/5",mazeTeam==i,i>=first))mazeTeam=i;
  if(Tile(new Rect(775,135,155,43),"推荐编队"))RecommendMazeTeam();
  if(Tile(new Rect(945,135,170,43),"队伍方案")){mazePage="presets";mazeScroll=Vector2.zero;}
  Sheet(new Rect(78,194,1044,332),Color.white);
  var members=new HashSet<string>(MazeRun["members"].Values<string>());var roster=MazeRoster.Where(m=>members.Contains((string)m["character_id"])).ToArray();
  for(int i=0;i<roster.Length;i++){var m=roster[i];string id=(string)m["character_id"];int assigned=Array.FindIndex(mazeTeams,t=>t.Contains(id));bool picked=assigned==mazeTeam,can=assigned<0&&mazeTeams[mazeTeam].Count<5||picked;var r=new Rect(98+i%8*125,213+i/8*140,114,114);
   FormationPortrait(r,m,picked,can);if(assigned>=0&&assigned!=mazeTeam){Fill(new Rect(r.x+2,r.y+84,110,28),navy);Type(new Rect(r.x,r.y+84,114,28),(assigned+1)+"队已使用",18,Color.white);}
   if(can&&HubHit(r,"选择成员")){if(picked)mazeTeams[mazeTeam].Remove(id);else mazeTeams[mazeTeam].Add(id);mazeStartRequest=null;SaveMazeFormation();}
  }
  Type(new Rect(85,535,550,37),"当前成员　"+mazeTeams[mazeTeam].Count+" / 5　·　点击头像撤下",21,sky,TextAnchor.MiddleLeft);
  for(int col=0;col<5;col++){int slot=4-col;var r=new Rect(85+col*131,585,116,112);Sheet(r,new Color(.9f,.91f,.94f));if(slot>=mazeTeams[mazeTeam].Count)continue;var m=MazeMember(mazeTeams[mazeTeam][slot]);if(m!=null)FormationPortrait(r,m,false,true);
   if(HubHit(r,"撤下成员")){mazeTeams[mazeTeam].RemoveAt(slot);mazeStartRequest=null;SaveMazeFormation();}}
  if(Tile(new Rect(780,547,330,43),"本局加成与入场数值"))ShowMazeBuild();
  Type(new Rect(780,592,330,52),mazeStudyHint,15,navy,TextAnchor.MiddleLeft);
  if(Tile(new Rect(619,539,135,42),"行动额度"))OpenStudyScope(false,true);
  if(Tile(new Rect(780,650,150,57),"返回地点"))MazeRequest("cancel_formation");
  if(Tile(new Rect(945,650,170,57),"开始挑战",true,mazeTeams[first].Count>0))StartCoroutine(StartMazeBattle());
 }
 void DrawDawnReceipt(){
  DrawTemplateDawnReceipt();
 }
 void DrawDawnCollection(){
  DawnWindow(new Rect(120,85,960,600),"RESULT · 难度 "+MazeRun["difficulty"]);
  Type(new Rect(145,151,910,40),"加入的角色",24,sky,TextAnchor.MiddleLeft);
  var members=MazeRun["members"].Values<string>().ToArray();
  for(int i=0;i<members.Length;i++)FaceBox(new Rect(150+i*115,201,103,103),IdentityIndex(members[i]));
  Type(new Rect(145,322,910,40),"本局获得的遗物",24,sky,TextAnchor.MiddleLeft);
  var relics=MazeRun["relics"].Values<string>().ToArray();
  inRecordList=true;mazeScroll=GUI.BeginScrollView(new Rect(145,375,910,281),mazeScroll,new Rect(0,0,885,Mathf.Max(270,Mathf.CeilToInt(relics.Length/5f)*102)));
  for(int i=0;i<relics.Length;i++){var r=new Rect(i%5*175,i/5*102,165,90);Sheet(r,Color.white);Type(new Rect(r.x+8,r.y+7,149,76),(string)maze["relic_catalog"][relics[i]]["name"],21,navy);}
  GUI.EndScrollView();inRecordList=false;
  if(Tile(new Rect(440,710,320,60),"下一步",true)){mazeScroll=Vector2.zero;MazeRequest("next");}
 }
 void DrawDawnScore(){
  DawnWindow(new Rect(120,85,960,600),"RESULT · 难度 "+MazeRun["difficulty"]);var score=MazeRun["score"];
  Type(new Rect(300,150,600,95),score["total"]+" pt",57,new Color(.9f,.5f,.12f));
  bool practice=(bool?)MazeRun["practice"]==true;
  Type(new Rect(155,246,890,48),practice?"无奖励练习 · 不计入累计奖励":"积分 +"+score["total"]+"　　强化碎片 +"+MazeRun["rewards"]["shards"]+"　　金币 +"+MazeRun["rewards"]["coins"],23,sky);
  Sheet(new Rect(145,308,910,310),Color.white);
  string[] keys={"traversal","recruits","relics","normal","extreme","hell","boss"},names={"路线踏破","角色招募","遗物收集","NORMAL","EXTREME","HELL","BOSS"};
  for(int i=0;i<7;i++){int col=i<3?0:1,row=i<3?i:i-3;float x=168+col*445,y=330+row*57;Type(new Rect(x,y,275,43),names[i],23,navy,TextAnchor.MiddleLeft);Type(new Rect(x+285,y,110,43),score["parts"][keys[i]]?.ToString()??"0",25,sky,TextAnchor.MiddleRight);}
  Type(new Rect(160,621,880,26),"难度倍率 ×"+score["multiplier"]+" · 本轮已结算评分 "+((int?)MazeRun["review_count"]??0)+" 次",19,navy);
  Type(new Rect(160,647,880,25),"评分计入学习记录与评分任务；远征不发放玩家经验、角色经验和训练代币。",16,sky);
  if(Tile(new Rect(232,710,300,60),"查看今日研习任务"))OpenHomePanel(HomePanel.Missions);
  bool rewardItems=MazeRun["loot"].Any();
  if(Tile(new Rect(668,710,300,60),rewardItems?"查看获得物品":"返回首页",true))MazeRequest("next",null,new JObject{["return_home"]=!rewardItems});
 }
 void DrawDawnReturn(){
  bool practice=(bool?)MazeRun?["practice"]==true;
  var preview=MazeRun?["return_preview"] as JObject;
  bool showReward=!practice&&preview!=null;
  DrawAuthoredTemplate("dawn.return-confirm",new JObject{
   ["summary"]=practice?"结束本次练习，不获得永久奖励。":"结束当前探索，将已获得的奖励带回。",
   ["reward"]=showReward?"积分 "+preview["score"]+"　　宝箱 "+preview["chests"]+"\n强化碎片 +"+preview["shards"]+"　　金币 +"+preview["coins"]:"",
   ["showReward"]=showReward,["notice"]=practice?"学习记录保留":"护照不返还；剩余路线不能继续。"
  });
 }

}



