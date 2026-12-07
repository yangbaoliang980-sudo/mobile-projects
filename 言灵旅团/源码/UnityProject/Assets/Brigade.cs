using System;
using System.Collections;
using System.Collections.Generic;
using System.Linq;
using Newtonsoft.Json;
using Newtonsoft.Json.Linq;
using System.Net;
using System.Text;
using System.Text.RegularExpressions;
using UnityEngine;
using UnityEngine.Networking;

public partial class Brigade : MonoBehaviour {
 [Serializable] public class Unit {public string side,unit_id,definition_id,studio_identity;public int slot;public int hp,max_hp,shield;}
 [Serializable] public class Intent {
  public string label,actor_id,skill_id,action_kind;
  public int base_amount,hit_count;
  public string[] target_ids;
  [JsonIgnore] public bool IsSweep=>action_kind=="SWEEP"||skill_id?.EndsWith("_SWEEP",StringComparison.Ordinal)==true;
  [JsonIgnore] public bool IsArea=>IsSweep||target_ids?.Length>1;
 }
 [Serializable] public class EnemyHit {public string target_id;public int hp_loss,absorbed;}
 [Serializable] public class BossTurn {public int turn;public string action_kind,skill_id;public EnemyHit[] hits;}
 [Serializable] public class EnemySequence {public string label,actor_id;public string[] target_ids;public Unit[] units,units_before;}
 [Serializable] public class MazeBattleStatus {public int spirit;public bool recovery_available;}
 [Serializable] public class EnemyTrait {public string tag,note;}
 [Serializable] public class RelicFeedback {public string name,note,source;}
 [Serializable] public class RelicTrigger {public string effect,unit_id,source;public int amount;}
 [Serializable] public class RelicTriggerReceipt {public int round;public string actor;public RelicTrigger[] triggers;}
 [Serializable] public class BossPressure {public int phase,total,armour,boost,enrage_turn,phase_bonus,fracture_bonus,frost_core_damage;public string name;}
 [Serializable] public class CompanionEffect {public string target;public int amount;public bool used;}
 [Serializable] public class Frame {public DawnEnemyProfile[] enemy_profiles;public BossPressure boss_pressure;public BossTurn boss_turn;public CompanionEffect companion;public int turn,energy,revision,wave,wave_total;public string outcome;public Unit[] units;public Intent intent;public Intent[] intents;public EnemySequence[] enemy_sequence;public System.Collections.Generic.Dictionary<string,MazeBattleStatus> labyrinth_status;public EnemyTrait[] enemy_traits;public RelicFeedback[] relic_feedback;public RelicTrigger[] relic_triggers;}
 [Serializable] public class Card {public string token,summary,action,front_display,front_rich,deck;public string Face => front_display==null?summary:string.IsNullOrWhiteSpace(front_display)?"—":front_display;}
 [Serializable] public class Selection {public string request,token,target;public int swipe;public bool flipped;}
 [Serializable] public class VolleyAction {public string id,actor,kind,skill_name,skill_effect,target;public int correct,charge,required;public int? power;public int[] ratings;public bool can_ub;public int Required=>required>0?required:4;}
 [Serializable] public class SuspendedAction {public string id;public VolleyAction action;public Card[] hand;public Selection selected;}
 [Serializable] public class UbRequest {public string id,actor,state,reason;}
 [Serializable] public class FormationMember {public string character_id;public int slot;}
 [Serializable] public class FormationSnapshot {public FormationMember[] members;public System.Collections.Generic.Dictionary<string,MotionOwner> studio_motion;}
 [Serializable] public class Admission {public string stage_id;public FormationSnapshot party;}
 [Serializable] public class StudyOptions {public int? back_seconds;public bool search_whole_collection;}
 [Serializable] public class CombatContribution {public int damage,received,healing,shielding,absorbed,fractures;}
 [Serializable] public class Session {public StudyOptions cfg;public Admission admission;public string id,mode,review_rules,draw_issue,overlay_exit,ub_notice,qa_fixture,undo_review,undo_card,labyrinth,labyrinth_label,last_rating_request;public bool closed,short_finish_available,sentry_wait;public Frame frame;public StudioTimeline timeline;public RelicTriggerReceipt last_relic_trigger;public System.Collections.Generic.Dictionary<string,int[]> final_damage;public System.Collections.Generic.Dictionary<string,CombatContribution> battle_contributions;public Card[] hand;public Selection selected;public Marker pending,pending_end,pending_action,settlement;public VolleyAction action,last_action;public SuspendedAction suspended;public UbRequest[] ub_requests;public System.Collections.Generic.Dictionary<string,int> charge,studio_forms;}
 [Serializable] public class EquipmentDrop {public string item_id,name,glyph,slot,material;public int amount,owned,available,rank,cost,level,upgrade_max,min_amount,max_amount;public EquipmentStats bonuses;public EquipmentStats5 bonuses5;}
 [Serializable] public class Marker {public EquipmentDrop[] drops;public string command_id,request,decision;public int? credited,player_exp;}
 [Serializable] public class ClearTeam {public string[] members;public int[] stars,slots;public int? turn,reviews,rating_ceiling;public string date,mode;}
 [Serializable] public class Stage {public EquipmentDrop[] possible_drops;public string stage_id,name,enemy,guide,enemy_affinity,route_id,route_name,art_asset;public DawnEnemyProfile[] enemies;public int phase_total;public int hp,wave_total,first_tokens,repeat_tokens;public string[] clear_party;public ClearTeam[] clear_teams;public bool unlocked,valid_confirmed_clear;}
 [Serializable] public class TimelineAcknowledgement {public string battle,cast;public int cursor;public Frame frame;public Dictionary<string,int> damageTotals,charge,forms;public Newtonsoft.Json.Linq.JArray impactProof,roleProof;}
 [Serializable] public class Reply {public string token,html,error,motion,meaning,pitch,back_display,back_rich;public int? volume,refresh_count,available_count;public bool? demo;public Session session;public TimelineAcknowledgement timelineAck;public Stage[] stages;public Selection selected;}
 [Serializable] public class Cmd {public bool unity_view=true;public bool? compactTimeline;public string op,battle,stage,token,target,request,actor;public int revision,rating;public int? frame;[JsonIgnore] public VolleyAction animationAction;}
 bool Volley {get{return session?.mode=="volley-v3";}}
 string url,auth,notice="",answer=""; Session session; Stage[] stages; Selection selected;Card picked; bool busy,camp=true;float origin;Vector2 scroll;
 GUIStyle title,label,button;Texture2D background,field,foe,boss;Texture2D[] heroes;
 IEnumerator Start(){
  InitializePageStudio();
  InitializeTemplateRuntime();
#if UNITY_ANDROID && !UNITY_EDITOR
  yield return ServiceRequest("bootstrap",null,value=>managedPack=(string)JObject.Parse(value)["content_pack"]);
#endif
  InitializeManagedContent();
  InitializeWorkshopLink();
  Application.runInBackground=true;KeepPlayerOnScreen();
  ApplyMotionSpeed();
  EnsureAudioListener();
  if(!string.IsNullOrEmpty(Environment.GetEnvironmentVariable("YL_UB_PREVIEW_FILE"))){
   LoadAnimatedActors(deferFrames:true);
   field=ContentTexture("Priconne/grassland");
   SetupStudioAnimation();
   yield break;
  }
  LoadAnimatedActors();LoadBattleArt();LoadStageViews();LoadQuestIcons();LoadMapArt();LoadCultureArt();LoadHomePortrait();
  InitBgm();
  StartCoroutine(AudioDiagnostics());
  background=ContentTexture("Priconne/background");field=ContentTexture("Priconne/grassland");foe=ContentTexture("Priconne/character1");boss=ContentTexture("Priconne/character2");
  LoadContentHeroTextures();
  if(SetupStudioAnimation())yield break;
  var rolesQA=Environment.GetEnvironmentVariable("YL_ROLES_TIMING_QA");
  if(!string.IsNullOrEmpty(rolesQA)){startupVisible=false;yield return RunRolesTimingQA(rolesQA);yield break;}
  if(Environment.GetEnvironmentVariable("YL_COMBAT_GROWTH_RENDER_QA")=="1"){startupVisible=false;yield return RunCombatGrowthRenderQA();yield break;}
  if(Environment.GetEnvironmentVariable("YL_ALIGNMENT_RENDER_QA")=="1"){startupVisible=false;yield return RunAlignmentRenderQA();yield break;}

  var replay=Environment.GetEnvironmentVariable("YL_PRESENTATION_REPLAY");
  if(!string.IsNullOrEmpty(replay)){startupVisible=false;yield return RunPresentationReplay(replay);yield break;}
  yield return ConnectResidence();
  if(!startupVisible){yield return RunAndroidAcceptance();StartCoroutine(WatchAndroidAcceptance());}
  var workshopQA=Environment.GetEnvironmentVariable("YL_CREATURE_WORKSHOP_QA");
  if(qaDemoSource&&workshopLink!=null&&System.IO.Directory.Exists(workshopQA)){
   yield return WorkshopBattleQA(workshopQA);yield break;
  }
  var roleWorkflowQA=Environment.GetEnvironmentVariable("YL_ROLE_WORKFLOW_QA");
  if(startupVisible){
   if(Environment.GetEnvironmentVariable("YL_CANDIDATE_DEMO_ONLY")=="1"&&System.IO.Directory.Exists(roleWorkflowQA)){
    System.IO.File.WriteAllText(System.IO.Path.Combine(roleWorkflowQA,"full-battle.json"),
     JsonConvert.SerializeObject(new{notice,startupFailure}));
    Application.Quit();
   }
   yield break;
  }
  if(Environment.GetEnvironmentVariable("YL_CANDIDATE_DEMO_ONLY")=="1"&&!string.IsNullOrEmpty(roleWorkflowQA)){
   yield return RoleWorkflowBattleQA(roleWorkflowQA);yield break;
  }
  if(Environment.GetEnvironmentVariable("YL_CANDIDATE_DEMO_ONLY")=="1"&&
     !string.IsNullOrEmpty(Environment.GetEnvironmentVariable("YL_UB_CINEMA_QA"))){
   yield return RunUbCinemaQa(Environment.GetEnvironmentVariable("YL_UB_CINEMA_QA"));yield break;
  }
  if(templateTrialDirectory!=null){
   string entry=Environment.GetEnvironmentVariable("YL_TEMPLATE_ENTRY");
   if(entry=="dawn"||entry=="permanent"){
    OpenLabyrinth();
    while(busy)yield return null;
    if(entry=="permanent"&&maze!=null)mazePage="permanent_shop";
    var restored=Environment.GetEnvironmentVariable("YL_TEMPLATE_RESTORE");
    if(!string.IsNullOrEmpty(restored)){
     var start=Newtonsoft.Json.Linq.JObject.Parse(restored);
     if(start["inputs"] is Newtonsoft.Json.Linq.JObject memory)
      foreach(var input in memory)templateValues[input.Key]=(string)input.Value;
     string choice=(string)start["shopSelection"];
     var item=MazeRun?["stock"]?.FirstOrDefault(row=>(string)row["id"]==choice);
     if(item!=null)MazeConfirm(TemplateRelicDescription(item,true),"buy",choice);
     string node=(string)start["nodeSelection"];
     var map=MazeRun?["areas"]?.SelectMany(area=>area).FirstOrDefault(row=>(string)row["id"]==node);
     if(map!=null&&MazePhase=="map")MazeConfirm("移动目标确认","node",node);
     if((bool?)start["showGuide"]==true&&MazeRun!=null)dawnGuideOpen=true;
     if((string)start["template"]=="dawn.route"){
      restoredDawnRoutePan=(float?)start["mapPan"];
      if((string)start["route"]=="dawn/route_preview")mazePage="route_preview";
     }
     if((bool?)start["showMenu"]==true&&MazeRun!=null)dawnMenuOpen=true;
     if((bool?)start["showDeparture"]==true&&MazeRun==null&&maze?["guilds"]?.FirstOrDefault() is JObject guild){
      mazeGuild=(string)guild["id"];mazeDifficulty=1;mazePractice=false;mazeReuseDeparture=false;
      mazePage="guild";MazeConfirm("出发确认","depart_preview");
     }
     if((int?)start["eventSelection"] is int eventSelection&&eventSelection>=0&&eventSelection<3&&
        (MazePhase=="event"||MazePhase=="sign"))
      MazeConfirm((string)start["eventSummary"]??"事件选择确认",MazePhase,eventSelection.ToString());
    }
   }
   else if(entry=="settings"||entry=="settings-layout"){
    OpenSettingsHub();
    if(entry=="settings-layout"){
     settingsCategory=3;OpenStudyLayoutPreview();
     var memory=Environment.GetEnvironmentVariable("YL_TEMPLATE_RESTORE");
     var state=string.IsNullOrEmpty(memory)?null:JObject.Parse(memory);
     if(state?["studyLayoutDraft"] is JObject draft)RestoreStudyLayoutTemplateDraft(draft);
     if(state?["inputs"] is JObject remembered)
      foreach(var item in remembered)templateValues[item.Key]=(string)item.Value;
    }
   }
   else if(entry=="adventure-list"){
    Visit("冒险");while(busy)yield return null;
    adventureCategory=0;questPage=2;
   }
   else if(entry!=null&&entry.StartsWith("growth-",StringComparison.Ordinal)){
    Visit("角色");while(busy)yield return null;
    int section=entry=="growth-rank"?1:entry=="growth-blossom"?2:entry=="growth-unique"?3:entry=="growth-sp"?4:entry=="growth-level"?6:entry=="growth-skills"?5:0;
    OpenCharacterGrowth(0,section);while(busy)yield return null;
    if(entry=="growth-details"){characterDetailTab=0;equipmentPageOverlay=5;}
    var source=Environment.GetEnvironmentVariable("YL_TEMPLATE_RESTORE");
    var options=string.IsNullOrEmpty(source)?null:JObject.Parse(source);
    string training=(string)options?["trainingConfirmation"];
    if(training=="experience"&&equipmentCharacters?.ElementAtOrDefault(equipmentCharacter) is EquipmentCharacter trainee)
     yield return LoadExperiencePlan(trainee.character_id,"small",1);
    else if(GrowthConfirmationTemplateId(training)!=null)
     AskEquipment("核对当前角色的强化条件。",training);
   }
   else if(entry=="study"){
    if(session?.frame?.outcome=="ONGOING"&&!session.closed){
     camp=desk=false;
     yield return ResumeStudySession();
     var saved=Environment.GetEnvironmentVariable("YL_TEMPLATE_RESTORE");
     if(!string.IsNullOrEmpty(saved)){
      var state=Newtonsoft.Json.Linq.JObject.Parse(saved);
      if((bool?)state["cardOpen"]==true&&(string)state["cardToken"]==VisibleStudyCard()?.token)
       studyCardExpanded=true;
     }
    }else yield return Perform("start","MOCK_P07_STAGE_001",0);
   }
  }
  if(Environment.GetEnvironmentVariable("YL_COMPLETENESS_QA")=="1"){yield return RunCompletenessQA();yield break;}
  if(Environment.GetEnvironmentVariable("YL_P1_UI_QA")=="1"){yield return RunP1UiQA();yield break;}
  if(Environment.GetEnvironmentVariable("YL_NATIVE_PRESENTATION_QA")=="1")yield return RunNativePresentationQA();
 }
 IEnumerator Call(Cmd c){
  if(c.op=="recover"&&session?.pending_action!=null)c.animationAction=session.action;
  string response=null;
  yield return ServiceRequest("studyAdventure",JsonConvert.SerializeObject(c,new JsonSerializerSettings{NullValueHandling=NullValueHandling.Ignore}),value=>response=value);
  if(response==null)yield break;
  {
   Reply reply=null;yield return DecodeJson<Reply>(response,j=>reply=j);
   if(reply==null)yield break;
   if(reply.timelineAck!=null){
    var ack=reply.timelineAck;
    if(session?.timeline?.cast!=ack.cast||session.id!=ack.battle||ack.cursor!=c.frame){notice="动作确认与当前实战不匹配，请重新进入战斗";yield break;}
    session.frame=ack.frame;session.charge=ack.charge;session.studio_forms=ack.forms;
    session.timeline.frame=ack.cursor;session.timeline.damageTotals=ack.damageTotals;
    session.timeline.impactProof=ack.impactProof;session.timeline.roleProof=ack.roleProof;
    yield break;
   }
   // status 响应携带真实玩家档案，强类型 Reply 会丢弃该字段，故单独解析一次。
   // 不能挂到 view 上——view 会被 partyView / atlas 等响应覆盖。
   if(c.op=="status"){
    var raw=Newtonsoft.Json.Linq.JObject.Parse(response);
    playerProfile=raw["player"] as Newtonsoft.Json.Linq.JObject;
   }
   if(reply.demo.HasValue)qaDemoSource=reply.demo.Value;
   if(reply.volume.HasValue)presentationVolume=Mathf.Clamp01(reply.volume.Value/100f);
   if(!string.IsNullOrEmpty(reply.motion))presentationMotion=reply.motion;
   if(reply.stages!=null)stages=reply.stages;
   var previous=session?.frame;
   if(previous!=null && reply.session!=null && previous.revision!=reply.session.frame.revision && (c.op=="rate"||c.op=="end"||c.op=="recover")){
    if(c.op=="rate")ClearFace();
    if(!battleSyncRequested)yield return AnimateAction(previous,reply.session.frame,c);
   }
   // Publish the next actor/hand only after the current actor has returned.
   if(reply.session!=null){
    var visibleToken=selected?.token;
    session=reply.session;selected=session.selected;
    if(answer!=""&&(selected?.flipped!=true||selected.token!=visibleToken))ClearFace();
    if(ratingAwaitingReceipt!=null&&session.last_rating_request==ratingAwaitingReceipt){
     studyFeedback=session.pending_action!=null?"评分已入账 · 本组完成":"评分已入账 · 下一张就绪";
     ratingAwaitingReceipt=null;
    }else if(c.op=="status"&&ratingAwaitingReceipt!=null&&session.pending==null){
     studyFeedback="上次评分未入账 · 可重新提交";
     ratingAwaitingReceipt=null;
    }
   }
   if(reply.selected!=null)selected=reply.selected;
   if(c.op=="back"){ShowBack(reply,c.rating);PlayStudyCue(turnCardClip,.36f);}
   if(c.op=="resumeCard"&&selected?.flipped==true)ShowBack(reply,selected.swipe);
   if(c.op=="rate"){PlaySwipeFeedback(c.rating);studyFeedback=session.pending_action!=null?"评分已入账 · 本组完成":"评分已入账 · 下一张就绪";}
   if(reply.refresh_count.HasValue)studyFeedback="检查完成 · 新增 "+reply.refresh_count+" 张 · 本组可用 "+reply.available_count+" 张";
  }
 }
 bool undoWindow,undoPressed,loadingCardFront,lastCardGrace,skipSettlement;
 string ratingAwaitingReceipt;
 // 玩家可调：普通卡背面停留秒数（0.2~3.0，默认 0.5，达到「秒响应」手感）
 float BackSeconds => Mathf.Clamp(PlayerPrefs.GetFloat("CardBackSeconds",0.5f),0.2f,3.0f);
 // 玩家可调：第四张卡 → 角色动作之间的等待秒数（0.0~5.0，默认 0.6，可设不足一秒到几秒）
 public static float FinalCardPause => Mathf.Clamp(PlayerPrefs.GetFloat("FinalCardPause",0.6f),0f,5f);
 string answerRich;
 void ShowBack(Reply reply,int rating){ClearFace();ResetMobileBackReading();answerRich=reply.back_rich;scroll=Vector2.zero;answer=string.IsNullOrWhiteSpace(reply.back_display)?"—":reply.back_display;if(selected!=null)selected.swipe=rating;backShown=Now;}
 void Act(string op,string stage=null,int rating=0){if(!busy)StartCoroutine(Perform(op,stage,rating));}
 IEnumerator Perform(string op,string stage,int rating,string requestId=null){
  busy=true;notice="";
  if(op=="front"||op=="back"||op=="rate")studyFeedback=op=="rate"?"已收到评分 · 等待入账":"正在读取词卡…";
  var c=new Cmd{op=op,stage=stage,battle=session?.id,revision=session?.frame.revision??0,rating=rating,token=selected?.token??picked?.token,request=selected?.request,target=selected?.target};
  if(op=="rate")ratingAwaitingReceipt=c.request;

  if(op=="start")c.request=requestId??Guid.NewGuid().ToString("N");
  if(op=="front"){frontScroll=Vector2.zero;var targets=session.frame.units.Where(u=>u.hp>0&&u.side==(Volley||picked.action=="attack"?"ENEMY":"PLAYER"));c.target=Volley?targets.OrderBy(u=>u.slot).First().unit_id:targets.OrderBy(u=>picked.action=="heal"?(float)u.hp/u.max_hp:u.shield).First().unit_id;}
  if(op=="recover"&&!string.IsNullOrEmpty(session?.overlay_exit))yield return ShatterUbLayer();
  loadingCardFront=op=="front";
  try{yield return Call(c);}finally{loadingCardFront=false;}
  if(op=="status"&&camp&&!desk&&notice==""){
   yield return Fetch("partyView",new Newtonsoft.Json.Linq.JObject(),j=>residenceState=j);
   if(notice=="")yield return ReadQuickReview();
  }
  if(notice==""&&op=="start"){localUb.Clear();ClearFace();studyFeedback="";dragging=picked=null;confirmLeaveBattle=battleMenu=relicPanel=false;desk=false;camp=false;}
  if(notice==""&&op=="status"&&!camp&&!desk&&selected?.flipped==true&&answer==""&&session.pending==null)
   yield return Call(new Cmd{op="resumeCard",battle=session.id});
  if(notice==""&&op=="close"){localUb.Clear();ClearFace();dragging=picked=null;confirmLeaveBattle=battleMenu=relicPanel=false;camp=true;desk=false;}
  if(notice==""&&c.op=="back"&&rating!=0){
   undoWindow=Volley;undoPressed=false;
   lastCardGrace=Volley&&session.action!=null&&session.action.ratings.Length+1==session.action.Required;
   float backDuration=BackSeconds+(lastCardGrace?FinalCardPause:0);
   bool captured=false;
   while(!undoPressed&&!skipSettlement&&!battleSyncRequested&&(LearningPaused||Now-backShown<backDuration)){
    if(!captured&&!string.IsNullOrEmpty(qaCaptureDirectory)&&Now-backShown>=.2f){
     captured=true;if(!System.IO.File.Exists(System.IO.Path.Combine(qaCaptureDirectory,"80-back-"+rating+".png")))CapturePresentation(80,"back-"+rating);
    }
    yield return null;
   }
   while(LearningPaused&&!battleSyncRequested)yield return null;
   undoWindow=false;lastCardGrace=false;
   // 「跳过」只加速演出，不撤销评分：仍然走 rate 完成结算。
   if(skipSettlement)undoPressed=false;
   c.op=undoPressed?"undoBack":"rate";
   if(c.op=="rate")ratingAwaitingReceipt=c.request;
   yield return Call(c);
   skipSettlement=false;
   if(notice=="")ClearFace();
   if(undoPressed){undoPressed=false;picked=null;busy=false;yield break;}
  }
  if(notice==""&&(op=="rate"||op=="undoBack"))ClearFace();
  if(notice==""&&op=="rate"&&session.pending_action!=null&&session.undo_review!=null&&FinalCardPause>0){
   undoWindow=true;undoPressed=false;
   float until=Now+FinalCardPause;
   while(!undoPressed&&!battleSyncRequested&&Now<until)yield return null;
   undoWindow=false;
   if(undoPressed){
    undoPressed=false;
    string word=session.undo_card??"末张词卡";
    yield return Call(new Cmd{op="undoReview",battle=session.id,request=session.undo_review});
    if(notice=="")studyFeedback="已撤回评分 · "+word;
    busy=false;yield break;
   }
  }
  if(notice==""&&(op=="back"||op=="resumeCard")&&rating==0)studyFeedback="";
  if(notice==""&&op=="front")studyFeedback="";
  if(notice==""&&op=="settle"&&session?.settlement?.decision!=null)
   yield return Fetch("partyView",new Newtonsoft.Json.Linq.JObject(),j=>residenceState=j);
  if(notice==""&&op=="settle"&&!string.IsNullOrEmpty(session?.labyrinth))yield return ReturnMazeResult();
  if(notice==""&&op!="close"&&!camp&&!battleSyncRequested)yield return AdvanceBattle();
  busy=false;
 }
 void Styles(){if(title!=null)return;
  fallbackUiFont=Font.CreateDynamicFontFromOSFont(new[]{"Microsoft YaHei","Yu Gothic","Arial"},24);
  roundedUiFont=Resources.Load<Font>("Fonts/ChillRoundM");
  var font=roundedUiFont?roundedUiFont:fallbackUiFont;
  label=new GUIStyle(GUI.skin.label){font=font,fontSize=19,wordWrap=true};title=new GUIStyle(label){fontSize=34,fontStyle=FontStyle.Bold};
  button=new GUIStyle(GUI.skin.button){font=font,fontSize=21,fontStyle=FontStyle.Bold,wordWrap=true};}
 float layoutHeightScale=1,layoutWidthScale=1;
 bool Btn(string t,float h=45){return LayoutAction(t,button,h);}
 void OnGUI(){
  BeginPageStudio();
  BeginTemplateDrawing();
  try{DrawWithTemplateStack();}finally{DrawPageStudioConfirmation();EndTemplateDrawing();}
  DrawWorkshopLink();
 }
 void DrawGameGUI(){
  if(Event.current.type==EventType.Repaint)managedHomeDrawn=false;
  Styles();GUI.matrix=Matrix4x4.Scale(new Vector3(Screen.width/1200f,Screen.height/800f,1));
  if(studioPreview!=null){DrawStudioAnimation();return;}
  if(cardDuelOpen){DrawCardDuel();return;}
  HandleShortcutEvent();
  if(shortcutsOpen){DrawShortcuts();return;}
  if(settingsHubOpen){DrawSettingsHub();return;}
  if(settingsCredits){DrawArtCredits();return;}
  if(studyScopeOpen){DrawStudyScope();return;}
  if(reviewDeskOpen){DrawReviewDesk();return;}
  if(companionSheet){DrawCompanion();return;}
  if(reportCard!=null){LobbyArt();DrawReportCard();return;}
  if(combatGrowthRenderQA){LobbyArt();DrawRewardReceipt();Type(new Rect(15,761,1170,30),"离线布局样例 · 17 项奖励压力测试 · 未连接存档或 Anki",16,navy);return;}
  if(alignmentRenderQA){LobbyArt();if(alignmentReportQA)DrawFinalParty(session.frame);else DrawRecruitPresentation();Type(new Rect(15,767,1170,27),"界面渲染验收 · 示例数据 · 未连接存档或 Anki",16,Color.white);return;}
  if(equipmentConfirm==null&&!growthReceiptOpen)ProbeMenuDrag();
  Fill(new Rect(0,0,1200,800),new Color(.69f,.81f,.9f,1));
  if(!camp&&!desk&&session?.frame!=null&&field){
   DrawAuthoredTemplate("battle.background",new JObject{["stage"]=ActiveStageId});
   if(BattleStudyExpanded)StudyBackdrop(new Rect(0,536,1200,264));
  }else if(background)UiTextureUV(new Rect(0,0,1200,800),background,new Rect(0,.27f,1,.73f));
  if(startupVisible){DrawStartup();return;}
  if(!camp&&!desk&&session?.frame!=null){
   if(watchingBattle){DrawReplayTheatre();return;}
   if(battleSyncChoice!=null){DrawBattleSyncChoice();return;}
   if(DrawMenuEvent())return;
   if(ShowAccessibleStudy)ReadAccessibleGesture();
   bool enabled=GUI.enabled,wasBusy=busy;
   GUI.enabled=enabled&&!artCredits&&!studyCardExpanded;
   bool blockForCredits=artCredits;
   if(blockForCredits)busy=true;
   DrawArena();
   if(blockForCredits)busy=wasBusy;
   GUI.enabled=enabled;
   if(artCredits)DrawArtCredits();
   else if(studyCardExpanded)DrawExpandedStudyCard();
   else if(battleMenu)BattleMenuPanel();
   if(ShowAccessibleStudy)PaintAccessibleStudy();
   return;
  }
  // Modal input belongs exclusively to the top layer, including raw IMGUI key handlers.
  if(studyHubOpen||growthHubOpen){LobbyArt();DrawGrowthHub();return;}
  if(homePanelKind==HomePanel.Missions){LobbyArt();DrawHomePanel();return;}
  if(confirmBackup!=null){LobbyArt();DrawBackupConfirmation();return;}
  var residenceEvent=Event.current;var residenceEventType=residenceEvent.type;
  bool residenceEnabled=GUI.enabled;
  if(equipmentConfirm!=null||growthReceiptOpen||(equipmentOpen&&trainConfirm)){
   if(residenceEventType==EventType.KeyDown&&BackShortcut(residenceEvent)&&
      (residenceEvent.keyCode!=KeyCode.Escape||!TemplateGrowthConfirmationOpen())){
    if(!busy){if(growthReceiptOpen)growthReceiptOpen=false;else if(trainConfirm)trainConfirm=false;else equipmentConfirm=null;}
    residenceEvent.Use();return;
   }
   GUI.enabled=false;
   if(residenceEvent.isMouse||residenceEvent.isKey||residenceEventType==EventType.ScrollWheel)residenceEvent.type=EventType.Ignore;
  }
  try{DrawResidence();}finally{
   GUI.enabled=residenceEnabled;
   if(residenceEvent.type==EventType.Ignore)residenceEvent.type=residenceEventType;
  }
  // 装备确认框统一在此绘制：装备仓库页与角色详情页的装备槽选择器共用。
  // 早期只在 DrawEquipmentInventory 里画，导致角色详情页点装备后看不到「是否装备」确认。
  DrawEquipmentConfirmDialog();
  if(equipmentOpen)TrainingDialog();
  DrawPowerFloat(); // 养成操作后的战力 +N/-N 飘字，绘制在所有页面之上
  DrawGrowthReceipt();
 }
}


