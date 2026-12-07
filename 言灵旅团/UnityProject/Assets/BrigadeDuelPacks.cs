using System;
using System.Linq;
using Newtonsoft.Json.Linq;
using UnityEngine;

public partial class Brigade {
 static readonly Color[] DuelPackColors={
  new Color(.48f,.80f,.71f),new Color(.97f,.59f,.41f),new Color(.73f,.68f,.98f),
  new Color(.43f,.75f,.83f),new Color(.93f,.48f,.39f),new Color(.66f,.61f,.97f),
  new Color(.89f,.70f,.45f),new Color(.57f,.83f,.55f),
  new Color(.94f,.62f,.74f),new Color(.63f,.87f,.90f),new Color(.93f,.72f,.52f),new Color(.74f,.78f,.99f)
 };
 static readonly string[] DuelPackStages={"起手","联动","收尾"};
 const int DuelPackPageSize=3,DuelOpponentPageSize=12,DuelDeckContentsPageSize=14;
 string duelPackName,duelPackCard,duelOpponentPack;
 bool duelChooseOpponent;
 int duelPackPage,duelOpponentPage,duelDeckContentsPage;
 GUIStyle duelPackParagraph;

 void DrawDuelLobby(){
  var packs=DuelRows(duelState["packs"]).OfType<JObject>().ToArray();
  var opened=packs.FirstOrDefault(pack=>(string)pack["name"]==duelPackName);
  bool enabled=GUI.enabled;
  GUI.enabled=enabled&&!duelChooseOpponent;
  if(opened!=null)DrawDuelPackDetail(opened);
  else DrawDuelPackList(packs);
  GUI.enabled=enabled;
  if(duelChooseOpponent)DrawDuelOpponentChooser(packs);
 }

 void DrawDuelPackList(JObject[] packs){
  DuelLabel(new Rect(30,118,620,44),"人机对战  ·  "+packs.Length+" 套预组",28,DuelText);
  DuelLabel(new Rect(32,160,744,28),"选定套牌后抽牌入手。拖牌出战，完成一张词卡并支付 PP。",16,DuelMuted);
  DrawDuelOpponentChoice(new Rect(853,119,319,41));
  int pageCount=Math.Max(1,(packs.Length+DuelPackPageSize-1)/DuelPackPageSize);
  duelPackPage=Mathf.Clamp(duelPackPage,0,pageCount-1);
  if(DuelButton(new Rect(856,167,102,29),"上一组",duelPackPage>0,13))duelPackPage--;
  DuelLabel(new Rect(971,165,81,32),(duelPackPage+1)+" / "+pageCount,15,DuelMuted,TextAnchor.MiddleCenter);
  if(DuelButton(new Rect(1068,167,102,29),"下一组",duelPackPage+1<pageCount,13))duelPackPage++;
  int first=duelPackPage*DuelPackPageSize;
  for(int i=0;i<DuelPackPageSize&&first+i<packs.Length;i++)
   DrawDuelPackTile(packs[first+i],new Rect(28+386*i,208,372,406));
  var custom=new Rect(28,642,1144,78);
  DuelFrame(custom,DuelEdge,DuelGlass);
  bool saved=DuelRows(duelState["deck"]).Count==40;
  DuelLabel(new Rect(47,653,213,28),"我的套牌",22,DuelText);
  DuelLabel(new Rect(49,681,583,26),saved?"已保存 40 张 · 可以直接出战":
   "可复制预组，也能从 "+DuelRows(duelState["collection"]).Count+" 张牌里自组",15,DuelMuted);
  if(DuelButton(new Rect(679,658,211,45),saved?"编辑自组套牌":"打开构筑",true,16))DuelCopyDeck();
  if(DuelButton(new Rect(907,658,242,45),"使用自组套牌",saved,17))StartDuelWithPlayerDeck("自组牌组");
  DuelLabel(new Rect(30,724,1139,25),(string)duelState["hint"],14,DuelMuted);
 }

 void StartDuelWithPlayerDeck(JToken deck,bool randomOpponent=false){
  if(randomOpponent)duelOpponentPack=null;
  DuelSend("prepare","deck",deck);
 }

