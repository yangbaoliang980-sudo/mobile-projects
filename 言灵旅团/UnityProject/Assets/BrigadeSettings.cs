using System.IO;
using Newtonsoft.Json.Linq;
using UnityEngine;

public partial class Brigade {
 bool settingsHubOpen;
 int settingsCategory;
 string buildDetails;
 bool buildCopied;
 static readonly JObject SharedStudySettingNodes=new JObject{
  ["study-layout"]=new JObject{["text"]="共用词卡尺寸与预览 · RPG / 卡牌对决"},
  ["duel-study-layout"]=new JObject{["visible"]=false},
  ["timing-note"]=new JObject{["text"]="两个模式共用词卡尺寸、字号、内边距与背面停留。\n正反面字段请在「词卡与学习」中设置。"},
  ["hotkey-rules"]=new JObject{["text"]="RPG 战斗的四个词卡位置分开设置。\n卡牌对决只有当前一张，并使用专用评分键。\n支持单键及 Ctrl / Shift / Alt 组合键。"},
  ["hotkey-open"]=new JObject{["text"]="设置 RPG 词卡快捷键"},
  ["rating-note"]=new JObject{["text"]="RPG 的评分键只作用于屏上词卡。\n默认先翻面，答案可停留，确认后才提交评分。"}
 };
 readonly string[] settingsCategories={"词卡与学习","快捷键设置","音效与音乐","卡片与战斗节奏","主页看板","存档与关于"};
 void OpenSettingsHub(){settingsHubOpen=true;buildCopied=false;homePanelKind=HomePanel.None;dragging=null;GUIUtility.hotControl=0;}
 string ReadBuildDetails(){
  string location=Path.GetDirectoryName(Application.dataPath);
  if(Application.isEditor||string.IsNullOrEmpty(location))return "客户端  Unity 编辑器\n后端版本  未读取\n构建时间  未打包";
  string client=Path.GetFileName(location),backend="未读取",built="未读取";
  try{
   var manifest=JObject.Parse(File.ReadAllText(Path.Combine(location,"Backend","backend-manifest.json")));
   backend=(string)manifest["backend_version"]??"随包 "+client+"（旧版清单）";
   if(backend.Length>24&&manifest["backend_version"]!=null)backend=backend.Substring(0,24);
   built=(string)manifest["created"]??built;
  }catch(IOException){}catch(Newtonsoft.Json.JsonException){}
  return "客户端  "+client+"\n配套后端  "+backend+"\n构建时间  "+built+"\n内容版本  "+ManagedRevision;
 }
 void SettingsCards(int page){settingsHubOpen=false;Visit("词卡");configPage=page;deskScroll=Vector2.zero;}
 JObject SettingsTemplateData(int category,bool battle){
  var categories=new JArray();
  for(int i=0;i<settingsCategories.Length;i++)categories.Add(new JObject{["id"]=i.ToString(),["index"]=i,["name"]=settingsCategories[i]});
  string[] links={"学习牌组","卡片正面 / 反面","Anki 账户与同步","抽卡范围 / 搜索与规则"};
  string[] notes={"选择参加战斗的牌组与子牌组","配置单词、释义、声调及字段高光；查看预览","选择资料库、关联账户与同步学习记录","按搜索式筛选；查看可抽卡数量与旧版规则"};
  var anki=new JArray();
  for(int i=0;i<links.Length;i++)anki.Add(new JObject{["id"]=i.ToString(),["index"]=i,["name"]=links[i],["description"]=notes[i]});
  var choices=new JArray();
  for(int i=0;i<Skins.Length-1;i++)choices.Add(new JObject{["id"]=Skins[i].member,["index"]=i,["name"]=heroNames[i],["character"]=Skins[i].member});
  if(category==5&&buildDetails==null)buildDetails=ReadBuildDetails();
  return new JObject{
   ["category"]=category,["menu"]=categories,["categoryTitle"]=settingsCategories[category],
   ["ankiNote"]=battle?"请先保存并回营，再修改牌组、字段或账户。已有行动使用出发时的牌组。":
    HasExpedition()?"已保存的战斗继续使用出发时的牌组。新的牌组和字段设置从下一场生效。":"修改后请在对应页面点击「保存词卡设置」。",
   ["canConfigure"]=!battle&&!busy,["ankiLinks"]=anki,["heroes"]=choices,["inBattle"]=battle,
   ["fastLabel"]=FastStudyKeys?"熟手快键 · 翻面后自动提交":"手动评分 · 翻面后等待确认",
   ["bgmLabel"]=BgmEnabled?"背景音乐 · 开":"背景音乐 · 关",
   ["effectsLabel"]=BattleSoundEnabled?"学习与战斗音效 · 开":"学习与战斗音效 · 关",
   ["buildDetails"]=buildDetails,["copyLabel"]=buildCopied?"已复制构建信息":"复制构建信息",
   ["backupNote"]=battle?"请先返回营地，再备份或恢复存档。":"核对备份后再恢复。"
  };
 }
 void DrawSettingsHub(){
  if(studyLayoutPreview){DrawStudyLayoutPreview();return;}
  LobbyArt();
  var e=Event.current;
  if(e.type==EventType.KeyDown&&e.keyCode!=KeyCode.Escape&&BackShortcut(e)){CloseSettingsHub();e.Use();return;}
  DrawAuthoredTemplate("settings.hub",SettingsTemplateData(settingsCategory,!camp&&!desk),SharedStudySettingNodes);
  if(settingsCategory==1&&HudButton(new Rect(385,610,680,52),"设置卡牌对决词卡快捷键",true,18))OpenShortcuts(true);
 }
 void CloseSettingsHub(){settingsHubOpen=false;shortcutReleaseFrame=Time.frameCount+2;}
 void DrawSettingsTemplateSlider(Rect r,string key){
  string title;
  float value,min,max;
  bool level=key=="BgmVolume"||key=="EffectsVolume";
  switch(key){
   case "BgmVolume":title="背景音乐音量";value=BgmVolume;min=0;max=1;break;
   case "EffectsVolume":title="学习与战斗音量";value=EffectsVolume;min=0;max=1;break;
   case "CardBackSeconds":title="词卡评分 · 背面停留";value=BackSeconds;min=.2f;max=3;break;
   case "FinalCardPause":title="词卡评分 · 末张提交前停留";value=FinalCardPause;min=0;max=5;break;
   case "BattleMotionSpeed":title="战斗演出时长系数";value=MotionSpeed;min=.15f;max=1.5f;break;
   default:return;
  }
  string number=level?"  "+Mathf.RoundToInt(value*100)+"%":"："+value.ToString("0.00")+(key=="BattleMotionSpeed"?"（越小越快）":" 秒");
  Type(new Rect(r.x-5,r.y,r.width+5,35),title+number,20,navy,TextAnchor.MiddleLeft);
  float next=GUI.HorizontalSlider(new Rect(r.x,r.y+(level?43:50),r.width,level?30:22),value,min,max);
  if(templateDesign!=null||Mathf.Approximately(next,value))return;
  PlayerPrefs.SetFloat(key,next);PlayerPrefs.Save();
  if(key=="BattleMotionSpeed")ApplyMotionSpeed();
  if(key=="BgmVolume"&&bgmSource)bgmSource.volume=BgmEnabled?next:0;
 }
 bool SettingsTemplateAction(string action,JObject data){
  int index=(int?)data["index"]??0;
  switch(action){
   case "settings.category":if(index<0||index>=settingsCategories.Length)return false;settingsCategory=index;return true;
   case "settings.close":CloseSettingsHub();return true;
   case "settings.cards":if((bool?)data["canConfigure"]!=true||index<0||index>3)return false;SettingsCards(index);return true;
   case "settings.shortcuts":OpenShortcuts();return true;
   case "settings.fast-study":ToggleFastStudyKeys();return true;
   case "settings.bgm":SetBgmEnabled(!BgmEnabled);return true;
   case "settings.effects":ToggleBattleSound();return true;
   case "settings.sample":PlayStudyCue(turnCardClip);return true;
   case "settings.study-layout":
   case "settings.duel-study-layout":OpenStudyLayoutPreview();return true;
   case "settings.board-choice":
    if((bool?)data["canConfigure"]!=true||index<0||index>=Skins.Length-1)return false;
    StartCoroutine(ChooseHomeMember(index));return true;
   case "settings.copy-build":GUIUtility.systemCopyBuffer=buildDetails;buildCopied=true;return true;
   case "settings.storage":if((bool?)data["canConfigure"]!=true)return false;settingsHubOpen=false;Visit("存档");return true;
   case "settings.credits":settingsHubOpen=false;settingsCredits=true;artCredits=true;return true;
   default:return false;
  }
 }
 bool settingsCredits;
}
