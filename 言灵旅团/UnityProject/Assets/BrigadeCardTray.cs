using System;
using UnityEngine;
public partial class Brigade {
 const float fanCenter=600,fanBottom=782;
 float backShown;
 GUIStyle reverseStyle;
 Texture2D priconnePanel; // 公主连结风金边面板
 Texture2D PriconnePanel{get{if(!priconnePanel)priconnePanel=ContentTexture("Priconne/panel");return priconnePanel;}}
 Texture2D crownTrim;     // 皇冠/缎带装饰横条（Culture/roster-trim）
 Texture2D CrownTrim{get{if(!crownTrim)crownTrim=ContentTexture("Culture/roster-trim");return crownTrim;}}
 // 词卡学习区底板：日服技能铭牌（九宫格保留两端卷饰）+ 上下金线 + 皇冠纹章。
 // 找不到贴图时回退为柔和渐变，绝不再用一整块纯色。
 void StudyPlate(Rect r,Color glow,bool crown=false){
  var saved=GUI.color;
  // 宽扁条用日服技能铭牌（两端卷饰），较高的面板用日服通用内框，避免卷饰被纵向拉变形。
  string key=r.width/Mathf.Max(1f,r.height)>4f?"battle_bg_skillname_blue":"common_iframe_bg";
  bool plated=false;
  if(battleSlices.TryGetValue(key,out var plate)){
   // 通用内框原本是浅色，压成深蓝以保证白字可读；铭牌本身深色则保持原色。
   GUI.color=key=="common_iframe_bg"?saved*new Color(.18f,.25f,.42f,1f):saved*new Color(1,1,1,.96f);
   plate.Draw(r,GUIContent.none,false,false,false,false);
   plated=true;GUI.color=saved;
  }
  if(!plated){
   Fill(r,new Color(.13f,.18f,.34f,.86f));
   Fill(new Rect(r.x,r.y,r.width,Mathf.Max(2,r.height*.18f)),new Color(.36f,.48f,.74f,.9f));
  }
  Fill(new Rect(r.x+6,r.y,r.width-12,2),new Color(glow.r,glow.g,glow.b,.9f));
  Fill(new Rect(r.x+6,r.yMax-2,r.width-12,2),new Color(.95f,.82f,.48f,.72f));
  // 四角菱形金饰：日服面板常见的铆钉细节
  for(int i=0;i<2;i++){
   float x=i==0?r.x+3:r.xMax-7;
   Fill(new Rect(x,r.center.y-2,4,4),new Color(.98f,.86f,.55f,.85f));
  }
  if(crown&&CrownTrim){
   GUI.color=saved*new Color(1,1,1,.82f);
   UiTexture(new Rect(r.center.x-96,r.y-30,192,34),CrownTrim,ScaleMode.ScaleToFit,true);
   GUI.color=saved;
  }
 }
 // 卡牌学习区底板：替换 OnGUI 全屏浅蓝纯色在舞台图下方露出的那一整块。
 // 日服战斗界面下半部是明亮的象牙白→淡蓝渐变 + 金色分隔线 + 中央纹章，卡牌浮在其上。
 void StudyGround(Rect r){
  const int bands=10;
  for(int i=0;i<bands;i++){
   float a=i/(float)bands;
   var c=Color.Lerp(new Color(.97f,.96f,.92f,.96f),new Color(.72f,.83f,.94f,.97f),a);
   Fill(new Rect(r.x,r.y+r.height*a,r.width,r.height/bands+1),c);
  }
  // 顶部金线 + 白色高光，明确分隔战场与学习区
  Fill(new Rect(r.x,r.y,r.width,3),new Color(.92f,.76f,.40f,.95f));
  Fill(new Rect(r.x,r.y+3,r.width,2),new Color(1,1,1,.72f));
  // 中央皇冠纹章与两侧对称金饰
  if(CrownTrim){
   var saved=GUI.color;GUI.color=saved*new Color(1,1,1,.26f);
   UiTexture(new Rect(r.center.x-150,r.y+6,300,50),CrownTrim,ScaleMode.ScaleToFit,true);
   GUI.color=saved;
  }
  for(int side=0;side<2;side++){
   float x=side==0?r.x+26:r.xMax-26;
   for(int k=0;k<3;k++){
    float y=r.y+34+k*22;
    Fill(new Rect(x-2,y,4,4),new Color(.90f,.76f,.42f,.55f));
   }
  }
  Fill(new Rect(r.x,r.yMax-3,r.width,3),new Color(.92f,.76f,.40f,.65f));
 }
 // 屏幕底部横贯带的替代：不再用一整块 ink 纯色，改为渐变 + 金线 + 中央纹章。
 void StudyBackdrop(Rect r){
  for(int i=0;i<8;i++){
   float a=i/8f;
   Fill(new Rect(r.x,r.y+r.height*a,r.width,r.height/8f+1),new Color(.06f+.03f*a,.09f+.04f*a,.16f+.05f*a,.62f+.30f*a));
  }
  Fill(new Rect(r.x,r.y,r.width,2),new Color(.95f,.82f,.48f,.72f));
  Fill(new Rect(r.x+40,r.y+5,r.width-80,1),new Color(1,1,1,.12f));
  if(CrownTrim){
   var saved=GUI.color;GUI.color=saved*new Color(1,1,1,.30f);
   UiTexture(new Rect(r.center.x-140,r.y+8,280,52),CrownTrim,ScaleMode.ScaleToFit,true);
   GUI.color=saved;
  }
 }
 // 大面积覆盖层：金边白面板 + 顶部皇冠，替换原来一整块半透明色。
 void StudySurface(Rect r,Color wash){
  var panel=PriconnePanel;
  var saved=GUI.color;
  if(panel){
   GUI.color=saved*new Color(wash.r*.6f+.4f,wash.g*.6f+.4f,wash.b*.6f+.4f,.93f);
   UiTexture(r,panel,ScaleMode.StretchToFill,true);
   GUI.color=saved;
  }else Fill(r,wash);
  Fill(new Rect(r.x,r.y,r.width,2),new Color(.95f,.82f,.48f,.85f));
  Fill(new Rect(r.x,r.yMax-2,r.width,2),new Color(.95f,.82f,.48f,.85f));
  if(CrownTrim){
   GUI.color=saved*new Color(1,1,1,.9f);
   UiTexture(new Rect(r.center.x-105,r.y-16,210,34),CrownTrim,ScaleMode.ScaleToFit,true);
   GUI.color=saved;
  }
 }
 static float FanAngle(int i,int count){return (i-(count-1)*.5f)*6f;}
 Rect HandRect(int i,int count){
  float h=135,w=Mathf.Clamp(h*Screen.height/800f/(Screen.width/1200f)*.82f,88,134);
  if(!camp&&session?.hand!=null){
   foreach(var card in session.hand){
    string face=card.Face;
    if(face.Length>18||face.IndexOf('\n')>=0){w=Mathf.Max(w,134);h=156;}
    if(face.Length>42||face.IndexOf('\n')!=face.LastIndexOf('\n')){w=Mathf.Max(w,152);h=171;break;}
   }
  }
  float offset=i-(count-1)*.5f;
  return new Rect(fanCenter+offset*w*.93f-w/2,fanBottom-h+Mathf.Abs(offset)*5,w,h);
 }
 bool FanContains(Vector2 point,Rect rect,float angle){
  float a=-angle*Mathf.Deg2Rad;
  Vector2 d=point-rect.center;
  return rect.Contains(rect.center+new Vector2(d.x*Mathf.Cos(a)-d.y*Mathf.Sin(a),d.x*Mathf.Sin(a)+d.y*Mathf.Cos(a)));
 }
 void CardFace(Rect r,string word,float angle,bool focus,bool activeCard=true,string rich=null){
  if(string.IsNullOrEmpty(rich))rich=null;
  var matrix=GUI.matrix;
  GUI.matrix=matrix*Matrix4x4.TRS(r.center,Quaternion.Euler(0,0,angle),Vector3.one)*Matrix4x4.Translate(-r.center);
  Fill(new Rect(r.x+2,r.y+3,r.width,r.height),new Color(.07f,.05f,.03f,.30f));
  bool burst=activeCard&&HasOverlay&&session.action?.kind=="ub";
  Color rim=burst?UbTone(UbLayerActor()):focus?mint:gold;
  Fill(r,rim);Fill(new Rect(r.x+2,r.y+2,r.width-4,r.height-4),ivory);
  var line=new Color(.66f,.54f,.34f,.55f);
  Fill(new Rect(r.x+8,r.y+10,r.width-16,1),line);Fill(new Rect(r.x+8,r.yMax-11,r.width-16,1),line);
  if(burst){
   // Decorate the margins only; the centre is reserved for the actual field text.
   var pivot=new Vector2(r.center.x,r.y+10);
   var m=GUI.matrix;GUIUtility.RotateAroundPivot(45,pivot);
   Fill(new Rect(pivot.x-3,pivot.y-3,6,6),rim);GUI.matrix=m;
   Fill(new Rect(r.x+8,r.yMax-12,r.width-16,2),rim);
  }
  // The face may be drawn from the rich field, so the size must follow what is
  // actually painted; measuring the short word squeezed long answers into one line.
  string shown=rich??word;
  if(rich==null){
   // A face is one flat line here, so an over-long front gets a short preview instead of
   // wrapping far past the card rim; the raised card still shows the whole text.
   string flat=shown.Replace("\n"," ").Trim();
   if(flat.Length>16)flat=flat.Substring(0,15)+"…";
   shown=flat;
  }
  Type(new Rect(r.x+6,r.y+13,r.width-12,r.height-26),shown,shown.Length>9?15:22,navy,TextAnchor.MiddleCenter,true,rich!=null);
  GUI.matrix=matrix;
 }
 Rect PickedSlot(out int index){
  var hand=session.hand;
  index=Array.FindIndex(hand,c=>c.token==selected.token);
  return HandRect(Mathf.Max(0,index),hand.Length);
 }
 void DrawOtherCards(int index){
  var hand=session.hand;
  for(int i=0;i<hand.Length;i++)if(i!=index)
   // Fan cards stay compact: the rich front belongs to the raised card, otherwise a
   // long sentence overflows the 88px face and paints over the neighbouring cards.
   CardFace(HandRect(i,hand.Length),hand[i].Face,FanAngle(i,hand.Length),false,true,null);
 }
 Rect RaisedSlot(){
  var r=PickedSlot(out int index);DrawOtherCards(index);
  r.y-=67;return r;
 }
 Vector2 frontScroll;
 Rect DrawRaisedFront(string text){
  var r=RaisedSlot();string rich=Array.Find(session.hand,c=>c.token==selected.token)?.front_rich;
  if(text.Length<22 && text.Split('\n').Length<=2){CardFace(r,text,0,true,true,rich);return r;}

  var matrix=GUI.matrix;float sx=matrix.m00,sy=matrix.m11;
  var style=reverseStyle??(reverseStyle=new GUIStyle(label){wordWrap=true,richText=false});
  style.richText=rich!=null;
  style.font=UiFontFor(text);
  style.fontSize=Mathf.Max(1,Mathf.RoundToInt(18*sy));style.normal.textColor=navy;
  float width=text.Length>55||text.Split('\n').Length>3?310:238;
  float height=Mathf.Clamp(style.CalcHeight(new GUIContent(rich??text),(width-38)*sx)/sy+36,r.height,235);
  r=new Rect(r.center.x-width/2,r.yMax-height,width,height);
  CardFace(r,"",0,true);
  var viewport=new Rect((r.x+8)*sx,(r.y+12)*sy,(r.width-16)*sx,(r.height-24)*sy);
  float w=viewport.width-20;var content=new GUIContent(rich??text);float h=Mathf.Max(viewport.height,style.CalcHeight(content,w));
  GUI.matrix=Matrix4x4.identity;
  var previousSkin=GUI.skin;ArchiveScrollSkin(1);GUI.skin=archiveScrollSkin;
  frontScroll=GUI.BeginScrollView(viewport,frontScroll,new Rect(0,0,w,h),false,false);
  GUI.Label(new Rect(0,0,w,h),content,style);GUI.EndScrollView();GUI.skin=previousSkin;GUI.matrix=matrix;
  return r;
 }
 void DrawCardBack(){
  PaintReverse(RaisedSlot(),answer,ref scroll,selected.swipe==1?rose:mint,Mathf.SmoothStep(.28f,1,Mathf.Clamp01((Now-backShown)/.14f)),answerRich);
 }
 void PaintReverse(Rect slot,string text,ref Vector2 scrollPosition,Color edge,float reveal,string rich=null){
  if(string.IsNullOrEmpty(rich))rich=null;
  float sx=GUI.matrix.m00,sy=GUI.matrix.m11;
  if(reverseStyle==null)reverseStyle=new GUIStyle(label){wordWrap=true,richText=false};
  reverseStyle.fontSize=Mathf.Max(1,Mathf.RoundToInt(20*sy));
  reverseStyle.richText=rich!=null;
  reverseStyle.font=UiFontFor(text);
  var content=new GUIContent(rich??text);
  bool inBattle=!camp&&!desk;
  int fields=text.Split('\n').Length;
  float minWidth=inBattle&&fields>=3?224:slot.width;
  float width=Mathf.Clamp(reverseStyle.CalcSize(content).x/sx+32,minWidth,inBattle?320:220);

  float bodyHeight=reverseStyle.CalcHeight(content,Mathf.Floor((width-22)*sx))/sy;
  float h=Mathf.Clamp(bodyHeight+26,56,inBattle?224:120);
  var r=new Rect(slot.center.x-width/2,inBattle?Mathf.Max(504,slot.y+56-h):slot.y+56-h,width,h);
  var matrix=GUI.matrix;

  GUI.matrix=matrix*Matrix4x4.TRS(r.center,Quaternion.identity,new Vector3(reveal,1,1))*Matrix4x4.Translate(-r.center);
  // 公主连结风卡片底：九宫格绘制金边面板，圆角与金边不随拉伸变形。
  var panel=PriconnePanel;
  if(panel){
   var prev=GUI.color;
   GUI.color=prev*new Color(.10f,.07f,.04f,.28f);
   UiTexture(new Rect(r.x+3,r.y+4,r.width,r.height),panel,ScaleMode.StretchToFill,true);
   GUI.color=prev;
   // 九宫格：中间纯白拉伸，四角/四边保持原始比例
   float bx=Mathf.Min(48f,r.width*.28f),by=Mathf.Min(46f,r.height*.34f);
   float u0=bx/panel.width,u1=1-u0,v0=by/panel.height,v1=1-v0;
   float ix0=r.x+bx,ix1=r.xMax-bx,iy0=r.y+by,iy1=r.yMax-by;
   UiTextureUV(new Rect(r.x,r.y,bx,by),panel,new Rect(0,v1,u0,1-v1));
   UiTextureUV(new Rect(ix0,r.y,ix1-ix0,by),panel,new Rect(u0,v1,u1-u0,1-v1));
   UiTextureUV(new Rect(ix1,r.y,bx,by),panel,new Rect(u1,v1,1-u1,1-v1));
   UiTextureUV(new Rect(r.x,iy0,bx,iy1-iy0),panel,new Rect(0,v0,u0,v1-v0));
   UiTextureUV(new Rect(ix0,iy0,ix1-ix0,iy1-iy0),panel,new Rect(u0,v0,u1-u0,v1-v0));
   UiTextureUV(new Rect(ix1,iy0,bx,iy1-iy0),panel,new Rect(u1,v0,1-u1,v1-v0));
   UiTextureUV(new Rect(r.x,iy1,bx,by),panel,new Rect(0,0,u0,v0));
   UiTextureUV(new Rect(ix0,iy1,ix1-ix0,by),panel,new Rect(u0,0,u1-u0,v0));
   UiTextureUV(new Rect(ix1,iy1,bx,by),panel,new Rect(u1,0,1-u1,v0));
   // 评级色：上沿 4px 着色条（上滑薄荷绿 / 下滑玫瑰）
   GUI.color=prev*edge;UiTexture(new Rect(r.x+8,r.y+4,r.width-16,4),Texture2D.whiteTexture);
   GUI.color=prev;
  }else{
   Fill(new Rect(r.x+2,r.y+3,r.width,r.height),new Color(.13f,.09f,.04f,.34f));Fill(r,gold);
   Fill(new Rect(r.x+2,r.y+2,r.width-4,r.height-4),ivory);
   Fill(new Rect(r.x+2,r.y+2,r.width-4,3),edge);
  }
  var body=new Rect(r.x+10,r.y+8,width-20,h-16);
  if(bodyHeight<=body.height)Type(body,rich??text,20,navy,TextAnchor.MiddleCenter,true,rich!=null);
  else if(reveal>.995f){
   float pxWidth=Mathf.Floor(body.width*sx)-20;
   float pxHeight=reverseStyle.CalcHeight(content,pxWidth);
   GUI.matrix=Matrix4x4.identity;
   var previousSkin=GUI.skin;ArchiveScrollSkin(1);GUI.skin=archiveScrollSkin;
   scrollPosition=GUI.BeginScrollView(new Rect(body.x*sx,body.y*sy,body.width*sx,body.height*sy),scrollPosition,new Rect(0,0,pxWidth,pxHeight),false,false);
   reverseStyle.normal.textColor=navy;GUI.Label(new Rect(0,0,pxWidth,pxHeight),content,reverseStyle);GUI.EndScrollView();
   GUI.skin=previousSkin;
   GUI.matrix=matrix;
  }
  GUI.matrix=matrix;
 }
}
