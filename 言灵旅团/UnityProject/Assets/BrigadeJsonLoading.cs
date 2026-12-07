using System;
using System.Collections;
using System.Threading.Tasks;
using Newtonsoft.Json;
public partial class Brigade {
 IEnumerator DecodeJson<T>(string json,Action<T> accept){
  // Small replies stay immediate; large reports must not stall animation/input.
  if(json.Length<32768){
   T value=default(T);bool failed=false;
   try{value=JsonConvert.DeserializeObject<T>(json);}
   catch(JsonException){notice="页面数据解析失败，请重试。";failed=true;}
   if(failed)yield break;
   accept(value);yield break;
  }
  var task=Task.Run(()=>JsonConvert.DeserializeObject<T>(json));
  while(!task.IsCompleted)yield return null;
  if(task.IsFaulted){notice="页面数据解析失败，请重试。";yield break;}
  accept(task.Result);
 }
}
