using System.Collections;
using System.Linq;
using Newtonsoft.Json.Linq;
using UnityEngine;

public partial class Brigade {
 Texture2D configButtonIdle;
 GUIStyle configChoiceStyle;
 bool ConfigChoice(string text,bool selected,float height,float width=0){
  if(configChoiceStyle==null){
   configChoiceStyle=new GUIStyle(button);
   configChoiceStyle.normal.background=configChoiceStyle.hover.background=configChoiceStyle.active.background=configChoiceStyle.focused.background=mapAction;
   configChoiceStyle.normal.textColor=configChoiceStyle.hover.textColor=configChoiceStyle.active.textColor=configChoiceStyle.focused.textColor=Color.white;
  }
  configChoiceStyle.font=button.font;configChoiceStyle.fontSize=button.fontSize;configChoiceStyle.border=button.border;
  var style=selected?configChoiceStyle:button;
  return LayoutAction(text,style,height,width);
 }
 bool LayoutAction(string text,GUIStyle style,float height,float width=0){
  style.font=UiFontFor(text);
  var content=new GUIContent(text);
  Rect rect=width>0?GUILayoutUtility.GetRect(content,style,GUILayout.Height(height*layoutHeightScale),GUILayout.Width(width*layoutWidthScale)):
   GUILayoutUtility.GetRect(content,style,GUILayout.Height(height*layoutHeightScale));
  bool available=GUI.enabled&&!busy;
  bool hovered=available&&rect.Contains(Event.current.mousePosition);
  bool pressed=hovered&&Input.GetMouseButton(0);
  var previousBackground=GUI.backgroundColor;
  bool previousEnabled=GUI.enabled;
  GUI.enabled=available;
  GUI.backgroundColor=previousBackground*(available?(pressed?new Color(.78f,.86f,.96f):hovered?new Color(.93f,.97f,1):Color.white):new Color(.70f,.72f,.76f));
  bool clicked=UiButton(rect,content,style);
  GUI.backgroundColor=previousBackground;GUI.enabled=previousEnabled;
  return clicked;
 }
 GUISkin archiveScrollSkin;
 Texture2D ArchiveScrollColor(Color color){
  var texture=new Texture2D(1,1,TextureFormat.RGBA32,false);
  texture.SetPixel(0,0,color);texture.Apply(false,true);return texture;
 }
 void ArchiveScrollSkin(float scale){
  if(!archiveScrollSkin){
   archiveScrollSkin=Instantiate(GUI.skin);
   var track=archiveScrollSkin.verticalScrollbar;
   track.border=new RectOffset();track.padding=new RectOffset(2,2,2,2);
   track.normal.background=track.hover.background=track.active.background=ArchiveScrollColor(new Color(.84f,.88f,.92f));
   var thumb=archiveScrollSkin.verticalScrollbarThumb;
   thumb.border=new RectOffset();thumb.margin=new RectOffset();thumb.padding=new RectOffset();
   thumb.normal.background=ArchiveScrollColor(sky);
   thumb.hover.background=ArchiveScrollColor(new Color(.31f,.59f,.85f));
   thumb.active.background=ArchiveScrollColor(navy);
   thumb.fixedHeight=thumb.fixedWidth=0;thumb.stretchWidth=true;
   archiveScrollSkin.verticalScrollbarUpButton=new GUIStyle();
   archiveScrollSkin.verticalScrollbarDownButton=new GUIStyle();
   var input=archiveScrollSkin.textField;
   input.border=new RectOffset();
   input.normal.background=input.hover.background=ArchiveScrollColor(new Color(.90f,.94f,.98f));
   input.focused.background=input.active.background=ArchiveScrollColor(new Color(.77f,.87f,.98f));
   input.normal.textColor=input.hover.textColor=input.focused.textColor=input.active.textColor=navy;
  }
  archiveScrollSkin.verticalScrollbar.fixedWidth=Mathf.Max(16,16*scale);
  var padding=archiveScrollSkin.textField.padding;
  padding.left=padding.right=Mathf.RoundToInt(10*scale);
  padding.top=padding.bottom=Mathf.RoundToInt(4*scale);
 }
 float configSavedAt=-10;
 int chosenStage,configPage;JObject detail;Texture2D cranes,ridge;
 string[] places={"中央广场","观测塔"},sections={"牌组与详情","战斗正反面字段","账户与同步","Anki 搜索与抽卡"};
 void Atlas(){DrawQuest();}
 IEnumerator JournalQuery(JObject query,bool page){
  busy=true;notice="";yield return Fetch("studyAdventure",query,j=>{if(page){view=j;detail=null;}else detail=j;deskScroll=Vector2.zero;});busy=false;
 }
 string Outcome(string o){return o=="WIN"?"胜利":o=="LOSS"?"战败":o=="ABORTED"?"已退出":"进行中";}
 static string JournalRating(int? rating){return rating switch {1=>"忘记",2=>"困难",3=>"良好",4=>"简单",_=>"评分未记录"};}
 int journalRound;
 void Journal(){
  if(detail!=null){
   if(Btn("‹  返回远征目录")){detail=null;journalRound=0;deskScroll=Vector2.zero;return;}
   int totalRounds=Mathf.Max(1,(int?)detail["frame"]?["turn"]??1);
   string state=(bool?)detail["closed"]==true&&(string)detail["frame"]["outcome"]=="ONGOING"?"已结束":Outcome((string)detail["frame"]["outcome"]);
   TextLine(((string)detail["label"]??"本场")+" · 第 "+totalRounds+" 回合 · "+state);
   if(Btn(journalRound==0?"筛选回合 · 全部 ›":"筛选回合 · 第 "+journalRound+" 回合 ›"))journalRound=(journalRound+1)%(totalRounds+1);
   foreach(var token in detail["log"]){
    var row=token as JObject;
    var turn=(row?["before"] as JObject)?["turn"];
    var word=(row?["card"] as JObject)?.Value<string>("summary");
    var rating=row?["rating"];
    if(journalRound!=0&&(int?)turn!=journalRound)continue;
    string round=turn?.Type==JTokenType.Integer?"第 "+turn+" 回合":"回合未记录";
    string actor="";var units=detail["frame"]?["units"] as JArray;
    if(units!=null&&row?["actor"]?.Type==JTokenType.String){
     var identity=units.FirstOrDefault(unit=>(string)unit["unit_id"]==(string)row["actor"]);
     if(identity!=null)actor=CharacterTitle(identity.ToObject<Unit>())+" · "+((string)row["kind"]=="ub"?"必杀":"常规行动");
    }
    TextLine(round+" · "+(string.IsNullOrWhiteSpace(word)?"词面未记录":word)+" · "+JournalRating(rating?.Type==JTokenType.Integer?(int?)rating:null)+"\n"+((string)row?["card"]?["deck"]??"牌组未记录")+(actor==""?"":" · "+actor));
   }
   return;
  }
  var rows=view["rows"] as JArray;if(rows==null||rows.Count==0){TextLine("尚无归档。开始下一场远征后，可在这里回看上一场的出牌记录。");return;}
  foreach(var r in rows){
   int index=stages==null?-1:System.Array.FindIndex(stages,stage=>stage.stage_id==(string)r["stage_id"]);
   string title=(string)r["label"]??(index>=0?StageName(index):"学习冒险");
   string state=(bool?)r["closed"]==true&&(string)r["outcome"]=="ONGOING"?"已结束":Outcome((string)r["outcome"]);
   if(Btn(title+"  /  "+state+" · "+r["cards"]+" 次评分  ›")){journalRound=0;StartCoroutine(JournalQuery(new JObject{["op"]="historyDetail",["id"]=r["id"]},false));}
  }
  if(view["before"]?.Type==JTokenType.Integer&&Btn("更早的远征"))StartCoroutine(JournalQuery(new JObject{["op"]="historyPage",["before"]=view["before"]},true));
 }
 void ArchiveDesk(){
  bool config=tab=="词卡";if(!cranes){cranes=ContentTexture("Lobby/cranes");ridge=ContentTexture("Lobby/ridge");}
  Header(config?"词卡设置":"旅团手记",config?"远征准备   /   DECK":"冒险档案   /   JOURNAL");
  if(config&&HudButton(new Rect(930,24,235,48),CanReturnToStudyScope?"返回牌组检查":"返回设置")){
   if(CanReturnToStudyScope)ReturnToStudyScope();
   else OpenSettingsHub();
   return;
  }
  bool sample=config&&configPage==1;float navWidth=sample?217:315;float editX=sample?268:373;
  Sheet(new Rect(34,114,navWidth,535),paper);UiTexture(new Rect(48,129,navWidth-28,152),config?ridge:cranes,ScaleMode.ScaleAndCrop);
  Type(new Rect(54,296,navWidth-40,45),config?"词卡工坊":"远征档案",28,navy);SectionDivider(new Rect(64,348,navWidth-60,17));
  if(config){for(int i=0;i<sections.Length;i++)if(Tile(new Rect(48,376+i*63,navWidth-28,52),sections[i],configPage==i)){configPage=i;deskScroll=Vector2.zero;}}
  else Type(new Rect(62,396,257,96),"按远征回看每一张词卡\n与每一次出手",19,sky);
  Sheet(new Rect(editX,114,sample?474:791,535),paper);Type(new Rect(editX+28,132,sample?419:520,48),config?sections[configPage]:detail==null?"远征目录":"本场出牌记录",26,navy,TextAnchor.MiddleLeft);
  var priorLabel=label;var priorButton=button;
  var pageMatrix=GUI.matrix;
  float xScale=pageMatrix.m00,yScale=pageMatrix.m11;
  GUI.matrix=Matrix4x4.identity;
  layoutHeightScale=yScale;layoutWidthScale=xScale;
  label=new GUIStyle(priorLabel){fontSize=Mathf.RoundToInt(priorLabel.fontSize*yScale)};label.normal.textColor=navy;
  button=new GUIStyle(priorButton){normal={background=gilded.normal.background,textColor=navy},border=gilded.border,fontSize=Mathf.RoundToInt(18*yScale)};button.hover.textColor=sky;
  if(config){
   if(!configButtonIdle)configButtonIdle=ContentTexture("LiveBattle/common_btn_middle_sub");
   button.border=new RectOffset(14,14,10,10);
   button.normal.background=button.hover.background=button.active.background=configButtonIdle;
   button.normal.textColor=navy;button.hover.textColor=button.active.textColor=sky;
  }
  var previousSkin=GUI.skin;ArchiveScrollSkin(xScale);GUI.skin=archiveScrollSkin;
  bool previousEnabled=GUI.enabled;
  GUILayout.BeginArea(new Rect((editX+24)*xScale,195*yScale,(sample?426:726)*xScale,(config?365:415)*yScale));GUI.enabled=previousEnabled&&!busy;deskScroll=GUILayout.BeginScrollView(deskScroll);
  if(view!=null){if(config&&cfg!=null)DrawConfig();else if(!config)Journal();}
  GUILayout.EndScrollView();GUILayout.EndArea();GUI.skin=previousSkin;GUI.matrix=pageMatrix;layoutHeightScale=layoutWidthScale=1;GUI.enabled=previousEnabled;label=priorLabel;button=priorButton;
  if(sample)DrawLiveExample();
  if(config&&Now-configSavedAt<3)Type(new Rect(sample?285:430,578,sample?180:360,45),"词卡设置已保存",19,navy);
  if(config&&view!=null&&Tile(new Rect(sample?490:860,574,sample?228:264,55),"保存词卡设置",true))Submit("studyAdventure",new JObject{["op"]="config",["counts_only"]=true,["cfg"]=cfg.DeepClone(),["source_id"]=sourceId});
 }
}

