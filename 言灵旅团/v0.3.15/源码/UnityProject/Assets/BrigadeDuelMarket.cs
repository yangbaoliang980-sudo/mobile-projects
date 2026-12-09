using System.Linq;
using Newtonsoft.Json.Linq;
using UnityEngine;

public partial class Brigade {
 const int DuelMarketPageSize=5;
 static readonly Rect DuelMarketTray=new Rect(19,136,206,511);
 static readonly Rect DuelHandTray=new Rect(712,603,465,187);
 int duelMarketPage,duelMarketPressed=-1,duelMarketControl,duelMarketRevision;
 int? duelMarketCard;
 string duelMarketPressedCard;
 bool duelMarketDragging;
 Vector2 duelMarketStart,duelBuyOrigin;
 int duelBuyOriginRevision=-1;
 Texture2D duelArenaArt;

 void DrawDuelBackdrop(){
  var background=ContentTexture("CardDuel/observatory");
  Fill(DuelTable,DuelInk);
  if(background)GUI.DrawTexture(DuelTable,background,ScaleMode.ScaleAndCrop);
  Fill(DuelTable,new Color(.02f,.039f,.075f,.27f));
  Fill(new Rect(0,0,1200,94),new Color(.018f,.043f,.063f,.90f));
  Fill(new Rect(22,92,1156,1),DuelEdge);
 }

 void DrawDuelStage(){
  if(!duelArenaArt)duelArenaArt=ContentTexture("CardDuel/mooncourt-cloister");
  var surface=duelArenaArt?duelArenaArt:ContentTexture("CardDuel/moonlit-table");
  Fill(DuelTable,DuelInk);
  if(surface){
   float physicalAspect=Screen.width/(float)Screen.height;
   float imageAspect=surface.width/(float)surface.height;
   float width=Mathf.Min(1,physicalAspect/imageAspect),height=Mathf.Min(1,imageAspect/physicalAspect);
   GUI.DrawTextureWithTexCoords(DuelTable,surface,new Rect((1-width)*.5f,(1-height)*.76f,width,height));
  }
  Fill(DuelTable,new Color(.026f,.043f,.071f,.07f));
 }

 int DuelMarketPages(int count)=>Mathf.Max(1,(count+DuelMarketPageSize-1)/DuelMarketPageSize);
 Rect DuelMarketCardRect(int slot){
  float height=Mathf.Min(114,89/DuelViewWidth(1,DuelHandAspect));
  return DuelPortrait(71+slot%2*101,198+slot/2*141+(114-height)*.5f,height,DuelHandAspect);
 }
 bool CanBuyDuelCard(int index)=>DuelRows(duelState?["legalBuy"]).Values<int>().Contains(index);

 void ResetDuelMarketInput(){
  if(duelMarketPressed>=0&&duelMarketControl!=0&&GUIUtility.hotControl==duelMarketControl)GUIUtility.hotControl=0;
  duelMarketPressed=-1;
  duelMarketPressedCard=null;
  duelMarketDragging=false;
 }

 string DuelBuyAvailability(JObject card){
  string phase=(string)DuelMatch?["phase"];
  if(phase=="opponent")return "对手回合";
  if(phase!="battle")return "当前不可买入";
  if((int?)DuelPlayer?["handCount"]>=9)return "手牌已满";
  int missing=((int?)card?["price"]??0)-((int?)DuelPlayer?["pp"]??0);
  return missing>0?"差 "+missing+" PP":"当前不可买入";
 }

 void BuyDuelMarketCard(int index,Rect source){
  if(!CanBuyDuelCard(index)||duelLoading||DuelSyncLocked)return;
  duelBuyOrigin=source.center;
  duelBuyOriginRevision=(int?)DuelMatch?["revision"]??-1;
  DuelSend("buy","index",index);
 }

