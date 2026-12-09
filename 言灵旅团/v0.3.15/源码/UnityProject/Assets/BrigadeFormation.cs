using System;
using System.Collections;
using System.Collections.Generic;
using System.Linq;
using Newtonsoft.Json.Linq;
using UnityEngine;
public partial class Brigade {
 List<string> formationDraft;
 long formationRevision=-1;
 int formationSelected=-1;
 int formationReturnStage=-1;
 int formationRole;
 string formationReplaceId;
 int formationReplaceSlot=-1,formationPlanMode;
 bool formationPlanOpen;
 string[] entryClearParty;
 string formationSearch="";
 int formationSortMode; // 0=角色顺序 1=等级↓ 2=战力↓（蓝图 §12：支持按战力/位置筛选排序）
 static readonly string[] formationSortLabels={"角色顺序","等级 ↓","战力 ↓"};
 Vector2 formationScroll;
 bool inFormationList;
 static int FormationColumn(int slot){return 4-slot;}
 void EnsureFormationDraft(){
  long revision=(long)view["party"]["revision"];
  if(formationDraft==null||editingPreset==0&&formationReturnStage<0&&formationRevision!=revision){
   formationDraft=Party().Select(m=>(string)m["character_id"]).ToList();
   formationRevision=revision;formationSelected=-1;
  }
 }
 bool ToggleFormationMember(string id){
  int index=formationDraft.IndexOf(id);
  if(index>=0){formationDraft.RemoveAt(index);formationSelected=-1;return true;}
  if(formationDraft.Count>=5)return false;
  formationDraft.Add(id);formationDraft=OrderedFormation(formationDraft);formationSelected=-1;return true;
 }
 static int FormationLane(string id){
  int index=IdentityIndex(id);
  if(index>=7&&index<Skins.Length-1){
   string position=Skins[index].managedPosition;
   return position=="front"?0:position=="middle"?1:2;
  }
  int[] lanes={0,1,2,0,2,1,2};
  return lanes[Mathf.Clamp(index,0,lanes.Length-1)];
 }
 static string FormationLaneName(string id)=>new[]{"前卫","中卫","后卫"}[FormationLane(id)];
 List<string> OrderedFormation(IEnumerable<string> ids)=>ids.OrderBy(FormationLane).ToList();
 bool CanMoveFormation(int delta){
  int slot=formationSelected+delta;
  return formationSelected>=0&&formationSelected<formationDraft.Count&&slot>=0&&slot<formationDraft.Count&&
   FormationLane(formationDraft[slot])==FormationLane(formationDraft[formationSelected]);
 }
 bool FormationChanged(){return formationDraft!=null&&!formationDraft.SequenceEqual(editingPreset>0?(PresetIds(editingPreset)??new string[0]):Party().Select(m=>(string)m["character_id"]));}
 void LeaveFormation(){
  formationReplaceId=null;formationPlanOpen=false;entryClearParty=null;
  formationDraft=null;formationSelected=-1;entryError=null;formationSaveRequest=null;entryRequest=null;
  if(editingPreset>0){editingPreset=0;culturePage=0;rosterOpen=true;partyLibrary=true;return;}
  if(formationReturnStage>=0){
   int target=formationReturnStage;formationReturnStage=-1;questPage=1;mapRegion=target/5;chosenStage=target;stageDetails=true;stagePanel=StagePanel.Main;
  }else{culturePage=0;rosterOpen=true;}
 }
 void FormationCheck(Rect card){
  CardOutlineText(new Rect(card.xMax-48,card.y+17,44,47),"✓",38,new Color(1,.81f,.24f),TextAnchor.MiddleCenter);
 }
 void FormationPortrait(Rect card,JToken member,bool selected,bool available,bool showName=true){
  int key=HeroIndex(member);
  EquipmentSurface(card,new Color(.86f,.81f,.69f));
  var inner=new Rect(card.x+4,card.y+4,card.width-8,card.height-8);
  Fill(inner,new Color(.80f,.87f,.96f));
  var face=MemberFace(key);
  if(face)UiTexture(inner,face,ScaleMode.ScaleAndCrop);
  else DrawCultureCard(inner,key);
  RosterEdge(card,false,RosterStar(member)>=6);CardFiligree(card);
  if(selected)Fill(inner,new Color(.035f,.045f,.09f,.48f));
  else if(!available)Fill(inner,new Color(.3f,.32f,.36f,.22f));
  if(showName){Fill(new Rect(card.x+5,card.yMax-25,card.width-10,21),new Color(.08f,.15f,.24f,.94f));
  Type(new Rect(card.x+5,card.yMax-25,card.width-10,21),heroNames[key],15,Color.white);}
  CardOutlineText(new Rect(card.x+7,card.y+4,card.width-14,23),"Lv."+member["level"],18,Color.white);
  CardIdentityBadges(new Rect(card.xMax-50,card.yMax-(showName?50:27),46,21),key);
  CardOutlineText(new Rect(card.x+7,card.yMax-(showName?48:25),42,23),"★"+RosterStar(member),16,new Color(1,.86f,.36f));
  if(selected)FormationCheck(card);
 }
 void DrawFormation(){
  EnsureFormationDraft();
  var roster=Roster();
  EquipmentSurface(new Rect(22,30,1156,676),paper);
  EquipmentRibbon(new Rect(29,37,1142,51));
  if(formationReplaceId!=null||formationPlanOpen){DrawFormationChange();return;}
  int formationPower=0;foreach(var id in formationDraft){var pm=roster.FirstOrDefault(x=>(string)x["character_id"]==id);if(pm!=null)formationPower+=CharacterPower(pm);}
  Type(new Rect(64,37,645,51),editingPreset>0?"预设编成 · "+PresetName(editingPreset):formationReturnStage>=0?"出战编队 · "+StageName(formationReturnStage):"出战编队",28,Color.white,TextAnchor.MiddleLeft);
  Type(new Rect(760,37,374,51),"总战力  "+formationPower.ToString("N0"),24,new Color(1,.9f,.55f),TextAnchor.MiddleRight);
  var shown=roster.Where(m=>formationRole==0||RoleIndex(HeroIndex(m))==formationRole-1);
  // 官方对应 #29：编队页同样按真实属性筛选（与角色一览共用 status 数据源）。
  if(formationAffinity>0)shown=shown.Where(m=>AffinityMatches(m,formationAffinity));
  if(formationSortMode==1)shown=shown.OrderByDescending(m=>(int)m["level"]);
  else if(formationSortMode==2)shown=shown.OrderByDescending(m=>CharacterPower(m,equipmentGrowth?[(string)m["character_id"]]));
  if(!string.IsNullOrWhiteSpace(formationSearch))shown=shown.Where(m=>heroNames[HeroIndex(m)].IndexOf(formationSearch,StringComparison.OrdinalIgnoreCase)>=0);
  var list=shown.ToArray();
  float rosterHeight=formationReturnStage>=0?146:284;
  Fill(new Rect(39,202,1122,rosterHeight+2),new Color(.93f,.93f,.95f));
  // 官方对应 #28：8 列候选网格，对齐日服出战编队密度。
  var previousSkin=GUI.skin;GUI.skin=RosterScrollSkin();inFormationList=true;
  formationScroll=GUI.BeginScrollView(new Rect(40,203,1120,rosterHeight),formationScroll,new Rect(0,0,1094,Mathf.Max(rosterHeight,Mathf.Ceil(list.Length/8f)*140)),false,false,GUIStyle.none,GUI.skin.verticalScrollbar);
  for(int i=0;i<list.Length;i++){
   var m=list[i];string id=(string)m["character_id"];bool selected=formationDraft.Contains(id),available=selected||formationDraft.Count<5;
   var r=new Rect(8+i%8*136,8+i/8*140,128,128);
   FormationPortrait(r,m,selected,available,false);
   if(GUI.enabled&&!busy&&UiButton(r,new GUIContent("",selected?"撤下 "+heroNames[HeroIndex(m)]:available?"加入 "+heroNames[HeroIndex(m)]:"选择要替换的成员"),GUIStyle.none)){
    if(available)ToggleFormationMember(id);
    else{formationReplaceId=id;formationReplaceSlot=-1;}
   }
  }
  GUI.EndScrollView();inFormationList=false;GUI.skin=previousSkin;
  if(list.Length==0){
   Type(new Rect(160,192,880,40),"没有符合当前职业与属性的队员",22,navy);
   if(RosterControl(new Rect(460,251,280,46),"清除筛选 · 查看全部",true)){formationRole=0;formationAffinity=0;formationScroll=Vector2.zero;}
  }
  if(formationReturnStage>=0&&stages!=null&&formationReturnStage<stages.Length){
   var stage=stages[formationReturnStage];
   Sheet(new Rect(47,359,1104,121),new Color(.87f,.91f,.96f));
   Type(new Rect(63,370,325,45),stage.enemy+" · HP "+stage.hp,22,navy,TextAnchor.MiddleLeft);
   Type(new Rect(63,425,325,38),(BossField(stage.stage_id)?"首领":"普通敌人")+" · "+(stage.enemy_affinity??"未知属性"),17,sky,TextAnchor.MiddleLeft);
   Type(new Rect(412,370,718,94),stage.guide??"",17,navy,TextAnchor.MiddleLeft);
  }
  Type(new Rect(44,157,140,36),"角色名称",18,navy);formationSearch=GUI.TextField(new Rect(190,157,470,36),formationSearch);
  if(RosterControl(new Rect(680,157,160,36),"清除搜索",false))formationSearch="";
  // Filters remain outside the scroll clip; portrait labels now share its coordinates.
  Fill(new Rect(35,96,1130,57),paper);
  string[] filters={"全部","突击","守护","治疗"};
  for(int i=0;i<filters.Length;i++)if(RosterControl(new Rect(43+i*90,104,86,37),filters[i],formationRole==i)){formationRole=i;formationScroll=Vector2.zero;}
  // 官方对应 #29：属性循环筛选，数值与角色一览共用 status 响应，不重复派生。
  for(int i=0;i<affinityLabels.Length;i++)if(RosterControl(new Rect(414+i*54,104,50,37),affinityLabels[i],AffinitySelected(formationAffinity,i))){
   formationAffinity=ToggleAffinity(formationAffinity,i);formationScroll=Vector2.zero;
  }
  if(RosterControl(new Rect(748,104,185,37),formationSortLabels[formationSortMode],formationSortMode>0)){
   formationSortMode=(formationSortMode+1)%3;formationScroll=Vector2.zero;
  }
  if(RosterControl(new Rect(941,104,207,37),"自动编队 · 预览",false)){formationPlanOpen=true;formationPlanMode=0;}
  Type(new Rect(47,490,340,34),"◆ 当前成员   "+formationDraft.Count+" / 5",20,navy,TextAnchor.MiddleLeft);
  Type(new Rect(393,492,276,30),"后排  ←  阵位  →  前排",17,sky);
  Type(new Rect(703,492,433,30),formationDraft.Count==0?"至少选择 1 名角色":formationDraft.Count==5?"队伍已满 · 点击第六人选择替换":"点击队伍头像可直接撤下",17,sky);
  for(int col=0;col<5;col++){
   var r=new Rect(48+col*123,532,113,113);int slot=4-col;
   if(slot>=formationDraft.Count){
    // Empty slot keeps the lane readable: pale card + dashed gold edge + slot caption.
    Fill(r,new Color(.935f,.94f,.955f));
    var dashGold=new Color(.72f,.62f,.42f,.55f);
    for(int d=0;d<6;d++){
     float seg=r.width/11f;
     Fill(new Rect(r.x+2+seg*d*2,r.y+2,seg,2),dashGold);
     Fill(new Rect(r.x+2+seg*d*2,r.yMax-4,seg,2),dashGold);
     Fill(new Rect(r.x+2,r.y+2+seg*d*2,2,seg),dashGold);
     Fill(new Rect(r.xMax-4,r.y+2+seg*d*2,2,seg),dashGold);
    }
    Type(r,"空位",17,new Color(.32f,.39f,.49f));
    continue;
   }
   var m=roster.FirstOrDefault(v=>(string)v["character_id"]==formationDraft[slot]);
   if(m!=null)FormationPortrait(r,m,false,true,false);
   if(GUI.enabled&&!busy&&UiButton(r,new GUIContent("","撤下此成员"),GUIStyle.none)){formationDraft.RemoveAt(slot);formationSelected=-1;continue;}
   if(RosterControl(new Rect(r.x,652,r.width,30),FormationLaneName(formationDraft[slot])+" "+(slot+1),formationSelected==slot))formationSelected=slot;
  }
  if(Tile(new Rect(689,535,217,43),"同列 · 向前一位",false,CanMoveFormation(-1))){
   int s=formationSelected;var id=formationDraft[s];formationDraft[s]=formationDraft[s-1];formationDraft[s-1]=id;formationSelected--;
  }
  if(Tile(new Rect(923,535,217,43),"同列 · 向后一位",false,CanMoveFormation(1))){
   int s=formationSelected;var id=formationDraft[s];formationDraft[s]=formationDraft[s+1];formationDraft[s+1]=id;formationSelected++;
  }
  if(Tile(new Rect(689,591,217,55),FormationChanged()?"放弃修改并返回":"返回")){LeaveFormation();return;}
  bool challenge=formationReturnStage>=0;
  if(Tile(new Rect(923,591,217,55),formationDraft.Count==0?"至少选择 1 人":challenge?"开始挑战":FormationChanged()?"保存编队":"已保存",true,formationDraft.Count>0&&(challenge||FormationChanged()))){
   if(editingPreset>0)StartCoroutine(SavePresetFormation());
   else if(challenge)StartCoroutine(CommitFormationAndChallenge());
   else Submit("party",new JObject{["members"]=new JArray(formationDraft),["revision"]=formationRevision,["request_id"]="unity.formation."+Guid.NewGuid().ToString("N")});
  }
  Type(new Rect(690,650,450,52),notice!=""?notice:challenge?entryStudyHint:FormationChanged()?"有未保存修改 · 返回或 Esc 将放弃":"点阵位标签后，可调整前后顺序",16,notice!=""?rose:sky);
 }
 bool CloseFormationChange(){
  if(formationReplaceId==null&&!formationPlanOpen)return false;
  formationReplaceId=null;formationPlanOpen=false;return true;
 }
 void DrawFormationChange(){
  bool replace=formationReplaceId!=null;
  Type(new Rect(60,37,1080,51),replace?"替换成员 · "+heroNames[IdentityIndex(formationReplaceId)]:"自动编队 · 预览取舍",29,Color.white);
  var roster=Roster();
  var next=new List<string>(formationDraft);
  if(replace){
   Type(new Rect(73,118,1054,58),"请选择要移出的成员。确认仅修改草稿。",22,navy);
   if(formationReplaceSlot>=0)next[formationReplaceSlot]=formationReplaceId;
  }else{
   string[] modes={"战力优先","保留当前前卫","优先补治疗"};
   for(int i=0;i<modes.Length;i++)if(Tile(new Rect(73+i*350,119,335,49),modes[i],formationPlanMode==i))formationPlanMode=i;
   var ranked=roster.OrderByDescending(member=>CharacterPower(member,equipmentGrowth?[(string)member["character_id"]]))
    .Select(member=>(string)member["character_id"]).ToArray();
   string keep=formationPlanMode==1?formationDraft.FirstOrDefault(id=>FormationLane(id)==0):
    formationPlanMode==2?ranked.FirstOrDefault(id=>RoleIndex(IdentityIndex(id))==2):null;
   next=(keep==null?ranked:ranked.Prepend(keep)).Distinct().Take(5).ToList();
   string reason=formationPlanMode==0?"取当前战力最高的五名成员。":keep==null?"现有候选里没有符合此偏好的成员，改按战力选择。":
    "优先选入 "+heroNames[IdentityIndex(keep)]+"，剩余位置按战力补齐。";
   Type(new Rect(73,180,1054,46),reason,20,navy);
  }
  if(!replace||formationReplaceSlot>=0)next=OrderedFormation(next);
  for(int i=0;i<next.Count;i++){
   string id=replace?formationDraft[i]:next[i];
   var row=roster.FirstOrDefault(member=>(string)member["character_id"]==id);
   var card=new Rect(72+i*217,256,185,181);
   if(row!=null)FormationPortrait(card,row,replace&&i==formationReplaceSlot,true);
   if(replace&&HubHit(card,"选择移出 "+heroNames[IdentityIndex(id)]))formationReplaceSlot=i;
   Type(new Rect(card.x,448,185,44),"站位 "+(i+1)+(replace&&i==formationReplaceSlot?" · 移出":""),18,navy);
  }
  string JoinNames(IEnumerable<string> ids)=>string.Join("、",ids.Select(id=>heroNames[IdentityIndex(id)]));
  Type(new Rect(73,500,1054,88),"加入  "+JoinNames(next.Except(formationDraft))+"\n移出  "+JoinNames(formationDraft.Except(next)),20,sky);
  if(Tile(new Rect(310,617,255,53),"取消"))CloseFormationChange();
  if(Tile(new Rect(635,617,255,53),"应用到编队草稿",true,!replace||formationReplaceSlot>=0)){
   formationDraft=next;formationSelected=-1;CloseFormationChange();
  }
 }
 enum EntryPhase { Loading, Ready, Submitting, Failed }
 EntryPhase entryPhase;
 string entryRequest,entryError,entryStudyHint="";
 JObject entryEquipment;
 JObject formationSaveRequest;
 void OpenStageFormation(string[] previous=null){
  formationReturnStage=chosenStage;formationDraft=null;formationSaveRequest=null;
  entryClearParty=previous;
  view=null;entryEquipment=null;
  entryRequest=Guid.NewGuid().ToString("N");entryError=null;entryPhase=EntryPhase.Loading;
  stageDetails=false;StartCoroutine(LoadEntryParty());
 }
 IEnumerator LoadEntryParty(){
  busy=true;notice="";
  yield return Fetch("partyView",new JObject(),j=>{view=j;residenceState=j;});
  if(notice==""&&entryClearParty!=null){
   var known=new HashSet<string>(Roster().Select(row=>(string)row["character_id"]));
   var missing=entryClearParty.Where(id=>!known.Contains(id)).ToArray();
   if(missing.Length==0){EnsureFormationDraft();formationDraft=entryClearParty.ToList();}
   else notice="通关阵容中有 "+missing.Length+" 名角色无法出战。请返回关卡，按当前名册编队。";
  }
  if(notice==""){
   yield return Fetch("studyAdventure",Op("equipmentInventory"),j=>entryEquipment=j);
   if(notice!=""){Debug.LogWarning("Equipment preview: "+notice);notice="";}
   yield return LoadEntryStudyHint(hint=>entryStudyHint=hint,formationReturnStage+1);
  }
  busy=false;entryPhase=notice==""?EntryPhase.Ready:EntryPhase.Failed;
  if(notice!=""){entryError=notice;Debug.LogError("Entry party: "+notice);notice="";}
 }
 IEnumerator LoadEntryStudyHint(Action<string> update,int stageNumber=0){
  update("暂未读到可用卡量，开始挑战时会再核对。");
  yield return Fetch("studyAdventure",Op("preflight"),j=>{
   int notes=(int?)j["notes"]??0;
   int group=(int?)j["first_group"]??0;
   string estimate=stageNumber==1?"约 4 张":stageNumber==2?"约 20–36 张":stageNumber==3?"约 4–8 张":"随队伍和敌方行动变化";
   string reason=(string)j["empty_reason"];
   if(notes==0&&!string.IsNullOrEmpty(reason)){
    string shortReason=reason.Replace("没有可用词卡。","").Split('。')[0];
    update("可用词卡 0 张\n"+shortReason);return;
   }
   string hint=notes<4?"可先完成一组，缺卡时保存回营。":"卡量不足时可保存回营后续战。";
   update("可用 "+notes+" 条 · 首组 "+group+" 张 · 全场 "+estimate+"\n"+hint);
  });
  if(notice!="")notice="";
 }
 IEnumerator CommitFormationAndChallenge(){
  int target=formationReturnStage;
  if(busy||target<0||stages==null||target>=stages.Length||formationDraft==null||formationDraft.Count==0)yield break;
  entryPhase=EntryPhase.Submitting;entryError=null;busy=true;notice="";
  JObject admissionCards=null;
  if(HasExpedition()&&session.frame.outcome=="ONGOING")
   notice="已有保存的战斗，请继续原战斗，或从战斗菜单结束本场后再挑战。";
  else yield return Fetch("studyAdventure",Op("preflight"),j=>admissionCards=j);
  if(notice==""&&(int?)admissionCards?["notes"]==0)
   notice=(string)admissionCards["empty_reason"]??"当前筛选范围没有可用词卡。请查看复习安排，或更换牌组后再挑战。";
  if(FormationChanged()){
   if(formationSaveRequest==null)formationSaveRequest=new JObject{["members"]=new JArray(formationDraft),["revision"]=formationRevision,["request_id"]="unity.formation."+Guid.NewGuid().ToString("N")};
   if(notice=="")yield return Fetch("party",formationSaveRequest,j=>{});
   if(notice=="")yield return Fetch("partyView",new JObject(),j=>{view=j;residenceState=j;formationRevision=(long)j["party"]["revision"];});
  }
  if(notice=="")yield return Perform("start",stages[target].stage_id,0,entryRequest);
  busy=false;
  if(notice!=""){
   entryError=notice;Debug.LogError("Stage entry: "+notice);notice="";entryPhase=EntryPhase.Failed;
   yield break;
  }
  formationReturnStage=-1;formationDraft=null;formationSaveRequest=null;entryRequest=null;entryPhase=EntryPhase.Ready;
 }
 void DrawEntryLayer(){
  bool oldDetails=stageDetails;bool enabledBack=GUI.enabled;stageDetails=true;GUI.enabled=false;StageDialog();GUI.enabled=enabledBack;stageDetails=oldDetails;
  Fill(new Rect(0,0,1200,800),new Color(.02f,.05f,.12f,.55f));
  if(Event.current.type==EventType.KeyDown&&BackShortcut(Event.current)&&!busy){if(!CloseFormationChange())LeaveFormation();Event.current.Use();return;}
  bool enabled=GUI.enabled;GUI.enabled=enabled&&!busy&&entryPhase!=EntryPhase.Failed;
  if(formationDraft!=null||view?["party"]!=null){var mx=GUI.matrix;GUI.matrix=mx*Matrix4x4.TRS(new Vector3(60,65,0),Quaternion.identity,new Vector3(.9f,.9f,1));DrawFormation();GUI.matrix=mx;}
  GUI.enabled=enabled;
  if(busy){
   Fill(new Rect(0,0,1200,800),new Color(.02f,.04f,.1f,.35f));
   Sheet(new Rect(350,310,500,132),paper);
   Type(new Rect(365,325,470,50),entryPhase==EntryPhase.Loading?"正在读取出战队伍…":"正在进入关卡…",25,navy);
   Type(new Rect(365,380,470,38),"请稍候，已保留当前队伍",18,sky);
  }else if(entryPhase==EntryPhase.Failed){
   Fill(new Rect(0,0,1200,800),new Color(.02f,.04f,.1f,.55f));
   Sheet(new Rect(290,245,620,280),paper);Fill(new Rect(298,253,604,48),sky);
   Type(new Rect(300,253,600,48),"无法进入关卡",26,Color.white);
   bool activeConflict=entryError!=null&&entryError.Contains("已有保存的战斗");
   string reason=entryError!=null&&(activeConflict||entryError.Contains("通关阵容")||entryError.Contains("词卡")||entryError.Contains("Anki")||entryError.Contains("牌组"))?entryError:"连接或战斗准备未完成。所选队伍已保留，可重试原请求。";
   Type(new Rect(320,320,560,100),reason,20,navy);
   if(Tile(new Rect(320,444,260,53),"返回关卡"))LeaveFormation();
   bool cardsUnavailable=entryError!=null&&(entryError.Contains("不足")||entryError.Contains("未配对")||entryError.Contains("没有可用词卡"))&&(entryError.Contains("词卡")||entryError.Contains("笔记")||entryError.Contains("Anki"));
   if(Tile(new Rect(620,444,260,53),activeConflict?"继续已保存的战斗":cardsUnavailable?"查看词卡设置":"重试",true)){
    if(activeConflict){LeaveFormation();ResumeExpedition();}
    else if(cardsUnavailable){LeaveFormation();OpenStudyScope(false);}
    else if(formationDraft==null)StartCoroutine(LoadEntryParty());else StartCoroutine(CommitFormationAndChallenge());
   }
  }
 }
 IEnumerator RunFormationReferenceQA(){
  if(!qaDemoSource||session!=null){Application.Quit(2);yield break;}
  InitBattlePresentation();Visit("角色");while(busy)yield return null;
  OpenMember(0);culturePage=2;EnsureFormationDraft();
  var ids=Roster().Take(6).Select(m=>(string)m["character_id"]).ToArray();
  if(ids.Length<6){Application.Quit(3);yield break;}
  foreach(var size in new[]{new Vector2Int(1280,800),new Vector2Int(1024,768)}){
   Screen.SetResolution(size.x,size.y,false);yield return new WaitForSecondsRealtime(.5f);
   for(int count=0;count<=5;count++){
    formationDraft=ids.Take(count).ToList();formationSelected=-1;
    if(count==5&&ToggleFormationMember(ids[5])){Application.Quit(4);yield break;}
    yield return CultureCapture(count,size.x+"x"+size.y+"-formation");
    if(count>0){
     yield return SaveDesk("party",new JObject{["members"]=new JArray(formationDraft),["revision"]=formationRevision,["request_id"]=Guid.NewGuid().ToString("N")});
     if(notice!=""||Party().Length!=count){Application.Quit(5);yield break;}
     EnsureFormationDraft();
    }
   }
  }
  formationDraft=ids.Take(3).ToList();
  ToggleFormationMember(ids[1]);if(formationDraft.Contains(ids[1])||formationDraft.Count!=2){Application.Quit(6);yield break;}
  ToggleFormationMember(ids[1]);if(formationDraft.Distinct().Count()!=3){Application.Quit(7);yield break;}
  formationDraft=null;EnsureFormationDraft();if(FormationChanged()||formationDraft.Count!=5){Application.Quit(8);yield break;}
  if(FormationColumn(0)!=4||FormationColumn(4)!=0||session!=null){Application.Quit(9);yield break;}
  System.IO.File.WriteAllText(System.IO.Path.Combine(qaCaptureDirectory,"pages-ok.txt"),"PASS: 0..5 layout; 1..5 save/reload; sixth rejected; toggle/dedup; reset; front-right slots; no battle.");
  Application.Quit();
 }
}
