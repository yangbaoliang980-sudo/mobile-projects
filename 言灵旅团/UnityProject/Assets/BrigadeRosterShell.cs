using UnityEngine;
public partial class Brigade {
 GUISkin rosterSkin;
 readonly GUIStyle[] rosterEdges=new GUIStyle[3];
 void DrawRosterToolbar(){
  EnsureArt2();
  for(int i=0;i<affinityLabels.Length;i++){
   var r=new Rect(306+i*77,18,77,46);bool on=AffinitySelected(rosterAffinity,i);
   bool first=i==0,last=i==affinityLabels.Length-1;
   var background=on?listActive:listRest;var end=on?capBlue:capWhite;
   if(background)UiTexture(new Rect(r.x+(first?17:0),r.y,r.width-((first||last)?17:0),r.height),background);
   if(first&&end)UiTexture(new Rect(r.x,r.y,17,r.height),end);
   if(last&&end)UiTextureUV(new Rect(r.xMax-17,r.y,17,r.height),end,new Rect(1,0,-1,1));
   if(i>0)Fill(new Rect(r.x,r.y+3,1,r.height-6),new Color(.55f,.60f,.67f));
   if(i>0&&art2Badges[i-1])UiTexture(new Rect(r.x+3,r.y+7,31,31),art2Badges[i-1],ScaleMode.ScaleToFit);
   Type(i==0?r:new Rect(r.x+34,r.y,40,r.height),affinityLabels[i],22,on?Color.white:navy);
   if(UiButton(r,GUIContent.none,GUIStyle.none)){rosterAffinity=ToggleAffinity(rosterAffinity,i);rosterScroll=Vector2.zero;}
  }
  if(ListOption(new Rect(782,18,132,46),orderLabels[(int)orderKey]+(highFirst?" ↓":" ↑"),sortIcon))OpenQuery(RosterPanel.Sort);
  string caption=roleFilter>0?rosterRoles[roleFilter]:rosterStatus>0?statusLabels[rosterStatus]:applied.Equals(default(QueryFilter))?"全部":"已筛选";
  if(ListOption(new Rect(919,18,133,46),caption,slotIcon))OpenQuery(RosterPanel.Filter);
  if(RosterControl(new Rect(1056,18,121,46),"我的队伍",false)){partyLibrary=true;replacePreset=0;libraryDialog=0;libraryCopySource=0;}
 }
 void EquipmentTabSurface(Rect r,bool on){
  EquipmentSurface(r,paper,true);
  if(on)EquipmentRibbon(new Rect(r.x+3,r.y+3,r.width-6,r.height-6),false);
 }
 void RosterEdge(Rect r,bool selected,bool capped){
  int key=selected?1:capped?2:0;
  if(rosterEdges[key]==null)rosterEdges[key]=MakeEquipmentFrame(Color.clear,key==1?new Color(.20f,.55f,.86f):key==2?new Color(.83f,.67f,.27f):new Color(.79f,.39f,.48f));
  if(Event.current.type==EventType.Repaint)rosterEdges[key].Draw(r,GUIContent.none,false,false,false,false);
 }
 GUISkin RosterScrollSkin(){
  if(rosterSkin)return rosterSkin;
  rosterSkin=Object.Instantiate(GUI.skin);
  var track=new Texture2D(1,1);track.SetPixel(0,0,new Color(.57f,.61f,.66f));track.Apply();
  rosterSkin.verticalScrollbar=new GUIStyle{fixedWidth=8,margin=new RectOffset(3,0,0,0)};
  rosterSkin.verticalScrollbar.normal.background=track;
  var image=new Texture2D(8,28,TextureFormat.RGBA32,false){filterMode=FilterMode.Bilinear};
  for(int y=0;y<28;y++)for(int x=0;x<8;x++){
   float d=Vector2.Distance(new Vector2(x,y),new Vector2(3.5f,Mathf.Clamp(y,4,23)));
   image.SetPixel(x,y,d>3.8f?Color.clear:d>2.8f?new Color(.22f,.44f,.71f):new Color(.47f,.73f,1));
  }
  image.Apply();var thumb=new GUIStyle{fixedWidth=8,border=new RectOffset(4,4,4,4)};thumb.normal.background=image;
  thumb.hover.background=thumb.active.background=thumb.normal.background;
  rosterSkin.verticalScrollbarThumb=thumb;
  rosterSkin.verticalScrollbarUpButton=new GUIStyle{fixedHeight=0};rosterSkin.verticalScrollbarDownButton=new GUIStyle{fixedHeight=0};
  return rosterSkin;
 }
}
