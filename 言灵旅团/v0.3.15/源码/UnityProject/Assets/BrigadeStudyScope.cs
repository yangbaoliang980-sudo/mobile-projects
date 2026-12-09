using System;
using System.Collections;
using System.Linq;
using Newtonsoft.Json.Linq;
using UnityEngine;

public partial class Brigade {
 bool studyScopeOpen, studyScopePinned, studyScopeLoading;
 bool studyScopeBudget;
 JObject studyScope;
 string studyScopeError;
 string studyScopeOriginTab,studyScopeDestination;
 bool studyScopeOriginMaze;
 bool CanReturnToStudyScope=>desk&&studyScopeDestination!=null&&tab==studyScopeDestination;

 IEnumerator StartHomeReview(){
  yield return Perform("start","MOCK_P07_STAGE_001",0);
  if(notice.Contains("没有可用词卡"))OpenStudyScope(false);
 }

 void OpenStudyScope(bool pinned,bool budget=false){
  studyScopeOpen=true;
  studyScopePinned=pinned;
  studyScopeBudget=budget;
  StartCoroutine(ReadStudyScope());
 }

 string StudyRouteBudget(int available){
  int first=Mathf.Min(4,available);
  if(!labyrinthOpen||MazeRun==null){
   if(available<4)return available==0?"当前无可用卡，可先查看到期安排。":"当前可完成 "+first+" 张的首组短目标；打完若仍缺卡，可保存回营。";
   return "主线首组至多 4 张。全场预算按关卡和编队在出战页显示。";
  }
  if(MazePhase=="map"){
   var nodes=MazeRun["areas"][(int)MazeRun["area"]];
   var accessible=MazeRun["available"].Values<string>().ToArray();
   var free=nodes.FirstOrDefault(n=>accessible.Contains((string)n["id"])&&
    new[]{"event","shop","relic","sign"}.Contains((string)n["kind"]));
   if(free!=null)return "第 "+((int)free["col"]+1)+" 列「"+MazeKind((string)free["kind"])+"」可先前往，进节点不使用词卡。事件若转为战斗，可另选是否挑战。";
   if(nodes.Any(n=>accessible.Contains((string)n["id"])&&(string)n["kind"]!="boss"))
    return "可在下一处非首领挑战选择跳过，消耗 0 张卡并继续走路线。跳过没有战斗奖励。";
  }
  return first>0?"可打完首组 "+first+" 张；整战取决于敌阵和阵容。缺卡后可保存续战。":"首组需要至少 1 张。可查看复习安排或带着已有收益归还。";
 }

 IEnumerator ReadStudyScope(){
  studyScopeLoading=true;
  while(busy)yield return null;
  studyScope=null;
  studyScopeError=null;
  string prior=notice;
  notice="";
  var request=Op("preflight");
  if(studyScopePinned)request["battle"]=session.id;
  yield return Fetch("studyAdventure",request,j=>studyScope=j);
  if(labyrinthOpen&&!studyScopePinned)mazeAvailableNotes=(int?)studyScope?["notes"];
  studyScopeError=notice;
  notice=prior;
  studyScopeLoading=false;
 }

 void OpenStudyScopeDestination(string page){
  studyScopeOriginTab=desk?tab:null;
  studyScopeOriginMaze=labyrinthOpen;
  studyScopeOpen=false;
  if(page=="词卡"){
   labyrinthOpen=false;
   SettingsCards(0);
  }else{
   labyrinthOpen=false;
   Visit(page);
  }
  studyScopeDestination=page;
 }

 void ReturnToStudyScope(){
  studyScopeDestination=null;
  desk=studyScopeOriginTab!=null;
  labyrinthOpen=studyScopeOriginMaze;
  if(desk)SetTab(studyScopeOriginTab);
  OpenStudyScope(studyScopePinned,studyScopeBudget);
 }

 void DrawStudyScope(){
  LobbyArt();
  Fill(new Rect(0,0,1200,800),new Color(.06f,.13f,.23f,.8f));
  Sheet(new Rect(207,132,786,528),paper);
  Type(new Rect(237,152,726,58),studyScopePinned?"本局牌组与复习安排":studyScopeBudget?"行动额度与路线":"牌组与复习安排",30,navy);
  if(studyScopeLoading)Type(new Rect(245,247,710,98),"正在读取 Anki 调度范围…",22,sky);
  else if(studyScope==null)Type(new Rect(245,236,710,126),studyScopeError??"暂时无法读取牌组。",20,rose);
  else{
   string decks=(bool?)studyScope["whole"]==true?"全部牌组":string.Join("、",studyScope["decks"].Values<string>());
   if(string.IsNullOrEmpty(decks))decks="尚未选择牌组";
   string search=(string)studyScope["search"];
   string children=(bool?)studyScope["children"]==true?"包含子牌组":"仅已选牌组";
   int available=(int)studyScope["notes"];
   Type(new Rect(252,217,695,100),decks+" · "+children+"\n筛选  "+(string.IsNullOrWhiteSpace(search)?"全部到期":search),19,navy,TextAnchor.UpperLeft);
   Type(new Rect(252,324,695,70),"当前可用 "+available+" 条 · 首组最多 "+studyScope["first_group"]+" 张\n本场剩余新卡上限 "+studyScope["new_limit"],21,available==0?new Color(.64f,.22f,.18f):navy,TextAnchor.UpperLeft);
   string detail=studyScopePinned?"继续时恢复原回合、敌人血量和卡面。牌组与筛选的修改从下一场生效。":
    studyScopeBudget?StudyRouteBudget(available):"可查看复习安排，或选择其他牌组和筛选条件后重新出发。";
   if(available==0&&!string.IsNullOrEmpty((string)studyScope["empty_reason"]))detail=(string)studyScope["empty_reason"];
   Type(new Rect(252,398,695,87),detail,18,navy,TextAnchor.MiddleLeft);
  }
  if(HudButton(new Rect(244,493,222,47),"查看复习安排",!studyScopeLoading))OpenStudyScopeDestination("学习报告");
  if(HudButton(new Rect(489,493,222,47),studyScopePinned?"下一场牌组设置":"更换牌组",!studyScopeLoading))OpenStudyScopeDestination("词卡");
  if(HudButton(new Rect(734,493,222,47),"刷新可用卡",!studyScopeLoading))StartCoroutine(ReadStudyScope());
  if(studyScopePinned){
   int round=session?.frame?.turn??0;
   if(HudButton(new Rect(489,566,467,46),"返回第 "+round+" 回合",!studyScopeLoading&&HasExpedition())){
    studyScopeOpen=false;
    ResumeExpedition();
   }
   if(HudButton(new Rect(244,566,222,46),"保存并回营",!studyScopeLoading)){studyScopeOpen=false;Visit("主页");}
  }else if(HudButton(new Rect(734,566,222,46),"返回",!studyScopeLoading))studyScopeOpen=false;
  if(!studyScopeLoading&&Event.current.type==EventType.KeyDown&&BackShortcut(Event.current)){
   studyScopeOpen=false;
   if(studyScopePinned)ResumeExpedition();
   Event.current.Use();
  }
 }
}
