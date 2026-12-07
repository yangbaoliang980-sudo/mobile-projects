using System.Collections;
using System.Linq;
using Newtonsoft.Json.Linq;
using UnityEngine;

public partial class Brigade {
 bool companionSheet,companionLoading;
 bool? companionEnabled;
 int companionStory;
 string companionError;
 Texture2D companionPortrait;
 Texture2D CompanionPortrait(){
  if(!companionPortrait)companionPortrait=ContentTexture("Companions/yandeng");
  return companionPortrait;
 }
 void OpenCompanion(){
  companionSheet=true;companionStory=0;companionEnabled=null;
  StartCoroutine(LoadCompanion(null));
 }
 IEnumerator LoadCompanion(bool? activate){
  companionLoading=true;companionError=null;
  string prior=notice;notice="";
  var request=Op("companion");
  if(activate.HasValue)request["enabled"]=activate.Value;
  yield return Fetch("studyAdventure",request,j=>companionEnabled=(bool?)j["enabled"]);
  companionError=notice;notice=prior;companionLoading=false;
 }
 void DrawCompanion(){
  LobbyArt();
  Sheet(new Rect(46,42,1108,718),paper);
  Fill(new Rect(58,54,1084,50),new Color(.4f,.18f,.24f));
  Type(new Rect(72,54,1056,50),"砚灯 · 巡夜制灯人",29,Color.white);
  var art=CompanionPortrait();
  if(art)UiTexture(new Rect(72,111,427,574),art,ScaleMode.ScaleToFit,true);
  Type(new Rect(525,122,590,62),"「灯不必照得远，先照清你脚下这一格。」",24,navy,TextAnchor.MiddleLeft);
  if(Tile(new Rect(529,199,180,43),"协战技能",companionStory==0))companionStory=0;
  if(Tile(new Rect(724,199,180,43),"夜纸",companionStory==1))companionStory=1;
  if(Tile(new Rect(919,199,180,43),"补灯",companionStory==2))companionStory=2;
  Sheet(new Rect(525,259,583,315),new Color(.93f,.89f,.84f));
  string[] titles={"纸灯护符","夜纸 · 阶下的墨","补灯 · 观测台的雨"};
  string[] text={
   "每场主线冒险一次。首位队员完成一次普通词卡行动后，砚灯为仍在战的最前排队员提供 12 点护盾，受护盾上限影响。\n\n协战设置从下一场冒险生效。砚灯在场外支援，无需占用编队位置。",
   "中央广场的阶缝里卡着一页纸。队伍只认得箭头，砚灯却把折灯横过来，让光贴着纸面走。另一行墨迹从纤维里浮起来：箭尾缺了一笔。\n\n脚步声追到阶下时，她把画错的路线折成纸罩，为最前面的队员挡住了碎石，没让他回头。",
   "观测塔破封时，雨打进裂开的窗框。砚灯拆下自己灯上的最后一张干纸，把那一笔补回塔基的刻痕。指针终于从墙里弹了出来。\n\n她只留了半片纸罩，却把开裂的一面朝向自己。回营路上，有人问灯为什么还没熄。她把灯递过去：“你已经走到这一格了。”"
  };
  Type(new Rect(546,273,544,61),titles[companionStory],27,navy,TextAnchor.MiddleLeft);
  Type(new Rect(549,341,539,211),text[companionStory],20,navy,TextAnchor.UpperLeft);
  if(!string.IsNullOrEmpty(companionError))Type(new Rect(545,574,551,35),companionError,17,rose);
  if(companionStory==0){
   if(Tile(new Rect(532,617,350,53),companionLoading?"读取中…":companionEnabled==true?"协战已开启 · 点击停用":companionEnabled.HasValue?"启用下一场协战":"重试读取",true,!companionLoading))
    StartCoroutine(LoadCompanion(companionEnabled.HasValue?!companionEnabled.Value:(bool?)null));
  }else if(Tile(new Rect(532,617,270,53),"跳过故事"))companionStory=0;
  if(Tile(new Rect(866,688,238,46),"返回角色一览",false,!companionLoading))companionSheet=false;
  if(!companionLoading&&Event.current.type==EventType.KeyDown&&BackShortcut(Event.current)){
   if(companionStory!=0)companionStory=0;
   else companionSheet=false;
   Event.current.Use();
  }
 }
 void DrawCompanionTrigger(Frame frame){
  var effect=frame.companion;
  var unit=frame.units.FirstOrDefault(v=>v.unit_id==effect.target);
  var box=new Rect(20,99,261,37);
  HudPlate(box,gold);
  Type(box,effect.used&&unit!=null?"纸灯护符 · "+CharacterTitle(unit)+" +"+effect.amount+" 盾":"砚灯 · 纸灯护符待触发",15,navy);
 }
}
