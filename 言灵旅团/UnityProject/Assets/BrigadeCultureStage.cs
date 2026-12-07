using UnityEngine;
using System.Linq;
using Newtonsoft.Json.Linq;

public partial class Brigade {
 Texture2D cultureMeadow,cultureBack,cultureStage,culturePrev,cultureSigil;
 float cultureEntryStart=-1;
 const float SigilOnset=.46f, LandingDuration=.16f;
 static readonly Rect CultureStageBounds=new Rect(67,56,491,558);
 float CultureEntryAge => presentationMotion=="none"?1f:Now-cultureEntryStart;
 readonly Texture2D[] cultureCards = new Texture2D[7];
 static readonly string[] cultureCardIds = {"105831","105931","106031","100131","100231","100331","101031"};
 readonly Texture2D[] cultureFaces=new Texture2D[7];
 Texture2D rosterTrim,rosterPill,rosterSelected;
 Texture2D listTitle,listRest,listActive,capBlue,capWhite,sortIcon,slotIcon;
 readonly Texture2D[] roleIcons=new Texture2D[3];
 int rosterSlot;
 Vector2 rosterScroll;
 bool inRosterList;
 static readonly string[] rosterRoles={"全部","突击","守护","治疗"};
 bool statDetails,showPainting;
 int lastRoster=-1,profilePage;
 Texture2D profileHeader,profileFade;
 static readonly string[] statKeys={"max_hp","attack","defense","support"};
 static readonly string[] statNames={"生命上限","攻击","防御","支援"};
 void LoadCultureArt(){
  LoadQueryArt();
  for(int i=0;i<cultureCards.Length;i++) cultureCards[i]=ContentTexture("Culture/"+cultureCardIds[i]);
  for(int i=0;i<cultureFaces.Length;i++)cultureFaces[i]=ContentTexture("Culture/unit-"+cultureCardIds[i]);
  capBlue=ContentTexture("Culture/cap-blue");capWhite=ContentTexture("Culture/cap-white");
  sortIcon=ContentTexture("Culture/sort");slotIcon=ContentTexture("Culture/positions");
  profileFade=new Texture2D(2,1,TextureFormat.RGBA32,false){wrapMode=TextureWrapMode.Clamp,filterMode=FilterMode.Bilinear};
  profileFade.SetPixels(new[]{new Color(1,1,1,0),Color.white});profileFade.Apply(false,true);
  profileHeader=ContentTexture("Culture/profile-header");
  listTitle=ContentTexture("Culture/list-title");
  listRest=ContentTexture("Culture/list-rest");
  listActive=ContentTexture("Culture/list-active");
  string[] iconNames={"attack","guard","support"};
  for(int i=0;i<roleIcons.Length;i++)roleIcons[i]=ContentTexture("Culture/role-"+iconNames[i]);
  rosterTrim=ContentTexture("Culture/roster-trim");
  rosterPill=ContentTexture("Culture/roster-pill");
  rosterSelected=ContentTexture("Culture/roster-selected");
  cultureStage=ContentTexture("Culture/culture-stage");
  cultureSigil=ContentTexture("Culture/culture-sigil");
  culturePrev=ContentTexture("Culture/culture-prev");
  cultureMeadow=ContentTexture("Culture/meadow");cultureBack=ContentTexture("Culture/back");
 }
 void CultureBack(){
  if(statDetails){statDetails=false;return;}
  if(trainConfirm){trainConfirm=false;return;}
  if(equipmentSlotSelect>=0){equipmentSlotSelect=-1;return;}
  if(!rosterOpen&&culturePage==2){if(!CloseFormationChange())LeaveFormation();return;}
  if(rosterOpen)Visit("主页");else{rosterOpen=true;showPainting=false;}
 }
 void OpenMember(int k){lastRoster=featured=k;culturePage=0;rosterOpen=false;statDetails=showPainting=false;equipmentSlotSelect=-1;}
 void DrawMemberStage(JToken member,JToken up,bool hasNext){
  // Shared continuous equipment landscape supplies the complete stage.
  if(cultureEntryStart<0) cultureEntryStart=Now;

  float elapsed=CultureEntryAge;
  // The platform precedes the sigil. The character then descends in front of it.
  if(cultureSigil && elapsed>=SigilOnset)
   UiTexture(new Rect(135,396,350,97),cultureSigil);
  float fall=Mathf.Clamp01((elapsed-SigilOnset)/LandingDuration);
  float footY=447-150*(1-fall*fall);
  bool animated=!showPainting && animatedRigs.ContainsKey(Skins[featured].rig);
  if(elapsed>=SigilOnset && animated){
   var rig=animatedRigs[Skins[featured].rig];var clip=rig.lookup["idle"];
   DrawRigFrame(rig,"idle",presentationMotion=="none"?0:(Now*10)%clip.count,new Vector2(300,footY),180,true);
  }else if(elapsed>=SigilOnset) UiTexture(new Rect(180,150,240,260),heroes[featured],ScaleMode.ScaleToFit);
  var tag=new Rect(210,105,189,40);UiTexture(tag,rosterSelected);Type(tag,heroNames[featured],23,Color.white);
  if(culturePage==0)DrawEquipmentSlots((string)member["character_id"]);
  else Type(new Rect(208,153,220,42),"Lv. "+member["level"],30,new Color(.23f,.65f,.50f));
  
  if(Tile(new Rect(14,510,112,34),showPainting?"看小人":"看立绘"))showPainting=!showPainting;
  if(culturePage==1){
   Type(new Rect(202,461,240,24),"EXP   "+up["xp_total"]+" / "+up["requires_xp_total"],16,navy);
   Meter(new Rect(202,488,240,10),hasNext?((float?)up["xp_total"]??0)/Mathf.Max(1,(float?)up["requires_xp_total"]??1):1,mint);
  }
  EquipmentSurface(new Rect(55,561,507,141),paper);
  FaceBox(new Rect(65,574,80,110),featured);
  float need=(float?)up["requires_xp_total"]??1,xp=(float?)up["xp_total"]??0;
  CultureSummaryRow(574,"RANK",((int?)equipmentGrowth?[(string)member["character_id"]]?["rank"]??1).ToString());
  CultureSummaryRow(615,"Lv.",member["level"].ToString());
  CultureSummaryRow(656,"战力",CharacterPower(member).ToString());
  if(Tile(new Rect(350,610,198,70),"等级强化",true))culturePage=1;
 }
 void CultureSummaryRow(float y,string caption,string value){
  var labelRect=new Rect(149,y,91,29);
  Fill(labelRect,sky);Type(labelRect,caption,18,Color.white);
  Type(new Rect(242,y,99,29),value,18,navy,TextAnchor.MiddleRight);
 }
 Texture2D MemberFace(int key){
  var authored=ManagedMemberArt(key,"icon");
  if(authored)return authored;
  return key>=0&&key<cultureFaces.Length?cultureFaces[key]:null;
 }
 void FaceBox(Rect rect,int key){
  var authored=ManagedMemberArt(key,"icon");
  if(authored){Sheet(rect,paper);UiTexture(rect,authored,ScaleMode.ScaleToFit);return;}
  var inner=new Rect(rect.x+4,rect.y+4,rect.width-8,rect.height-8);
  if(key>=0 && key<cultureFaces.Length && cultureFaces[key]){
   var art=cultureFaces[key];var matrix=GUI.matrix;
   float sx=matrix.MultiplyVector(Vector3.right).magnitude,sy=matrix.MultiplyVector(Vector3.up).magnitude;
   float aspect=(float)art.width/art.height;
   float width=Mathf.Min(inner.width,inner.height*sy*aspect/Mathf.Max(.001f,sx));
   float height=Mathf.Min(inner.height,inner.width*sx/(Mathf.Max(.001f,sy)*aspect));
   inner=new Rect(inner.center.x-width/2,inner.center.y-height/2,width,height);
   Sheet(new Rect(inner.x-4,inner.y-4,inner.width+8,inner.height+8),paper);
   UiTexture(inner,art);
  }else{
   Sheet(rect,paper);
   if(key>=0&&key<heroes.Length&&heroes[key]){if(key<faceCrops.Length)UiTextureUV(inner,heroes[key],faceCrops[key]);else UiTexture(inner,heroes[key],ScaleMode.ScaleToFit);}
  }
 }
 void DrawStatSheet(){
  if(!statDetails||view==null)return;
  var member=Roster().FirstOrDefault(x=>HeroIndex(x)==featured);if(member==null)return;
  string id=(string)member["character_id"];
  var preview=view["learning_view"]["previews"][id];var upgrade=view["nav"]["upgrades"][id];
  bool forecast=profilePage==1;
  Fill(new Rect(0,0,1200,800),new Color(.025f,.06f,.12f,.70f));
  Sheet(new Rect(32,39,1136,724),Color.white);
  UiTexture(new Rect(32,39,1136,52),profileHeader);
  Type(new Rect(40,41,1120,47),"角色资料",26,Color.white);
  var picture=new Rect(35,91,588,562);
  DrawCultureCard(picture,featured);
  UiTextureUV(new Rect(489,picture.y,135,picture.height),profileFade,new Rect(.25f,0,.5f,1));
  if(RoleIndex(featured)<roleIcons.Length&&roleIcons[RoleIndex(featured)]){
   var badge=new Rect(56,522,83,51);
   UiTexture(badge,rosterPill);UiTexture(badge,roleIcons[RoleIndex(featured)],ScaleMode.ScaleToFit);
  }
  Type(new Rect(640,97,300,38),heroNames[featured],24,navy,TextAnchor.MiddleLeft);
  Art2RankBadge(new Rect(1000,142,130,26),"RANK");
  Type(new Rect(934,98,207,35),roles[featured]+" · "+((int)member["slot"]<0?"待命":"第 "+((int)member["slot"]+1)+" 阵位"),17,sky);
  Fill(new Rect(622,138,523,2),sky);
  Sheet(new Rect(621,153,524,251),paper);
  string heading=forecast?(preview["after"] is JObject?"等级强化预览":"已达到等级上限"):"当前属性";
  Type(new Rect(642,167,482,50),heading,23,navy,TextAnchor.MiddleLeft);
  string description=forecast?(preview["after"] is JObject?"Lv. "+member["level"]+"  →  "+preview["to_level"]+"    需要 "+upgrade["amount"]+" 训练代币":"当前角色已达到等级上限"):"学习评分积累 UB 能量，达到 10 后可手动释放。";
  Type(new Rect(642,218,480,45),description,17,navy,TextAnchor.MiddleLeft);
  var before=preview["before"];
  var after=forecast?preview["after"] as JObject:null;
  for(int i=0;i<4;i++){
   float x=637+(i%2)*249,y=266+(i/2)*54;
   Fill(new Rect(x,y,105,33),sky);Type(new Rect(x,y,105,33),statNames[i],16,Color.white);
   string value=before[statKeys[i]].ToString();
   if(after!=null)value+=" → "+after[statKeys[i]];
   Type(new Rect(x+105,y,138,33),value,19,navy);
  }
  bool previousPage=ProfileArrow(new Rect(597,247,33,58),false);
  bool nextPage=ProfileArrow(new Rect(1130,247,33,58),true);
  if(previousPage||nextPage)profilePage=1-profilePage;
  for(int i=0;i<2;i++)Fill(new Rect(852+i*18,448,10,8),i==profilePage?sky:Color.gray);
  Type(new Rect(625,467,492,42),"培养进度",21,navy,TextAnchor.MiddleLeft);
  Fill(new Rect(624,507,428,2),sky);
  FaceBox(new Rect(625,518,90,96),featured);
  Type(new Rect(731,521,394,37),"Lv. "+member["level"]+"    累计经验  "+upgrade["xp_total"],19,navy,TextAnchor.MiddleLeft);
  int accountLevel=(int?)playerProfile?["player_level"]??1;
  Type(new Rect(731,562,406,42),"角色上限按玩家 Lv."+accountLevel+" · 通关冒险获得账号经验",16,sky,TextAnchor.MiddleLeft);
  if(StageButton(new Rect(335,673,257,74),"返回培养",false))statDetails=false;
  if(StageButton(new Rect(607,673,257,74),"查看强化",true)){statDetails=false;culturePage=1;}
 }
 bool ProfileArrow(Rect rect,bool right){
  bool available=GUI.enabled&&!busy;
  bool hovered=available&&rect.Contains(Event.current.mousePosition);
  bool pressed=hovered&&Input.GetMouseButton(0);
  var tint=GUI.color;
  GUI.color=tint*(available?(pressed?new Color(.78f,.86f,.96f):Color.white):new Color(.70f,.72f,.76f,.82f));
  var image=rect;
  if(hovered)image.x+=right?2:-2;
  if(pressed)image.y+=1;
  UiTextureUV(image,mapStep,right?new Rect(1,0,-1,1):new Rect(0,0,1,1));
  GUI.color=tint;
  return available&&UiButton(rect,GUIContent.none,GUIStyle.none);
 }
 void DrawCultureCard(Rect area,int character,bool topAligned=false){
  var authored=ManagedMemberArt(character,"portrait");
  if(authored){UiTexture(area,authored,ScaleMode.ScaleToFit);return;}
  Texture2D art=character<cultureCards.Length?cultureCards[character]:null;
  if(!art){UiTexture(area,heroes[character],ScaleMode.ScaleToFit);return;}
  // Home and culture use different canvas scales; crop in the actual draw space.
  var matrix=GUI.matrix;
  float pixelWidth=matrix.MultiplyVector(new Vector3(area.width,0,0)).magnitude;
  float pixelHeight=matrix.MultiplyVector(new Vector3(0,area.height,0)).magnitude;
  float aspect=pixelWidth/Mathf.Max(.001f,pixelHeight);
  float width=Mathf.Min(1f,aspect*art.height/art.width);
  float height=Mathf.Min(1f,art.width/(aspect*art.height));
  UiTextureUV(area,art,new Rect((1-width)/2,topAligned?1-height:(1-height)/2,width,height));
 }
 bool RosterControl(Rect rect,string caption,bool selected){
  bool available=GUI.enabled&&!busy;
  bool hovered=available&&rect.Contains(Event.current.mousePosition);
  bool pressed=hovered&&Input.GetMouseButton(0);
  var texture=selected?rosterSelected:rosterPill;
  if(!texture)return Tile(rect,caption,selected);
  var tint=GUI.color;
  GUI.color=tint*(available?(pressed?new Color(.78f,.86f,.96f):Color.white):new Color(.70f,.72f,.76f,.82f));
  UiTexture(rect,texture);
  if(hovered&&!pressed)Fill(new Rect(rect.x+6,rect.y+6,rect.width-12,rect.height-12),new Color(1,1,1,.16f));
  Type(rect,caption,20,selected?Color.white:navy);
  if(selected)Fill(new Rect(rect.x+8,rect.yMax-3,rect.width-16,3),new Color(.98f,.80f,.30f));
  GUI.color=tint;
  return available && UiButton(rect,GUIContent.none,GUIStyle.none);
 }
 bool ListOption(Rect rect,string caption,Texture2D icon){
  bool available=GUI.enabled&&!busy;
  bool hovered=available&&rect.Contains(Event.current.mousePosition);
  bool pressed=hovered&&Input.GetMouseButton(0);
  var tint=GUI.color;
  GUI.color=tint*(available?(pressed?new Color(.78f,.86f,.96f):Color.white):new Color(.70f,.72f,.76f,.82f));
  UiTexture(rect,rosterPill);
  if(hovered&&!pressed)Fill(new Rect(rect.x+6,rect.y+6,rect.width-12,rect.height-12),new Color(1,1,1,.16f));
  Type(new Rect(rect.x+3,rect.y,rect.width-35,rect.height),caption,18,navy);
  if(icon)UiTexture(new Rect(rect.xMax-33,rect.y+8,27,28),icon,ScaleMode.ScaleToFit);
  GUI.color=tint;
  return available&&UiButton(rect,GUIContent.none,GUIStyle.none);
 }
  // 竖版角色卡的状态角标：只画有真实数据支撑的状态，不造「可开花 / RANK加成」等假角标。
  // 「解放OK」角标（日服 キャラ一覧 右上橙标）：只在专武解锁条件全部真实满足时显示，
  // 数据取 equipmentGrowth / equipmentMaterials，无数据时返回 false，不伪造。
  // T3：满星判定。星级唯一来源是后端 growth.star（真实 character_blossom.star），
  // equipmentGrowth 缺失或该角色无记录时按 ★1 处理，绝不假设或伪造星级。
  int RosterStar(JToken m){
   if(m==null||equipmentGrowth==null)return 1;
   string cid=(string)m["character_id"];
   var g=equipmentGrowth[cid] as JObject;
   if(g==null)return 1;
   return (int?)g["star"]??1;
  }
  bool CanUnlockUnique(JToken m){
  string cid=(string)m["character_id"];
  var g=equipmentGrowth?[cid] as JObject;
  if(g==null||g["unique"] is JObject)return false;
  int star=(int?)g["star"]??1;
  var need=g["unique_unlock"] as JObject;
  if(need==null||star<((int?)need["star"]??3))return false;
  return MaterialCount("角色记忆碎片")>=((int?)need["shards"]??50)
      && MaterialCount("属性原石")>=((int?)need["stones"]??30);
 }
 void RosterBadge(Rect r,string text,Color tint){
  Fill(r,new Color(.05f,.09f,.15f,.84f));
  Fill(new Rect(r.x,r.y,3,r.height),tint);
  Type(r,text,12,Color.white);
 }
 // 星形排布：实的心=已达 Rank，空心=未达。数据来自 equipmentGrowth.rank（1→4），非伪造星级。
 void RankStars(Rect r,int rank){
  int cap=4;
  for(int i=0;i<cap;i++){
   var star=new Rect(r.x+i*(r.width/cap),r.y,r.width/cap,r.height);
   Type(star,i<rank?"★":"☆",17,i<rank?gold:new Color(.62f,.68f,.76f));
  }
 }
 void DrawRoster(JToken[] members){
  EquipmentSurface(new Rect(50,90,1100,602),paper);
  DrawRosterToolbar();
  if(Tile(new Rect(945,80,187,34),"协战角色 · 砚灯",false,!busy))OpenCompanion();
  var shown=QueryResults(members).ToArray();
  int index=0;
  // Keep the same landscape card geometry when filters change the result count.
  // All three columns stay inside the sheet; three rows fit above the bottom dock.
  const int cols=3;
  const float cw=340, ch=198, gx=16, gy=18;
  bool rosterPointerInside=new Rect(65,118,1068,564).Contains(Event.current.mousePosition);
  var priorRosterSkin=GUI.skin;GUI.skin=RosterScrollSkin();
  inRosterList=true;
  rosterScroll=GUI.BeginScrollView(new Rect(65,118,1068,564),rosterScroll,new Rect(0,0,1052,Mathf.Max(564,12+Mathf.Ceil(shown.Length/3f)*(ch+gy))),false,false,GUIStyle.none,GUI.skin.verticalScrollbar);
  foreach(var m in shown){
   int k=HeroIndex(m);
   Rect card=new Rect((index%cols)*(cw+gx),4+(index/cols)*(ch+gy),cw,ch);index++;
   bool available=GUI.enabled&&!busy;
   bool hot=available&&rosterPointerInside&&card.Contains(Event.current.mousePosition);
   bool inParty=(int?)m["slot"]>=0;
   EquipmentSurface(card,paper,true);
   var art=new Rect(card.x+4,card.y+4,cw-8,ch-8);
   DrawCultureCard(art,k,true);
   Fill(new Rect(art.x,art.yMax-28,art.width,28),new Color(.05f,.09f,.16f,.38f));
   RosterEdge(card,lastRoster==k,RosterStar(m)>=6);
   CardCornerDiamond(new Vector2(card.x+14,card.y+2));
   CardIdentityBadges(new Rect(card.x+9,card.y+13,72,32),k);
   var nameplate=new Rect(art.x+4,art.yMax-56,art.width-8,27);
   Fill(nameplate,new Color(.07f,.12f,.22f,.78f));
   Type(new Rect(nameplate.x+8,nameplate.y,nameplate.width-16,27),heroNames[k]+" · "+roles[k]+(k==2?" · 黎明界UB打后排":""),16,Color.white,TextAnchor.MiddleLeft);
   // 右上：收藏丝带
   var pin=new Rect(card.xMax-40,card.y+7,33,31);
   bool pinHot=available&&pin.Contains(Event.current.mousePosition);
   bool pinned=IsPinned(m);CardRibbon(pin,pinned,pinHot);
   if(available&&UiButton(pin,GUIContent.none,GUIStyle.none)){Submit("rosterPin",new JObject{["member"]=m["character_id"],["marked"]=!pinned});GUI.EndScrollView();GUI.skin=priorRosterSkin;inRosterList=false;return;}
   // RANK 星形 + 等级
   string cid=(string)m["character_id"];int rank=1,star=1,starMax=6;
   if(equipmentGrowth!=null){var g=equipmentGrowth[cid];if(g!=null){rank=(int?)g["rank"]??1;star=(int?)g["star"]??1;starMax=(int?)g["star_max"]??6;}}
   // 官方对应 #15：金★/灰☆ 表示真实星级 character_blossom.star（★1→★6），RANK 另用文字角标。
   var stars=new Rect(card.x+9,card.y+ch-31,144,26);
   for(int si=0;si<starMax;si++)
    Type(new Rect(stars.x+si*(stars.width/starMax),stars.y,stars.width/starMax,stars.height),
         si<star?"★":"☆",21,si<star?gold:new Color(.62f,.68f,.76f));
   string metric=orderKey==OrderKey.Level?"Lv."+m["level"]:
    orderKey==OrderKey.Name?heroNames[k]:orderKey==OrderKey.Position?new[]{"","前卫","中卫","后卫"}[RosterPosition(k)]:
    orderKey==OrderKey.Favorite?(IsPinned(m)?"已收藏":"未收藏"):
    orderLabels[(int)orderKey]+" "+QueryNumber(m,orderKey).ToString("N0");
   CardOutlineText(new Rect(card.x+145,card.y+ch-32,cw-154,27),metric,20,Color.white,TextAnchor.MiddleRight);
   if(available&&UiButton(card,GUIContent.none,GUIStyle.none))OpenMember(k);
  }
  GUI.EndScrollView();GUI.skin=priorRosterSkin;
  inRosterList=false;
  if(index==0){
   Type(new Rect(230,292,740,53),"没有符合当前条件的成员",25,navy);
   if(RosterControl(new Rect(483,369,235,52),"显示全部成员",true)){roleFilter=0;rosterSlot=0;rosterStatus=0;rosterAffinity=0;applied=new QueryFilter();}
  }
 }
}
