using System;
using System.Collections;
using System.IO;
using Newtonsoft.Json.Linq;
using UnityEngine;
using UnityEngine.Networking;

public partial class Brigade {
 JArray historyMedia;
 Texture2D historyImage;
 AudioClip historyClip;
 AudioSource historyAudio;
 string historyMediaMessage,historyFallback;
 int historyMediaIndex,historyMediaGeneration;
 bool historyMediaLoading,historyAudioLoading;
 Action historyRetry;

 void CloseHistoryMedia(){
  historyMediaGeneration++;
  if(historyAudio)historyAudio.Stop();
  if(historyImage)Destroy(historyImage);
  if(historyClip)Destroy(historyClip);
  historyImage=null;historyClip=null;historyMedia=null;
  historyMediaIndex=0;historyFallback=null;historyMediaMessage=null;
  historyMediaLoading=historyAudioLoading=false;
  historyRetry=null;
 }

 void OpenHistoryMedia(JToken cardId,JToken scope){
  CloseHistoryMedia();
  historyRetry=()=>OpenHistoryMedia(cardId,scope);
  if(cardId==null||cardId.Type!=JTokenType.Integer||string.IsNullOrEmpty((string)scope)){
   historyMediaMessage="这条旧记录没有可核对的媒体来源。";
   return;
  }
  StartCoroutine(LoadHistoryMedia(cardId,scope,historyMediaGeneration));
 }

 IEnumerator LoadHistoryMedia(JToken cardId,JToken scope,int generation){
  historyMediaLoading=true;
  string previous=notice;notice="";
  JObject result=null;
  var request=Op("reviewFace");
  request["card_id"]=cardId;request["scope"]=scope;request["with_media"]=true;
  yield return Fetch("studyAdventure",request,reply=>result=reply);
  string failure=notice;notice=previous;
  if(generation!=historyMediaGeneration)yield break;
  historyMediaLoading=false;
  historyFallback=(string)result?["back_display"];
  historyMedia=result?["media"] as JArray;
  historyMediaMessage=(string)result?["reason"]??failure;
  if((bool?)result?["media_unavailable"]==true)historyMediaMessage="部分媒体文件缺失或当前无法预览。";
  if(historyMedia?.Count>0)SelectHistoryMedia(0);
 }

 void SelectHistoryMedia(int index){
  if(historyAudioLoading)return;
  if(historyAudio)historyAudio.Stop();
  if(historyImage)Destroy(historyImage);
  if(historyClip)Destroy(historyClip);
  historyClip=null;historyImage=null;historyMediaIndex=index;
  var entry=historyMedia[index];
  if(!((string)entry["mime"]).StartsWith("image/"))return;
  var texture=new Texture2D(2,2);
  if(texture.LoadImage(Convert.FromBase64String((string)entry["data"])))historyImage=texture;
  else{Destroy(texture);historyMediaMessage="这张图片无法解码。";}
 }

 IEnumerator PlayHistoryAudio(JToken entry,int generation){
  if(historyClip){
   historyAudio.Stop();
   historyAudio.Play();
   yield break;
  }
  historyAudioLoading=true;
  string mime=(string)entry["mime"];
  var type=mime.Contains("wav")?AudioType.WAV:mime.Contains("ogg")?AudioType.OGGVORBIS:AudioType.MPEG;
  string extension=type==AudioType.WAV?".wav":type==AudioType.OGGVORBIS?".ogg":".mp3";
  string file=Path.Combine(Application.temporaryCachePath,"review-"+Guid.NewGuid().ToString("N")+extension);
  try{
   File.WriteAllBytes(file,Convert.FromBase64String((string)entry["data"]));
   using(var request=UnityWebRequestMultimedia.GetAudioClip(new Uri(file).AbsoluteUri,type)){
    yield return request.SendWebRequest();
    if(generation!=historyMediaGeneration)yield break;
    if(request.result==UnityWebRequest.Result.Success)historyClip=DownloadHandlerAudioClip.GetContent(request);
    if(historyClip){
     if(!historyAudio)historyAudio=gameObject.AddComponent<AudioSource>();
     historyAudio.playOnAwake=false;historyAudio.spatialBlend=0;
     historyAudio.clip=historyClip;historyAudio.Play();
    }else historyMediaMessage="这段音频无法播放。";
   }
  }finally{
   if(File.Exists(file))File.Delete(file);
   if(generation==historyMediaGeneration)historyAudioLoading=false;
  }
 }

 void DrawHistoryMedia(){
  Rect stage=new Rect(688,212,244,286);
  Sheet(stage,new Color(.93f,.95f,.98f));
  Type(new Rect(700,216,220,30),"词卡媒体",17,sky);
  if(historyMedia?.Count>0){
   var entry=historyMedia[historyMediaIndex];
   bool image=((string)entry["mime"]).StartsWith("image/");
   string side=(string)entry["face"]=="front"?"正面":"反面";
   Type(new Rect(700,250,220,24),side+" · "+(image?"图片":"音频")+"  "+(historyMediaIndex+1)+"/"+historyMedia.Count,15,sky);
   if(historyImage)UiTexture(new Rect(704,278,212,153),historyImage,ScaleMode.ScaleToFit);
   else if(!image){
    string caption=historyAudioLoading?"正在读取音频":historyAudio&&historyAudio.isPlaying?"停止音频":"播放音频";
    if(Tile(new Rect(709,330,202,52),caption,true,!historyAudioLoading)){
     if(historyAudio&&historyAudio.isPlaying)historyAudio.Stop();
     else StartCoroutine(PlayHistoryAudio(entry,historyMediaGeneration));
    }
   }
   if(historyMedia.Count>1){
    if(Tile(new Rect(703,448,99,34),"上一项",false,historyMediaIndex>0&&!historyAudioLoading))SelectHistoryMedia(historyMediaIndex-1);
    if(Tile(new Rect(819,448,99,34),"下一项",false,historyMediaIndex<historyMedia.Count-1&&!historyAudioLoading))SelectHistoryMedia(historyMediaIndex+1);
   }
  }else{
   string message=historyMediaLoading?"正在读取原资料库…":string.IsNullOrEmpty(historyMediaMessage)?"这张词卡没有图片或音频。":historyMediaMessage;
   Type(new Rect(704,275,212,133),message,16,sky,TextAnchor.MiddleCenter,true);
   if(!historyMediaLoading&&historyRetry!=null&&!string.IsNullOrEmpty(historyMediaMessage)&&
      Tile(new Rect(708,426,204,43),"重新读取",false))historyRetry();
  }
  if(historyMedia?.Count>0&&!string.IsNullOrEmpty(historyMediaMessage))
   Type(new Rect(689,507,242,58),historyMediaMessage,14,sky,TextAnchor.UpperCenter,true);
 }
}
