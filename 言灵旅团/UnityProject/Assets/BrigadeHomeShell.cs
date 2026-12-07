using System.Collections.Generic;
using System.Linq;
using UnityEngine;

public partial class Brigade {
 bool trainingFromDock, viewingHome;
 int homeHero=2, previousHero=2, homeBannerPage;
 float heroChanged=-10, pageChanged=-10;
 readonly Dictionary<string,Texture2D> homeIcons=new Dictionary<string,Texture2D>();
 Texture2D coinTexture;
 Texture2D homeGradient;
 Texture2D Coin(){
  if(coinTexture)return coinTexture;
  int s=64;coinTexture=new Texture2D(s,s,TextureFormat.RGBA32,false);
  for(int y=0;y<s;y++)for(int x=0;x<s;x++){
   float dx=(x+.5f)/s-.5f,dy=(y+.5f)/s-.5f;float d=Mathf.Sqrt(dx*dx+dy*dy);
   if(d>.5f){coinTexture.SetPixel(x,y,new Color(0,0,0,0));continue;}
   Color c=Color.Lerp(new Color(1,.93f,.6f),new Color(.84f,.6f,.16f),Mathf.Clamp01(d*1.7f));
   if(d>.43f)c=Color.Lerp(c,new Color(.6f,.4f,.07f),Mathf.Clamp01((d-.43f)/.07f));
   if(d>.27f&&d<.33f)c=Color.Lerp(c,new Color(.72f,.5f,.1f),.5f);
   coinTexture.SetPixel(x,y,c);
  }
  coinTexture.Apply();return coinTexture;
 }
 void DrawCoin(Rect r){var c=GUI.color;GUI.color=Color.white;UiTexture(r,Coin(),ScaleMode.ScaleToFit);GUI.color=c;}
 Texture2D topGlow;
 void TopGlowFill(Rect r){
  if(!topGlow){
   int h=32;topGlow=new Texture2D(1,h,TextureFormat.RGBA32,false);
   for(int y=0;y<h;y++)topGlow.SetPixel(0,y,Color.Lerp(new Color(1,1,1,.55f),new Color(1,1,1,0f),y/(float)(h-1)));
   topGlow.Apply();
  }
  var c=GUI.color;GUI.color=Color.white;UiTexture(r,topGlow,ScaleMode.StretchToFill);GUI.color=c;
 }
 Texture2D glowTexture;
 Texture2D Glow(){
  if(glowTexture)return glowTexture;
  int s=128;glowTexture=new Texture2D(s,s,TextureFormat.RGBA32,false);
  for(int y=0;y<s;y++)for(int x=0;x<s;x++){
   float dx=(x+.5f)/s-.5f,dy=(y+.5f)/s-.5f;
   float d=Mathf.Sqrt(dx*dx+dy*dy)*2f;
   float a=Mathf.Clamp01(1f-d);a=a*a;
   glowTexture.SetPixel(x,y,new Color(1,1,1,a));
  }
  glowTexture.Apply();return glowTexture;
 }
 void DrawGlow(Rect r,float alpha){
  var c=GUI.color;GUI.color=new Color(1,.98f,1,alpha);UiTexture(r,Glow(),ScaleMode.StretchToFill);GUI.color=c;
 }
 Texture2D circleTexture;
 Texture2D Circle(){
  if(circleTexture)return circleTexture;
  int s=96;circleTexture=new Texture2D(s,s,TextureFormat.RGBA32,false);
  for(int y=0;y<s;y++)for(int x=0;x<s;x++){
   float dx=(x+.5f)/s-.5f,dy=(y+.5f)/s-.5f;
   float d=Mathf.Sqrt(dx*dx+dy*dy)*2f;
   float a=Mathf.Clamp01((1f-d)*5f);
   circleTexture.SetPixel(x,y,new Color(1,1,1,a));
  }
  circleTexture.Apply();return circleTexture;
 }
 void DrawCircle(Rect r,Color tint){
  var c=GUI.color;GUI.color=tint;UiTexture(r,Circle(),ScaleMode.StretchToFill);GUI.color=c;
 }
 static readonly string[] dockIcons={"home","character","strength","journal","quest","fields-dock","book","shield"};
 static readonly Vector2[] faceAnchor={new Vector2(.52f,.21f),new Vector2(.42f,.27f),new Vector2(.52f,.17f)};
 static readonly Color berry=new Color(.75f,.12f,.40f), ivory=new Color(1,.98f,.92f,.96f);
 Matrix4x4 HomeMatrix(){return Matrix4x4.Scale(new Vector3(Screen.width/1280f,Screen.height/720f,1));}
 Texture2D HomeIcon(string key){if(managedStamp&&key==managedStampKey)return managedStamp;if(!homeIcons.TryGetValue(key,out var t)){t=ContentTexture("HomeDock/"+key);homeIcons[key]=t;}return t;}
 readonly Dictionary<Texture2D,RenderTexture> enlargedIcons=new Dictionary<Texture2D,RenderTexture>();
 Material iconReconstruction;
 Texture IconForPixels(Texture2D source,Rect r){
  float fit=Mathf.Min(r.width*Screen.width/1280f/source.width,r.height*Screen.height/720f/source.height);
  if(fit<=1.05f || !SystemInfo.SupportsRenderTextureFormat(RenderTextureFormat.ARGB32))return source;
  if(enlargedIcons.TryGetValue(source,out var cached) && cached.IsCreated())return PageStudioDerived(cached,source);
  if(!iconReconstruction){
   var shader=Resources.Load<Shader>("IconReconstruction");
   if(!shader||!shader.isSupported)return source;
   iconReconstruction=new Material(shader);
  }
  if(!cached){
   cached=new RenderTexture(source.width*3,source.height*3,0,RenderTextureFormat.ARGB32);
   cached.filterMode=FilterMode.Bilinear;cached.wrapMode=TextureWrapMode.Clamp;
   enlargedIcons[source]=cached;
  }
  var previous=RenderTexture.active;
  Graphics.Blit(source,cached,iconReconstruction);
  RenderTexture.active=previous;
  return PageStudioDerived(cached,source);
 }
 void Stamp(Rect r,string key){
  var tex=HomeIcon(key);
  if(tex && Event.current.type==EventType.Repaint){
   // Fit the source in screen pixels, including the non-uniform home canvas.
   var matrix=GUI.matrix;
   float sx=matrix.MultiplyVector(Vector3.right).magnitude;
   float sy=matrix.MultiplyVector(Vector3.up).magnitude;
   if(sx<=0 || sy<=0)return;
   float fit=Mathf.Min(r.width*sx/tex.width,r.height*sy/tex.height);
   float width=tex.width*fit/sx,height=tex.height*fit/sy;
   var fitted=new Rect(r.center.x-width*.5f,r.center.y-height*.5f,width,height);
   UiTexture(fitted,IconForPixels(tex,fitted),ScaleMode.StretchToFill);
  }
 }
 void PageTransition(){
  float opacity=Mathf.Clamp01(1-(Now-pageChanged)/.17f);
  if(opacity>0)Fill(new Rect(0,0,1200,718),new Color(1,.99f,.96f,opacity*.64f));
 }
 Texture2D kyaruPortrait,kyaruScenery,homePanel,homeArrow,homeAdventure,homeCapsule;
 readonly Texture2D[] kyaruExpressionSheets=new Texture2D[12];
 float kyaruStarted;
 void LoadHomePortrait(){
  const string folder="HomeKyaru/";
  kyaruPortrait=ContentTexture(folder+"1060-face");
  kyaruScenery=ContentTexture(folder+"1060-back");
  homePanel=ContentTexture(folder+"home-info");
  homeArrow=ContentTexture(folder+"home-arrow");
  homeAdventure=ContentTexture(folder+"home-adventure");
  homeCapsule=ContentTexture(folder+"home-capsule");
  for(int i=0;i<kyaruExpressionSheets.Length;i++)
   kyaruExpressionSheets[i]=ContentTexture(folder+"1060-motion-"+i.ToString("00"));
 }
 void DrawKyaruHome(float alpha,float offset){
  var saved=GUI.color;GUI.color=new Color(1,1,1,alpha);
  float fit=Mathf.Max(1,(Screen.height/720f)/(Screen.width/1280f));
  float left=640*(1-fit)+offset;
  var portraitRect=new Rect(left,0,1280*fit,660);
  if(kyaruScenery)UiTexture(portraitRect,kyaruScenery);
  UiTexture(portraitRect,kyaruPortrait);
  // 2026-11-09 修正：1060-motion-* 是配合原 1280x660 「脸部特写」的表情层，
  // 叠在完整半身/全身看板立绘上会造成人设错位与明显的 682x616 矩形接缝。
  // 仅当底图仍是原始特写尺寸时启用；换上新的大尺寸立绘后自动停用。
  bool legacyCloseup = kyaruPortrait && kyaruPortrait.width<=1280 && kyaruPortrait.height<=660;
  if(legacyCloseup && presentationMotion!="none" && presentationMotion!="reduced"){
   int frame=Mathf.FloorToInt(Mathf.Max(0,Now-kyaruStarted)*15)%48;
   var sheet=kyaruExpressionSheets[frame/4];
   var uv=new Rect((frame%2)*.5f,(1-(frame%4)/2)*.5f,.5f,.5f);
   if(sheet)UiTextureUV(new Rect(left+282*fit,0,682*fit,616),sheet,uv);
  }
  GUI.color=saved;
 }
 void DrawHeroCloseup(int hero,float alpha,float offset){
  if(alpha<=0)return;
  if(Skins[hero].rig=="kyaru" && kyaruPortrait){DrawKyaruHome(alpha,offset);return;}
  var managed=ManagedMemberArt(hero,"portrait");
  if(managed){UiTexture(new Rect(260+offset,35,740,625),managed,ScaleMode.ScaleToFit);return;}
  if(hero<cultureCards.Length&&cultureCards[hero]){
   var oldColor=GUI.color;GUI.color=new Color(1,1,1,alpha);
   DrawCultureCard(new Rect(offset,0,1280,660),hero);GUI.color=oldColor;return;
  }
  var tex=heroes[hero];if(!tex||alpha<=0)return;
  var anchor=hero<faceAnchor.Length?faceAnchor[hero]:new Vector2(.5f,.2f);float scale=hero==1?8.5f:7.9f;
  var dest=new Rect(640+offset-anchor.x*tex.width*scale,274-anchor.y*tex.height*scale,tex.width*scale,tex.height*scale);
  var old=GUI.color;GUI.color=new Color(1,1,1,alpha);UiTexture(dest,tex);GUI.color=old;
 }
 void ChangeHomeHero(int delta){CycleHomeBoard(delta);}
 bool HomeHit(Rect r,string tip){return !busy&&GUI.enabled&&UiButton(r,new GUIContent("",tip),GUIStyle.none);}
 void Caption(Rect r,string t,int size){
  Type(r,t,size,Color.white,TextAnchor.MiddleCenter,false,false,true);
 }
 bool Medallion(Rect r,string icon,string name,bool label){
  using(var studioGroup=UiGroup(r,name)){
   if(studioGroup!=null&&!studioGroup.visible)return false;
  bool available=GUI.enabled&&!busy;
  bool hot=available&&r.Contains(Event.current.mousePosition);
  bool pressed=hot&&Input.GetMouseButton(0);
  var old=GUI.color;
  GUI.color=old*(available?(pressed?new Color(.78f,.86f,.96f):Color.white):new Color(.82f,.82f,.82f,.72f));
  float size=hot&&!pressed?64:62;
  Stamp(new Rect(r.center.x-size*.5f,r.y+(pressed?1:0)-(size-62)*.5f,size,size),icon);
  if(label){
   var caption=new Rect(r.x-4,r.y+52,r.width+8,24);
   Type(caption,name,ShortcutLabelSize(name,caption.width),Color.white,TextAnchor.MiddleCenter,false,false,true);
  }
  GUI.color=old;
  return HomeHit(r,name);
  }
 }
 GUIStyle shortcutMeasure;
 Vector2Int shortcutViewport;
 readonly Dictionary<(string,float),int> shortcutSizes=new Dictionary<(string,float),int>();
 int ShortcutLabelSize(string text,float width){
  var viewport=new Vector2Int(Screen.width,Screen.height);
  if(shortcutViewport!=viewport){shortcutSizes.Clear();shortcutViewport=viewport;}
  var key=(text,width);
  if(shortcutSizes.TryGetValue(key,out int size))return size;
  if(shortcutMeasure==null)shortcutMeasure=new GUIStyle(this.label){wordWrap=false};
  float sx=Screen.width/1280f,sy=Screen.height/720f;
  shortcutMeasure.fontSize=Mathf.Max(1,Mathf.RoundToInt(17*sy));
  float needed=shortcutMeasure.CalcSize(new GUIContent(text)).x;
  size=needed<=(width-4)*sx?17:Mathf.Max(1,Mathf.FloorToInt(17*(width-4)*sx/needed));
  shortcutSizes[key]=size;
  return size;
 }
 string quickReviewInfo="建议给首组预留约 1 分钟";
 int quickReviewNotes=-1,quickReviewFirst;
 int homeRatedToday;
 System.Collections.IEnumerator ReadQuickReview(){
  string prior=notice;
  try{
   notice="";
   homeRatedToday=-1;
   yield return Fetch("studyAdventure",Op("learningReport"),j=>homeRatedToday=(int?)j["attempts"]??-1);
   if(HasExpedition())yield break;
   notice="";
   quickReviewNotes=-1;quickReviewFirst=0;
   quickReviewInfo="正在读取可用词卡";
   yield return Fetch("studyAdventure",Op("preflight"),j=>{
    quickReviewNotes=(int?)j["notes"]??-1;
    quickReviewFirst=(int?)j["first_group"]??0;
    string deck=(bool?)j["whole"]==true?"全部牌组":(string)j["decks"]?.FirstOrDefault()??"当前牌组";
    quickReviewInfo=deck+" · 可用 "+quickReviewNotes+" 条";
   });
   if(quickReviewNotes<0)quickReviewInfo="暂时无法读取可用词卡";
  }finally{notice=prior;}
 }
 void DrawHomeLinks(){
  using(var studioGroup=UiGroup(new Rect(16,198,270,402),"学习入口")){
   if(studioGroup!=null&&!studioGroup.visible)return;
  // Left-side shortcuts and one right-side carousel leave the centre for the character.
  HomeCapsule(new Rect(16,202,239,68),"book","学习报告","学习报告");
  bool resume=HasExpedition();
  var review=new Rect(54,286,201,70);
  Sheet(review,paper);
  bool first=stages?.Length>0&&stages[0].valid_confirmed_clear==false;
  Type(new Rect(61,290,187,26),resume?"继续已保存的战斗":quickReviewNotes==0?"检查牌组与复习安排":first?"开始第一次冒险":"开始复习 · 短战",18,navy);
  Type(new Rect(61,318,187,19),resume?ActiveStageLabel():quickReviewInfo,12,sky);
  string opening=quickReviewNotes<0?"正在检查首组":quickReviewNotes==0?"暂无可用词卡":"首组 "+quickReviewFirst+" 张 · 中央广场";
  Type(new Rect(61,337,187,15),resume?"恢复原回合与词卡":opening,11,navy);
  if(HomeHit(review,resume?"继续已保存的战斗":"从主页开始短复习")){
   if(resume)ResumeExpedition();else if(quickReviewNotes==0)OpenStudyScope(false);else StartCoroutine(StartHomeReview());
  }
  HomeCapsule(new Rect(16,367,239,68),"fields-dock","词卡工坊","词卡");
  var member=new Rect(16,463,239,127);
  DrawCultureCard(member,homeHero,true);
  Fill(new Rect(16,556,239,34),new Color(.09f,.13f,.21f,.80f));
  Caption(new Rect(16,556,239,34),"更换看板角色",18);
  if(HomeHit(member,"更换看板角色"))OpenHomePanel(HomePanel.Display);
  var banner=new Rect(958,103,280,204);
  int page=homeBannerPage%3;
  string title=page==0?"主线地图":page==1?"记忆召唤":"学习记录";
  if(page==0&&homeAdventure)UiTexture(new Rect(970,98,260,140),homeAdventure,ScaleMode.ScaleToFit);
  else Stamp(new Rect(1010,108,170,119),page==1?"strength":"book");
  var titlePlate=new Rect(968,241,263,36);
  Fill(titlePlate,new Color(.10f,.17f,.29f,.91f));
  Type(titlePlate,title,24,Color.white);
  var strip=new Rect(968,278,263,31);Fill(strip,new Color(.43f,.12f,.17f,.97f));
  string subtitle=page==0?"浏览区域与通关进度":page==1?"持有 "+((int?)playerProfile?["gacha_tickets"]??0)+" 次冒险扭蛋机会":"查看评分与成长记录";
  Caption(strip,subtitle,16);
  if(HomeHit(new Rect(banner.x,banner.y,banner.width,100),title)||HomeHit(new Rect(banner.x,236,banner.width,71),title)){
   if(page==0)Visit("冒险");
   else if(page==1)OpenEquipmentInventory(4);else Visit("学习报告");
  }
  var paging=new Rect(1015,205,165,31);Fill(paging,new Color(.07f,.12f,.25f,.87f));
  for(int i=0;i<3;i++){
   var dot=new Rect(1030+i*47,214,14,14);DrawCircle(dot,i==page?new Color(.52f,.83f,1):new Color(.72f,.77f,.87f));
   if(HomeHit(new Rect(dot.x-9,dot.y-7,34,29),"推荐第 "+(i+1)+" 页"))homeBannerPage=i;
  }
  }
 }
 GUIStyle homeCapsuleStyle;
 void HomeCapsule(Rect rect,string icon,string title,string destination,Color? tint=null){
  bool available=GUI.enabled&&!busy;
  bool hovered=available&&rect.Contains(Event.current.mousePosition);
  bool pressed=hovered&&Input.GetMouseButton(0);
  var previousColor=GUI.color;
  GUI.color=previousColor*(available?(pressed?new Color(.78f,.86f,.96f):Color.white):new Color(.82f,.82f,.82f,.72f));
  if(homeCapsule){
   if(homeCapsuleStyle==null){
    homeCapsuleStyle=new GUIStyle{border=new RectOffset(16,16,16,16)};
    homeCapsuleStyle.normal.background=homeCapsule;
   }
   if(Event.current.type==EventType.Repaint)homeCapsuleStyle.Draw(rect,GUIContent.none,false,false,false,false);
  }else Sheet(rect,ivory);
  if(tint.HasValue)Fill(new Rect(rect.x+6,rect.y+5,rect.width-12,rect.height-10),tint.Value);
  TopGlowFill(new Rect(rect.x+8,rect.y+4,rect.width-16,Mathf.Max(6,rect.height*.26f)));
  if(hovered&&!pressed)Fill(new Rect(rect.x+5,rect.y+5,rect.width-10,rect.height-10),new Color(1,1,1,.16f));
  Stamp(new Rect(rect.x+8,rect.y+7,61,58),icon);
  int capsuleSize=title.Length>=12?16:(title.Length>=8?19:22);
  Type(new Rect(rect.x+72,rect.y+8,rect.width-85,rect.height-16),title,capsuleSize,navy);
  GUI.color=previousColor;
  if(HomeHit(rect,title)){ if(destination=="__equipment")OpenEquipmentInventory(); else Visit(destination); }
 }
 void HomeStatCaption(Rect area,string text){
  Type(area,text,16,navy);
 }
 // 玩家档案独立字段：由 Call() 的 status 响应填充，避免被其它响应覆盖。
 Newtonsoft.Json.Linq.JObject playerProfile;
 // A3：红点只接真实计数。status.player 缺字段时返回 0，前端据此不显示红点；
 // 绝不写死常亮红点。
 int HomeCounter(string key){
  if(playerProfile==null)return 0;
  return (int?)playerProfile[key]??0;
 }
 void RedDot(Rect anchor,int count,bool asNumber=false){
  if(count<=0)return;
  if(asNumber){
   Fill(anchor,new Color(.90f,.26f,.40f));Type(anchor,count.ToString(),12,Color.white);
  }else Fill(anchor,new Color(.90f,.26f,.40f));
 }
 bool staminaInfo;
 void HomeStats(){
  using(var studioGroup=UiGroup(new Rect(14,16,419,87),"等级和资源")){
   if(studioGroup!=null&&!studioGroup.visible)return;
  EnsureVisualArt();var p=playerProfile;
  int level=(int?)p?["player_level"]??1,xp=(int?)p?["exp"]??0,next=(int?)p?["exp_to_next"]??100;
  // Reference hierarchy: compact two-row resource group at top-left.
  var group=new Rect(14,16,419,87);
  if(vCapsule)UiTexture(group,vCapsule);else Sheet(group,paper);
  if(vMedal)UiTexture(new Rect(12,23,86,84),vMedal);
  Type(new Rect(19,39,72,18),"玩家 Lv.",12,navy);Type(new Rect(19,56,72,42),level.ToString(),30,navy);
  Type(new Rect(105,17,144,24),"EXP "+xp+" / "+next,13,navy);
  HomeStatusTrack(new Rect(106,43,139,10),next>0?(float)xp/next:0,mint);
  Type(new Rect(260,17,144,24),"体力 ∞",17,navy);
  HomeStatusTrack(new Rect(259,43,146,10),1,gold);
  if(HomeHit(new Rect(253,16,174,42),"无限体力说明"))staminaInfo=!staminaInfo;
  DrawCoin(new Rect(105,68,23,23));
  Type(new Rect(135,64,77,30),"训练代币",15,navy,TextAnchor.MiddleLeft);
  Type(new Rect(215,64,37,30),residenceState?["economy"]?["balance"]?.ToString()??"—",17,navy);
  if(HomeHit(new Rect(103,61,145,37),"训练代币明细"))OpenHomePanel(HomePanel.Wallet);
  Type(new Rect(258,64,150,30),"扭蛋 "+((int?)p?["gacha_tickets"]??0)+" ›",18,navy);
  if(HomeHit(new Rect(254,61,173,37),"查看扭蛋机会"))OpenEquipmentInventory(4);
  }
 }
 void DrawPlayerProfile(){
  if(!staminaInfo)return;
  var panel=new Rect(255,115,470,149);Sheet(panel,paper);
  Type(new Rect(274,124,395,30),"无限体力",22,navy,TextAnchor.MiddleLeft);
  Type(new Rect(274,164,424,27),"冒险不消耗体力，不限制挑战次数",18,sky,TextAnchor.MiddleLeft);
  Type(new Rect(274,200,424,52),"每次冒险胜利获得 1 次扭蛋机会。\n同一场战斗重复结算不会重复发放。",16,navy,TextAnchor.MiddleLeft);
  if(HomeHit(new Rect(681,124,36,32),"关闭体力说明"))staminaInfo=false;
  Type(new Rect(681,124,36,32),"×",24,navy);
 }
  void HomeStatFeedback(Rect rect){
  if(!GUI.enabled||busy||!rect.Contains(Event.current.mousePosition))return;
  bool pressed=Input.GetMouseButton(0);
  Fill(new Rect(rect.x+4,rect.y+6,rect.width-8,rect.height-10),
   (pressed?new Color(.72f,.82f,.91f,.9f):new Color(.84f,.91f,.97f,.85f))*GUI.color);
 }
 void HomeStatusTrack(Rect rect,float value,Color color){
  // 胶囊形进度条：浅灰底槽 + 圆角内芯 + 进度主色 + 顶部玻璃高光（糖果质感）
  Fill(rect,new Color(.72f,.78f,.83f));
  Fill(new Rect(rect.x+1,rect.y,rect.width-2,rect.height),new Color(.85f,.89f,.92f));
  Fill(new Rect(rect.x+2,rect.y+1,rect.width-4,rect.height-2),new Color(.90f,.93f,.95f));
  float w=(rect.width-2)*Mathf.Clamp01(value);
  if(w>2){
   Color shade=Color.Lerp(color,new Color(0f,0f,0f,.28f),.5f);
   Fill(new Rect(rect.x+1,rect.y,w,rect.height),shade);
   Fill(new Rect(rect.x+1,rect.y+1,w,rect.height-2),color);
   Fill(new Rect(rect.x+1,rect.y+1,w,Mathf.Max(2,rect.height*.34f)),Color.Lerp(color,Color.white,.5f));
  }
 }
 void DrawHomeViewer(){
  var matrix=GUI.matrix;
  GUI.matrix=HomeMatrix()*Matrix4x4.TRS(new Vector3(-58,0,0),Quaternion.identity,new Vector3(720f/660f,720f/660f,1));
  if(homeGradient)UiTexture(new Rect(0,0,1280,720),homeGradient,ScaleMode.ScaleAndCrop);DrawHomeStanding(homeHero,1,0);GUI.matrix=HomeMatrix();
  var returnHint=new Rect(420,658,440,42);
  Fill(returnHint,new Color(.04f,.07f,.12f,.82f));
  Fill(new Rect(returnHint.x+14,returnHint.y+5,2,returnHint.height-10),new Color(.82f,.73f,.56f,.85f));
  Type(new Rect(returnHint.x+24,returnHint.y,returnHint.width-38,returnHint.height),"点击任意处或按 Esc 返回营地",18,Color.white);
  if(UiButton(new Rect(0,0,1280,720),GUIContent.none,GUIStyle.none))viewingHome=false;
  var e=Event.current;
  if(e.type==EventType.KeyDown&&BackShortcut(e)){viewingHome=false;e.Use();}
  GUI.matrix=matrix;
 }
 void DrawHomeStanding(int hero,float alpha,float offset){
  using(var studioGroup=UiGroup(new Rect(260+offset,110,740,550),"看板角色")){
   if(studioGroup!=null&&!studioGroup.visible)return;
  if(alpha<=0)return;
  var tint=GUI.color;GUI.color=new Color(1,1,1,alpha);
  DrawHomeMotion(hero,new Rect(260+offset,110,740,740),true,true);
  GUI.color=tint;
  }
 }
 void Lobby(){DrawTemplateHome();}
 void SelectDock(string dst,bool active){
  if(labyrinthOpen){labyrinthOpen=false;mazeModal=mazeInfo=null;}
  if(equipmentOpen) {equipmentOpen=false;equipmentPageOverlay=0;equipmentInfo=null;}
  if(dst=="设置"){OpenSettingsHub();return;}
  // 新增的一级入口用浮层/独立面板实现，不新增 SetTab 分支，避免破坏存档恢复。
  if(dst=="装备"){OpenCharacterSelection();return;}
  if(dst=="学习"){OpenGrowthHub(false);return;}
  if(dst=="强化"){OpenCharacterSelection();return;}
  if(!active){Visit(dst);return;}
  if(dst=="角色"){rosterOpen=true;culturePage=0;trainConfirm=false;}
  else if(dst=="冒险"){questPage=0;stageDetails=false;}
 }
 string CurrentDock(){
  if(equipmentOpen)return "角色";
  if(studyHubOpen)return "学习";
  if(growthHubOpen)return "强化";
  if(!desk)return "主页";
  if(tab=="手记"||tab=="学习报告")return "学习";
  if(tab!="队伍")return tab;
  return trainingFromDock && !rosterOpen?"强化":"角色";
 }
 static readonly string[] selectedFooters={"footer-left_home_press","footer-m_unit_press","footer-m_knight_press","footer-m_story_press","footer-m_quest_press","footer-m_town_press","footer-m_story_press","footer-right"};
 void Dock(){
  if(ManagedDockHere)return;
  var original=GUI.matrix;GUI.matrix=HomeMatrix();
  DrawDockContents();
  GUI.matrix=original;
 }
 void DrawDockContents(){
  using(var studioGroup=UiGroup(new Rect(18,655,1244,65),"底部导航")){
   if(studioGroup!=null&&!studioGroup.visible)return;
  const float start=24;float width=1232f/destinations.Length;
  int[] dockArt={0,1,2,3,5,6,7};
  string current=CurrentDock();
  // 整体厚底座：投影 + 米白主体 + 顶面高光 + 亮/暗边（糖果厚质感，对齐日服底座）
  var plate=new Rect(18,655,1244,65);
  // Use the existing ornamental rail, without painting an opaque rectangle over it.
  for(int i=0;i<destinations.Length;i++){
   string dst=destinations[i];int art=dockArt[i];
   var r=new Rect(start+i*width,621,width,99);
   bool active=dst==current;
   bool available=GUI.enabled&&!busy&&!trainConfirm&&!stageDetails&&!statDetails;
   bool hover=available&&r.Contains(Event.current.mousePosition);
   string rail=active?selectedFooters[art]:i==0?"footer-left":i==destinations.Length-1?"footer-right":"footer-m";
   var railTexture=HomeIcon(rail);
   if(railTexture)UiTexture(new Rect(r.x,655,width+1,65),railTexture,ScaleMode.StretchToFill);
   if(hover&&!active)Fill(new Rect(r.x+4,663,width-8,54),new Color(.82f,.88f,1,.22f));
   var originalTint=GUI.color;
   if(!available)GUI.color=originalTint*new Color(.82f,.82f,.82f,.72f);
   float size=active?79:hover?76:72;float y=active?618:hover?621:624;
   if(hover&&Input.GetMouseButton(0))y+=3;
   size=active?97:hover?94:90;y=active?609:615;
   if(art==7)DrawDockCrystal(new Rect(r.center.x-34,y,68,79));
   else Stamp(new Rect(r.center.x-size*.5f,y,size,size),art==6?"book":art==3?"quest_press":dockIcons[art]+"_press");
   var caption=new Rect(r.x,685,width,31);
   Color color=active?new Color(.83f,.37f,.08f):new Color(.28f,.33f,.52f);
   Type(caption,dst,active?22:20,color,TextAnchor.MiddleCenter,false,false,true);
   GUI.color=originalTint;
   if(available&&HomeHit(r,dst))SelectDock(dst,active);
  }
  for(int i=0;i<destinations.Length-1;i++)DockDiamond(new Vector2(start+(i+1)*width,657));
  }
 }
}