 void DrawDuelOpponentChoice(Rect rect){
  if(DuelButton(rect,"对手  ·  "+(duelOpponentPack??"随机匹配"),true,16)){
   duelOpponentPage=0;
   duelChooseOpponent=true;
  }
 }

 void DrawDuelOpponentChooser(JObject[] packs){
  Fill(DuelTable,new Color(.012f,.026f,.045f,.83f));
  DuelPlate(new Rect(154,142,892,514),DuelGold,DuelGlass,17);
  DuelLabel(new Rect(180,165,840,46),"选择人机对手",28,DuelText,TextAnchor.MiddleCenter);
  DuelLabel(new Rect(180,220,840,30),"默认随机匹配。也可以为下一局指定对手的套牌。",16,DuelMuted,TextAnchor.MiddleCenter);
  if(DuelBoardAction(new Rect(452,254,296,43),duelOpponentPack==null?"随机匹配 · 已选择":"使用随机匹配",
    duelOpponentPack==null?DuelTeal:DuelGold,true,16)){
   duelOpponentPack=null;duelChooseOpponent=false;
  }
  int pages=Math.Max(1,(packs.Length+DuelOpponentPageSize-1)/DuelOpponentPageSize);
  duelOpponentPage=Mathf.Clamp(duelOpponentPage,0,pages-1);
  if(pages>1){
   if(DuelButton(new Rect(184,591,87,35),"上一组",duelOpponentPage>0,14))duelOpponentPage--;
   DuelLabel(new Rect(275,591,74,35),(duelOpponentPage+1)+" / "+pages,15,DuelMuted,TextAnchor.MiddleCenter);
   if(DuelButton(new Rect(354,591,87,35),"下一组",duelOpponentPage+1<pages,14))duelOpponentPage++;
  }
  int first=duelOpponentPage*DuelOpponentPageSize;
  for(int i=0;i<DuelOpponentPageSize&&first+i<packs.Length;i++){
   var pack=packs[first+i];
   string name=(string)pack["name"];
   var tile=new Rect(184+i%3*282,312+i/3*65,269,56);
   var accent=PackAccent(pack);
   bool selected=duelOpponentPack==name;
   bool hovered=tile.Contains(Event.current.mousePosition);
   DuelPlate(tile,accent,Color.Lerp(DuelGlass,accent,selected?.30f:hovered?.20f:.08f),10);
   DuelLabel(new Rect(tile.x+13,tile.y+5,tile.width-26,24),(string)pack["opponent"],16,DuelText);
   DuelLabel(new Rect(tile.x+13,tile.y+31,tile.width-26,17),name+" · "+pack["style"],13,accent);
   if(!duelLoading&&GUI.Button(tile,GUIContent.none,GUIStyle.none)){
    duelOpponentPack=name;duelChooseOpponent=false;
   }
  }
  if(DuelButton(new Rect(778,591,233,36),"返回套牌",true,16))duelChooseOpponent=false;
 }

 void DrawDuelPackTile(JObject pack,Rect tile){
  Color accent=PackAccent(pack);
  DuelFrame(tile,accent,DuelGlass);
  DrawDuelPackCover(new Rect(tile.x+7,tile.y+7,tile.width-14,139),pack);
  var role=new Rect(tile.x+18,tile.y+111,104,28);
  Fill(role,DuelGlass);
  DuelLabel(role,(string)pack["style"],15,accent,TextAnchor.MiddleCenter);
  DuelLabel(new Rect(tile.x+18,tile.y+148,tile.width-36,41),(string)pack["name"],29,DuelText);
  DrawDuelPackParagraph(new Rect(tile.x+19,tile.y+196,tile.width-39,45),(string)pack["summary"],16,DuelMuted);
  var keys=DuelRows(pack["key_cards"]);
  for(int i=0;i<Math.Min(keys.Count,DuelPackStages.Length);i++){
   var row=new Rect(tile.x+18,tile.y+248+i*29,tile.width-36,25);
   Fill(row,Color.Lerp(DuelGlass,accent,.09f));
   DuelLabel(new Rect(row.x+9,row.y,53,row.height),DuelPackStages[i],13,accent);
   var card=DuelCard((string)keys[i]);
   DuelLabel(new Rect(row.x+63,row.y,row.width-131,row.height),(string)card?["name"],15,DuelText);
   DuelLabel(new Rect(row.xMax-60,row.y,49,row.height),card?["price"]+" PP",13,DuelMuted,TextAnchor.MiddleRight);
  }
  if(DuelButton(new Rect(tile.x+17,tile.y+345,tile.width-34,44),"查看打法和套牌",true,18)){
   duelPackName=(string)pack["name"];
   duelPackCard=(string)keys.FirstOrDefault();
   duelDeckContentsPage=0;
  }
 }

