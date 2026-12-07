using System.Linq;
using Newtonsoft.Json.Linq;
public partial class Brigade {
 bool IsFieldHighlighted(string side,string key){return (cfg["field_highlights"]?[fieldModel]?[side] as JArray)?.Values<string>().Contains(key)??false;}
 void ToggleFieldHighlight(string side,string key){
  if(cfg["field_highlights"]==null)cfg["field_highlights"]=new JObject();
  if(cfg["field_highlights"][fieldModel]==null)cfg["field_highlights"][fieldModel]=new JObject();
  var model=cfg["field_highlights"][fieldModel];
  if(model[side]==null)model[side]=new JArray();
  var keys=(JArray)model[side];var existing=keys.FirstOrDefault(k=>(string)k==key);
  if(existing!=null)existing.Remove();else keys.Add(key);
 }
 string ExampleRichSide(string side){
  var values=DisplayItems(side).Values<string>().Select(key=>{
   string text=ExampleField(key);if(string.IsNullOrWhiteSpace(text))return "";
   text=text.Replace("<","<\u200b");
   return IsFieldHighlighted(side,key)?"<color=#A04B12><b>"+text+"</b></color>":text;
  }).Where(v=>v.Length>0);
  return string.Join("\n",values);
 }
}
