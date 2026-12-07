using System;
using System.Collections;
using System.Linq;
using Newtonsoft.Json.Linq;
using UnityEngine;

public partial class Brigade {
 enum HomePanel { None, Calendar, Missions, Wallet, Display, Resources }
 HomePanel homePanelKind;
 string reportDay;
 DateTime calendarMonth;
 JObject todayReport;
 JObject calendarReport;
 int walletPage;
 static DateTime StudyToday {get{return DateTime.UtcNow.AddHours(8).Date;}}
 void OpenHomePanel(HomePanel panel){
  homePanelKind=panel;walletPage=0;
  if(panel==HomePanel.Display)BeginHomeBoard();
  calendarMonth=new DateTime(StudyToday.Year,StudyToday.Month,1);
  if(panel==HomePanel.Wallet)StartCoroutine(RefreshWallet());
  if(panel==HomePanel.Calendar){calendarReport=null;StartCoroutine(ReadCalendarDates());}
  if(panel==HomePanel.Missions){todayReport=null;StartCoroutine(ReadDailyMissions());}
 }
 IEnumerator RefreshWallet(){
  busy=true;notice="";
  yield return Fetch("state",null,j=>residenceState=j);
  if(notice=="" && (int?)residenceState?["learning_view"]?["pending"]>0 && string.IsNullOrEmpty((string)residenceState?["native_history"]?["held"])){
   yield return Fetch("native",new JObject(),j=>{});
   if(notice=="")yield return Fetch("state",null,j=>residenceState=j);
  }
  busy=false;
 } IEnumerator ReadDailyMissions(){
  busy=true;notice="";var request=Op("learningReport");request["adventure_only"]=true;
  yield return Fetch("studyAdventure",request,j=>todayReport=j);busy=false;
 }
 IEnumerator ReadCalendarDates(){
  busy=true;notice="";
  yield return Fetch("studyAdventure",Op("learningReport"),j=>calendarReport=j);
  busy=false;
 }
 IEnumerator ChooseHomeMember(int hero){
  busy=true;notice="";
  yield return Fetch("homeMember",new JObject{["member"]=Skins[hero].member},j=>{
   residenceState["home_member"]=j["member"];previousHero=homeHero;homeHero=hero;heroChanged=kyaruStarted=Now;homePanelKind=HomePanel.None;
  });busy=false;
 }
 void OpenDay(DateTime day){homePanelKind=HomePanel.None;Visit("学习报告",day.ToString("yyyy-MM-dd",System.Globalization.CultureInfo.InvariantCulture));}
 void DrawHomePanel(){
  using(var studioGroup=UiGroup(new Rect(12,18,1176,716),"主页浮层")){
   if(studioGroup!=null&&!studioGroup.visible)return;
  if(homePanelKind==HomePanel.None)return;
  if(homePanelKind==HomePanel.Display){DrawHomeBoard();return;}
  var e=Event.current;
  if(e.type==EventType.KeyDown&&BackShortcut(e)&&!busy){homePanelKind=HomePanel.None;e.Use();return;}
  Fill(new Rect(0,0,1200,800),new Color(.025f,.035f,.08f,.68f));Sheet(new Rect(186,65,828,665),paper);
  Fill(new Rect(193,73,814,51),sky);
  string name=homePanelKind==HomePanel.Calendar?"研习日历":homePanelKind==HomePanel.Wallet?"训练代币明细":homePanelKind==HomePanel.Missions?"今日研习任务":homePanelKind==HomePanel.Resources?"成长材料":"看板与设置";
  Type(new Rect(203,75,794,48),name,26,Color.white);
  if(homePanelKind==HomePanel.Calendar){
   Type(new Rect(350,138,500,49),calendarMonth.ToString("yyyy 年 MM 月"),23,navy);
   if(Tile(new Rect(231,140,119,46),"上月",false,calendarMonth.Year>1))calendarMonth=calendarMonth.AddMonths(-1);
   if(Tile(new Rect(841,140,119,46),"下月",false,calendarMonth.AddMonths(1)<=StudyToday))calendarMonth=calendarMonth.AddMonths(1);
   for(int i=0;i<7;i++)Type(new Rect(222+i*108,209,100,32),"一二三四五六日"[i].ToString(),18,sky);
   int offset=((int)calendarMonth.DayOfWeek+6)%7;
   for(int d=1;d<=DateTime.DaysInMonth(calendarMonth.Year,calendarMonth.Month);d++){
    int pos=offset+d-1;var date=calendarMonth.AddDays(d-1);
    string dateKey=date.ToString("yyyy-MM-dd");
    var row=(calendarReport?["days"] as JArray)?.FirstOrDefault(day=>(string)day["day"]==dateKey);
    string caption=d.ToString()+(row==null?"":"  ·"+row["attempts"]);
    if(Tile(new Rect(222+(pos%7)*108,254+(pos/7)*59,98,49),caption,date==StudyToday,date<=StudyToday&&!busy)){OpenDay(date);return;}
   }
  }else if(homePanelKind==HomePanel.Missions){
   Type(new Rect(231,128,734,43),"任务只统计冒险中的评分。Anki 配对复习入账请在「训练代币明细」查看。",18,navy);
   if(todayReport==null)Type(new Rect(248,251,704,88),busy?"正在读取学习记录":notice,19,navy);
   else{
    int[] values={(int)todayReport["attempts"],(int)todayReport["cards"],(int)todayReport["first_recalled"]};
    string[] names={"完成四次评分","复习四张不同词卡","首次回想起一张词卡"};
    int[] goals={4,4,1};
    for(int i=0;i<3;i++){
     var area=new Rect(233,176+i*122,734,104);Sheet(area,paper);
     Type(new Rect(253,area.y+12,416,44),names[i],22,navy,TextAnchor.MiddleLeft);
     Meter(new Rect(254,area.y+69,417,9),values[i]/(float)goals[i],mint);
     Type(new Rect(663,area.y+15,110,42),Math.Min(values[i],goals[i])+" / "+goals[i],19,sky);
     bool done=values[i]>=goals[i];
     if(Tile(new Rect(792,area.y+24,151,50),done?"查看记录":"前往冒险")){homePanelKind=HomePanel.None;Visit(done?"学习报告":"冒险");}
    }
   }
  }else if(homePanelKind==HomePanel.Wallet){
   if(busy||notice!=""){
    Type(new Rect(250,250,700,110),busy?"正在核对复习入账…":"未能核对复习记录",22,navy);
    if(!busy&&Tile(new Rect(486,425,228,56),"重新核对"))StartCoroutine(RefreshWallet());
   }else{
   DrawTrainingToken(new Rect(434,161,32,32));
   Type(new Rect(477,146,480,65),"当前持有   "+(residenceState?["economy"]?["balance"]?.ToString()??"—"),26,navy,TextAnchor.MiddleLeft);
   if(!string.IsNullOrEmpty((string)residenceState?["native_history"]?["held"]))
    Type(new Rect(228,535,744,29),"配对资料库已隔离，后续复习入账暂停。已确认的余额保留。",18,navy);
   var completed=residenceState?["nav"]?["completed"] as JObject;
   var entries=completed?.Properties().Where(x=>(string)x.Value["result"]?["outcome"]=="WIN").Reverse().ToArray();
   var learning=residenceState?["learning_view"];
   int credited=(int?)learning?["gross_credited"]??0, revoked=(int?)learning?["revoked_unspent"]??0;
   int reconciliation=(int?)learning?["reconciliation"]??0;
   if(reconciliation>0)Type(new Rect(238,201,724,32),"撤销复习：已消费 "+reconciliation+" 枚待核对，培养保留，无需补款。",18,navy);
   else Type(new Rect(238,196,724,32),"每关首通代币只发一次，跨日不重置；重打按关卡规则，复习另记。",16,sky);
   int studyRows=(credited>0?1:0)+(revoked>0?1:0);
   if(studyRows==0&&(entries==null||entries.Length==0))Type(new Rect(250,300,700,77),"还没有复习或远征代币入账",22,navy);
   else{
    const int perPage=5;
    int count=studyRows+(entries?.Length??0);
    for(int i=walletPage*perPage;i<Math.Min(count,(walletPage+1)*perPage);i++){
     string source,amount;
     if(i<studyRows){
      bool reversal=revoked>0&&i==studyRows-1;
      source=reversal?"复习撤销（累计收回）":"复习入账（累计）";
      amount=reversal?"−"+revoked:"+"+credited;
     }else{
      var row=entries[i-studyRows].Value;
      int stage=Array.FindIndex(stages??Array.Empty<Stage>(),x=>x.stage_id==(string)row["result"]?["stage_id"]);
      source=stage<0?"历史冒险":StageName(stage);
      string decision=(string)row["decision"];
      string purpose=decision=="FIRST_CLEAR"?"首通":decision=="REPEAT_DISABLED"?"重打无代币":"重打";
      string stamp=DateTimeOffset.TryParse((string)row["settled_at"],out var when)?when.ToOffset(TimeSpan.FromHours(8)).ToString("MM-dd HH:mm"):"时间未记录";
      source+=" · "+purpose+" · "+stamp;amount="+"+((int?)row["credited"]??0);
     }
     int y=232+(i%perPage)*62;
     Type(new Rect(250,y,520,55),source,20,navy,TextAnchor.MiddleLeft);
     Type(new Rect(774,y,150,55),amount,21,sky);
    }
    if(count>perPage){
     if(Tile(new Rect(350,563,160,48),"上一页",false,walletPage>0))walletPage--;
     if(Tile(new Rect(690,563,160,48),"下一页",false,(walletPage+1)*perPage<count))walletPage++;
    }
   }
   }
  }else if(homePanelKind==HomePanel.Resources){
   var materials=playerProfile?["materials"] as JArray;
   Type(new Rect(230,140,740,45),"当前持有 · 用于角色培养与装备制作",22,navy);
   if(materials!=null)for(int i=0;i<materials.Count&&i<6;i++){
    var item=materials[i];float y=207+i*62;
    Type(new Rect(255,y,480,48),(string)item["name"],22,navy,TextAnchor.MiddleLeft);
    Type(new Rect(745,y,190,48),((int?)item["amount"]??0).ToString(),24,sky,TextAnchor.MiddleRight);
   }
   if(Tile(new Rect(390,570,420,48),"前往角色培养")){homePanelKind=HomePanel.None;Visit("角色");}
  }else{
   Type(new Rect(220,138,760,42),"选择下次启动时展示的角色",20,navy,TextAnchor.MiddleLeft);
   for(int i=0;i<Skins.Length-1;i++){
    int k=i;float x=260+i%4*177,y=184+i/4*156;FaceBox(new Rect(x,y,100,106),k);
    bool selected=(string)residenceState?["home_member"]==Skins[k].member;
    if(Tile(new Rect(x-20,y+104,143,42),heroNames[k],selected))StartCoroutine(ChooseHomeMember(k));
   }
   if(Tile(new Rect(228,535,744,50),"打开统一设置"))OpenSettingsHub();

  }
  bool display=homePanelKind==HomePanel.Display;
  if(Tile(new Rect(472,display?680:634,256,display?46:62),"关闭",false,!busy))homePanelKind=HomePanel.None;
  }
 }
}