 void DrawDuelPackDetail(JObject pack){
  Color accent=PackAccent(pack);
  var rows=DuelRows(pack["cards"]).OrderBy(row=>(int)DuelCard((string)row[0])["price"]).ToArray();
  var keys=DuelRows(pack["key_cards"]);
  var steps=DuelRows(pack["sequence"]);
  DuelFrame(new Rect(28,128,392,597),accent,DuelGlass);
  DrawDuelPackCover(new Rect(38,139,372,91),pack);
  DuelLabel(new Rect(49,237,348,43),(string)pack["name"],31,DuelText);
  DuelLabel(new Rect(50,281,345,25),(string)pack["style"],18,accent);
  DrawDuelPackParagraph(new Rect(50,313,348,39),(string)pack["opening"],16,DuelMuted);
  int stageCount=Math.Min(DuelPackStages.Length,Math.Min(keys.Count,steps.Count));
  for(int i=0;i<stageCount;i++){
   string id=(string)keys[i];
   var card=DuelCard(id);
   var row=new Rect(49,353+i*76,350,69);
   bool selected=duelPackCard==id;
   Fill(row,Color.Lerp(DuelGlass,accent,selected ? .21f : .08f));
   if(selected)Fill(new Rect(row.x,row.y,3,row.height),accent);
   DrawDuelArtwork(new Rect(row.x+7,row.y+6,41,56),card);
   DuelLabel(new Rect(row.x+57,row.y+5,47,24),DuelPackStages[i],13,accent);
   DuelLabel(new Rect(row.x+105,row.y+5,153,24),(string)card?["name"],15,DuelText);
   var recipeRow=rows.FirstOrDefault(item=>(string)item[0]==id);
   DuelLabel(new Rect(row.xMax-91,row.y+5,80,24),card?["price"]+" PP · ×"+recipeRow?[1],13,DuelMuted,TextAnchor.MiddleRight);
   DrawDuelPackParagraph(new Rect(row.x+57,row.y+31,row.width-68,34),(string)steps[i],14,DuelText);
   if(!duelLoading&&GUI.Button(row,GUIContent.none,GUIStyle.none))duelPackCard=id;
  }
  DrawDuelOpponentChoice(new Rect(50,594,348,36));
  if(DuelButton(new Rect(50,642,132,52),"复制到构筑",true,16))DuelCopyDeck(pack);
  if(DuelButton(new Rect(192,642,206,52),"用这套开始对决",true,18))StartDuelWithPlayerDeck(pack["name"]);

  DuelFrame(new Rect(440,128,732,597),DuelEdge,DuelGlass);
  DuelLabel(new Rect(460,143,417,39),"套牌清单 · "+rows.Sum(row=>(int)row[1])+" 张",25,DuelText);
  int pages=Math.Max(1,(rows.Length+DuelDeckContentsPageSize-1)/DuelDeckContentsPageSize);
  duelDeckContentsPage=Mathf.Clamp(duelDeckContentsPage,0,pages-1);
  if(pages>1){
   if(DuelButton(new Rect(893,147,76,31),"上一页",duelDeckContentsPage>0,13))duelDeckContentsPage--;
   DuelLabel(new Rect(976,147,84,31),(duelDeckContentsPage+1)+" / "+pages,14,DuelMuted,TextAnchor.MiddleCenter);
   if(DuelButton(new Rect(1072,147,76,31),"下一页",duelDeckContentsPage+1<pages,13))duelDeckContentsPage++;
  }else DuelLabel(new Rect(889,143,260,39),"点选卡牌查看实际效果",15,DuelMuted,TextAnchor.MiddleRight);
  DrawDuelCostCurve(new Rect(460,191,689,35),DuelRows(pack["curve"]),accent);
  int first=duelDeckContentsPage*DuelDeckContentsPageSize;
  for(int i=0;i<DuelDeckContentsPageSize&&first+i<rows.Length;i++){
   var row=rows[first+i];
   string id=(string)row[0];
   var card=DuelCard(id);
   var line=new Rect(460+i%2*349,238+(i/2)*44,340,39);
   bool selected=duelPackCard==id;
   var ink=selected?Color.Lerp(DuelGlass,accent,.25f):new Color(.093f,.16f,.21f);
   Fill(line,ink);
   if(selected)Fill(new Rect(line.x,line.y,3,line.height),accent);
   DuelLabel(new Rect(line.x+12,line.y,52,line.height),card["price"]+" PP",14,accent);
   DuelLabel(new Rect(line.x+70,line.y,209,line.height),(string)card["name"],16,DuelText);
   DuelLabel(new Rect(line.x+279,line.y,50,line.height),"×"+row[1],15,DuelMuted,TextAnchor.MiddleRight);
   if(!duelLoading&&GUI.Button(line,GUIContent.none,GUIStyle.none))duelPackCard=id;
  }
  DrawDuelPackCard(new Rect(460,567,689,137),DuelCard(duelPackCard));
 }

