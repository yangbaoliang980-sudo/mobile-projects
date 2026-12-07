using System;
using System.Collections;
using System.Collections.Generic;
using System.Linq;
using Newtonsoft.Json.Linq;
using UnityEngine;

public partial class Brigade {
 bool labyrinthOpen;
 bool mazePractice;
 int mazeDifficulty=1;
 JObject maze,mazeRetry;
 JToken MazeRun=>maze?["run"]?.Type==JTokenType.Object?maze["run"]:null;
 string mazePage="",mazePrevPage="",mazeGuild="rescue",mazeModal,mazeConfirmAction,mazeConfirmChoice,mazeInfo;
 readonly List<string> mazeInitial=new List<string>();
 List<string>[] mazeTeams={new List<string>(),new List<string>(),new List<string>()};
 int mazeTeam,mazeRole;
 string mazeDraftRun,mazeDraftNode,mazeStartRequest;
 string mazeStudyHint="";
 int? mazeAvailableNotes;
 IEnumerator ReadMazeCardBudget(){
  mazeAvailableNotes=null;
  yield return Fetch("studyAdventure",Op("preflight"),j=>mazeAvailableNotes=(int?)j["notes"]);
  if(notice!=""){Debug.LogWarning("黎明界词卡余量："+notice);notice="";}
 }
 void DawnCardBudgetButton(Rect rect){
  string label=mazeAvailableNotes.HasValue?"可学词卡　"+mazeAvailableNotes.Value+" 张":"查看可学词卡";
  if(Tile(rect,label))OpenStudyScope(false,true);
 }
 Vector2 mazeScroll;
 string MazeResumeKey=>"mazeResumePage"+demoLabel+(Environment.GetEnvironmentVariable("YL_PRESENTATION_CAPTURE")??"");
 string mazeSeries;
 string mazeRelicSelection;
 Vector2 mazeSeriesScroll;
 Vector2 mazeInfoScroll;
 string mazeLastInfo;
 Color mazeViolet=new Color(.34f,.26f,.55f),mazeLight=new Color(.72f,.81f,1);
 void OpenLabyrinth(){labyrinthOpen=true;camp=desk=true;mazeModal=null;mazeInfo=null;
  // 008: reopen on the last sub-page the player was on, but never on the
  // departure/guild page and never on a modal (those reset to the phase page).
  string resume=PlayerPrefs.GetString(MazeResumeKey,"");
  mazePage=(resume!=""&&resume!="guild")?resume:"";
  MazeRequest("status");}
 IEnumerator ReturnMazeResult(){
  bool prior=busy;busy=true;camp=desk=true;labyrinthOpen=true;mazePage="";mazeDraftRun=null;
  battleMenu=battleSettings=confirmLeaveBattle=relicPanel=false;localUb.Clear();ClearFace();dragging=picked=null;selected=null;
  yield return Fetch("studyAdventure",Op("labyrinth"),j=>maze=j);busy=prior;
 }
 void MazeRequest(string action,string choice=null,JObject extra=null,Action<bool> finished=null){
  if(busy)return;
  if(mazePage=="route_preview"&&action!="status")mazePage="";
  var body=extra??new JObject();body["op"]="labyrinth";body["action"]=action;
  if(choice!=null)body["choice"]=choice;
  body["revision"]=(int?)maze?["revision"]??0;body["request"]=Guid.NewGuid().ToString("N");
  StartCoroutine(MazeSend(body,finished));
 }
 IEnumerator MazeSend(JObject body,Action<bool> finished=null){
  busy=true;notice="";mazeRetry=body;
  string previousPhase=MazePhase;
  yield return Fetch("studyAdventure",body,j=>{maze=j;mazeRetry=null;});
  if(mazeRetry==null&&MazeRun==null&&(bool?)body["return_home"]==true){
   busy=false;labyrinthOpen=false;Visit("主页");finished?.Invoke(true);yield break;
  }
  bool entered=previousPhase!=MazePhase||(string)body["action"]=="status";
  if(mazeRetry==null&&entered&&(MazePhase=="map"||MazePhase=="encounter"))
   yield return ReadMazeCardBudget();
  if(mazeRetry==null&&MazePhase=="formation"&&entered)
   yield return LoadEntryStudyHint(hint=>mazeStudyHint=hint);
  busy=false;
  finished?.Invoke(mazeRetry==null);
 }
 void MazeConfirm(string text,string action,string choice=null){mazeModal=text;mazeConfirmAction=action;mazeConfirmChoice=choice;}
 string MazeName(string id){return heroNames[IdentityIndex(id)];}
 JToken[] MazeRoster=> (maze?["roster"] as JArray)?.ToArray()??new JToken[0];
 JToken MazeMember(string id)=>MazeRoster.FirstOrDefault(m=>(string)m["character_id"]==id);
 JToken MazeNode=>MazeRun==null?null:MazeRun["areas"].SelectMany(a=>a).FirstOrDefault(n=>(string)n["id"]==(string)MazeRun["node"]);
 string MazeKind(string key)=>(string)maze?["kinds"]?[key]??key;
 string MazePhase=>(string)MazeRun?["phase"]??"home";
 void MazeBackground(){
  Fill(new Rect(0,0,1200,800),new Color(.09f,.10f,.24f));
  if(towerView){var c=GUI.color;GUI.color=new Color(.60f,.57f,.90f,.48f);UiTexture(new Rect(0,0,1200,800),towerView,ScaleMode.ScaleAndCrop);GUI.color=c;}
  for(int i=0;i<12;i++){
   float x=48+i*113,y=245+Mathf.Sin(i*4.3f)*150;
   Fill(new Rect(x,y,55,260),new Color(.43f,.43f,.73f,.10f));
   Stroke(new Vector2(x-17,y),new Vector2(x+73,y),3,new Color(.77f,.81f,1,.23f));
  }
  for(int i=0;i<42;i++){
   float x=(i*137+39)%1190,y=(i*83+57)%650;
   float a=.25f+.18f*Mathf.Sin(Now*.8f+i);
   Fill(new Rect(x,y,2,2),new Color(.77f,.86f,1,a));
  }
  Fill(new Rect(0,0,1200,87),new Color(.07f,.08f,.18f,.85f));
  Fill(new Rect(0,697,1200,103),new Color(.07f,.08f,.18f,.92f));
 }
 void DrawLabyrinth(){
  if(watchingBattle){DrawStageView(new Rect(0,0,1200,800),ActiveStageId);DrawReplayTheatre();return;}
  if(studyReceiptBattle!=null&&studyReceiptBattle==session?.id){MazeBackground();DrawBattleStudyReceipt();return;}
  if(reportBattle!=null&&reportBattle==session?.id&&session.final_damage!=null){
   var key=Event.current;
   if(key.type==EventType.KeyDown&&BackShortcut(key)){reportBattle=null;key.Use();return;}
   MazeBackground();DrawCombatReport(session.frame);return;
  }
  if(equipmentOpen){DrawEquipmentInventory();return;}
  // 008: remember the current sub-page for the next launch, keyed by demo label
  // so the isolated demo never pollutes the personal save's resume position.
  if(growthSourceCharacter<0&&mazePrevPage!=mazePage){mazePrevPage=mazePage;if(mazePage!="guild")PlayerPrefs.SetString(MazeResumeKey,mazePage);}
  bool templateShop=maze!=null&&mazePage==""&&MazePhase=="shop";
  bool templateLanding=maze!=null&&MazeRun==null&&mazePage==""&&mazeModal==null&&mazeInfo==null;
  bool templateOwnsBack=templateLanding||dawnMenuOpen||dawnGuideOpen||
   mazePage=="route_preview"&&mazeModal==null&&mazeInfo==null||mazeModal!=null&&(mazeConfirmAction=="buy"||mazeConfirmAction=="permanent_buy"||mazeConfirmAction=="node"||mazeConfirmAction=="event"||mazeConfirmAction=="sign"||mazeConfirmAction=="return"||mazeConfirmAction=="depart_preview")||
   templateShop&&mazeModal==null&&mazeInfo==null&&mazeSeries==null&&!dawnMenuOpen&&!dawnGuideOpen;
  if(!templateOwnsBack&&Event.current.type==EventType.KeyDown&&BackShortcut(Event.current)&&!busy){MazeBack();Event.current.Use();return;}
  MazeBackground();
  if(MazeRun!=null&&(MazePhase=="map"||mazePage=="route_preview"))DawnRouteBackground();
  bool enabled=GUI.enabled;GUI.enabled=enabled&&!busy&&mazeModal==null&&mazeInfo==null&&mazeSeries==null&&notice==""&&!dawnGuideOpen&&!dawnMenuOpen&&dawnEnemyInfo<0;
  bool landing=maze!=null&&((MazePhase=="home"&&mazePage=="")||mazePage=="objectives");
  if(DawnRouteScreen)DawnRouteHeader();
  if(!templateShop&&!landing&&!DawnRouteScreen&&!((MazePhase=="encounter"||MazePhase=="join")&&mazePage=="")){
  GUI.enabled=GUI.enabled&&dawnAlpha==null;
  if(Tile(new Rect(18,18,110,48),"返回"))MazeBack();
  Type(new Rect(138,16,270,50),demoLabel==""?"黎明界 · 学习远征":"黎明界 · 隔离演示",24,Color.white,TextAnchor.MiddleLeft);
  if(MazeRun!=null&&!(bool)MazeRun["paid"]&&mazeModal==null&&mazeInfo==null&&mazeSeries==null){
   if(Tile(new Rect(416,18,84,48),"总览"))mazePage="overview";
   if(MazePhase!="battle"&&Tile(new Rect(508,18,84,48),"归还"))MazeConfirm(MazeReturnPreview(),"return");
  }
  string balance=MazeRun==null?"护照 "+maze?["tickets"]+" · 碎片 "+maze?["shards"]:"AREA "+((int)MazeRun["area"]+1)+"/3 · 金币 "+MazeRun["money"]+" · 宝箱 "+MazeRun["chests"];
  if((bool?)MazeRun?["practice"]==true)balance="练习 · "+balance;
  Type(new Rect(600,20,430,44),balance,19,mazeLight,TextAnchor.MiddleRight);
  if(Tile(new Rect(1042,18,140,48),"说明"))mazeInfo="沿三片区域的分支路线，招募伙伴、组合遗物、挑战最终首领。新远征重新生成路线；已走过的选择不能反悔。\n\n战斗保留四张词卡一次行动、答对蓄力和独立 UB 四卡。会心、守备、加速、强化、弱体达到 4 / 9 / 15 点时获得系列加成，同名遗物可叠加。\n\nHELL 只在最后一片区域出现：敌方生命高于强敌，胜利后给三个宝箱、遗物三选一与招募机会。\n\n归还领取已有战果；撤退放弃本局奖励。强化碎片可在局外解锁永久强化。旅团七人名册与本地平衡数值构成独立的学习轻肉鸽模式。";
  }
  GUI.enabled=enabled&&!busy&&notice==""&&mazeModal==null&&mazeInfo==null&&mazeSeries==null&&!dawnGuideOpen&&!dawnMenuOpen&&dawnEnemyInfo<0;
  if(maze==null){Type(new Rect(280,310,640,80),busy?"正在读取远征存档…":"读取失败，请重试",28,Color.white);}
  else if(mazePage=="guild")DrawMazeGuild();
  else if(mazePage=="alpha")DrawDawnAlpha();
  else if(mazePage=="relics")DrawMazeRelicBook();
  else if(mazePage=="route_preview")DrawAuthoredTemplate("dawn.route",DawnRouteTemplateData(false,true));
  else if(mazePage=="members")DrawMazeMembers();
  else if(mazePage=="inventory")DrawMazeInventory();
  else if(mazePage=="objectives")DrawDawnMissions();
  else if(mazePage=="rewards")DrawDawnRewards();
  else if(mazePage=="permanent_shop")DrawDawnShop();
  else if(mazePage=="overview")DrawMazeOverview();
  else if(mazePage=="about")DrawMazeAbout();
  else if(mazePage=="presets")DrawMazePresets();
  else switch(MazePhase){
   case "home":DrawMazeHome();break;
   case "map":DrawDawnMap();break;
   case "initial":DrawDawnInitial();break;
   case "encounter":DrawDawnEncounter();break;
   case "formation":DrawDawnFormation();break;
   case "battle":
    MazePanel("挑战进行中","当前战斗已经保存。可以继续战斗，不会重新抽取路线或消耗护照。");
    if(Tile(new Rect(440,540,320,62),"继续战斗",true))StartCoroutine(ResumeMazeBattle());break;
   case "relic":DrawMazeRelicChoice();break;
   case "recruit":DrawMazeRecruit();break;
   case "event":case "sign":DrawDawnEvent();break;
   case "shop":DrawDawnRunShop();break;
   case "receipt":DrawDawnReceipt();break;
   case "join":DrawMazeJoin();break;
   case "area":
    Type(new Rect(190,245,820,105),"AREA "+((int)MazeRun["area"]+1),64,Color.white);
    Type(new Rect(200,364,800,45),"新的路线已经展开",26,mazeLight);
    if(Tile(new Rect(445,510,310,64),"前往下一区域",true))MazeRequest("next");break;
   case "collection":DrawDawnCollection();break;
   case "score":DrawDawnScore();break;
   case "chests":case "summary":DrawMazeChests();break;
  }
  GUI.enabled=enabled&&!busy;
  if(dawnEnemyInfo>=0)DrawDawnEnemyInfo();
  if(dawnMenuOpen)DrawDawnMenu();
  if(dawnGuideOpen)DrawDawnGuide();
  if(mazeSeries!=null)DrawMazeSeries();
  if(mazeModal!=null)DrawMazeConfirmation();
  if(mazeInfo!=null){
   Fill(new Rect(0,0,1200,800),new Color(0,0,0,.68f));Sheet(new Rect(228,140,744,510),paper);
   if(mazeLastInfo!=mazeInfo){mazeInfoScroll=Vector2.zero;mazeLastInfo=mazeInfo;}
   float infoHeight=Mathf.Max(350,mazeInfo.Split('\n').Sum(line=>Mathf.Max(1,Mathf.CeilToInt(line.Length/26f)))*32);
   inRecordList=true;mazeInfoScroll=GUI.BeginScrollView(new Rect(258,166,684,374),mazeInfoScroll,new Rect(0,0,657,infoHeight));
   Type(new Rect(8,0,642,infoHeight),mazeInfo,22,navy,TextAnchor.UpperLeft);GUI.EndScrollView();inRecordList=false;
   if(Tile(new Rect(455,565,290,56),"关闭"))mazeInfo=null;
  }
  if(notice!=""){
   Sheet(new Rect(145,672,910,112),paper);Type(new Rect(165,681,550,90),notice,18,rose);
   if(Tile(new Rect(740,688,130,70),"刷新")){mazeModal=null;mazeInfo=null;MazeRequest("status");}
   if(Tile(new Rect(890,688,140,70),"重试",true,mazeRetry!=null))StartCoroutine(MazeSend((JObject)mazeRetry.DeepClone()));
  }else if(busy){Type(new Rect(350,740,500,40),"CONNECTING…",20,mazeLight);}
  GUI.enabled=enabled;
 }
 void MazeBack(){
  if(dawnEnemyInfo>=0){dawnEnemyInfo=-1;return;}
  if(dawnMenuOpen){dawnMenuOpen=false;return;}
  if(dawnGuideOpen){dawnGuideOpen=false;return;}
  if(dawnAlpha!=null){dawnAlpha=null;return;}
  if(mazeModal!=null){mazeModal=null;return;}
  if(mazeInfo!=null){mazeInfo=null;return;}
  if(mazeSeries!=null){mazeSeries=null;return;}
  if(ReturnToGrowthSource())return;
  if(mazePage!=""){mazePage="";mazeScroll=Vector2.zero;return;}
  labyrinthOpen=false;Visit("冒险");
 }
 string MazeReturnPreview(){
  if((bool?)MazeRun?["practice"]==true)return "结束练习并保留已经提交的 Anki 评分？本局未扣护照，局内金币、宝箱及遗物不计入永久奖励。";
  if((bool?)MazeRun?["practice"]==true)return "结束无奖励练习？不会获得永久积分、材料、金币或图鉴进度。已提交的学习记录保留。";
  var rp=MazeRun?["return_preview"];
  if(rp!=null&&rp.Type!=JTokenType.Null)
   return "归还后结算 "+rp["chests"]+" 个宝箱、预计积分 "+rp["score"]+"、强化碎片 +"+rp["shards"]+"、远征金币 +"+rp["coins"]+"。宝箱开启后材料存入装备与技能成长仓库。剩余路线不能继续，护照不返还；若放弃奖励并返还护照，请选择撤退。";
  return "归还后结算 "+MazeRun?["chests"]+" 个宝箱及本局积分，材料用于装备、Rank 和技能成长。剩余路线不能继续，护照不返还；若放弃奖励并返还护照，请选择撤退。";
 }
 string MazeNodeReward(string kind,JToken rewards=null){
  if(rewards is JObject){
   string reward="胜利：金币 "+rewards["coins"]+"、宝箱 ×"+rewards["chests"];
   if((bool?)rewards["recruit"]==true)reward+="、招募机会";
   if((bool?)rewards["relic"]==true)reward+="、遗物三选一";
   return reward+(kind=="boss"?"\n首领不可跳过。":"\n跳过不发战斗奖励。");
  }
  switch(kind){
   case "normal":return "胜利：金币、1个宝箱、招募机会。";
   case "extreme":return "胜利：金币、2个宝箱、遗物三选一与招募机会。";
   case "hell":return "HELL：敌方生命高于强敌，胜利后给金币、3个宝箱、遗物三选一与招募机会。";
   case "boss":return "胜利：金币、3个宝箱，并进入整局结算。首领不可跳过。";
   case "relic":return "从三个候选遗物中选择一个，立即加入本局构筑。";
   case "sign":return "选择扩充名册、伙伴与金币组合，或金币补给。";
   case "event":return "根据事件选择伙伴、资金或战斗挑战。";
   case "shop":return "花费本局金币购买遗物或招募印记；离店后不能返回。";
   default:return "进入后查看具体内容。";
  }
 }
 void MazePanel(string heading,string description){
  Sheet(new Rect(150,150,900,490),paper);Fill(new Rect(157,157,886,58),mazeViolet);
  Type(new Rect(165,160,870,50),heading,29,Color.white);
  Type(new Rect(200,255,800,200),description,24,navy);
 }
 void DrawMazeHome(){DrawDawnLanding();}
 void DrawMazeOverview(){
  var run=MazeRun;if(run==null){mazePage="";return;}var resume=run["resume"];
  Type(new Rect(90,110,1020,56),"远征总览 · 进行中",32,Color.white);
  Sheet(new Rect(140,186,920,404),paper);
  Type(new Rect(172,204,860,46),(run["guild_name"]?.ToString()??"远征")+" · 难度 "+run["difficulty"]+" · "+(run["practice"]?.Value<bool>()==true?"无奖励练习":"奖励远征"),25,navy,TextAnchor.MiddleLeft);
  SectionDivider(new Rect(172,254,856,8));
  string node=resume["node_kind"]?.Type==JTokenType.String?MazeKind((string)resume["node_kind"]):"尚未进入节点";
  Type(new Rect(176,276,850,200),
    string.Join("\n",new[]{
      "区域 AREA "+resume["area"]+" / 3 · 当前阶段 "+(string)resume["label"],
      "金币 "+resume["money"]+" · 宝箱 "+resume["chests"]+" · 已胜利 "+resume["battles"]+" 场",
      "队伍 "+resume["members"]+" 人 · 下次出战第 "+resume["team"]+" 队 · 当前节点 "+node,
      "路线种子 "+(string)run["seed"]+"（同一种子对应同一条路线与同一组候选）"}),
    21,navy,TextAnchor.UpperLeft);
  if(Tile(new Rect(170,516,250,60),"继续当前阶段",true)){
    if(MazePhase=="battle")StartCoroutine(ResumeMazeBattle());else mazePage="";
  }
  if(Tile(new Rect(440,516,250,60),"构筑加成"))ShowMazeBuild();
  if(Tile(new Rect(710,516,250,60),"本局选择记录"))mazeInfo="本局选择记录\n\n"+MazeDecisionText(run);
  Type(new Rect(160,606,880,54),"总览只读取当前远征存档；关闭页面或重开客户端后仍回到同一阶段，不重新抽路线、不消耗护照。",18,sky);
}
void DrawMazeAbout(){
  var env=maze["environment"];
  Type(new Rect(90,110,1020,56),"版本与存档信息",32,Color.white);
  Sheet(new Rect(110,186,980,430),paper);
  if(env==null||env.Type!=JTokenType.Object){
    Type(new Rect(140,220,920,120),"后台尚未提供环境信息。请正常退出并重新启动游戏后再查看；此处不会读取或修改个人卡库。",22,navy,TextAnchor.UpperLeft);
  }else{
    var build=env["build"] as JObject;
    var lines=new List<string>();
    lines.Add("存档目录："+(env["save_dir"]?.ToString()??"未提供"));
    lines.Add("远征数据库："+((env["study_dir"]?.ToString()??"未提供"))+"\\session.sqlite");
    lines.Add("远征存档版本 v"+env["save_version"]+" · 规则 "+(env["rules_version"]?.ToString()??"未提供"));
    lines.Add("演示环境："+(env["demo"]?.Value<bool>()==true?"隔离演示（示例名册与示例词卡）":"个人存档"));
    lines.Add("发布版本："+(build?["built"]?.ToString()??"未记录"));
    lines.Add("播放器："+(build?["player"]?.ToString()??"未记录"));
    if(MazeRun!=null)lines.Add("当前局号 "+MazeRun["id"]+" · 路线种子 "+(string)MazeRun["seed"]+" · 战斗 "+(MazeRun["combat_version"]?.ToString()??"旧局未记录"));
    Type(new Rect(140,212,925,330),MazeWrap(string.Join("\n",lines),62),18,navy,TextAnchor.UpperLeft);
  }
  Type(new Rect(130,560,940,46),"以上均为只读信息；不会修改存档、评分或个人学习统计。旧远征的版本字段可能显示「旧局未记录」。",17,sky);
}
string MazeWrap(string text,int width){
  var output=new List<string>();
  foreach(string raw in text.Split('\n')){
    string rest=raw;
    while(rest.Length>width){
      int cut=rest.LastIndexOfAny(new[]{'\\','/',' '},Mathf.Min(width,rest.Length-1));
      if(cut<=0)cut=width;
      output.Add(rest.Substring(0,cut+1));rest=rest.Substring(cut+1);
    }
    output.Add(rest);
  }
  return string.Join("\n",output);
}
void DrawMazeGuild(){DrawDawnGuilds();}
void DrawMazeInitial(){
  var allowed=new HashSet<string>(MazeRun["initial_allowed"]?.Values<string>()??Enumerable.Empty<string>());
  var list=allowed.Count==0?MazeRoster:MazeRoster.Where(m=>allowed.Contains((string)m["character_id"])).ToArray();
  mazeInitial.RemoveAll(id=>allowed.Count>0&&!allowed.Contains(id));
  int required=Mathf.Min(3,list.Length);
  Type(new Rect(100,108,1000,50),"初始连接印记 · "+(string)MazeRun["guild_name"],30,Color.white);
  Type(new Rect(100,168,1000,42),"公会候选 "+list.Length+" 人 · 请选择 "+required+" 名；候选受公会定位限制，但不代表推荐阵容。",20,mazeLight);
  for(int i=0;i<list.Length;i++){
   var m=list[i];string id=(string)m["character_id"];var r=new Rect(100+i%7*145,255+i/7*155,132,132);
   bool selected=mazeInitial.Contains(id);FormationPortrait(r,m,selected,selected||mazeInitial.Count<required);
   if(HubHit(r,"招募角色")){if(selected)mazeInitial.Remove(id);else if(mazeInitial.Count<required)mazeInitial.Add(id);}
  }
  Type(new Rect(100,470,1000,50),"已选择 "+mazeInitial.Count+" / "+required,26,Color.white);
  if(Tile(new Rect(440,548,320,66),"决定",true,mazeInitial.Count==required))MazeRequest("initial",null,new JObject{["members"]=new JArray(mazeInitial)});
}
 Vector2 MazeNodePosition(JToken n){return new Vector2(95+(int)n["col"]*185,350+((int)n["row"]-((int)n["rows"]-1)/2f)*151);}
 void DrawMazeMap(){
  if(Tile(new Rect(955,99,220,46),"本局选择记录"))mazeInfo="本局选择记录\n\n"+MazeDecisionText(MazeRun);
  var nodes=MazeRun["areas"][(int)MazeRun["area"]].ToArray();var accessible=new HashSet<string>(MazeRun["available"].Values<string>());
  int totalAreas=((JArray)MazeRun["areas"]).Count;
  int areaCleared=nodes.Count(n=>(string)n["status"]=="clear"||(string)n["status"]=="pass");
  Type(new Rect(65,101,1070,42),"AREA "+((int)MazeRun["area"]+1)+" / "+totalAreas+" · 本区已走 "+areaCleared+" / "+nodes.Length+" · 全局踏破 "+MazeRun["progress"]?["visited"]+" / "+MazeRun["progress"]?["total"]+" · 首领在 AREA "+totalAreas+"     选择发光的路线节点",25,Color.white,TextAnchor.MiddleLeft);
  foreach(var n in nodes)foreach(var next in n["next"]){
   var target=nodes.First(v=>(string)v["id"]==(string)next);
   bool visited=((string)n["status"]=="clear"||(string)n["status"]=="pass")&&((string)target["status"]=="clear"||(string)target["status"]=="pass");
   bool route=accessible.Contains((string)n["id"])||accessible.Contains((string)target["id"]);
   Stroke(MazeNodePosition(n),MazeNodePosition(target),visited||route?4:2,visited?mint:route?gold:new Color(.61f,.66f,.92f,.35f));
  }
  foreach(var n in nodes){
   var p=MazeNodePosition(n);string id=(string)n["id"],kind=(string)n["kind"],status=(string)n["status"];
   bool can=accessible.Contains(id);var r=new Rect(p.x-58,p.y-50,116,100);
   Color tone=can?gold:status=="clear"?mint:status=="pass"?sky:new Color(.34f,.35f,.49f);
   Sheet(r,tone);Fill(new Rect(r.x+5,r.y+5,r.width-10,r.height-10),new Color(.14f,.16f,.31f));
   Type(new Rect(r.x+4,r.y+8,r.width-8,42),kind=="boss"?"首":kind=="relic"?"物":kind=="event"?"事":kind=="shop"?"商":kind=="sign"?"招":kind=="extreme"?"险":kind=="hell"?"狱":"战",36,tone);
   Type(new Rect(r.x-12,r.y+56,r.width+24,30),MazeKind(kind),17,tone);
   Type(new Rect(r.x-4,r.y-34,r.width+8,30),status=="clear"?"已完成":status=="pass"?"已跳过":status=="closed"?"路线关闭":can?"可前往":"后续地点",17,tone);
   if(can&&HubHit(r,"前往此节点"))MazeConfirm("前往「"+MazeKind(kind)+"」？\n"+MazeNodeReward(kind,n["victory_rewards"])+"\n"+MazeRoutePreview(n)+"\n确认后，本列其他分支将不能选择。","node",id);
  }
  if(Tile(new Rect(45,605,210,55),"角色 · "+MazeRun["members"].Count()))mazePage="members";
  if(Tile(new Rect(273,605,210,55),"遗物 · "+MazeRun["relics"].Count())){mazePage="relics";mazeScroll=Vector2.zero;}
  string[] seriesKeys={"critical","guard","acceleration","strength"};
  for(int i=0;i<seriesKeys.Length;i++){
   string key=seriesKeys[i];
   if(Tile(new Rect(503+i*163,605,153,55),(string)maze["series_names"]?[key]+" · "+MazeRun["series"]?[key]))OpenMazeSeries(key);
  }
  var guide=MazeRun["guide"];
  if(guide!=null&&guide.Type!=JTokenType.Null){
   Sheet(new Rect(45,658,1195,56),new Color(.12f,.14f,.28f,.93f));
   Type(new Rect(58,660,880,52),"引导 "+guide["step"]+"/"+guide["total"]+" · "+guide["title"]+"\n"+guide["body"],15,mazeLight,TextAnchor.UpperLeft);
   if(Tile(new Rect(950,663,130,46),"下一步",true))MazeRequest("guide_next");
   if(Tile(new Rect(1092,663,140,46),"跳过引导"))MazeRequest("guide_skip");
  }
  if(Tile(new Rect(45,719,230,55),"撤退"))MazeConfirm("撤退放弃本局奖励，并返还本次实际消耗的护照；无奖励练习不返还护照。已经提交的学习记录保留。","retreat");
  if(Tile(new Rect(925,719,230,55),"归还",true))MazeConfirm(MazeReturnPreview(),"return");
  if(Tile(new Rect(435,719,330,55),"构筑加成与下一阈值"))ShowMazeBuild();
 }
 void DrawMazeEncounter(){
  string kind=(string)MazeRun["event_battle"]??(string)MazeNode["kind"];
  MazePanel(MazeKind(kind)+" · 挑战",kind=="boss"?"最终首领\n最多三队依次出战，同一角色只能加入一队。\n第一队获胜即可结束；第二、第三队可以留空。":kind=="hell"?"HELL 挑战\n敌方生命高于强敌，但仍按四卡行动推进。\n胜利后：金币、3个宝箱、遗物三选一与招募。\n失败不会扣除护照，可重新编队或归还。":kind=="extreme"?"强敌挑战\n胜利后获得金币、两个宝箱、遗物选择和角色招募。":"遗迹守卫\n胜利后获得金币、一个宝箱和角色招募。");
  if(kind=="boss"){
   int formed=MazeRun["teams"].Count(t=>t.Values<string>().Count()>0);
   Type(new Rect(200,462,800,64),"已编成 "+formed+" 队 · 出战顺序 1 → "+Mathf.Max(1,formed)+"\n未编成的队伍不参战，也不占用角色；同一角色只能出现在一队。",20,sky);
  }
  if(Tile(new Rect(210,540,255,60),"跳过",false,kind!="boss"))MazeConfirm("跳过本次战斗，不获得战斗积分、金币和宝箱。","pass");
  if(Tile(new Rect(735,540,255,60),"挑战",true))MazeRequest("formation");
 }
 void EnsureMazeTeams(){
  string run=(string)MazeRun["id"],node=(string)MazeRun["node"];
  if(mazeDraftRun==run&&mazeDraftNode==node)return;
  mazeDraftRun=run;mazeDraftNode=node;mazeStartRequest=null;mazeTeam=(int)MazeRun["team_index"];
  mazeTeams=MazeRun["teams"].Select(t=>t.Values<string>().ToList()).ToArray();
  if((string)MazeNode["kind"]!="boss"){mazeTeams[1].Clear();mazeTeams[2].Clear();}
  mazeRole=0;
 }
 void DrawMazeFormation(){
  EnsureMazeTeams();bool boss=(string)MazeNode["kind"]=="boss";int first=(int)MazeRun["team_index"];
  mazeTeam=Mathf.Max(first,mazeTeam);
  Sheet(new Rect(32,103,1136,568),paper);
  Type(new Rect(50,113,1100,43),"出战编队 · "+MazeKind((string)MazeNode["kind"]),28,navy);
  for(int i=0;i<(boss?3:1);i++)if(Tile(new Rect(55+i*240,164,220,46),(i+1)+" 队 · "+mazeTeams[i].Count+" / 5"+(boss&&i<first?" · 已出战":""),mazeTeam==i,i>=first))mazeTeam=i;
  Type(new Rect(790,166,345,42),"后排 ← 阵位 → 前排",20,sky);
  var members=new HashSet<string>(MazeRun["members"].Values<string>());
  var roster=MazeRoster.Where(m=>members.Contains((string)m["character_id"])).ToArray();
  for(int i=0;i<roster.Length;i++){
   var m=roster[i];string id=(string)m["character_id"];int assigned=Array.FindIndex(mazeTeams,t=>t.Contains(id));
   var r=new Rect(65+i%7*151,233+i/7*155,134,134);bool picked=assigned==mazeTeam,can=assigned<0&&mazeTeams[mazeTeam].Count<5||picked;
   FormationPortrait(r,m,picked,can);
   if(assigned>=0)Type(new Rect(r.x,r.yMax+4,r.width,27),(assigned+1)+" 队",18,sky);
   if(can&&HubHit(r,"选择出战成员")){if(picked)mazeTeams[mazeTeam].Remove(id);else mazeTeams[mazeTeam].Add(id);mazeStartRequest=null;SaveMazeFormation();}
  }
  Type(new Rect(58,412,850,37),"当前 "+mazeTeams[mazeTeam].Count+" / 5 · "+MazeTeamAdvice(mazeTeams[mazeTeam]),18,sky);
  if(Tile(new Rect(920,407,210,42),"推荐编队",false,mazeTeam>=first))RecommendMazeTeam();
  for(int col=0;col<5;col++){
   int slot=4-col;var r=new Rect(86+col*156,461,125,125);
   if(slot>=mazeTeams[mazeTeam].Count){Sheet(r,new Color(.89f,.89f,.92f));continue;}
   var m=MazeMember(mazeTeams[mazeTeam][slot]);if(m!=null)FormationPortrait(r,m,false,true);
   if(HubHit(r,"撤下")){mazeTeams[mazeTeam].RemoveAt(slot);mazeStartRequest=null;SaveMazeFormation();continue;}
   if(Tile(new Rect(r.x,r.yMax+8,59,37),"←",false,slot<mazeTeams[mazeTeam].Count-1)){var id=mazeTeams[mazeTeam][slot];mazeTeams[mazeTeam][slot]=mazeTeams[mazeTeam][slot+1];mazeTeams[mazeTeam][slot+1]=id;mazeStartRequest=null;SaveMazeFormation();}
   if(Tile(new Rect(r.x+65,r.yMax+8,59,37),"→",false,slot>0)){var id=mazeTeams[mazeTeam][slot];mazeTeams[mazeTeam][slot]=mazeTeams[mazeTeam][slot-1];mazeTeams[mazeTeam][slot-1]=id;mazeStartRequest=null;SaveMazeFormation();}
  }
  int teamHp=mazeTeams[mazeTeam].Sum(id=>(int?)MazeMember(id)?["stats"]?["max_hp"]??0),teamAtk=mazeTeams[mazeTeam].Sum(id=>(int?)MazeMember(id)?["stats"]?["attack"]??0);
  // 037: the base row is the draft the player is editing; the entry row is what
  // the server will actually hand to the battle worker (equipment added first,
  // then this run's HP/attack multipliers, defense unmultiplied).
  string entryLine="";var entryTeams=MazeRun["team_entry"]?["teams"];
  if(entryTeams!=null&&entryTeams.Count()>mazeTeam){
   var t=entryTeams[mazeTeam];
   entryLine="\n入场 "+t["entry"]["max_hp"]+" / "+t["entry"]["attack"]+" / "+t["entry"]["defense"];
  }
  Type(new Rect(910,446,235,150),"基础合计\n生命 "+teamHp+" · 攻击 "+teamAtk+"\n"+entryLine+"\n入场=生命/攻击/防御",17,navy);
  if(Tile(new Rect(910,600,220,42),"本局加成"))ShowMazeBuild();
  if(Tile(new Rect(300,717,200,58),"队伍方案")){mazePage="presets";mazeScroll=Vector2.zero;}
  if(Tile(new Rect(38,717,230,58),"牌组与行动额度"))OpenStudyScope(false,true);
  if(Tile(new Rect(906,717,260,58),"开始挑战",true,mazeTeams[first].Count>0))StartCoroutine(StartMazeBattle());
 }
 JArray MazeTeamsJArray(){
  var teams=new JArray();foreach(var t in mazeTeams)teams.Add(new JArray(t));
  return teams;
 }
 void ApplyMazePreset(JArray teams){
  // 040: a draft loads only against the roster this run actually recruited;
  // already-deployed teams and the non-boss single-team rule stay authoritative.
  var members=new HashSet<string>(MazeRun["members"].Values<string>());
  var applied=new List<string>[]{new List<string>(),new List<string>(),new List<string>()};
  var missing=new List<string>();
  int first=(int)MazeRun["team_index"];
  for(int i=0;i<first&&i<3;i++)applied[i]=new List<string>(mazeTeams[i]);
  bool boss=MazeNode!=null&&(string)MazeNode["kind"]=="boss";
  int limit=boss?3:1;
  for(int i=first;i<limit&&i<teams.Count;i++)foreach(var id in teams[i].Values<string>()){
   if(members.Contains(id))applied[i].Add(id);else missing.Add(MazeName(id));
  }
  mazeTeams=applied;mazeStartRequest=null;SaveMazeFormation();
  mazeInfo=(missing.Count>0?"方案包含未招募角色："+string.Join("、",missing)+"，已跳过。":"已按方案载入编队。")+(boss?"":"\n普通战只使用第 1 队。");
 }
 void DrawMazePresets(){
  Type(new Rect(100,108,1000,48),"队伍方案 · 跨局复用",31,Color.white);
  bool formation=MazeRun!=null&&(string)MazeRun["phase"]=="formation";
  Type(new Rect(100,168,1000,40),formation?"方案保存当前出战编队（三队）；载入时只填入本局已招募的角色。":"当前没有处于编队阶段的远征，仅可查看与清空方案。",19,mazeLight);
  var presets=maze["team_presets"] as JObject;
  for(int i=0;i<8;i++){
   string slot=(i+1).ToString();
   JArray teams=presets!=null?presets[slot] as JArray:null;
   var r=new Rect(90+i%2*545,232+i/2*104,525,92);Sheet(r,paper);
   string preview=teams==null?"方案 "+slot+" · 空槽位":"方案 "+slot+" · "+string.Join(" · ",teams.Select((t,k)=>((k+1)+" 队 "+((JArray)t).Count+" 人")));
   if(teams!=null)preview+="\n"+string.Join("、",teams.SelectMany(t=>t.Values<string>()).Select(id=>MazeName(id)));
   Type(new Rect(r.x+16,r.y+10,292,72),preview,16,navy,TextAnchor.UpperLeft);
   if(formation&&Tile(new Rect(r.x+318,r.y+12,192,32),"保存当前编队"))MazeRequest("preset_save",null,new JObject{["name"]=slot,["teams"]=MazeTeamsJArray()});
   if(formation&&Tile(new Rect(r.x+318,r.y+50,92,32),"载入",true,teams!=null))ApplyMazePreset(teams);
   if(Tile(new Rect(r.x+414,r.y+50,92,32),"清空",true,teams!=null))MazeRequest("preset_delete",null,new JObject{["name"]=slot});
  }
  if(MazeRun!=null&&Tile(new Rect(38,717,230,58),"返回编队"))mazePage="";
 }
 void SaveMazeFormation(){
  var teams=new JArray();foreach(var t in mazeTeams)teams.Add(new JArray(t));
  MazeRequest("save_formation",null,new JObject{["teams"]=teams});
 }
 IEnumerator StartMazeBattle(){
  busy=true;notice="";if(mazeStartRequest==null)mazeStartRequest=Guid.NewGuid().ToString("N");
  var teams=new JArray();foreach(var t in mazeTeams)teams.Add(new JArray(t));
  var body=new JObject{["op"]="start",["labyrinth"]=(string)MazeRun["id"],["labyrinth_revision"]=(int)maze["revision"],["teams"]=teams,["request"]=mazeStartRequest,["battle"]=session?.id};
  yield return Fetch("studyAdventure",body,j=>{session=j["session"].ToObject<Session>();});
  if(notice.Contains("没有可用词卡")){
   notice="";busy=false;OpenStudyScope(false,true);yield break;
  }
  if(notice==""){localUb.Clear();ClearFace();studyFeedback="";dragging=picked=null;selected=session.selected;camp=desk=false;labyrinthOpen=false;battleMenu=confirmLeaveBattle=relicPanel=false;yield return AdvanceBattle();}
  busy=false;
 }
 IEnumerator ResumeMazeBattle(){
  busy=true;notice="";yield return Call(new Cmd{op="status"});
  if(notice==""&&session?.labyrinth==(string)MazeRun["id"]&&!session.closed){labyrinthOpen=false;camp=desk=false;yield return ResumeStudySession();}
  else if(notice=="")notice="战斗已结束，请刷新远征进度";
  busy=false;
 }
 void DrawMazeRelicCard(Rect r,string key,bool buttonEnabled,string action){
  var relic=maze["relic_catalog"][key];Sheet(r,paper);
  Fill(new Rect(r.x+7,r.y+7,r.width-14,48),mazeViolet);
  Type(new Rect(r.x+10,r.y+8,r.width-20,45),(string)relic["name"],24,Color.white);
  DawnItem(new Rect(r.center.x-60,r.y+57,120,110),key);
  Type(new Rect(r.x+12,r.y+153,r.width-24,34),new string('★',(int)relic["stars"]),24,gold);
  Type(new Rect(r.x+21,r.y+197,r.width-42,105),(string)relic["description"],20,navy);
  string series=(string)maze["series_names"][(string)relic["series"]];
  int points=(int?)MazeRun?["series"]?[(string)relic["series"]]??0;
  int after=points+(int)relic["points"],next=new[]{4,9,15}.FirstOrDefault(n=>n>points);
  string forecast=next==0?"所有阈值已达成":after>=next?"激活 "+next+" 点效果":"距 "+next+" 点还差 "+(next-after);
  if(Tile(new Rect(r.x+15,r.y+313,r.width-30,34),series+" "+points+" → "+after))OpenMazeSeries((string)relic["series"]);
  Type(new Rect(r.x+15,r.y+349,r.width-30,30),forecast,17,sky);
  if(buttonEnabled&&Tile(new Rect(r.x+30,r.yMax-70,r.width-60,52),"选择",true))MazeRequest(action,key);
 }
void DrawMazeRelicChoice(){
  Type(new Rect(100,108,1000,48),"选择一个遗物",30,Color.white);
  var choices=MazeRun["choices"].Values<string>().ToArray();
  for(int i=0;i<choices.Length;i++)DrawMazeRelicCard(new Rect(95+i*350,175,310,460),choices[i],true,"relic");
  string bias=(string)MazeRun["relic_bias"];
  Type(new Rect(120,646,960,42),string.IsNullOrEmpty(bias)?"候选按路线种子生成；选择后立即加入本局构筑。":"本局保底：尚未开启的「"+maze["series_names"][bias]+"」系列至少提供一个候选；保底只扩大选择，不代替你决定。",18,mazeLight);
  if(Tile(new Rect(430,700,340,60),"比较构筑收益与理由"))ShowMazeRelicAdvice();
}
 void DrawMazeRecruit(){
  Type(new Rect(100,105,1000,55),"连接印记 · 选择一名伙伴",30,Color.white);
  var choices=MazeRun["choices"].Values<string>().ToArray();
  int recruitPer=0;
  foreach(var rk in MazeRun["relics"].Values<string>()){
   var rc=maze["relic_catalog"]?[rk];
   if(rc!=null&&rc["recruit_attack"]!=null&&rc["recruit_attack"].Type!=JTokenType.Null)
    recruitPer=Math.Max(recruitPer,rc["recruit_attack"].Type==JTokenType.Boolean?4:(int)rc["recruit_attack"]);
  }
  if(recruitPer>0){
   int now=MazeRun["members"].Count(),after=now+1;
   Type(new Rect(100,160,1000,30),"招募增益：全体攻击随加入人数提高，当前 +"+(now*recruitPer)+"% → 加入后 +"+(after*recruitPer)+"%（上限 100%）",18,sky);
  }
  for(int i=0;i<choices.Length;i++){
   var r=new Rect(95+i*350,190,310,415);Sheet(r,paper);
   FaceBox(new Rect(r.x+70,r.y+18,170,170),IdentityIndex(choices[i]));
   Type(new Rect(r.x+15,r.y+194,280,42),MazeName(choices[i]),28,navy);
   var profile=maze["character_profiles"]?[choices[i]];
   Type(new Rect(r.x+15,r.y+236,280,34),(string)profile?["role"]??"旅团成员",21,sky);
   if(Tile(new Rect(r.x+35,r.y+277,240,42),"定位与技能循环")){
    var member=MazeMember(choices[i]);
    bool present=MazeRun["members"].Values<string>().Any(id=>(string)maze["character_profiles"]?[id]?["role"]==(string)profile?["role"]);
    mazeInfo=MazeName(choices[i])+" · "+profile?["role"]+"\n"+(present?"扩充已有定位，方便多队编组":"补充当前名册缺少的定位")+"\n基础生命 "+member?["stats"]?["max_hp"]+" / 攻击 "+member?["stats"]?["attack"]+"\n"+profile?["effect"]+"\n循环："+profile?["cycle"]+"\n"+profile?["detail"];
   }
   if(Tile(new Rect(r.x+35,r.y+330,240,57),"加入",true))MazeRequest("recruit",choices[i]);
  }
 }
 void DrawMazeEvent(){
  bool sign=MazePhase=="sign";
  bool arena=!sign&&(string)MazeRun["event_variant"]=="arena";
  bool tablet=!sign&&(string)MazeRun["event_variant"]=="tablet";
  if(tablet){
   Type(new Rect(100,104,1000,52),"神秘石板 · 三个选项都先公开概率",32,Color.white);
   Type(new Rect(140,158,940,40),"免费选项只有收益差别；付费选项确认后才会扣金币，结果随即揭晓。",21,mazeLight);
   var opts=(JArray)MazeRun["event_options"];
   for(int i=0;i<opts.Count;i++){
    var o=opts[i];var r=new Rect(75+i*310,210,290,352);Sheet(r,paper);
    Type(new Rect(r.x+14,r.y+12,262,56),(string)o["label"],23,navy);
    Type(new Rect(r.x+14,r.y+74,262,76),(string)o["odds"],20,sky);
    Type(new Rect(r.x+14,r.y+158,262,86),(string)o["note"],18,navy);
    int cost=(int)o["cost"];bool afford=cost==0||(int)MazeRun["money"]>=cost;
    if(Tile(new Rect(r.x+20,r.y+268,250,54),cost==0?"免费尝试":"金币 "+cost,true,afford)){
     if(cost==0)MazeRequest("event",i.ToString());
     else MazeConfirm("消耗 "+cost+" 金币？\n金币 "+MazeRun["money"]+" → "+((int)MazeRun["money"]-cost)+"\n结果在扣除后揭晓："+(string)o["odds"],"event",i.ToString());
    }
   }
   Type(new Rect(150,600,900,64),"石板每次只结算一次；概率文字与实际抽取使用同一随机源，重开不会重抽。\n旧远征没有石板，保留其原有事件类型。",19,mazeLight);
   return;
  }
  if(!sign&&!arena&&(string)MazeRun["event_rule"]=="role-recruit-v2"){
   Type(new Rect(100,122,1000,60),"公会协会 · 你需要什么样的伙伴？",32,Color.white);
   string[] labels={"前卫守护","治疗与护盾支援"};
   for(int i=0;i<2;i++){
    var candidates=MazeRun["event_candidates"][i.ToString()].Values<string>().ToArray();var r=new Rect(220+i*410,250,350,330);Sheet(r,paper);
    Type(new Rect(r.x+20,r.y+20,310,58),labels[i],29,navy);
    Type(new Rect(r.x+20,r.y+92,310,120),"实际加入 "+candidates.Length+" 人\n金币 +"+(200+(2-candidates.Length)*100)+"\n不足名额每人补偿100",22,navy);
    if(Tile(new Rect(r.x+25,r.y+245,300,57),"选择这类伙伴",true))MazeRequest("event",i.ToString());
   }
   Type(new Rect(140,620,920,55),"定位来自项目实际技能；候选已保存，返回或重开不会重抽。",20,mazeLight);return;
  }
  Type(new Rect(100,122,1000,60),sign?"连接印记":arena?"竞技场 · 选择挑战":"公会协会 · 旅途中的相遇",32,Color.white);
  Type(new Rect(160,224,880,83),sign?"扩充名册，还是保留金币购买遗物？选择一项补给。":arena?"普通挑战报酬 300；高难挑战报酬 450。":"选择伙伴援助或商旅资金，规划接下来的路线。",25,mazeLight);
  for(int i=0;i<(sign?3:2);i++)if(Tile(new Rect(sign?90+i*350:240+i*400,400,sign?320:330,115),sign?(i==0?"招募三名伙伴":i==1?"招募一人 + 500 金币":"获得 900 金币"):arena?(i==0?"普通挑战 · 300":"高难挑战 · 450"):i==0?"招募两人 + 200 金币":"获得 800 金币",true))MazeRequest(sign?"sign":"event",i.ToString());
  int remaining=MazeRoster.Length-MazeRun["members"].Count();
  Type(new Rect(150,580,900,80),arena?"事件约定报酬与战斗奖励分开；跳过战斗仍可领取事件报酬。":"尚可加入 "+remaining+" 人；每个不足的招募位补偿 100 金币。\n招募优先选项实际："+Mathf.Min(remaining,sign?3:2)+" 人 + "+((sign?0:200)+Mathf.Max(0,(sign?3:2)-remaining)*100)+" 金币。",19,mazeLight);
 }
 void DrawMazeShop(){
  Type(new Rect(65,99,750,46),"遗迹商店 · 购买后立即加入本局遗物",27,Color.white,TextAnchor.MiddleLeft);
  var stock=MazeRun["stock"].OrderBy(e=>(bool)e["sold"]).ToArray();
  bool fullRoster=MazeRun["members"].Count()>=MazeRoster.Length;
  for(int i=0;i<stock.Length;i++){
   var e=stock[i];bool sign=(string)e["kind"]=="sign";var relic=sign?null:maze["relic_catalog"][(string)e["relic"]];bool sold=(bool)e["sold"];var r=new Rect(70+i%3*360,163+i/3*232,340,212);
   string name=sign?"角色连接印记":(string)relic["name"],description=sign?"随机招募一名尚未加入的伙伴":(string)relic["description"];
   if(sign&&fullRoster)description="名册已齐全：不会新增伙伴\n购买后仅获得100金币替代补给";
   if(!sign)description+="\n"+maze["series_names"][(string)relic["series"]]+" +"+relic["points"]+" · 已持有 "+MazeRun["relics"].Values<string>().Count(k=>k==(string)e["relic"]);
   Sheet(r,paper);Type(new Rect(r.x+12,r.y+8,316,42),name,24,navy);
   Type(new Rect(r.x+18,r.y+57,304,82),description,18,navy);
   if(Tile(new Rect(r.x+25,r.y+145,290,48),sold?"SOLD OUT":"金币 "+e["price"],!sold,!sold&&(int)MazeRun["money"]>=(int)e["price"]))MazeConfirm("购买「"+name+"」？\n"+(sign&&fullRoster?"名册已满，仅返还100金币；不会招募新角色。\n":"")+"公会折扣 "+MazeRun["discount_detail"]?["guild"]+"% + 强化折扣 "+MazeRun["discount_detail"]?["alpha"]+"%\n金币 "+MazeRun["money"]+" → "+((int)MazeRun["money"]-(int)e["price"]+(sign&&fullRoster?100:0)),"buy",(string)e["id"]);
  }
  int unsold=stock.Count(e=>!(bool)e["sold"]),affordable=stock.Count(e=>!(bool)e["sold"]&&(int)e["price"]<=(int)MazeRun["money"]);
  if(unsold==0)Type(new Rect(70,600,1060,40),"货架已全部售完 · 可以刷新（300金币）重新进货，或离开商店继续前进。",19,gold);
  Type(new Rect(70,645,1060,44),"本店已刷新 "+MazeRun["refreshes"]+" 次 · 未售商品 "+unsold+" 件 · 当前买得起 "+affordable+" 件",19,mazeLight);
  if(Tile(new Rect(65,715,300,58),"刷新货架 · 300",false,(int)MazeRun["money"]>=300))MazeConfirm("刷新将替换全部货架，未购买的 "+unsold+" 件商品也会消失。\n金币 "+MazeRun["money"]+" → "+((int)MazeRun["money"]-300)+"\n新货架可能包含相同商品，确定刷新？","refresh");
  if(Tile(new Rect(835,715,300,58),"离开商店",true))MazeConfirm("尚有 "+affordable+" 件商品买得起，剩余金币 "+MazeRun["money"]+"。\n离开后不能返回这家商店，继续前进？","exit_shop");
 }
 void DrawMazeReceipt(){
  var receipt=MazeRun["receipt"];var lines=receipt["lines"].Values<string>().ToArray();
  var joined=MazeRun["joined"]?.Values<string>().ToArray();
  bool faces=joined!=null&&joined.Length>0;
  Sheet(new Rect(150,150,900,490),paper);Fill(new Rect(157,157,886,58),mazeViolet);
  Type(new Rect(165,160,870,50),(string)receipt["title"],29,Color.white);
  // The receipt can carry a dozen lines (guild relics, discount, seed). Scale the
  // body down instead of letting it run under the portrait row.
  int body=lines.Length>=8?18:lines.Length>=6?20:23;
  Type(new Rect(185,228,830,faces?196:300),string.Join("\n",lines),body,navy,TextAnchor.UpperCenter);
  if(faces)for(int i=0;i<joined.Length;i++)FaceBox(new Rect(600-joined.Length*50+i*100,436,92,92),IdentityIndex(joined[i]));
  if(Tile(new Rect(440,545,320,62),"下一步",true))MazeRequest("next");
 }
 void DrawMazeJoin(){
  int index=(int)MazeRun["join_cursor"];string id=(string)MazeRun["joined"][index];int hero=IdentityIndex(id);
  if(hero<cultureCards.Length&&cultureCards[hero])UiTexture(new Rect(0,0,1200,800),cultureCards[hero],ScaleMode.ScaleAndCrop);
  else if(heroes[hero])UiTexture(new Rect(0,0,1200,800),heroes[hero],ScaleMode.ScaleToFit);
  DawnSoftPanel(new Rect(36,30,300,52),new Color(.07f,.12f,.28f,.82f),20);
  Type(new Rect(45,32,282,48),"伙伴加入 · "+(index+1)+" / "+MazeRun["joined"].Count(),24,Color.white);
  DawnSoftPanel(new Rect(30,563,600,128),new Color(1,1,1,.88f),16);
  Type(new Rect(55,574,550,55),MazeName(id),36,navy,TextAnchor.MiddleLeft);
  Type(new Rect(55,632,550,40),"加入了本次远征！",24,sky,TextAnchor.MiddleLeft);
  if(Tile(new Rect(860,717,300,58),index+1<MazeRun["joined"].Count()?"下一位":"确认",true))MazeRequest("next");
  if(index+1<MazeRun["joined"].Count()&&Tile(new Rect(40,717,300,58),"查看加入汇总"))MazeRequest("next",null,new JObject{["skip_join"]=true});
 }
 void DrawMazeMembers(){
  Type(new Rect(100,102,1000,43),"本局加入的伙伴 · 点击查看定位与技能",27,Color.white);
  if(Tile(new Rect(70,158,330,45),MazeRoleFilters[mazeMemberFilter]))mazeMemberFilter=(mazeMemberFilter+1)%4;
  string[] sorts={"加入顺序","攻击优先","生命优先"};
  if(Tile(new Rect(430,158,330,45),sorts[mazeMemberSort]))mazeMemberSort=(mazeMemberSort+1)%3;
  var candidates=MazeRun?["members"]?.Values<string>().Where(id=>MazeRoleMatches(id,mazeMemberFilter))??Enumerable.Empty<string>();
  if(mazeMemberSort>0)candidates=candidates.OrderByDescending(id=>(int?)MazeMember(id)?["stats"]?[mazeMemberSort==1?"attack":"max_hp"]??0);
  var ids=candidates.ToArray();
  for(int i=0;i<ids.Length;i++){
   var r=new Rect(80+i%7*152,240+i/7*180,135,135);var m=MazeMember(ids[i]);if(m!=null)FormationPortrait(r,m,false,true);
   Type(new Rect(r.x,r.yMax+7,r.width,34),(string)maze["character_profiles"]?[ids[i]]?["role"]??"伙伴",17,mazeLight);
   if(HubHit(r,"查看伙伴详情"))ShowMazeMember(ids[i]);
  }
  if(ids.Length==0)Type(new Rect(200,300,800,150),"没有符合此定位的伙伴，切换筛选或前往招募节点。",24,Color.white);
  Type(new Rect(90,585,1020,65),MazeTeamAdvice(MazeRun?["members"]?.Values<string>()??Enumerable.Empty<string>()),22,mazeLight);
 }
 void DrawMazeCollection(){
  Type(new Rect(100,108,1000,50),"探险结束 · 本局收集",32,Color.white);
  var members=MazeRun["members"].Values<string>().ToArray();
  Type(new Rect(70,178,1060,42),"角色 "+members.Length,24,mazeLight,TextAnchor.MiddleLeft);
  for(int i=0;i<members.Length;i++)FaceBox(new Rect(75+i*145,240,120,120),IdentityIndex(members[i]));
  Type(new Rect(70,395,1060,42),"遗物 "+MazeRun["relics"].Count(),24,mazeLight,TextAnchor.MiddleLeft);
  string names=string.Join("  ·  ",MazeRun["relics"].Values<string>().Select(k=>(string)maze["relic_catalog"][k]["name"]));
  Type(new Rect(75,450,1050,122),names,22,Color.white);
  if(Tile(new Rect(870,714,280,60),"查看评分",true))MazeRequest("next");
 }
void DrawMazeScore(){
  Sheet(new Rect(170,108,860,556),paper);Type(new Rect(190,125,820,58),"探险结果",33,navy);
  var score=MazeRun["score"];Type(new Rect(210,186,780,76),score["total"]+"  pt",50,gold);
  string[] keys={"traversal","recruits","relics","normal","extreme","hell","boss"},labels={"路线踏破","角色招募","遗物收集","NORMAL","EXTREME","HELL","BOSS"};
  for(int i=0;i<keys.Length;i++){
   float y=266+i*37;Type(new Rect(247,y,430,34),labels[i],21,navy,TextAnchor.MiddleLeft);
   Type(new Rect(690,y,240,34),score["parts"][keys[i]]?.ToString()??"0",22,sky,TextAnchor.MiddleRight);
  }
  Type(new Rect(215,532,780,42),(bool?)MazeRun["practice"]==true?"练习成绩仅供参考 · 不计入累计奖励":"难度倍率 ×"+score["multiplier"]+"   ·   强化碎片 +"+MazeRun["rewards"]["shards"],22,navy);
  Type(new Rect(205,574,795,70),"计分说明：踏破每列 200 · 每名成员 100 · 每件遗物 200 · NORMAL 100 · EXTREME 1000 · HELL 2000 · BOSS 1500，合计后乘难度倍率。\n宝箱按结算页数量开启；练习局不计分、不发材料。",17,sky,TextAnchor.UpperLeft);
  if(Tile(new Rect(440,706,320,57),"开启宝箱",true))MazeRequest("next");
}
 void DrawMazeChests(){
  bool summary=MazePhase=="summary";
  Type(new Rect(100,108,1000,60),summary?"获得物品":"宝箱开启 · "+MazeRun["chests"],34,Color.white);
  var loot=MazeRun["loot"].GroupBy(x=>(string)x["name"]).Select(g=>(JToken)new JObject{["name"]=g.Key,["amount"]=g.Sum(x=>(int)x["amount"])}).ToArray();
  for(int i=0;i<loot.Length;i++){
   var r=new Rect(75+i%6*177,220+i/6*168,160,150);Sheet(r,paper);
   Type(new Rect(r.x+8,r.y+10,144,55),"◆",41,gold);
   Type(new Rect(r.x+8,r.y+72,144,60),loot[i]["name"]+"\n× "+loot[i]["amount"],18,navy);
  }
  if(loot.Length==0)Type(new Rect(250,280,700,120),(bool?)MazeRun["practice"]==true?"无奖励练习结束 · 未消耗护照":"本次没有获得宝箱",29,Color.white);
  Type(new Rect(130,600,940,50),(bool?)MazeRun["practice"]==true?"可继续尝试不同路线与构筑；学习规则保持不变":"远征金币 +"+MazeRun["rewards"]["coins"]+" · 材料已存入装备与技能成长仓库",22,mazeLight);
  if(Tile(new Rect(440,714,320,60),summary?"返回首页":"确认",true))MazeRequest("next",null,new JObject{["return_home"]=summary});
 }
 void DrawMazeAlpha(){
  Type(new Rect(100,105,1000,52),"阿尔法强化 · 远征永久成长（三路线，一次性解锁）",30,Color.white);
  var nodes=maze["alpha_catalog"].ToArray();var owned=new HashSet<string>(maze["alpha"].Values<string>());
  var routes=new (string id,string title)[]{
   ("生存","生存路线 · 生命 / 护盾 / 治疗"),
   ("经济","经济路线 · 攻击 / 商店 / 金币"),
   ("招募","招募路线 · 出发招募与候选")};
  for(int c=0;c<routes.Length;c++){
   float x=60+c*370;Type(new Rect(x,168,360,40),routes[c].title,24,gold);
   var group=nodes.Where(n=>(string)n["route"]==routes[c].id).ToArray();
   for(int i=0;i<group.Length;i++){
    var n=group[i];var r=new Rect(x,220+i*140,350,130);bool unlocked=owned.Contains((string)n["id"]);
    bool ready=n["requires"].Type==JTokenType.Null||owned.Contains((string)n["requires"]);
    Sheet(r,paper);Type(new Rect(r.x+12,r.y+6,r.width-24,32),(string)n["name"],21,unlocked?mint:navy);
    Type(new Rect(r.x+18,r.y+38,r.width-36,48),(string)n["description"]+(n["requires"].Type==JTokenType.Null?"":"\n前置："+nodes.First(x=>(string)x["id"]==(string)n["requires"])["name"]),16,sky);
    if(Tile(new Rect(r.x+20,r.y+88,310,36),unlocked?"已解锁":!ready?"前置未解锁":"碎片 "+n["cost"],!unlocked,ready&&!unlocked&&(int)maze["shards"]>=(int)n["cost"]&&MazeRun==null))MazeConfirm("花费 "+n["cost"]+" 强化碎片解锁「"+n["name"]+"」？","alpha",(string)n["id"]);
   }
  }
 }
 void DrawMazeRelicBook(){
  Type(new Rect(100,105,1000,50),MazeRun!=null?"本局遗物":"遗物图鉴",30,Color.white);
  var owned=MazeRun!=null?MazeRun["relics"].Values<string>().ToArray():maze["collection"].Values<string>().ToArray();
  string[] filters={"全部系列","critical","guard","acceleration","strength","weakness"};
  if(Tile(new Rect(45,684,325,42),mazeRelicFilter==0?"全部系列":(string)maze["series_names"][filters[mazeRelicFilter]]))mazeRelicFilter=(mazeRelicFilter+1)%filters.Length;
  if(Tile(new Rect(390,684,325,42),mazeOwnedOnly?"仅显示已获得":"显示全部遗物"))mazeOwnedOnly=!mazeOwnedOnly;
  var keys=((JObject)maze["relic_catalog"]).Properties().Where(p=>(!mazeOwnedOnly||owned.Contains(p.Name))&&(mazeRelicFilter==0||(string)p.Value["series"]==filters[mazeRelicFilter])).Select(p=>p.Name).ToArray();
  if(!keys.Contains(mazeRelicSelection))mazeRelicSelection=keys.FirstOrDefault();
  Sheet(new Rect(28,167,1144,505),paper);
  Fill(new Rect(740,180,2,477),new Color(.77f,.79f,.85f));
  inRecordList=true;mazeScroll=GUI.BeginScrollView(new Rect(43,181,682,469),mazeScroll,new Rect(0,0,658,Mathf.Max(458,Mathf.Ceil(keys.Length/5f)*136)));
  for(int i=0;i<keys.Length;i++){
   string key=keys[i];var relic=maze["relic_catalog"][key];string series=(string)relic["series"];
   var r=new Rect(6+i%5*130,6+i/5*136,120,122);bool selected=mazeRelicSelection==key;
   Color accent=series=="guard"?mint:series=="acceleration"?sky:gold;
   DawnRelicTile(r,key,selected);
   Fill(new Rect(r.x+5,r.yMax-31,110,26),accent);
   int count=owned.Count(k=>k==key);
   Type(new Rect(r.x+6,r.yMax-30,108,25),(string)maze["series_names"][series]+" +"+relic["points"],16,navy);
   if(count==0)Type(new Rect(r.x,r.yMax+2,120,23),"未获得",15,mazeLight);
   else if(MazeRun!=null&&count>1)Type(new Rect(r.x+76,r.y+5,37,25),"×"+count,16,Color.white);
   if(HubHit(r,"查看遗物详情"))mazeRelicSelection=key;
  }
  if(keys.Length==0)Type(new Rect(12,14,630,110),"当前筛选没有遗物。\n切换系列、关闭「仅显示已获得」，或先出发并在遗物节点获取。",20,navy,TextAnchor.UpperLeft);
  GUI.EndScrollView();inRecordList=false;
  if(mazeRelicSelection!=null){
   var relic=maze["relic_catalog"][mazeRelicSelection];string series=(string)relic["series"];
   Type(new Rect(764,185,382,54),(string)relic["name"],27,navy,TextAnchor.MiddleLeft);
   SectionDivider(new Rect(764,242,382,8));
   DawnRelicTile(new Rect(764,258,108,108),mazeRelicSelection);
   Type(new Rect(884,264,257,92),(string)relic["description"],20,navy,TextAnchor.UpperLeft);
   int points=(int?)MazeRun?["series"]?[series]??0;
   if(Tile(new Rect(767,370,373,45),(string)maze["series_names"][series]+" +"+relic["points"]+"   ⓘ"))OpenMazeSeries(series);
   Type(new Rect(769,422,370,32),MazeRun!=null?"当前系列点数："+points:owned.Contains(mazeRelicSelection)?"已收集":"尚未收集",19,sky,TextAnchor.MiddleLeft);
   Type(new Rect(764,462,382,36),"迷宫遗物效果",22,sky,TextAnchor.MiddleLeft);
   Type(new Rect(764,505,382,48),(string)relic["description"],19,navy,TextAnchor.UpperLeft);
   string trig=(string)relic["trigger"],tgt=(string)relic["target"];
   if(!string.IsNullOrEmpty(trig))Type(new Rect(764,556,382,30),"触发 "+trig+"  ·  作用 "+tgt,17,new Color(.42f,.5f,.6f),TextAnchor.MiddleLeft);
   if(Tile(new Rect(765,600,376,45),"叠加规则与获取来源")){
    int count=owned.Count(k=>k==mazeRelicSelection);
    mazeInfo=(string)relic["name"]+"\n"+(MazeRun!=null?"本局持有 ":"图鉴收集 ")+count+"\n每件系列点数 +"+relic["points"]+(MazeRun!=null?"，本局合计 +"+(count*(int)relic["points"]):"")+"\n触发："+trig+" · 作用目标："+tgt+"\n\n"+relic["description"]+"\n\n同名遗物每件累加基础效果和系列点数；系列达到阈值后按该档说明替换或叠加，不会每件重复触发阈值奖励。\n\n来源："+((int)relic["price"]==0?"对应公会的出发遗物":"遗物节点、强敌奖励三选一、局内商店（随机货架）")+"\n这些是已接入学习战斗的效果；不会自动评分或跳过四卡。";
   }
  }else Type(new Rect(765,300,375,180),"没有符合条件的遗物，请切换筛选。",24,navy);
  if(MazeRun!=null&&Tile(new Rect(765,684,375,42),"查看本局最终加成"))ShowMazeBuild();
  Type(new Rect(110,740,980,40),"点击遗物查看详情；系列栏可查看 4 / 9 / 15 点效果。",19,mazeLight);
 }
 void DrawMazeInventory(){
  Sheet(new Rect(90,135,1020,510),paper);Type(new Rect(120,151,960,50),"远征材料 · 累计获得",30,navy);
  var items=((JObject)maze["inventory"]).Properties().ToArray();
  for(int i=0;i<items.Length;i++){
   string name=items[i].Name;int tab=name=="装备合成碎片"?0:1;
   string purpose=name=="远征强化晶石"?"强化技能":name=="属性原石"?"晋升 Rank":"锻造装备";
   if(Tile(new Rect(150,220+i*56,900,48),name+"    × "+items[i].Value+"    → 点击前往「"+purpose+"」",false,true))OpenEquipmentInventory(tab);
  }
  if(items.Length==0)Type(new Rect(150,225,900,110),"这里还没有远征材料。\n完成一次奖励远征并在结算页开启宝箱后，晶石 / 原石 / 碎片会存入这里；练习远征不产生材料。",20,navy,TextAnchor.UpperLeft);
  // 010: show whether the materials have actually reached the growth warehouse;
  // the durable watermark means any pending delta is re-imported on the next read.
  var sync=maze["environment"]?["sync"];
  bool synced=sync==null||(sync["synced"]?.Value<bool>()??true);
  int pendingN=sync==null?0:(int?)sync["pending"]??0;
  string syncLine="材料已接入队伍成长仓库"+(synced?" · 已同步到账":" · 尚有 "+pendingN+" 件待同步，下次进入自动补登（可安全重试）")+"\n晶石强化技能 · 原石晋升 Rank · 碎片锻造装备";
  Type(new Rect(145,412,910,70),syncLine,21,sky,TextAnchor.MiddleLeft);
  var history=maze["history"].ToArray();
  inRecordList=true;mazeHistoryScroll=GUI.BeginScrollView(new Rect(140,500,930,130),mazeHistoryScroll,new Rect(0,0,905,Mathf.Max(125,history.Length*61)));
  for(int i=0;i<history.Length;i++){
   var record=history[i];
   if(Tile(new Rect(5,i*61,890,55),"难度 "+record["difficulty"]+" · "+record["score"]+" pt · 宝箱 "+record["chests"]+((bool?)record["practice"]==true?" · 练习":"")+"  查看详情"))ShowMazeHistory(record);
  }
  if(history.Length==0)Type(new Rect(5,20,890,70),"还没有结算的远征。完成或归还后，这里会保存奖励与路线。",20,navy);
  GUI.EndScrollView();inRecordList=false;
  if(Tile(new Rect(340,660,520,60),"装备 / Rank / 技能 · 查看可用材料",true))OpenEquipmentInventory();
 }
 void DrawMazeConfirmation(){
  if(mazeConfirmAction=="event"||mazeConfirmAction=="sign"){DrawDawnEventConfirm();return;}
  if(mazeConfirmAction=="node"){DrawDawnNodeConfirm();return;}
  if(mazeConfirmAction=="buy"){DrawDawnBuy();return;}
  if(mazeConfirmAction=="return"){DrawDawnReturn();return;}
  if(mazeConfirmAction=="permanent_buy"){DrawDawnPurchase();return;}
  if(mazeConfirmAction=="depart_preview"){DrawDawnDepartureConfirm();return;}
  Fill(new Rect(0,0,1200,800),new Color(0,0,0,.68f));Sheet(new Rect(270,215,660,365),paper);
  Type(new Rect(300,235,600,50),"确认",29,navy);
  Type(new Rect(315,283,570,197),mazeModal,20,navy);
  if(Tile(new Rect(310,490,250,57),"取消"))mazeModal=null;
  bool afford=true;
  if(mazeConfirmAction=="event"&&(string)MazeRun?["event_variant"]=="tablet")afford=(int)MazeRun["money"]>=(int)MazeRun["event_options"][int.Parse(mazeConfirmChoice)]["cost"];
  if(Tile(new Rect(640,490,250,57),afford?"确认":"金币不足",true,afford)){var action=mazeConfirmAction;var choice=mazeConfirmChoice;mazeModal=null;MazeRequest(action,choice);}
 }
 void DrawMazePermanentShop(){
  Type(new Rect(80,105,1040,64),"永久商店 · 远征金币 "+maze["coins"],30,Color.white);
  var items=(maze["permanent_shop"]?.ToArray()??new JToken[0]).Where(item=>growthSourceCharacter<0||(string)item["id"]=="memory_shard").ToArray();
  for(int i=0;i<items.Length;i++){
   var item=items[i];var r=new Rect(growthSourceCharacter>=0?435:80+i*350,220,330,340);Sheet(r,paper);
   Type(new Rect(r.x+20,r.y+30,290,90),item["name"]+" ×"+item["amount"],27,navy);
   Type(new Rect(r.x+20,r.y+130,290,75),"兑换后进入装备成长仓库\n可保存并用于队伍养成",20,sky);
   if(Tile(new Rect(r.x+25,r.y+245,280,60),"金币 "+item["cost"],true,(int)maze["coins"]>=(int)item["cost"]))MazeConfirm("花费 "+item["cost"]+" 永久远征金币兑换 "+item["name"]+" ×"+item["amount"]+"？","permanent_buy",(string)item["id"]);
  }
  Type(new Rect(100,610,1000,65),"这里使用结算后的永久金币；局内商店使用本局金币，两者独立。",21,mazeLight);
 }
 void DrawMazeObjectives(){
  Type(new Rect(80,105,1040,55),"远征任务 · 每项仅领取一次",30,Color.white);
  var entries=(maze["objectives"]?.ToArray()??new JToken[0]).Where(x=>(string)x["kind"]!="score").ToArray();
  inRecordList=true;mazeScroll=GUI.BeginScrollView(new Rect(70,180,1060,490),mazeScroll,new Rect(0,0,1035,entries.Length*110));
  for(int i=0;i<entries.Length;i++){
   var e=entries[i];float y=i*110;Sheet(new Rect(0,y,1020,100),paper);
   Type(new Rect(20,y+7,710,38),e["name"]+"   "+e["progress"]+" / "+e["target"],24,navy,TextAnchor.MiddleLeft);
   Type(new Rect(20,y+48,710,36),"永久金币 +"+e["coins"]+" · 强化碎片 +"+e["shards"],20,sky,TextAnchor.MiddleLeft);
   bool claimed=(bool)e["claimed"],ready=(bool)e["ready"];
   if(Tile(new Rect(760,y+22,230,56),claimed?"已领取":ready?"领取":"进行中",ready,ready))MazeRequest("claim_objective",(string)e["id"]);
  }
  GUI.EndScrollView();inRecordList=false;
  Type(new Rect(100,710,1000,55),"无奖励练习不推进永久目标；奖励不会修改学习成绩。",20,mazeLight);
 }
 void OpenMazeSeries(string key){mazeSeries=key;mazeSeriesScroll=Vector2.zero;}
 void DrawMazeSeries(){
  if(mazeSeries=="all"){DrawDawnBuild();return;}
  Fill(new Rect(0,0,1200,800),new Color(0,0,0,.68f));
  Sheet(new Rect(245,88,710,624),paper);
  Fill(new Rect(252,95,696,54),mazeViolet);
  Type(new Rect(260,98,680,48),"系列效果详情",28,Color.white);
  int points=(int?)MazeRun?["series"]?[mazeSeries]??0;
  Type(new Rect(280,166,640,54),(string)maze["series_names"]?[mazeSeries]+"   ·   当前 "+points+" 点",29,navy);
  var rules=maze["series_rules"]?[mazeSeries] as JArray;
  if(rules==null){Type(new Rect(285,280,630,200),"该系列尚未收录完整规则",24,navy);}
  else {
   inRecordList=true;mazeSeriesScroll=GUI.BeginScrollView(new Rect(273,240,654,360),mazeSeriesScroll,new Rect(0,0,625,rules.Count*207));
   for(int i=0;i<rules.Count;i++){
    var rule=rules[i];int threshold=(int)rule["threshold"];float y=i*207;
    Fill(new Rect(4,y,613,38),points>=threshold?new Color(.81f,.91f,.84f):new Color(.88f,.89f,.94f));
    Type(new Rect(15,y,590,38),threshold+" 点以上"+(points>=threshold?" · 已达到点数":" · 还差 "+(threshold-points)+" 点"),22,navy,TextAnchor.MiddleLeft);
    Type(new Rect(15,y+43,590,106),(string)rule["description"],20,navy,TextAnchor.UpperLeft);
    Type(new Rect(15,y+152,590,46),(string)rule["implemented"],17,sky,TextAnchor.UpperLeft);
   }
   GUI.EndScrollView();inRecordList=false;
  }
  if(Tile(new Rect(450,632,300,55),"关闭"))mazeSeries=null;
 }
}
