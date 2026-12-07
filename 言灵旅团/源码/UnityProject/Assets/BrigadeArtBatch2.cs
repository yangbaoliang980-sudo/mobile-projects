using UnityEngine;

// 第二批原创美术资源（C 组 12 张）的懒加载与绘制辅助。
// 设计约束：
//   1. 全部 null-safe —— 任一贴图缺失都静默跳过，绝不改变既有交互与数据逻辑。
//   2. 不覆盖任何既有九宫格资源，技能名条由调用方在失败时回退原 Slice()。
//   3. 只做绘制叠加，不新增状态、不碰存档、不改数值。
public partial class Brigade {
 Texture2D[] art2Badges;
 Texture2D art2Bar, art2Radial, art2Frame, art2Gem, art2Ribbon, art2Rank, art2Filigree;
 bool art2Ready;
 GUIStyle art2FrameStyle;

 static readonly string[] art2ElementKeys = {"fire", "water", "wind", "light", "dark"};

 void EnsureArt2(){
  if(art2Ready)return;
  art2Ready = true;
  art2Badges = new Texture2D[art2ElementKeys.Length];
  for(int i=0;i<art2ElementKeys.Length;i++)
   art2Badges[i] = ContentTexture("ElementBadges/"+art2ElementKeys[i]);
  art2Bar       = ContentTexture("UbArt/skill-name-bar");
  art2Radial    = ContentTexture("UbArt/ub-radial");
  art2Frame     = ContentTexture("UbArt/card-frame");
  art2Gem       = ContentTexture("UbArt/corner-gem");
  art2Ribbon    = ContentTexture("UbArt/star-ribbon");
  art2Rank      = ContentTexture("UbArt/rank-badge");
  art2Filigree  = ContentTexture("UbArt/panel-filigree");
 }

 // 属性角标与筛选共用真实属性；缺失数据时不绘制猜测的属性。
 void Art2Badge(Rect r,int key){
  EnsureArt2();
  if(art2Badges==null || key<0||key>=Skins.Length)return;
  int affinity=System.Array.IndexOf(affinityLabels,MemberAffinity(Skins[key].member))-1;
  if(affinity<0||affinity>=art2Badges.Length)return;
  var t = art2Badges[affinity];
  if(t)UiTexture(r,t,ScaleMode.ScaleToFit,true);
 }

 // C06 · UB 技能名条。返回 false 时调用方回退原有九宫格条。
 bool Art2NameBar(Rect r){
  EnsureArt2();
  if(!art2Bar)return false;
  UiTexture(r,art2Bar,ScaleMode.StretchToFill,true);
  return true;
 }

 // C07 · UB 放射光叠加层（画在暗底之上、角色之下）
 void Art2Radial(Rect r,float alpha){
  EnsureArt2();
  if(!art2Radial || alpha<=0f)return;
  var saved = GUI.color;
  GUI.color = new Color(1,1,1,Mathf.Clamp01(alpha));
  UiTexture(r,art2Radial,ScaleMode.ScaleAndCrop,true);
  GUI.color = saved;
 }

 // C08 · 九宫格卡框。用 GUIStyle.border 让四角装饰在任意卡片比例下不被拉伸。
 void Art2CardFrame(Rect r){
  EnsureArt2();
  if(!art2Frame)return;
  if(art2FrameStyle==null){
   art2FrameStyle = new GUIStyle();
   art2FrameStyle.normal.background = art2Frame;
   art2FrameStyle.border = new RectOffset(96,96,80,80);
  }
  art2FrameStyle.Draw(r,GUIContent.none,false,false,false,false);
 }

 // C08-C10 · 角色一览卡：四角宝石 + 顶部星级丝带。
 // 2026-11-09 修正：角色卡已有 Culture/roster-trim 细藤蔓卡框；此处再叠一层
 // C08 card-frame 会形成「双层大金框」并遮挡插画（819x512 素材按
 // RectOffset(96,96,80,80) 九宫格画在 258x252 卡片上，四角装饰被原尺寸放大）。
 // 卡框统一由 roster-trim 负责，需要换框时直接同名覆盖那张贴图即可。
 void Art2CardDecor(Rect card,int key){
  EnsureArt2();
  if(art2Gem){
   const float s = 17f;
   UiTexture(new Rect(card.x+2,card.y+2,s,s),art2Gem,ScaleMode.ScaleToFit,true);
   UiTexture(new Rect(card.xMax-s-2,card.y+2,s,s),art2Gem,ScaleMode.ScaleToFit,true);
   UiTexture(new Rect(card.x+2,card.yMax-s-2,s,s),art2Gem,ScaleMode.ScaleToFit,true);
   UiTexture(new Rect(card.xMax-s-2,card.yMax-s-2,s,s),art2Gem,ScaleMode.ScaleToFit,true);
  }
  if(art2Ribbon)
   UiTexture(new Rect(card.center.x-20,card.y-7,40,34),art2Ribbon,ScaleMode.ScaleToFit,true);
 }

 // C11 · 角色资料面板的 RANK 底牌；文字仍由程序 Type() 绘制，图里不含字。
 void Art2RankBadge(Rect r,string caption){
  EnsureArt2();
  if(!art2Rank)return;
  UiTexture(r,art2Rank,ScaleMode.StretchToFill,true);
  Type(r,caption,13,Color.white);
 }

 // C12 · 面板四角藤蔓角饰。单角素材用负 UV 做水平/垂直镜像，避免矩阵旋转影响后续绘制。
 void Art2FiligreeCorners(Rect r){
  EnsureArt2();
  if(!art2Filigree)return;
  const float s = 36f;
  var t = art2Filigree;
  UiTextureUV(new Rect(r.x+2,r.y+2,s,s),t,new Rect(0,0,1,1));
  UiTextureUV(new Rect(r.xMax-s-2,r.y+2,s,s),t,new Rect(1,0,-1,1));
  UiTextureUV(new Rect(r.x+2,r.yMax-s-2,s,s),t,new Rect(0,1,1,-1));
  UiTextureUV(new Rect(r.xMax-s-2,r.yMax-s-2,s,s),t,new Rect(1,1,-1,-1));
 }
}
