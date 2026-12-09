using System;
using System.Collections.Generic;
using System.Globalization;
using System.Linq;
using Newtonsoft.Json.Linq;
using UnityEngine;

public partial class Brigade {
 sealed class TemplateControl {
  public string target,id,kind,action,style;
  public Rect area;
  public bool enabled;
  public JObject data,node;
 }
 readonly Dictionary<string,JObject> defaultTemplates=new Dictionary<string,JObject>();
 readonly Dictionary<string,string> templateValues=new Dictionary<string,string>();
 readonly Dictionary<string,Vector2> templateScroll=new Dictionary<string,Vector2>();
 readonly List<TemplateControl> templateControls=new List<TemplateControl>();
 readonly HashSet<string> visitedTemplates=new HashSet<string>();
 readonly HashSet<string> declaredTemplatesDrawn=new HashSet<string>();
 string templateId,templateState,templateWidth,templateFocus,templateFocusBefore,templateEditBefore;
 JObject templateDefinition,templateContext;
 bool templateRestoreFocus;
 Vector2 templatePress;
 string templatePointerTarget;
 bool templatePointerHeld;

 JObject LoadAuthoredTemplate(string id){
  if(managedContent?["templates"]?[id] is JObject authored)return authored;
  if(!defaultTemplates.TryGetValue(id,out var value)){
   var source=Resources.Load<TextAsset>("StudioTemplates/"+id);
   defaultTemplates[id]=value=source?JObject.Parse(source.text):null;
  }
  return value;
 }

