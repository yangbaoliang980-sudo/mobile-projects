using System;
using System.Linq;
using Newtonsoft.Json.Linq;
using UnityEngine;

public partial class Brigade {
 Texture2D wave;
 bool inRecordList;
 JObject reportCard;
 bool reportForgotten,reportFaces;
 void DrawStudyRecordFaces(string front,string back,Action close){
  Fill(new Rect(0,0,1200,800),new Color(.03f,.05f,.1f,.73f));
  Sheet(new Rect(225,132,750,536),paper);
  Type(new Rect(256,147,688,46),"词卡回顾 · 只读",26,navy);
  Type(new Rect(266,205,668,26),"正面",17,sky,TextAnchor.MiddleLeft);
  Type(new Rect(266,236,390,86),front??"词面未记录",21,navy,TextAnchor.UpperLeft,true);
  Type(new Rect(266,338,668,26),"反面",17,sky,TextAnchor.MiddleLeft);
  string reply=back??historyFallback;
  Type(new Rect(266,373,390,206),string.IsNullOrWhiteSpace(reply)?"这条历史记录未保存反面。":reply,20,navy,TextAnchor.UpperLeft,true);
  DrawHistoryMedia();
  if(Tile(new Rect(458,595,284,45),"返回记录",true)){CloseHistoryMedia();close();}
 }
 void RecordsRoom(){
  bool report=tab=="学习报告";
  if(!wave)wave=ContentTexture("Lobby/wave");
  if(!report&&HudButton(new Rect(930,24,235,48),"返回设置"))OpenSettingsHub();
  if(report&&CanReturnToStudyScope&&HudButton(new Rect(930,24,235,48),"返回牌组检查")){ReturnToStudyScope();return;}
  Header(tab,report?"学习回顾   /   REPORT":"旅团档案   /   STORAGE");
  Sheet(new Rect(34,114,315,535),paper);
  UiTexture(new Rect(48,129,287,157),report?wave:chapter,ScaleMode.ScaleAndCrop);
  Type(new Rect(52,308,278,43),report?(reportDay==null?"今日研习":"当日研习"):"存档管理",29,navy);
  SectionDivider(new Rect(91,363,198,17));
  bool canCreate=(bool?)view?["can_create"]!=false;
  Type(new Rect(57,394,269,80),report?(view==null?"读取报告中…":(string)view["day"]+"\n按北京时间统计"):!canCreate?"当前进度无法读取。\n仅可核对已有备份。":"为当前旅团进度创建备份，\n或核对已有备份。",19,sky);
  if(!report&&canCreate&&Tile(new Rect(58,545,267,65),"创建当前备份",true,view!=null)){confirmBackup=null;Submit("backup",new JObject());}
  if(report&&Tile(new Rect(58,471,267,45),"开始独立到期复习",true,!busy))OpenReviewDesk();
  if(report&&Tile(new Rect(58,521,267,45),(bool?)view?["demo"]==true?"查看示例牌组到期卡":"查看当前牌组到期卡",false,!busy)){
   if(CanReturnToStudyScope)ReturnToStudyScope();else OpenStudyScope(false);
  }
  if(report&&reportDay!=null&&Tile(new Rect(58,571,267,45),"回到今天",false,!busy))Visit("学习报告");
  Sheet(new Rect(373,114,791,535),paper);
  Type(new Rect(403,131,555,55),report?"词卡研习记录":"备份目录",27,navy,TextAnchor.MiddleLeft);
  if(view==null){if(!busy&&Tile(new Rect(570,347,360,58),"重新读取"))SetTab(tab);return;}
  // These lists already use the page GUI matrix, so keep skin sizes in logical pixels.
  var previousSkin=GUI.skin;
  ArchiveScrollSkin(1);
  GUI.skin=archiveScrollSkin;
  if(report)ReportList();else BackupList();
  GUI.skin=previousSkin;
 }
 JArray measuredCards;
 float[] rowOffsets;
 void MeasureReportRows(JArray cards){
  if(ReferenceEquals(measuredCards,cards))return;
  measuredCards=cards;
  var style=new GUIStyle(label){fontSize=21,wordWrap=true,richText=false};
  rowOffsets=new float[cards.Count+1];
  for(int i=0;i<cards.Count;i++){
   float height=style.CalcHeight(new GUIContent((string)cards[i]["word"]),412);
   rowOffsets[i+1]=rowOffsets[i]+Mathf.Max(54,Mathf.Ceil(height))+6;
  }
 }
 void ReportList(){
  string[] keys={"attempts","cards","repeats","needs_practice"},captions={"复习次数","不同词卡","重复复习","末次忘记／困难"};
  for(int i=0;i<keys.Length;i++){
   float x=404+i*183;Fill(new Rect(x,200,172,84),i==3?new Color(.96f,.89f,.79f):new Color(.87f,.92f,.94f));
   Type(new Rect(x,205,172,43),view[keys[i]].ToString(),29,navy);Type(new Rect(x,248,172,27),captions[i],16,sky);
  }
  if(view["days"] is JArray days){
   int index=0;
   foreach(var day in days){
    if(index>=5)break;
    string date=(string)day["day"];
    string caption=date.Substring(5)+"  ·  "+day["attempts"]+" 次";
    if(Tile(new Rect(405+index*145,297,138,39),caption,date==(string)view["day"],!busy)){
     reportCard=null;Visit("学习报告",date);return;
    }
    index++;
   }
  }
  if((string)view["day"] is string currentDay&&DateTime.TryParseExact(currentDay,"yyyy-MM-dd",System.Globalization.CultureInfo.InvariantCulture,System.Globalization.DateTimeStyles.None,out var dateValue)){
   if(Tile(new Rect(405,342,164,33),"‹ 前一天",false,!busy)){reportCard=null;Visit("学习报告",dateValue.AddDays(-1).ToString("yyyy-MM-dd"));return;}
   if(Tile(new Rect(576,342,164,33),"后一天 ›",false,!busy&&currentDay!=DateTimeOffset.UtcNow.ToOffset(TimeSpan.FromHours(8)).ToString("yyyy-MM-dd"))){reportCard=null;Visit("学习报告",dateValue.AddDays(1).ToString("yyyy-MM-dd"));return;}
  }
  var sources=view["sources"];
  if(sources!=null)Type(new Rect(750,342,374,33),"主线 "+sources["adventure"]+" · 黎明界 "+sources["dawn"]+
   " · 独立 "+sources["independent"]+" · 卡牌对决 "+((int?)sources["duel"]??0),14,sky,TextAnchor.MiddleRight);
  if(Tile(new Rect(943,297,182,37),reportForgotten?"显示全部词卡":"只看忘记",reportForgotten,!busy)){
   reportForgotten=!reportForgotten;deskScroll=Vector2.zero;
  }
  var cards=(JArray)view["items"];
  if(reportForgotten){
   if(!ReferenceEquals(reportFilterSource,cards)){
    reportFilterSource=cards;
    reportFilterCards=new JArray(cards.Where(card=>(int?)card["forgotten"]>0));
   }
   cards=reportFilterCards;
  }
  if(cards.Count==0){Type(new Rect(430,400,676,130),"当天没有评分记录",20,sky);return;}
  MeasureReportRows(cards);
  Rect list=new Rect(405,385,725,233);deskScroll=GUI.BeginScrollView(list,deskScroll,new Rect(0,0,700,rowOffsets[cards.Count]));
  inRecordList=true;
  int first=Array.BinarySearch(rowOffsets,deskScroll.y);
  if(first<0)first=Mathf.Max(0,~first-1);
  for(int i=first;i<cards.Count && rowOffsets[i]<deskScroll.y+list.height;i++){
   var card=cards[i];float y=rowOffsets[i],height=rowOffsets[i+1]-y-6;Fill(new Rect(0,y,700,height),i%2==0?new Color(.93f,.94f,.91f):paper);
   Type(new Rect(14,y,412,height),(string)card["word"],21,navy,TextAnchor.MiddleLeft,true);
   Type(new Rect(438,y,116,height),card["attempts"]+" 次",18,navy);
   int forgotten=(int?)card["forgotten"]??0;
   Type(new Rect(560,y,135,height),forgotten>0?"忘记 "+forgotten+" 次 ›":"评分详情 ›",17,sky);
   if(reportCard==null&&UiButton(new Rect(0,y,700,height),new GUIContent("","查看该词卡的评分记录"),GUIStyle.none))reportCard=(JObject)card;
  }
  inRecordList=false;
  GUI.EndScrollView();
 }
 JArray reportFilterSource,reportFilterCards;
 void DrawReportCard(){
  var backKey=Event.current;
  if(backKey.type==EventType.KeyDown&&BackShortcut(backKey)){
   if(reportFaces){reportFaces=false;CloseHistoryMedia();}else reportCard=null;
   backKey.Use();return;
  }
  if(reportFaces){
   DrawStudyRecordFaces((string)(reportCard["front_display"]??reportCard["word"]),
    (string)reportCard["back_display"],()=>reportFaces=false);
   return;
  }
  Fill(new Rect(0,0,1200,800),new Color(.05f,.09f,.18f,.7f));
  Sheet(new Rect(252,235,696,330),paper);
  Type(new Rect(280,255,640,62),(string)reportCard["word"],25,navy);
  Type(new Rect(280,330,640,65),"当日 "+reportCard["attempts"]+" 次评分，忘记 "+reportCard["forgotten"]+" 次。\n"+((bool?)view?["demo"]==true?"当前到期来自旅团示例牌组。":"当前到期以所选资料库为准。"),19,sky);
  string last="";var rows=reportCard["records"] as JArray;
  if(rows!=null&&rows.Count>0){
   var rating=rows[rows.Count-1];
   last=JournalRating((int?)rating["rating"]);
   if((string)rating["source"]=="duel"){
    bool? demo=(bool?)rating["demo"];
    last+=" · 卡牌对决"+(demo==true?" · 示例牌组":demo==false?" · Anki":"");
   }
  }
  Type(new Rect(280,405,640,43),"当日末次评分  "+last,21,navy);
  if(Tile(new Rect(302,478,281,49),"返回学习报告"))reportCard=null;
  if(Tile(new Rect(616,478,281,49),"回顾词卡",true,!busy)&&reportCard!=null){
   reportFaces=true;OpenHistoryMedia(reportCard["card_id"],reportCard["scope"]);
  }
 }
 void BackupList(){
  var rows=(JArray)view["rows"];Type(new Rect(929,140,195,37),"共 "+rows.Count+" 份备份",17,sky);
  if(rows.Count==0){Type(new Rect(432,291,675,160),(bool?)view["can_create"]==false?"当前存档没有可供核对的备份。":"尚未创建备份\n点击左侧按钮，保存当前旅团进度。",20,sky);return;}
  var list=new Rect(402,202,733,407);deskScroll=GUI.BeginScrollView(list,deskScroll,new Rect(0,0,704,rows.Count*99));
  inRecordList=true;
  for(int i=0;i<rows.Count;i++){
   var row=rows[i];string key=(string)row["key"];float y=i*99;bool valid=row.Value<bool>("valid"),selected=key==confirmBackup;
   Fill(new Rect(0,y,704,89),selected?new Color(.85f,.92f,.96f):new Color(.92f,.93f,.90f));
   var stamp=key.Split('-')[0];long nanos;string when=long.TryParse(stamp,out nanos)&&nanos>0?DateTimeOffset.FromUnixTimeMilliseconds(nanos/1000000).LocalDateTime.ToString("yyyy-MM-dd  HH:mm:ss"):key;
   Type(new Rect(12,y+5,435,36),when,21,navy,TextAnchor.MiddleLeft);
   Type(new Rect(12,y+42,482,38),(string)(row["error"]??row["progress"]),16,sky,TextAnchor.MiddleLeft);
   if(Tile(new Rect(502,y+17,187,55),valid?"选择恢复":"无法恢复",false,valid))confirmBackup=key;
  }
  inRecordList=false;
  GUI.EndScrollView();
 }
 void DrawBackupConfirmation(){
  if(Event.current.type==EventType.KeyDown&&BackShortcut(Event.current)){confirmBackup=null;Event.current.Use();return;}
  Fill(new Rect(0,0,1200,800),new Color(.03f,.05f,.11f,.66f));
  Sheet(new Rect(260,200,680,380),paper);
  Type(new Rect(290,220,620,50),"恢复旅团存档",27,navy);
  Type(new Rect(304,290,592,150),"将使用所选备份替换当前旅团进度。\n确认前请先保留当前进度的备份。\n\n取消或按 Esc 返回，不执行恢复。",20,navy);
  if(Tile(new Rect(306,478,250,58),"取消",false)){confirmBackup=null;return;}
  if(Tile(new Rect(644,478,250,58),"确认恢复",true,!busy)){
   string key=confirmBackup;confirmBackup=null;Submit("restore",new JObject{["key"]=key});
  }
 }
}
