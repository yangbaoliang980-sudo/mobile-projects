using Newtonsoft.Json.Linq;
using System;
using System.IO;
using System.Linq;
using UnityEngine;

public partial class Brigade {
 [Serializable] public class Shortcut {public KeyCode key;public bool ctrl,shift,alt; public Shortcut(KeyCode k,bool c=false){key=k;ctrl=c;}}
 [Serializable] public class ShortcutSettings {public Shortcut[] bindings;}
 const string ShortcutPref="KeyboardShortcuts.v1";
 const string DuelRatingShortcutPref="DuelRatingShortcuts.v1";
 string IsolatedShortcutsPath=>Path.Combine(StudyAcceptanceDirectory,"acceptance-shortcuts.json");
 string ReadShortcuts(){
  if(StudyAcceptanceDirectory!=null&&File.Exists(IsolatedShortcutsPath))return File.ReadAllText(IsolatedShortcutsPath);
  return PlayerPrefs.GetString(ShortcutPref,"");
 }
 void SaveShortcuts(){
  string value=JsonUtility.ToJson(new ShortcutSettings{bindings=shortcuts});
  if(StudyAcceptanceDirectory!=null){File.WriteAllText(IsolatedShortcutsPath,value);return;}
  PlayerPrefs.SetString(ShortcutPref,value);PlayerPrefs.Save();
 }
 Shortcut[] shortcuts,shortcutDraft;
 Shortcut[] duelRatingShortcuts;
 bool shortcutsOpen;
 bool editingDuelShortcuts;
 int shortcutCapture=-1,shortcutReleaseFrame;
 string shortcutMessage="";
 static readonly string[] ShortcutNames={"第 1 张 · 上滑良好","第 2 张 · 上滑良好","第 3 张 · 上滑良好","第 4 张 · 上滑良好","第 1 张 · 下滑忘记","第 2 张 · 下滑忘记","第 3 张 · 下滑忘记","第 4 张 · 下滑忘记","撤回翻卡 / 上次评分","返回 / 战斗菜单"};
 static readonly string[] DuelShortcutNames={"当前词卡 · 良好","当前词卡 · 忘记"};
 static readonly JObject RpgShortcutNodes=new JObject{
  ["title"]=new JObject{["text"]="设置 › RPG 词卡快捷键"},
  ["hint"]=new JObject{["text"]="战斗中的四个词卡位置各有按键。\n点击按键后输入单键或 Ctrl / Shift / Alt 组合键。"}
 };
 static readonly JObject DuelShortcutNodes=new JObject{
  ["title"]=new JObject{["text"]="设置 › 卡牌对决词卡快捷键"},
  ["hint"]=new JObject{["text"]="只对卡牌对决当前词卡生效，按一次即可评分。\n点击按键后输入单键或 Ctrl / Shift / Alt 组合键。"}
 };
 Shortcut[] DefaultShortcuts(){return new[]{new Shortcut(KeyCode.Alpha1),new Shortcut(KeyCode.Alpha2),new Shortcut(KeyCode.Alpha3),new Shortcut(KeyCode.Alpha4),new Shortcut(KeyCode.Alpha8),new Shortcut(KeyCode.Alpha9),new Shortcut(KeyCode.Alpha0),new Shortcut(KeyCode.Minus),new Shortcut(KeyCode.Z,true),new Shortcut(KeyCode.Escape)};}
 Shortcut[] DefaultDuelRatingShortcuts()=>new[]{new Shortcut(KeyCode.Q),new Shortcut(KeyCode.W)};
 string DuelShortcutTrialDirectory=>templateTrialDirectory??pageStudioDirectory??StudyAcceptanceDirectory??Environment.GetEnvironmentVariable("YL_DUEL_SETTINGS_DIR");
 void EnsureDuelRatingShortcuts(){
  if(duelRatingShortcuts!=null)return;
  duelRatingShortcuts=DefaultDuelRatingShortcuts();
  try{
   var directory=DuelShortcutTrialDirectory;
   var path=directory==null?null:Path.Combine(directory,"duel-rating-shortcuts.json");
   string text=path==null?PlayerPrefs.GetString(DuelRatingShortcutPref,""):File.Exists(path)?File.ReadAllText(path):"";
   if(string.IsNullOrEmpty(text))return;
   var loaded=JsonUtility.FromJson<ShortcutSettings>(text)?.bindings;
   if(loaded?.Length==DuelShortcutNames.Length&&loaded.All(b=>b!=null&&Enum.IsDefined(typeof(KeyCode),b.key))&&
    (loaded[0].key==KeyCode.None||loaded[1].key==KeyCode.None||ShortcutLabel(loaded[0])!=ShortcutLabel(loaded[1])))
    duelRatingShortcuts=loaded;
  }catch(Exception){Debug.LogWarning("卡牌对决评分键配置无效，已使用 Q / W。");}
 }
 void SaveDuelRatingShortcuts(Shortcut[] bindings){
  var json=JsonUtility.ToJson(new ShortcutSettings{bindings=bindings});
  var directory=DuelShortcutTrialDirectory;
  if(directory!=null){
   Directory.CreateDirectory(directory);
   File.WriteAllText(Path.Combine(directory,"duel-rating-shortcuts.json"),json);
  }else{
   PlayerPrefs.SetString(DuelRatingShortcutPref,json);
   PlayerPrefs.Save();
  }
  duelRatingShortcuts=bindings;
 }
 bool MatchesDuelRatingShortcut(Event e,Shortcut key)=>key.key!=KeyCode.None&&e.keyCode==key.key&&
  e.control==key.ctrl&&e.shift==key.shift&&e.alt==key.alt&&!e.command;
 int DuelRatingShortcut(Event e){
  EnsureDuelRatingShortcuts();
  if(MatchesDuelRatingShortcut(e,duelRatingShortcuts[0]))return 3;
  return MatchesDuelRatingShortcut(e,duelRatingShortcuts[1])?1:0;
 }
 string DuelRatingShortcutHint(bool flipped){
  EnsureDuelRatingShortcuts();
  var good=duelRatingShortcuts[0];var forget=duelRatingShortcuts[1];
  return (flipped?"":"轻点翻面 · ")+
   (good.key==KeyCode.None?"↑":ShortcutLabel(good)+" / ↑")+" 良好 · "+
   (forget.key==KeyCode.None?"↓":ShortcutLabel(forget)+" / ↓")+" 忘记";
 }
 void EnsureShortcuts(){
  if(shortcuts!=null)return;
  shortcuts=DefaultShortcuts();
  try{var saved=JsonUtility.FromJson<ShortcutSettings>(ReadShortcuts());
   if(saved?.bindings?.Length==10&&saved.bindings.All(b=>b!=null&&Enum.IsDefined(typeof(KeyCode),b.key))&&saved.bindings.Where(b=>b.key!=KeyCode.None).Select(ShortcutLabel).Distinct().Count()==saved.bindings.Count(b=>b.key!=KeyCode.None))shortcuts=saved.bindings;
  }catch(Exception){Debug.LogWarning("快捷键配置无效，已使用默认按键。");}
 }
 string ShortcutLabel(Shortcut b){string k=b.key.ToString();if(b.key==KeyCode.None)return "未设置";if(k.StartsWith("Alpha"))k=k.Substring(5);if(b.key==KeyCode.Minus)k="-";return (b.ctrl?"Ctrl+":"")+(b.shift?"Shift+":"")+(b.alt?"Alt+":"")+k;}
 string ShortcutText(int index){EnsureShortcuts();return ShortcutLabel(shortcuts[index]);}
 bool ShortcutModifiers(Shortcut b){return b.ctrl==(Input.GetKey(KeyCode.LeftControl)||Input.GetKey(KeyCode.RightControl))&&b.shift==(Input.GetKey(KeyCode.LeftShift)||Input.GetKey(KeyCode.RightShift))&&b.alt==(Input.GetKey(KeyCode.LeftAlt)||Input.GetKey(KeyCode.RightAlt));}
 bool StudyUndoShortcut(Event e){
  EnsureShortcuts();
  var key=shortcuts[8];
  return key.key!=KeyCode.None&&e.keyCode==key.key&&e.control==key.ctrl&&e.shift==key.shift&&e.alt==key.alt;
 }
 bool BackShortcut(Event e){EnsureShortcuts();return !shortcutsOpen&&Time.frameCount>shortcutReleaseFrame&&e.keyCode==shortcuts[9].key&&shortcuts[9].key!=KeyCode.None&&e.control==shortcuts[9].ctrl&&e.shift==shortcuts[9].shift&&e.alt==shortcuts[9].alt;}
 void OpenShortcuts(bool duel=false){
  EnsureShortcuts();editingDuelShortcuts=duel;
  if(duel)EnsureDuelRatingShortcuts();
  shortcutDraft=(duel?duelRatingShortcuts:shortcuts).Select(b=>new Shortcut(b.key,b.ctrl){shift=b.shift,alt=b.alt}).ToArray();
  shortcutsOpen=true;shortcutCapture=-1;shortcutMessage="";dragging=null;GUIUtility.hotControl=0;
 }
 readonly System.Collections.Generic.HashSet<KeyCode> shortcutHeld=new System.Collections.Generic.HashSet<KeyCode>();
 void HandleShortcutEvent(){
  var e=Event.current;
  if(e.type==EventType.KeyUp){shortcutHeld.Remove(e.keyCode);return;}
  if(e.type!=EventType.KeyDown||!shortcutHeld.Add(e.keyCode))return;
  EnsureShortcuts();
  if(reviewDeskOpen){HandleReviewDeskKey(e);return;}
  if(studioPlaying!=null||settingsHubOpen||settingsCredits||shortcutsOpen||Time.frameCount<=shortcutReleaseFrame||LearningPaused||studyCardExpanded||camp||desk||startupVisible||watchingBattle||relicPanel||battleSettings||confirmLeaveBattle||session?.frame?.outcome!="ONGOING")return;
  if(e.keyCode==KeyCode.Space&&!e.control&&!e.shift&&!e.alt&&string.IsNullOrEmpty(answer)){
   e.Use();FlipVisibleStudyCard();return;
  }
  for(int i=0;i<9;i++){
   var b=shortcuts[i];if(b.key==KeyCode.None||e.keyCode!=b.key||e.control!=b.ctrl||e.shift!=b.shift||e.alt!=b.alt)continue;
   e.Use();
   if(i==8){RequestReviewUndo();return;}
   RateVisibleStudyCard(i<4?3:1);
   return;
  }
 }
 void DrawShortcuts(){
  var e=Event.current;
  if(e.type==EventType.KeyDown&&shortcutCapture>=0){
   if(e.keyCode!=KeyCode.None&&e.keyCode!=KeyCode.LeftControl&&e.keyCode!=KeyCode.RightControl&&e.keyCode!=KeyCode.LeftShift&&e.keyCode!=KeyCode.RightShift&&e.keyCode!=KeyCode.LeftAlt&&e.keyCode!=KeyCode.RightAlt){
    var b=new Shortcut(e.keyCode,e.control){shift=e.shift,alt=e.alt};
    int conflict=Array.FindIndex(shortcutDraft,x=>x.key!=KeyCode.None&&ShortcutLabel(x)==ShortcutLabel(b));
    if((e.alt&&e.keyCode==KeyCode.F4)||(e.alt&&e.keyCode==KeyCode.Tab)||e.command)shortcutMessage="该组合由系统使用，请选择其他按键。";
    else if(editingDuelShortcuts&&((e.keyCode==KeyCode.Space&&!e.control&&!e.shift&&!e.alt)||
     MatchesDuelRatingShortcut(e,shortcuts[8])||MatchesDuelRatingShortcut(e,shortcuts[9])))shortcutMessage="该按键用于翻面、撤回或返回，请选择其他按键。";
    else if(conflict>=0&&conflict!=shortcutCapture)shortcutMessage="已用于「"+(editingDuelShortcuts?DuelShortcutNames:ShortcutNames)[conflict]+"」，请先清除该项或选择其他按键。";
    else{shortcutDraft[shortcutCapture]=b;shortcutCapture=-1;shortcutMessage="已修改，点击保存后生效。";}
   }
   e.Use();
  }
  DrawAuthoredTemplate("settings.hotkeys",ShortcutsTemplateData(false),editingDuelShortcuts?DuelShortcutNodes:RpgShortcutNodes);
 }
 JObject ShortcutsTemplateData(bool sample){
  var list=new JArray();
  var keys=sample?DefaultShortcuts():shortcutDraft;
  var names=!sample&&editingDuelShortcuts?DuelShortcutNames:ShortcutNames;
  for(int i=0;i<names.Length;i++)list.Add(new JObject{["id"]=i.ToString(),["index"]=i,["name"]=names[i],
   ["binding"]=!sample&&shortcutCapture==i?"请按键…":ShortcutLabel(keys[i])});
  return new JObject{["bindings"]=list,["message"]=sample?"点击按键查看录入状态":shortcutMessage,["capturing"]=!sample&&shortcutCapture>=0};
 }
 bool ShortcutsTemplateAction(string action,JObject data){
  int index=(int?)data["index"]??-1;
  switch(action){
   case "shortcuts.pick":
    if(index<0||index>=shortcutDraft.Length)return false;
    shortcutCapture=index;shortcutMessage="等待按键；可点「取消录入」，Esc 也可以作为绑定。";return true;
   case "shortcuts.clear":
    if(index<0||index>=shortcutDraft.Length)return false;
    shortcutDraft[index]=new Shortcut(KeyCode.None);shortcutCapture=-1;shortcutMessage="已清除，点击保存后生效。";return true;
   case "shortcuts.reset":shortcutDraft=editingDuelShortcuts?DefaultDuelRatingShortcuts():DefaultShortcuts();shortcutMessage="已恢复默认草稿，保存后生效。";return true;
   case "shortcuts.cancel-input":shortcutCapture=-1;shortcutMessage="已取消录入。";return true;
   case "shortcuts.cancel":shortcutsOpen=false;shortcutReleaseFrame=Time.frameCount+2;return true;
   case "shortcuts.save":
    if(editingDuelShortcuts){
     try{SaveDuelRatingShortcuts(shortcutDraft);shortcutsOpen=false;shortcutReleaseFrame=Time.frameCount+2;}
     catch(IOException){shortcutMessage="快捷键保存失败，请重试。";return false;}
     catch(UnauthorizedAccessException){shortcutMessage="快捷键保存失败，请重试。";return false;}
     return true;
    }
    var prior=shortcuts;shortcuts=shortcutDraft;
    try{SaveShortcuts();shortcutsOpen=false;shortcutReleaseFrame=Time.frameCount+2;}
    catch(IOException){shortcuts=prior;shortcutMessage="快捷键保存失败，请重试。";return false;}
    return true;
   default:return false;
  }
 }

}
