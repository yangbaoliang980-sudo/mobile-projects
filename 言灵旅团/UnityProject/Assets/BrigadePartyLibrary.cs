using System;
using System.Collections;
using System.Linq;
using Newtonsoft.Json.Linq;
using UnityEngine;
public partial class Brigade {
 bool partyLibrary,libraryDescending;
 int libraryCopySource,libraryTag,libraryTagDraft;
 static readonly string[] presetTagIds={"none","quest","event","arena","clan","dungeon","tower"};
 static readonly string[] presetTagLabels={"无","任务","活动","竞技场","公会","地下城","露娜之塔"};
 int PresetTag(int slot){int i=Array.IndexOf(presetTagIds,(string)view?["party_library"]?["tags"]?[slot.ToString()]??"none");return Math.Max(0,i);}
 int replacePreset,libraryGroup,libraryDialog,librarySlot,libraryTarget=1,libraryTargetGroup,editingPreset;
 long editingPresetRevision;
 string libraryName="";
 Vector2 libraryScroll,libraryTagScroll;
 void RegisterPreset(int slot){var body=LibraryBody("save",slot);body["members"]=new JArray(Party().Select(m=>(string)m["character_id"]));body["overwrite"]=true;LibraryCommand(body);}
 string[] PresetIds(int slot){return (view?["party_presets"]?[slot.ToString()] as JArray)?.Values<string>().ToArray();}
 string PresetName(int slot){return (string)view?["party_library"]?["names"]?[slot.ToString()]??"队伍 "+((slot-1)%10+1);}
 string GroupName(int group){return (string)view?["party_library"]?["groups"]?[(group+1).ToString()]??"编成 "+(group+1);}
 long LibraryRevision(){return (long?)view?["party_library"]?["revision"]??0;}
 JObject LibraryBody(string op,int slot){return new JObject{["op"]=op,["slot"]=slot,["revision"]=LibraryRevision(),["request_id"]="unity.library."+Guid.NewGuid().ToString("N")};}
 void LibraryCommand(JObject body){if((string)body["op"]=="copy")libraryCopySource=0;libraryDialog=0;replacePreset=0;Submit("partyLibrary",body);}
 void OpenPresetEditor(int slot){
  editingPreset=slot;editingPresetRevision=LibraryRevision();partyLibrary=false;libraryDialog=0;
  OpenMember(HeroIndex(Roster()[0]));culturePage=2;formationReturnStage=-1;
  formationDraft=(PresetIds(slot)??Party().Select(m=>(string)m["character_id"]).ToArray()).ToList();
  formationRevision=(long)view["party"]["revision"];formationSelected=-1;
 }
 IEnumerator SavePresetFormation(){
  busy=true;notice="";var body=LibraryBody("save",editingPreset);
  body["revision"]=editingPresetRevision;body["members"]=new JArray(formationDraft);body["overwrite"]=true;
  yield return Fetch("partyLibrary",body,j=>{});
  if(notice==""){yield return LoadDesk();if(notice=="")LeaveFormation();}
  busy=false;
 }
 void DrawPartyLibrary(){
  if(!partyLibrary||view==null)return;
  Fill(new Rect(0,0,1200,800),new Color(.025f,.035f,.08f,.65f));
  EquipmentSurface(new Rect(48,40,1104,710),paper);EquipmentRibbon(new Rect(54,46,1092,46));
  Type(new Rect(100,46,1000,46),libraryCopySource>0?"选择复制目标队伍":"我的队伍一览",28,Color.white);
  bool previousEnabled=GUI.enabled;GUI.enabled=previousEnabled&&!busy&&libraryDialog==0;
  for(int g=0;g<5;g++)if(RosterControl(new Rect(76+g*166,110,164,43),GroupName(g),libraryGroup==g)){libraryGroup=g;libraryScroll=Vector2.zero;}
  if(libraryCopySource==0&&RosterControl(new Rect(913,110,47,43),"✎",false)){libraryDialog=4;libraryName=GroupName(libraryGroup);}
  if(RosterControl(new Rect(970,110,151,43),libraryDescending?"降序 ↓":"升序 ↑",false)){libraryDescending=!libraryDescending;libraryScroll=Vector2.zero;}
  Type(new Rect(80,162,1040,33),libraryCopySource>0?"查看目标队伍，选择复制到此；原位置不可选择。":"通过编成保存预设；点击角色卡查看队伍与使用。",19,navy);
  var roster=Roster();var current=Party().Select(m=>(string)m["character_id"]).ToArray();
  var skin=GUI.skin;GUI.skin=RosterScrollSkin();inFormationList=true;
  libraryScroll=GUI.BeginScrollView(new Rect(70,222,1060,425),libraryScroll,new Rect(0,0,1034,10*176),false,false,GUIStyle.none,GUI.skin.verticalScrollbar);
  for(int row=0;row<10;row++){
   int slot=libraryGroup*10+(libraryDescending?10-row:row+1);float y=row*176;
   var ids=PresetIds(slot);bool populated=ids!=null&&ids.Length>0;
   EquipmentSurface(new Rect(5,y+3,1023,162),Color.white);
   Fill(new Rect(18,y+14,122,24),new Color(.56f,.65f,.78f));Type(new Rect(18,y+14,122,24),presetTagLabels[PresetTag(slot)],15,Color.white);
   Type(new Rect(18,y+43,164,40),PresetName(slot),21,navy,TextAnchor.MiddleLeft);
   if(libraryCopySource==0&&RosterControl(new Rect(184,y+48,34,35),"✎",false)){librarySlot=slot;libraryDialog=1;libraryName=PresetName(slot);libraryTag=PresetTag(slot);}
   int power=0;
   if(populated)for(int i=0;i<ids.Length;i++){
    var m=roster.FirstOrDefault(v=>(string)v["character_id"]==ids[i]);
    if(m!=null){FormationPortrait(new Rect(250+i*102,y+24,98,119),m,false,true,false);power+=CharacterPower(m);}
   }
   else Type(new Rect(245,y+40,450,67),"尚未登记 · 编成创建预设",20,sky);
   Fill(new Rect(18,y+113,65,27),new Color(.93f,.57f,.22f));Type(new Rect(18,y+113,65,27),"总战力",15,Color.white);
   Type(new Rect(83,y+111,133,31),power.ToString("N0"),23,new Color(.85f,.52f,.07f),TextAnchor.MiddleRight);
   if(libraryCopySource>0){
    if(Tile(new Rect(808,y+48,195,69),slot==libraryCopySource?"原位置":"复制到此",true,slot!=libraryCopySource)){
     librarySlot=libraryCopySource;libraryTarget=slot;libraryDialog=3;
    }
   }else{
    if(Tile(new Rect(770,y+48,86,69),"清除",false,populated)){librarySlot=slot;libraryDialog=2;}
    if(Tile(new Rect(862,y+48,86,69),"复制",false,populated)){libraryCopySource=slot;libraryScroll=Vector2.zero;}
    if(Tile(new Rect(954,y+48,68,69),"编成",true)){OpenPresetEditor(slot);}
    if(!busy&&UiButton(new Rect(245,y+18,512,130),new GUIContent("","查看队伍并使用"),GUIStyle.none)){librarySlot=slot;libraryDialog=6;}
   }
  }
  GUI.EndScrollView();inFormationList=false;GUI.skin=skin;
  if(Tile(new Rect(474,674,252,60),libraryCopySource>0?"取消复制":"关闭")){if(libraryCopySource>0){libraryCopySource=0;libraryScroll=Vector2.zero;}else{partyLibrary=false;libraryDialog=0;}}
  Type(new Rect(80,646,1040,24),notice,17,rose);
  GUI.enabled=previousEnabled&&!busy;
  if(libraryDialog!=0)DrawLibraryDialog();
  GUI.enabled=previousEnabled;
 }
 void DrawLibraryDialog(){
  if(libraryDialog==7){
   Fill(new Rect(0,0,1200,800),new Color(.02f,.04f,.08f,.55f));
   EquipmentSurface(new Rect(285,40,630,710),paper);
   var old=GUI.skin;GUI.skin=RosterScrollSkin();inFormationList=true;
   libraryTagScroll=GUI.BeginScrollView(new Rect(325,122,550,514),libraryTagScroll,new Rect(0,0,524,7*75),false,false,GUIStyle.none,GUI.skin.verticalScrollbar);
   for(int i=0;i<presetTagIds.Length;i++)if(RosterControl(new Rect(5,i*75+4,510,67),presetTagLabels[i],libraryTagDraft==i))libraryTagDraft=i;
   GUI.EndScrollView();inFormationList=false;GUI.skin=old;
   if(Tile(new Rect(325,659,245,65),"取消"))libraryDialog=1;
   if(Tile(new Rect(630,659,245,65),"确定",true)){libraryTag=libraryTagDraft;libraryDialog=1;}
   return;
  }
  Fill(new Rect(0,0,1200,800),new Color(.02f,.04f,.08f,.55f));
  EquipmentSurface(new Rect(285,198,630,412),paper);EquipmentRibbon(new Rect(292,205,616,47));
  string title=libraryDialog==1?"队伍名称编辑":libraryDialog==2?"清除队伍":libraryDialog==3?"复制队伍":libraryDialog==4?"编成名称编辑":libraryDialog==7?"选择队伍分类":libraryDialog==6?"队伍详情":"登记当前队伍";
  Type(new Rect(330,205,540,47),title,26,Color.white);
  bool valid=true;
  if(libraryDialog==1){
   Type(new Rect(325,270,200,45),"分类标签",21,navy,TextAnchor.MiddleLeft);
   if(RosterControl(new Rect(590,270,285,45),presetTagLabels[libraryTag]+" ▾",false)){libraryTagDraft=libraryTag;libraryTagScroll=Vector2.zero;libraryDialog=7;return;}
   Type(new Rect(325,337,550,40),"队伍名称（1–10个字符）",21,navy,TextAnchor.MiddleLeft);
   var input=new GUIStyle(GUI.skin.textField){font=UiFontFor(libraryName+"名称"),fontSize=26,padding=new RectOffset(12,12,8,8)};
   libraryName=GUI.TextField(new Rect(325,389,550,60),libraryName,10,input);valid=!string.IsNullOrWhiteSpace(libraryName);
  }else if(libraryDialog==4){
   Type(new Rect(325,275,550,42),"名称（1–10个字符）",21,navy,TextAnchor.MiddleLeft);
   var input=new GUIStyle(GUI.skin.textField){font=UiFontFor(libraryName+"名称"),fontSize=26,padding=new RectOffset(12,12,8,8)};
   libraryName=GUI.TextField(new Rect(325,332,550,60),libraryName,10,input);valid=!string.IsNullOrWhiteSpace(libraryName);
  }else if(libraryDialog==3){
   Type(new Rect(325,270,550,65),"将「"+PresetName(librarySlot)+"」复制到\n"+GroupName((libraryTarget-1)/10)+" · "+PresetName(libraryTarget)+"？",22,navy);
   var target=PresetIds(libraryTarget);var roster=Roster();
   if(target!=null)for(int i=0;i<target.Length;i++){var m=roster.FirstOrDefault(v=>(string)v["character_id"]==target[i]);if(m!=null)FormationPortrait(new Rect(335+i*108,350,98,119),m,false,true,false);}
   else Type(new Rect(325,355,550,75),"目标尚未登记",22,sky);
   valid=libraryTarget!=librarySlot;
   Type(new Rect(325,485,550,30),target!=null?"确认后覆盖目标成员；当前出战队伍不变。":"确认后创建副本；当前出战队伍不变。",18,rose);
  }else if(libraryDialog==6){
   Type(new Rect(325,275,550,50),GroupName((librarySlot-1)/10)+" · "+PresetName(librarySlot),23,navy);
   if(Tile(new Rect(325,350,550,55),"编辑预设成员",true)){OpenPresetEditor(librarySlot);return;}
   if(Tile(new Rect(325,420,260,55),"登记当前队伍")){libraryDialog=5;return;}
   var ids=PresetIds(librarySlot);bool matches=ids!=null&&ids.SequenceEqual(Party().Select(m=>(string)m["character_id"]));
   if(Tile(new Rect(615,420,260,55),matches?"使用中":"使用此队伍",false,ids!=null&&!matches)){
    libraryDialog=0;Submit("party",new JObject{["members"]=new JArray(ids),["revision"]=view["party"]["revision"],["request_id"]="unity.preset."+Guid.NewGuid().ToString("N")});return;
   }
   if(Tile(new Rect(475,526,250,58),"返回"))libraryDialog=0;
   return;
  }else Type(new Rect(325,290,550,160),libraryDialog==2?"清除「"+PresetName(librarySlot)+"」的成员？\n当前出战队伍和角色不会改变。":"将当前出战队伍登记到「"+PresetName(librarySlot)+"」？\n"+(PresetIds(librarySlot)!=null?"原预设成员将被覆盖。":""),23,navy);
  if(Tile(new Rect(325,526,245,58),"取消")){libraryDialog=0;return;}
  if(Tile(new Rect(630,526,245,58),libraryDialog==2?"确认清除":libraryDialog==3&&PresetIds(libraryTarget)!=null?"确认覆盖":"确认",true,valid)){
   var b=LibraryBody(libraryDialog==1?"metadata":libraryDialog==2?"clear":libraryDialog==3?"copy":libraryDialog==4?"groupName":"save",libraryDialog==3?libraryTarget:libraryDialog==4?libraryGroup+1:librarySlot);
   if(libraryDialog==1||libraryDialog==4)b["name"]=libraryName.Trim();
   if(libraryDialog==1)b["tag"]=presetTagIds[libraryTag];
   if(libraryDialog==3){b["source"]=librarySlot;b["overwrite"]=true;}
   if(libraryDialog==5){b["members"]=new JArray(Party().Select(m=>(string)m["character_id"]));b["overwrite"]=true;}
   LibraryCommand(b);
  }
 }
}