 static JToken TemplateField(JObject data,string field){
  JToken current=data;
  foreach(string key in (field??"").Split('.'))current=(current as JObject)?[key];
  return current;
 }
 static double TemplateNumber(JToken token){
  return token!=null&&double.TryParse(token.ToString(),NumberStyles.Float,CultureInfo.InvariantCulture,out var value)?value:0;
 }
 static string TemplateString(JToken token){
  return token==null||token.Type==JTokenType.Null?"":token.ToString();
 }
 static bool TemplateBool(JToken token,bool fallback=true){
  if(token==null)return fallback;
  if(token.Type==JTokenType.Boolean)return (bool)token;
  if(token.Type==JTokenType.Integer||token.Type==JTokenType.Float)return TemplateNumber(token)!=0;
  return token.Type!=JTokenType.Null&&TemplateString(token)!="";
 }
 static JToken TemplateValue(JToken token,JObject data){
  if(!(token is JObject binding))return token;
  if(binding["not"]!=null||binding["all"]!=null||binding["any"]!=null||binding["eq"]!=null||
     binding["ne"]!=null||binding["contains"]!=null||binding["gt"]!=null||binding["lt"]!=null)
   return new JValue(TemplateMatching(binding,data));
  string field=(string)binding["field"];
  if(field!=null)return TemplateField(data,field);
  var args=(binding["args"] as JArray??new JArray()).Select(value=>TemplateValue(value,data)).ToArray();
  var left=args.FirstOrDefault();
  var right=args.Length>1?args[1]:null;
  switch((string)binding["expr"]){
   case "add":return new JValue(TemplateNumber(left)+TemplateNumber(right));
   case "subtract":return new JValue(TemplateNumber(left)-TemplateNumber(right));
   case "multiply":return new JValue(TemplateNumber(left)*TemplateNumber(right));
   case "concat":return new JValue(string.Concat(args.Select(TemplateString)));
   case "number":return new JValue(TemplateNumber(left).ToString("N0",CultureInfo.InvariantCulture));
   default:return null;
  }
 }
 static bool TemplateMatching(JToken rule,JObject data){
  if(rule is JValue literal&&literal.Type==JTokenType.Boolean)return (bool)literal;
  if(!(rule is JObject condition))return false;
  if(condition["all"] is JArray all)return all.All(test=>TemplateMatching(test,data));
  if(condition["any"] is JArray any)return any.Any(test=>TemplateMatching(test,data));
  if(condition["not"]!=null)return !TemplateMatching(condition["not"],data);
  var left=TemplateField(data,(string)condition["field"]);
  if(condition["eq"]!=null)return JToken.DeepEquals(left,TemplateValue(condition["eq"],data));
  if(condition["ne"]!=null)return !JToken.DeepEquals(left,TemplateValue(condition["ne"],data));
  if(condition["contains"]!=null)return TemplateString(left).IndexOf(TemplateString(TemplateValue(condition["contains"],data)),StringComparison.CurrentCultureIgnoreCase)>=0;
  if(condition["gt"]!=null)return TemplateNumber(left)>TemplateNumber(TemplateValue(condition["gt"],data));
  if(condition["lt"]!=null)return TemplateNumber(left)<TemplateNumber(TemplateValue(condition["lt"],data));
  return TemplateBool(left,false);
 }
 static JObject TemplateState(JToken states,JObject data){
  return (states as JArray)?.OfType<JObject>().Where(s=>TemplateMatching(s["when"],data))
   .OrderByDescending(s=>(int?)s["priority"]??0).FirstOrDefault();
 }
 static Rect TemplateRect(JToken token,JObject data,Vector2 origin){
  var rect=TemplateValue(token,data) as JArray;
  return rect?.Count==4?new Rect(origin.x+(float)rect[0],origin.y+(float)rect[1],(float)rect[2],(float)rect[3]):new Rect();
 }
 static JArray TemplateRectData(Rect rect){return new JArray(rect.x,rect.y,rect.width,rect.height);}
 JObject TemplateNode(JObject node,string id,List<JObject> patches){
  JObject result=node;
  foreach(var patch in patches)if(patch?[id] is JObject overrides){
   if(result==node)result=(JObject)node.DeepClone();
   foreach(var value in overrides)result[value.Key]=value.Value.DeepClone();
  }
  return result;
 }
 Color TemplateColor(string key){
  switch(key){
   case "white":return Color.white;
   case "paper":return paper;
   case "mazeLight":return mazeLight;
   case "sky":return sky;
   case "mint":return mint;
   case "gold":return gold;
   case "ivory":return ivory;
   case "rose":return rose;
   case "sold":return new Color(.8f,.82f,.85f);
   case "shade":return new Color(0,0,0,.68f);
   case "studyShade":return new Color(.04f,.06f,.12f,.76f);
   case "studyBody":return new Color(.92f,.93f,.96f,.86f);
   default:return ColorUtility.TryParseHtmlString(key,out var color)?color:navy;
  }
 }
 static TextAnchor TemplateAlignment(string value){
  if(value=="left")return TextAnchor.MiddleLeft;
  if(value=="right")return TextAnchor.MiddleRight;
  return value=="top-left"?TextAnchor.UpperLeft:TextAnchor.MiddleCenter;
 }
 void BeginTemplateDrawing(){
  templateControls.Clear();declaredTemplatesDrawn.Clear();
  templateDefinition=templateContext=null;
 }
 bool DrawAuthoredTemplate(string id,JObject data,JObject runtimeOverrides=null){
  var definition=LoadAuthoredTemplate(id);
  if(definition==null)return false;
  declaredTemplatesDrawn.Add(id);
  var entering=visitedTemplates.Add(id);
  if(entering&&(bool?)definition["resetOnRestart"]==true)
   foreach(string entry in templateValues.Keys.Where(key=>key.StartsWith(id+"/",StringComparison.Ordinal)).ToArray())templateValues.Remove(entry);
  var local=new JObject();
  foreach(var entry in templateValues.Where(value=>value.Key.StartsWith(id+"/",StringComparison.Ordinal)))
   local[entry.Key.Substring(id.Length+1)]=entry.Value;
  data["ui"]=local;
  string width=Screen.width<((int?)definition["breakpoint"]??1000)?"narrow":"wide";
  var state=TemplateState(definition["states"],data);
  if((string)templateDesign?["template"]==id&&templateDesignOutcome!="failure"&&
     templateDesign?["state"] is JValue specified&&TemplateString(specified)!="")
   state=(definition["states"] as JArray)?.OfType<JObject>().FirstOrDefault(s=>(string)s["id"]==(string)specified)??state;
  string selected=(string)state?["id"]??"base";
  var patches=new List<JObject>{
   definition["widths"]?[width] as JObject,state?["patch"] as JObject,
   definition["combinations"]?[width+"."+selected] as JObject,runtimeOverrides
  };
  templateId=id;templateState=selected;templateWidth=width;
  templateDefinition=definition;templateContext=data;
  if(GUI.enabled&&Event.current.type==EventType.KeyDown&&TemplateHandleKeyboard(definition))Event.current.Use();
  DrawTemplateNodes(definition["nodes"] as JArray,data,Vector2.zero,patches,"",null);
  return true;
 }
 void DrawTemplateNodes(JArray nodes,JObject data,Vector2 origin,List<JObject> patches,string instance,Vector2? cell){
  if(nodes==null)return;
  foreach(var original in nodes.OfType<JObject>()){
   string nodeId=(string)original["id"];
   var node=TemplateNode(original,nodeId,patches);
   if(!TemplateBool(TemplateValue(node["visible"],data),node["visible"]==null))continue;
   var rect=TemplateRect(node["rect"],data,origin);
   if((bool?)node["fitCell"]==true&&cell.HasValue)rect.size=cell.Value;
   string kind=(string)node["kind"],text=TemplateString(TemplateValue(node["text"],data));
   string target=templateId+"/"+nodeId+instance;
   bool enabled=GUI.enabled&&(!templateListClip.HasValue||
    templateListClip.Value.width>0&&templateListClip.Value.height>0&&templateListClip.Value.Overlaps(rect))&&
    TemplateBool(TemplateValue(node["enabled"],data),node["enabled"]==null);
   var color=TemplateColor((string)node["color"]??"navy");
   switch(kind){
    case "group":
     if((string)node["pan"]=="horizontal")DrawTemplatePan(node,data,rect,patches,instance,target);
     else DrawTemplateNodes(node["children"] as JArray,data,rect.position,patches,instance,null);
     break;
    case "list":DrawTemplateList(node,data,rect,patches,instance);break;
    case "fill":DrawTemplateSurface(node,data,rect,color,false);break;
    case "panel":DrawTemplateSurface(node,data,rect,color,true);break;
    case "image":DrawTemplateSurface(node,data,rect,color,false);break;
    case "text":
     Type(rect,text,(int?)node["size"]??20,color,TemplateAlignment((string)node["align"]));break;
    case "meter":
     float amount=(float)TemplateNumber(TemplateValue(node["value"],data));
     if((string)node["style"]=="home-meter")HomeStatusTrack(rect,amount,color);else Meter(rect,amount,color);
     break;
    case "native":
     if(!DrawTemplateImage(node,data,rect))DrawTemplateNative((string)node["component"],rect,text,data);
     break;
    case "button":
    case "input":
    case "gesture":
     var control=new TemplateControl{target=target,id=nodeId,kind=kind,action=(string)node["action"],
      style=(string)node["style"]??"tile",area=rect,enabled=enabled,data=data,node=node};
     templateControls.Add(control);
     if(kind=="button")DrawTemplateButton(control,text);
     else if(kind=="input")DrawTemplateInput(control,text);
     else DrawTemplateGesture(control);
     break;
   }
  }
 }
 bool DrawTemplateImage(JObject node,JObject data,Rect rect){
  string asset=TemplateString(TemplateValue(node["asset"],data)),resource=(string)node["resource"];
  var texture=string.IsNullOrEmpty(asset)?null:ManagedTexture(asset);
  if(!texture&&!string.IsNullOrEmpty(resource))texture=ContentTexture(resource);
  if(!texture)return false;
  string fit=(string)node["fit"];
  GUI.DrawTexture(rect,texture,fit=="cover"?ScaleMode.ScaleAndCrop:fit=="contain"?ScaleMode.ScaleToFit:ScaleMode.StretchToFill);
  return true;
 }
 void DrawTemplateSurface(JObject node,JObject data,Rect rect,Color color,bool panel){
  if(DrawTemplateImage(node,data,rect))return;
  if(panel)Sheet(rect,color);
  else if((string)node["kind"]!="image")Fill(rect,color);
 }
 Rect? templateListClip;
 void DrawTemplateList(JObject node,JObject data,Rect rect,List<JObject> patches,string instance){
  var items=TemplateValue(node["items"],data) as JArray;
  if(items==null)return;
  var size=node["cell"] as JArray??new JArray(100,50);
  var gap=node["gap"] as JArray??new JArray(0,0);
  int columns=Math.Max(1,(int?)node["columns"]??1),index=0;
  var visible=items.OfType<JObject>().Where(item=>{
   if(node["filter"]==null)return true;
   var scope=(JObject)item.DeepClone();scope["ui"]=data["ui"]?.DeepClone();
   return TemplateMatching(node["filter"],scope);
  });
  if(node["sort"] is JObject sort&&sort["field"]!=null){
   string field=(string)sort["field"];
   Func<JObject,double> rank=item=>TemplateNumber(TemplateField(item,field));
   visible=(bool?)sort["descending"]==true?visible.OrderByDescending(rank):visible.OrderBy(rank);
  }
  if((int?)node["limit"] is int limit)visible=visible.Take(Math.Max(0,limit));
  var rows=visible.ToArray();
  var scroll=(string)node["overflow"]=="scroll";
  var target=templateId+"/"+(string)node["id"]+instance;
  bool previousListCoordinates=inRecordList;
  Rect? previousClip=templateListClip;
  if(scroll){
   templateScroll.TryGetValue(target,out var before);
   float height=node["scrollHeight"]!=null?(float)TemplateNumber(TemplateValue(node["scrollHeight"],data)):Mathf.Ceil(rows.Length/(float)columns)*((float)size[1]+(float)gap[1]);
   var after=GUI.BeginScrollView(rect,before,new Rect(0,0,Mathf.Max(1,rect.width-20),Mathf.Max(rect.height,height)));
   templateScroll[target]=after;
   templateControls.Add(new TemplateControl{target=target,id=(string)node["id"],kind="scroll",area=rect,enabled=GUI.enabled});
   if(after!=before)RecordTemplateInput("scroll",target,after.y.ToString(CultureInfo.InvariantCulture));
   var visibleRect=new Rect(rect.x,rect.y,Mathf.Max(1,rect.width-20),rect.height);
   if(previousClip is Rect clip)visibleRect=Rect.MinMaxRect(
    Mathf.Max(clip.xMin,visibleRect.xMin),Mathf.Max(clip.yMin,visibleRect.yMin),
    Mathf.Min(clip.xMax,visibleRect.xMax),Mathf.Min(clip.yMax,visibleRect.yMax));
   templateListClip=new Rect(visibleRect.position-rect.position+after,
    new Vector2(Mathf.Max(0,visibleRect.width),Mathf.Max(0,visibleRect.height)));
   rect.position=Vector2.zero;
   // Unity's scroll view owns the clip origin. Type must use the same local
   // coordinates as the background and hit area while inside that clip.
   inRecordList=true;
  }
  try{
  foreach(JObject item in rows){
   var position=new Vector2(rect.x+(index%columns)*((float)size[0]+(float)gap[0]),
       rect.y+(index/columns)*((float)size[1]+(float)gap[1]));
   var local=(JObject)data.DeepClone();
   foreach(var value in item)local[value.Key]=value.Value.DeepClone();
   if(node["itemPosition"]!=null){
    Rect anchor=TemplateRect(node["itemPosition"],local,rect.position);
    position=anchor.position;
   }
   string key=(string)item["id"]??index.ToString(CultureInfo.InvariantCulture);
   var state=TemplateState(node["itemStates"],local);
   var stack=new List<JObject>(patches){state?["patch"] as JObject,node["itemOverrides"]?[key] as JObject};
   DrawTemplateNodes(node["children"] as JArray,local,position,stack,instance+":"+key,new Vector2((float)size[0],(float)size[1]));
   index++;
  }
  }finally{
   inRecordList=previousListCoordinates;
   templateListClip=previousClip;
   if(scroll)GUI.EndScrollView();
  }
 }
 void DrawTemplateButton(TemplateControl control,string text){
  GUI.SetNextControlName(control.target);
  bool clicked=false,primary=TemplateBool(TemplateValue(control.node["primary"],control.data),false);
  switch(control.style){
   case "transparent":clicked=control.enabled&&GUI.Button(control.area,GUIContent.none,GUIStyle.none);break;
   case "hud":clicked=HudButton(control.area,text,control.enabled);break;
   case "home-hit":clicked=control.enabled&&HomeHit(control.area,text);break;
   case "hub-hit":clicked=control.enabled&&HubHit(control.area,text);break;
   case "confirm-tile":clicked=Tile(control.area,text,primary,control.enabled,true);break;
   case "equipment-tab":clicked=control.enabled&&EquipmentTab(control.area,text,primary);break;
   case "home-capsule":case "medallion":clicked=TemplateHomeButton(control,text);break;
   case "rating-forget":
   case "rating-good":if(control.enabled)clicked=StudyRatingButton(control.area,text,control.style=="rating-good"?0:4,out _);break;
   default:clicked=Tile(control.area,text,primary,control.enabled);break;
  }
  if(templateFocus==control.target&&control.enabled&&Event.current.type==EventType.Repaint){
   var r=control.area;
   Fill(new Rect(r.x,r.y,r.width,2),gold);Fill(new Rect(r.x,r.yMax-2,r.width,2),gold);
  }
  if(clicked&&control.enabled)InvokeTemplateControl(control,"click");
 }
 void DrawTemplateInput(TemplateControl control,string initial){
  GUI.SetNextControlName(control.target);
  if(!templateValues.TryGetValue(control.target,out string current))current=initial;
  bool prior=GUI.enabled;GUI.enabled=control.enabled;
  int max=Mathf.Clamp((int?)control.node["maxLength"]??240,1,240);
  string value=(bool?)control.node["multiline"]==true?GUI.TextArea(control.area,current,max):GUI.TextField(control.area,current,max);
  GUI.enabled=prior;
  if(value!=current){
   if(templateFocusBefore!=control.target){templateFocusBefore=control.target;templateEditBefore=current;}
   templateValues[control.target]=value;
  }
  if(templateRestoreFocus&&templateFocus==control.target){
   GUI.FocusControl(control.target);templateRestoreFocus=false;
  }
 }
 bool TemplateHandleKeyboard(JObject definition){
  var e=Event.current;
  var focusable=templatePreviousControls.Where(c=>c.target.StartsWith(templateId+"/",StringComparison.Ordinal)&&c.enabled&&
       (c.kind=="button"||c.kind=="input"));
  var order=(definition["tabOrder"] as JArray)?.Values<string>().ToList();
  var inputs=order==null?focusable.OrderBy(c=>c.area.y).ThenBy(c=>c.area.x).ToArray():
      focusable.OrderBy(c=>order.Contains(c.id)?order.IndexOf(c.id):int.MaxValue).ToArray();
  if(inputs.Length==0)return false;
  var focused=inputs.FirstOrDefault(c=>c.target==GUI.GetNameOfFocusedControl()&&c.kind=="input");
  if(focused!=null&&(e.keyCode==KeyCode.Return||e.keyCode==KeyCode.KeypadEnter||e.keyCode==KeyCode.Escape)){
   var accepted=e.keyCode!=KeyCode.Escape;
   if(!accepted&&templateFocusBefore==focused.target)templateValues[focused.target]=templateEditBefore;
   if(accepted&&templateValues.TryGetValue(focused.target,out var value)){
    SaveTemplateMemory();RecordTemplateInput("text",focused.target,value);
   }
   templateFocusBefore=null;templateFocus=null;GUI.FocusControl(null);
   return true;
  }
  if(focused!=null&&e.keyCode!=KeyCode.Tab)return false;
  if(e.keyCode==KeyCode.Tab){
   int old=Array.FindIndex(inputs,c=>c.target==templateFocus||c.target==GUI.GetNameOfFocusedControl());
   int initial=Array.FindIndex(inputs,c=>c.id==(string)definition["initialFocus"]);
   int next=old<0?e.shift?inputs.Length-1:Math.Max(0,initial):(old+(e.shift?-1:1)+inputs.Length)%inputs.Length;
   templateFocus=inputs[next].target;templateRestoreFocus=inputs[next].kind=="input";return true;
  }
  string chord=(e.control?"Ctrl+":"")+(e.shift?"Shift+":"")+(e.alt?"Alt+":"")+e.keyCode;
  var key=(string)definition["keys"]?[chord];
  var target=inputs.FirstOrDefault(c=>c.kind=="button"&&(key!=null?c.id==key:
      (e.keyCode==KeyCode.Return||e.keyCode==KeyCode.KeypadEnter)&&c.target==templateFocus));
  if(target==null)return false;
  InvokeTemplateControl(target,"key",chord);
  return true;
 }
}