 bool HandleDuelMarketInput(Event ev,JArray cards,bool enabled){
  int control=GUIUtility.GetControlID(663529,FocusType.Passive);
  if(!enabled||!Application.isFocused){
   ResetDuelMarketInput();
   return false;
  }
  int page=Mathf.Clamp(duelMarketPage,0,DuelMarketPages(cards.Count)-1);
  int revision=(int?)DuelMatch?["revision"]??-1;
  if(duelMarketPressed>=0&&(duelMarketRevision!=revision||duelMarketPressed>=cards.Count||
      (string)cards[duelMarketPressed]!=duelMarketPressedCard)){
   ResetDuelMarketInput();
   if(ev.type==EventType.MouseUp||ev.type==EventType.MouseDrag){ev.Use();return true;}
  }
  if(ev.type==EventType.MouseDown&&ev.button==0&&DuelMarketTray.Contains(ev.mousePosition)){
   for(int slot=0;slot<DuelMarketPageSize;slot++){
    int index=page*DuelMarketPageSize+slot;
    if(index>=cards.Count||!DuelMarketCardRect(slot).Contains(ev.mousePosition))continue;
    ResetDuelBoardInput();
    duelMarketPressed=index;
    duelMarketPressedCard=(string)cards[index];
    duelMarketRevision=revision;
    duelMarketStart=ev.mousePosition;
    duelMarketControl=control;
    GUIUtility.hotControl=control;
    ev.Use();
    return true;
   }
  }else if(ev.type==EventType.MouseDrag&&duelMarketPressed>=0){
   duelMarketDragging|=Vector2.Distance(duelMarketStart,ev.mousePosition)>9;
   ev.Use();
   return true;
  }else if(ev.type==EventType.MouseUp&&ev.button==0&&duelMarketPressed>=0){
   int index=duelMarketPressed;
   var source=DuelMarketCardRect(index%DuelMarketPageSize);
   bool dragged=duelMarketDragging||Vector2.Distance(duelMarketStart,ev.mousePosition)>9;
   ResetDuelMarketInput();
   if(dragged&&DuelHandTray.Contains(ev.mousePosition)){
    if(CanBuyDuelCard(index))BuyDuelMarketCard(index,source);
    else ShowDuelBoardHint(DuelBuyAvailability(DuelCard((string)cards[index])));
   }else if(!dragged&&source.Contains(ev.mousePosition))duelMarketCard=index;
   else if(dragged)ShowDuelBoardHint("拖到右下手牌区即可买入。");
   ev.Use();
   return true;
  }
  return duelMarketPressed>=0;
 }

 void DrawDuelMarket(JArray cards,bool live,bool preview=false){
  int count=preview?DuelMarketPageSize:cards.Count;
  int pages=DuelMarketPages(count);
  int page=preview?0:Mathf.Clamp(duelMarketPage,0,pages-1);
  if(!preview)duelMarketPage=page;
  DuelCardRim(DuelMarketTray,DuelEdge,new Color(.026f,.062f,.085f,.94f),15);
  DuelLabel(new Rect(34,146,176,23),"候选牌",19,DuelText);
  DuelLabel(new Rect(34,171,176,20),"拖到手牌区买入",14,DuelTeal);
  if(count==0)
   DrawDuelPackParagraph(new Rect(36,224,173,95),"候选区为空。下回合补充时会在这里显示。",15,DuelMuted);
  for(int slot=0;slot<DuelMarketPageSize;slot++){
   int index=page*DuelMarketPageSize+slot;
   if(index>=count)break;
   var rect=DuelMarketCardRect(slot);
   if(preview){DuelFrame(rect,DuelEdge,DuelPanel);continue;}
   var card=DuelCard((string)cards[index]);
   bool canBuy=live&&CanBuyDuelCard(index);
   DrawDuelTableCard(rect,card,null,canBuy?DuelTeal:DuelEdge,null);
   var caption=new Rect(rect.center.x-48,rect.yMax+4,96,23);
   DuelRounded(caption,canBuy?new Color(.065f,.204f,.21f):new Color(.064f,.107f,.132f),5);
   DuelLabel(caption,canBuy?card["price"]+" PP":DuelBuyAvailability(card),13,canBuy?DuelTeal:DuelMuted,TextAnchor.MiddleCenter);
  }
  if(pages>1&&!preview){
   if(DuelBoardAction(new Rect(124,145,26,24),"‹",DuelGold,page>0,17))duelMarketPage--;
   DuelLabel(new Rect(152,145,34,24),(page+1)+"/"+pages,12,DuelText,TextAnchor.MiddleCenter);
   if(DuelBoardAction(new Rect(188,145,26,24),"›",DuelGold,page+1<pages,17))duelMarketPage++;
  }
 }

