using UnityEngine;

// 第四批「页面视觉对齐」素材接入骨架（2026-11-10）
// 设计原则：全部 Resources.Load 懒加载 + null-safe 绘制；素材缺失时静默跳过或回退原绘制。
// 因此本文件与各调用点在素材到位前**不改变任何现状**；图包落盘后立即生效。
// 配套：iteration/labyrinth100-20261107/visual-diff-20261110/素材提示词包.md、替换映射.json
public partial class Brigade {
 Texture2D vCapsule,vMedal,vGem,vPlus,vPlaque,vDockBase,vDiamond,vBadgeNew,vBadgeCount,
           vGlass,vAura,vDialog,vRound,vMapNode,vChapterRoute,vPortrait;
 readonly Texture2D[] vEquip=new Texture2D[6];
 bool vArtLoaded;

 void EnsureVisualArt(){
  if(vArtLoaded)return;vArtLoaded=true;
  vCapsule   =ContentTexture("UI/topbar-capsule");
  vMedal     =ContentTexture("UI/level-medal");
  vGem       =ContentTexture("UI/gem-icon");
  vPlus      =ContentTexture("UI/plus-button");
  vPlaque    =ContentTexture("UI/title-plaque");
  vDockBase  =ContentTexture("HomeDock/dock-base");
  vDiamond   =ContentTexture("UI/dock-diamond");
  vBadgeNew  =ContentTexture("UI/badge-new");
  vBadgeCount=ContentTexture("UI/badge-count");
  vGlass     =ContentTexture("UI/panel-glass");
  vAura      =ContentTexture("HomeKyaru/home-aura");
  vPortrait  =ContentTexture("HomeKyaru/1060-face");
  vDialog    =ContentTexture("HomeKyaru/dialog-frame");
  vRound     =ContentTexture("UI/round-button");
  vMapNode   =ContentTexture("MapNodes/node-base");
  vChapterRoute=ContentTexture("QuestIcons/chapter-route");
  for(int i=0;i<vEquip.Length;i++)
   vEquip[i]=ContentTexture("Equipment/equip-"+(i+1).ToString("00"));
 }

 // G01/H02/Q10 顶栏分块：返回 false 时调用方回退整条通栏（现状不变）
 bool VisualTopBlocks(Rect bar){
  EnsureVisualArt();
  if(!vCapsule)return false;
  Rect[] blocks={
   new Rect(12,18,92,78),  new Rect(106,20,182,62), new Rect(294,20,194,62),
   new Rect(494,20,190,62), new Rect(698,20,240,62)
  };
  foreach(var b in blocks)UiTexture(b,vCapsule);
  if(vMedal)UiTexture(new Rect(16,12,88,88),vMedal);
  if(vGem)UiTexture(new Rect(502,33,32,32),vGem);
  if(vPlus){
   UiTexture(new Rect(466,36,26,26),vPlus);
   UiTexture(new Rect(658,36,26,26),vPlus);
   UiTexture(new Rect(912,36,26,26),vPlus);
  }
  return true;
 }

 // G11/H20 底部导航厚底座（贴图存在时叠在程序底座之上）
 void VisualDockDecor(Rect plate){
  EnsureVisualArt();
  if(vDockBase)UiTexture(new Rect(plate.x,plate.y-16,plate.width,plate.height+16),vDockBase);
 }

 // G13 每两个导航图标之间的粉色菱形
 void VisualDockDiamond(int index,int count,float start,float width){
  EnsureVisualArt();
  if(!vDiamond||index>=count-1)return;
  UiTexture(new Rect(start+(index+1)*width-8,650,16,16),vDiamond);
 }

 // G09/Q11/R11/M06 页标题金色装饰底：返回 true 时调用方不再画米白外框
 bool VisualTitlePlaque(Rect area){
  EnsureVisualArt();
  if(!vPlaque)return false;
  UiTexture(new Rect(area.x-6,area.yMax-14,area.width+12,42),vPlaque);
  return true;
 }

 // G25/H08 主页放射光：在立绘之前绘制
 void VisualHomeAura(){
  EnsureVisualArt();
  if(vAura)UiTexture(new Rect(0,0,1280,660),vAura);
 }

 // H09 剧情对话框（位置固定，文字由调用方 Type() 绘制）
 void VisualDialogFrame(){
  EnsureVisualArt();
  if(vDialog)UiTexture(new Rect(690,410,560,170),vDialog);
 }

 // H10 右下 5 个圆形功能按钮底（在 Medallion 之前绘制）
 void VisualRoundButtons(){
  EnsureVisualArt();
  if(!vRound)return;
  for(int i=0;i<5;i++)UiTexture(new Rect(786+i*100,541,76,76),vRound);
 }

 // G14/H16 角标：文字/数字由代码绘制，这里只画底
 void VisualBadge(Rect r,bool isCount){
  EnsureVisualArt();
  var t=isCount?vBadgeCount:vBadgeNew;
  if(t)UiTexture(r,t);
 }

 // G17/E12 通用玻璃面板（中央全透明，仅边框装饰）
 void VisualGlassPanel(Rect r){
  EnsureVisualArt();
  // 仅大面板使用；小卡片用会被九宫格比例拉伸，边框变形
  if(vGlass&&r.width>=700&&r.height>=400)UiTexture(r,vGlass);
 }

 // Q01/Q02/Q03 冒险页第二张伪斜面横幅：返回 false 时调用方回退平面矩形
 bool VisualChapterRoute(Rect r){
  EnsureVisualArt();
  if(!vChapterRoute)return false;
  UiTexture(r,vChapterRoute);
  return true;
 }

 // M03 地图节点石板底座（在节点图标之前绘制）
 void VisualMapNodeBase(Rect r){
  EnsureVisualArt();
  if(vMapNode)UiTexture(r,vMapNode);
 }

 // E02 六件装备图标
 bool VisualEquipIcon(Rect r,int index){
  EnsureVisualArt();
  if(index>=0&&index<vEquip.Length&&vEquip[index]){UiTexture(r,vEquip[index]);return true;}
  return false;
 }
}