 void DrawDuelCostCurve(Rect strip,JArray curve,Color accent){
  DuelLabel(new Rect(strip.x,strip.y,95,strip.height),"费用分布",15,DuelMuted);
  float width=(strip.width-101)/curve.Count;
  for(int i=0;i<curve.Count;i++){
   float x=strip.x+101+i*width;
   Fill(new Rect(x,strip.y,width-5,strip.height),DuelPanel);
   string cost=i==6?"7+":(i+1).ToString();
   DuelLabel(new Rect(x,strip.y,width-5,strip.height),cost+" PP · "+curve[i],13,accent,TextAnchor.MiddleCenter);
  }
 }

 void DrawDuelPackCard(Rect rect,JObject card){
  if(card==null)return;
  Fill(rect,new Color(.09f,.16f,.20f));
  DrawDuelArtwork(new Rect(rect.x+6,rect.y+6,122,rect.height-12),card);
  DuelLabel(new Rect(rect.x+146,rect.y+7,rect.width-158,37),(string)card["name"],24,DuelText);
  string stats=(string)card["kind"]=="unit"?card["attack"]+" 攻 · "+card["hp"]+" 命":DuelCardTypeName(card);
  DuelLabel(new Rect(rect.x+147,rect.y+47,rect.width-160,20),card["price"]+" PP  ·  "+stats,14,DuelGold);
  DrawDuelPackParagraph(new Rect(rect.x+147,rect.y+78,rect.width-164,50),(string)card["description"],17,DuelText);
 }

 Color PackAccent(JObject pack){
  return DuelPackColors[Mathf.Clamp((int)pack["panel"],0,DuelPackColors.Length-1)];
 }

 void DrawDuelPackCover(Rect rect,JObject pack){
  var cover=ContentTexture("CardDuel/pack-covers");
  if(!cover||(int)pack["panel"]>=3){
   DrawDuelArtwork(rect,DuelCard((string)pack["key_cards"][0]));
   return;
  }
  int panel=(int)pack["panel"];
  float span=1f/3;
  float panelAspect=cover.width/(cover.height*span);
  float rectAspect=rect.width/rect.height;
  float width=Mathf.Min(1,rectAspect/panelAspect);
  float height=span*Mathf.Min(1,panelAspect/rectAspect);
  GUI.DrawTextureWithTexCoords(rect,cover,new Rect((1-width)*.5f,(2-panel)*span+(span-height)*.5f,width,height));
 }

 void DrawDuelPackParagraph(Rect rect,string value,int size,Color color){
  if(string.IsNullOrEmpty(value))return;
  if(duelPackParagraph==null)duelPackParagraph=new GUIStyle(GUI.skin.label){
   alignment=TextAnchor.UpperLeft,clipping=TextClipping.Clip,richText=false,wordWrap=true,
   padding=new RectOffset(0,0,0,0)
  };
  duelPackParagraph.font=UiFontFor(value);
  duelPackParagraph.fontSize=size;
  duelPackParagraph.normal.textColor=color;
  GUI.Label(rect,value,duelPackParagraph);
 }
}