 void DrawDuelMarketDrag(Vector2 pointer,JArray cards){
  if(!duelMarketDragging||duelMarketPressed<0||duelMarketPressed>=cards.Count)return;
  var card=DuelCard((string)cards[duelMarketPressed]);
  bool affordable=CanBuyDuelCard(duelMarketPressed);
  bool inside=DuelHandTray.Contains(pointer);
  Color edge=affordable?DuelTeal:DuelAttackColor;
  var slot=new Rect(DuelHandTray.x+5,DuelHandTray.y+2,DuelHandTray.width-10,DuelHandTray.height-5);
  GUI.DrawTexture(slot,Texture2D.whiteTexture,ScaleMode.StretchToFill,true,0,edge,inside?3:1.5f,15);
  float center=Mathf.Clamp(pointer.x,68,1132);
  var rect=DuelPortrait(center,Mathf.Clamp(pointer.y-132,10,625),124,DuelHandAspect);
  DrawDuelTableCard(rect,card,null,edge,null);
  var label=new Rect(center-98,rect.yMax+4,196,23);
  DuelPlate(label,edge,DuelGlass,7);
  DuelLabel(label,affordable?(inside?"松手买入 · "+card["price"]+" PP":"拖到右下手牌区"):DuelBuyAvailability(card),
   14,edge,TextAnchor.MiddleCenter);
 }

 void DrawDuelHandTray(int count){
  DuelRounded(DuelHandTray,new Color(.017f,.044f,.063f,count==0?.49f:.31f),21);
  var title=new Rect(DuelHandTray.x+12,DuelHandTray.y-25,count==0?85:191,23);
  DuelRounded(title,new Color(.027f,.057f,.074f,.90f),6);
  DuelLabel(title,"手牌  "+count+"/9"+(count==0?"":"    拖进战场"),14,DuelText,TextAnchor.MiddleCenter);
  if(count==0)
   DuelLabel(DuelHandTray,(int?)DuelMatch?["rules"]==3?"把候选牌拖到这里":"手牌为空 · 回合开始时抽牌",
    17,DuelTeal,TextAnchor.MiddleCenter);
 }

 void DrawDuelMarketCard(){
  int index=duelMarketCard.Value;
  var cards=DuelRows(DuelPlayer["market"]);
  if(index<0||index>=cards.Count){duelMarketCard=null;return;}
  var card=DuelCard((string)cards[index]);
  Fill(DuelTable,new Color(.012f,.026f,.045f,.78f));
  DuelFrame(new Rect(257,183,686,436),DuelGold,DuelGlass);
  DrawDuelArtwork(new Rect(280,207,225,372),card,true);
  DuelLabel(new Rect(528,209,387,52),(string)card["name"],28,DuelText);
  string type=(string)card["kind"]=="unit"?card["attack"]+" 攻 / "+card["hp"]+" 命":DuelCardTypeName(card);
  DuelLabel(new Rect(529,268,381,32),"买入 "+card["price"]+" PP  ·  "+type,18,DuelGold);
  var marketContext=DuelRows(duelState["marketContext"]);
  string context=index<marketContext.Count?(string)marketContext[index]:"";
  DrawDuelPackParagraph(new Rect(529,318,381,string.IsNullOrEmpty(context)?164:112),(string)card["description"],18,DuelText);
  if(!string.IsNullOrEmpty(context))DrawDuelPackParagraph(new Rect(529,432,381,51),context,15,DuelTeal);
  bool available=CanBuyDuelCard(index);
  if(!available)DuelLabel(new Rect(531,487,372,28),DuelBuyAvailability(card),15,DuelMuted);
  if(DuelButton(new Rect(530,524,178,48),"买入手牌",available,17))
   BuyDuelMarketCard(index,DuelMarketCardRect(index%DuelMarketPageSize));
  if(DuelButton(new Rect(723,524,181,48),"返回战场",true,17))duelMarketCard=null;
 }
}
