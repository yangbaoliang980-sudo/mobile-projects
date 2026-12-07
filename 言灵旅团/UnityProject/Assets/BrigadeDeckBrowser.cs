using System;
using System.Collections;
using System.Collections.Generic;
using System.Linq;
using Newtonsoft.Json.Linq;
using UnityEngine;

public partial class Brigade {
 readonly HashSet<string> openBranches=new HashSet<string>();
 string inspectedDeck,fieldDeck,fieldModel,openField;
 bool modelMenu;
 Vector2 treeScroll;
 JObject cardPage;
 readonly Stack<long> pageTrail=new Stack<long>();
 long cursor,expandedCard;
 static readonly string[] displayKeys={"word_fields","meaning_fields","pitch_fields","reading_fields"};
 static readonly string[] displayLabels={"单词来源","释义来源","声调来源","读音来源"};
 JObject Catalog => info?["catalog"] as JObject;
 void ResetDeckBrowser(){searchFeedback=null;searchFingerprint=null;cardPage=null;pageTrail.Clear();openBranches.Clear();inspectedDeck=fieldDeck=fieldModel=openField=null;treeScroll=Vector2.zero;modelMenu=false;}
 string Leaf(string path){int i=path.LastIndexOf("::",StringComparison.Ordinal);return i<0?path:path.Substring(i+2);}
 bool NarrowButton(string text,float width){return LayoutAction(text,button,40,width);}
 void ToggleBranch(string name){if(!openBranches.Remove(name))openBranches.Add(name);}
 bool OwnDeck(string name){return cfg["decks"].Values<string>().Contains(name);}
 bool InheritedDeck(string name){return (bool)cfg["children"]&&cfg["decks"].Values<string>().Any(p=>name.StartsWith(p+"::",StringComparison.Ordinal));}
 void ToggleDeck(string name){
  var decks=(JArray)cfg["decks"];var own=decks.FirstOrDefault(x=>(string)x==name);
  if(own!=null)own.Remove();else if(!InheritedDeck(name))decks.Add(name);else return;
  cfg["search_whole_collection"]=false;
 }
 void InspectDeck(string name){cardPage=null;treeScroll=deskScroll;inspectedDeck=name;deskScroll=Vector2.zero;}
 GUIStyle inheritedDeckLabel;
 void DeckRow(string name,int depth){
  var data=Catalog[name];var children=(JArray)data["children"];
  GUILayout.BeginHorizontal();GUILayout.Space(Mathf.Min(depth,8)*18*layoutWidthScale);
  if(children.Count>0){if(NarrowButton(openBranches.Contains(name)?"−":"+",40))ToggleBranch(name);}
  else GUILayout.Space(40*layoutWidthScale);
  if(Btn(Leaf(name)+"   ·   待学 "+(((int?)data["learning"]??0)+((int?)data["review"]??0)),40))InspectDeck(name);
  bool inherited=InheritedDeck(name),own=OwnDeck(name);
  if(inherited&&!own){
   if(inheritedDeckLabel==null)inheritedDeckLabel=new GUIStyle(label){alignment=TextAnchor.MiddleCenter};
   inheritedDeckLabel.font=label.font;inheritedDeckLabel.fontSize=button.fontSize;inheritedDeckLabel.normal.textColor=navy;
   GUILayout.Label("随父组",inheritedDeckLabel,GUILayout.Width(88*layoutWidthScale),GUILayout.Height(40*layoutHeightScale));
  }else if(ConfigChoice(own?"已勾选":"勾选",own,40,88))ToggleDeck(name);
  GUILayout.EndHorizontal();
  if(openBranches.Contains(name))foreach(string child in children.Values<string>())DeckRow(child,depth+1);
 }
 IEnumerator LoadDeckCards(long after){
  busy=true;notice="";
  yield return Fetch("studyAdventure",new JObject{["op"]="deckCards",["source_id"]=sourceId,["cfg"]=cfg.DeepClone(),["deck"]=inspectedDeck,["after"]=after},j=>{cardPage=j;cursor=after;expandedCard=0;deskScroll=Vector2.zero;});
  busy=false;
 }
 void DrawCardPage(){
  if(Btn("‹ 返回牌组详情",36)){cardPage=null;deskScroll=Vector2.zero;return;}
  TextLine(inspectedDeck.Replace("::"," › ")+"　·　词卡（含下级）");
  var cards=(JArray)cardPage["cards"];
  if(cards.Count==0)TextLine("这个牌组及其子组中没有词卡。");
  foreach(var c in cards){
   long id=(long)c["id"];if(Btn((string)c["word"],36))expandedCard=expandedCard==id?0:id;
   if(expandedCard==id){TextLine((string)c["deck"]+"   /   "+(string)c["model"]);TextLine("正面　"+DisplayValue(c["front_display"]));TextLine("反面　"+DisplayValue(c["back_display"]));}
  }
  bool prev=false,next=false;GUILayout.BeginHorizontal();
  if(pageTrail.Count>0)prev=Btn("上一页",36);
  if(cardPage["next"]?.Type==JTokenType.Integer)next=Btn("下一页",36);
  GUILayout.EndHorizontal();
  if(prev)StartCoroutine(LoadDeckCards(pageTrail.Pop()));
  if(next){pageTrail.Push(cursor);StartCoroutine(LoadDeckCards((long)cardPage["next"]));}
 }
 void DrawDeckBrowser(){
  if(Catalog==null){TextLine(string.IsNullOrEmpty(notice)?"正在读取牌组…":notice);if(Btn("打开账户与同步")){configPage=2;deskScroll=Vector2.zero;}return;}
  if(inspectedDeck!=null && Catalog[inspectedDeck]!=null){
   if(cardPage!=null){DrawCardPage();return;}
   if(Btn("‹ 返回牌组树",36)){inspectedDeck=null;deskScroll=treeScroll;return;}
   var data=Catalog[inspectedDeck];TextLine(inspectedDeck.Replace("::","  ›  "));
   int learning=(int?)data["learning"]??0,review=(int?)data["review"]??0;
   TextLine("当前待学 "+(learning+review)+" 张　·　牌组共 "+data["total"]+" 张（含下级）");
   TextLine("学习（红） "+learning+"　＋　复习（绿） "+review+"　　直接子组 "+((JArray)data["children"]).Count+" 个");
   TextLine("评分会更新复习安排，练过的词卡仍留在牌组内。");
   TextLine("范围内笔记类型："+string.Join("、",data["models"].Values<string>()));
   if(Btn("设置本组卡片的正反面字段",40)){OpenFields(inspectedDeck);return;}
   if(Btn("浏览本组全部词卡（含下级）",36)){pageTrail.Clear();StartCoroutine(LoadDeckCards(0));return;}
   foreach(string child in data["children"].Values<string>())if(Btn("下级  ›  "+Leaf(child),36)){inspectedDeck=child;deskScroll=Vector2.zero;return;}
   return;
  }
  if(Btn("按 Anki 搜索式筛选战斗词卡　›",36)){configPage=3;deskScroll=Vector2.zero;return;}
  if((bool?)cfg["search_whole_collection"]==true)TextLine("当前范围：整个账户。更改牌组勾选后将改用所选范围。");
  TextLine("待学数量来自 Anki 的学习（红）与复习（绿）队列，父组包含下级。已勾选 "+((JArray)cfg["decks"]).Count+" 个牌组。");
  if(ConfigChoice((bool)cfg["children"]?"✓ 包含子牌组":"○ 仅勾选的牌组",(bool)cfg["children"],34))cfg["children"]=!(bool)cfg["children"];
  foreach(var deck in Catalog.Properties())if(!deck.Name.Contains("::"))DeckRow(deck.Name,0);
 }
 void OpenFields(string deck){
  fieldDeck=deck;fieldModel=openField=null;modelMenu=false;configPage=1;deskScroll=Vector2.zero;
 }
 void ChooseField(string key,string value){if(cfg[key]==null)cfg[key]=new JObject();cfg[key][fieldModel]=value;openField=null;deskScroll=Vector2.zero;}
 bool showSources;
 string DisplayValue(JToken value){string text=(string)value;return string.IsNullOrWhiteSpace(text)?"—":text;}
 string DisplayName(string key){
  switch(key){case "@pitch":return "声调";case "@word":return "单词";case "@meaning":return "单词释义";case "@kana":return "片假名";default:return key.StartsWith("field:")?key.Substring(6):key;}
 }
 static readonly string[] bindingNotes={"@word","@meaning","@pitch","@kana"};
 string BoundField(string key){
  int i=Array.IndexOf(bindingNotes,key);
  if(i<0)return key.StartsWith("field:")?key.Substring(6):"";
  string chosen=(string)cfg[displayKeys[i]]?[fieldModel];
  return string.IsNullOrEmpty(chosen)?(string)info?["auto_fields"]?[fieldModel]?[key]??"":chosen;
 }
 JArray DisplayItems(string side){
  if(cfg["card_layout"]==null)cfg["card_layout"]=new JObject();
  var layouts=(JObject)cfg["card_layout"];
  if(layouts[fieldModel]==null)layouts[fieldModel]=new JObject();
  var m=(JObject)layouts[fieldModel];
  if(m[side]==null)m[side]=side=="front"?new JArray("@pitch","@word"):new JArray("@meaning","@kana");
  return (JArray)m[side];
 }
 void AddDisplayItem(string key){var items=DisplayItems(openField);if(!items.Values<string>().Contains(key))items.Add(key);openField=null;deskScroll=Vector2.zero;}
 string limitInput="",limitReplacement="[空]";
 void DrawBattleFields(){
  if(info?["models"] is not JObject models){TextLine(string.IsNullOrEmpty(notice)?"正在读取笔记类型…":notice);return;}
  if(fieldDeck!=null && Catalog?[fieldDeck]==null)fieldDeck=null;
  var choices=fieldDeck==null?models.Properties().Select(p=>p.Name).ToArray():Catalog[fieldDeck]["models"].Values<string>().ToArray();
  if(choices.Length==0){TextLine("此范围没有卡片。");if(Btn("查看全部笔记类型"))OpenFields(null);return;}
  if(!choices.Contains(fieldModel)){fieldModel=choices[0];
   if(fieldDeck==null && Catalog!=null){
    var preferred=cfg["decks"].Values<string>().SelectMany(d=>Catalog[d]?["models"]?.Values<string>()??Enumerable.Empty<string>())
     .Concat(Catalog.Properties().SelectMany(d=>d.Value["models"].Values<string>())).FirstOrDefault(choices.Contains);
    if(preferred!=null)fieldModel=preferred;
   }
   openField=null;}
  if(openField=="front"||openField=="back"){
   TextLine(openField=="front"?"添加正面项目":"添加反面项目");
   if(Btn("‹ 返回显示顺序",34)){openField=null;deskScroll=Vector2.zero;return;}
   foreach(string key in new[]{"@pitch","@word","@meaning","@kana"})if(Btn(DisplayName(key),34)){AddDisplayItem(key);return;}
   TextLine("或直接添加 Anki 文本字段");
   foreach(string f in models[fieldModel].Values<string>())if(Btn(f,34)){AddDisplayItem("field:"+f);return;}
   return;
  }
  if(openField!=null&&openField.StartsWith("limit:")){
   string field=openField.Substring(6);
   TextLine(fieldModel+"  /  "+field);
   TextLine("最多显示多少字（留空为不限，0 表示有内容就替换）");
   var editor=new GUIStyle(GUI.skin.textField){font=label.font,fontSize=label.fontSize};
   limitInput=GUILayout.TextField(limitInput,10,editor,GUILayout.Height(38*layoutHeightScale));
   TextLine("超限时整项显示为");
   limitReplacement=GUILayout.TextField(limitReplacement,editor,GUILayout.Height(38*layoutHeightScale));
   TextLine("空格和换行不计数。刚好达到上限仍显示原文。");
   if(Btn("应用到示例",34)){
    int maximum=0;
    if(limitInput.Length>0&&(!int.TryParse(limitInput,out maximum)||maximum<0)){notice="请输入有效的非负整数，或清空上限";return;}
    notice="";
    if(cfg["field_limits"]==null)cfg["field_limits"]=new JObject();
    var all=(JObject)cfg["field_limits"];
    if(all[fieldModel]==null)all[fieldModel]=new JObject();
    var rules=(JObject)all[fieldModel];
    if(limitInput.Length==0)rules.Remove(field);
    else rules[field]=new JObject{["max"]=maximum,["replacement"]=limitReplacement};
    openField=null;deskScroll=Vector2.zero;
   }
   if(Btn("返回",34)){openField=null;deskScroll=Vector2.zero;}return;
  }
  if(openField!=null){
   string key=openField;
   bool replace=key.StartsWith("replace:");
   TextLine(fieldModel+"   /   "+(replace?"选择 Anki 字段":displayLabels[Array.IndexOf(displayKeys,key)]));
   if(Btn("‹ 返回字段设置",34)){openField=null;deskScroll=Vector2.zero;return;}
   if(!replace&&Btn("自动识别",34)){ChooseField(key,"");return;}
   var fields=models[fieldModel].Values<string>().ToArray();
   for(int n=0;n<fields.Length;n+=2){
    string chosen=null;GUILayout.BeginHorizontal();
    for(int j=n;j<Math.Min(n+2,fields.Length);j++)if(Btn(fields[j],38))chosen=fields[j];
    GUILayout.EndHorizontal();if(chosen!=null){if(replace){var parts=key.Split(':');DisplayItems(parts[1])[int.Parse(parts[2])]="field:"+chosen;openField=null;deskScroll=Vector2.zero;}else ChooseField(key,chosen);return;}
   }
   return;
  }
  if(modelMenu){
   if(Btn("‹ 返回字段设置",34)){modelMenu=false;deskScroll=Vector2.zero;return;}
   foreach(var m in choices)if(Btn(m,36)){fieldModel=m;modelMenu=false;deskScroll=Vector2.zero;return;}
   return;
  }
  if(fieldDeck!=null){
   if(Btn("‹ "+fieldDeck.Replace("::"," › ")+"　·　返回详情",36)){configPage=0;inspectedDeck=fieldDeck;deskScroll=Vector2.zero;return;}
   if(Btn("查看全部笔记类型",32)){OpenFields(null);return;}
  }
  if(Btn("笔记类型　"+fieldModel+"　▾",38)){modelMenu=true;deskScroll=Vector2.zero;return;}
  TextLine("背面停留 "+BackSeconds.ToString("0.00")+" 秒；末张额外等待 "+FinalCardPause.ToString("0.00")+" 秒。");
  if(Btn("前往设置 · 卡片与战斗节奏",34)){settingsCategory=3;OpenSettingsHub();return;}
  TextLine("点项目绑定 Anki 字段。备注只在设置中显示。");
  foreach(string side in new[]{"front","back"}){
   var items=DisplayItems(side);
   TextLine(side=="front"?"正面显示顺序":"反面显示顺序");
   for(int i=0;i<items.Count;i++){
    string key=(string)items[i];string source=BoundField(key);
    GUILayout.BeginHorizontal();bool bind=Btn(DisplayName(key)+"  →  "+(string.IsNullOrEmpty(source)?"未绑定":source),34);
    bool limits=!string.IsNullOrEmpty(source)&&NarrowButton("字数",55);
    bool up=i>0&&NarrowButton("上移",68);bool remove=NarrowButton("删除",68);
    GUILayout.EndHorizontal();
    if(ConfigChoice(IsFieldHighlighted(side,key)?"✓ 此字段高光（暖橙加粗）":"此字段高光：关闭",IsFieldHighlighted(side,key),27))ToggleFieldHighlight(side,key);
    if(limits){
     var rule=cfg["field_limits"]?[fieldModel]?[source];
     limitInput=(string)rule?["max"]??"";limitReplacement=(string)rule?["replacement"]??"[空]";
     openField="limit:"+source;deskScroll=Vector2.zero;return;
    }
    if(bind){int j=Array.IndexOf(bindingNotes,key);openField=j<0?"replace:"+side+":"+i:displayKeys[j];deskScroll=Vector2.zero;return;}
    if(up){var item=items[i];item.Remove();items.Insert(i-1,item);return;}
    if(remove){items.RemoveAt(i);return;}
   }
   if(Btn(side=="front"?"＋ 添加正面项目":"＋ 添加反面项目",34)){openField=side;deskScroll=Vector2.zero;return;}
  }
  if(Btn("恢复此笔记类型的默认显示顺序",34)){((JObject)cfg["card_layout"]).Remove(fieldModel);return;}
  if(Btn(showSources?"收起字段来源":"选择单词、释义、声调和读音的来源字段",36))showSources=!showSources;
  if(showSources)for(int i=0;i<displayKeys.Length;i++){
   string key=displayKeys[i];if(cfg[key]==null)cfg[key]=new JObject();string value=(string)cfg[key][fieldModel];
   if(Btn(displayLabels[i]+"　"+(string.IsNullOrEmpty(value)?"自动识别":value),34)){openField=key;deskScroll=Vector2.zero;return;}
  }

 }
}


