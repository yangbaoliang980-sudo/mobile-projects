using System;
using System.Collections;
using System.Collections.Generic;
using System.IO;
using System.Net;
using System.Text.RegularExpressions;
using UnityEngine;
using UnityEngine.Networking;

public partial class Brigade {
 readonly List<Texture2D> illustrations=new List<Texture2D>();
 readonly List<AudioClip> recordings=new List<AudioClip>();
 AudioSource voice;
 void ClearFace(){
  if(voice)voice.Stop();
  foreach(var t in illustrations)Destroy(t);
  foreach(var clip in recordings)Destroy(clip);
  illustrations.Clear();recordings.Clear();answer="";answerRich=null;studyCardExpanded=false;
 }
 IEnumerator ReadFace(string html){
  ClearFace();
  scroll=Vector2.zero;
  string body=Regex.Replace(html,@"(?is)<style.*?</style>|<script.*?</script>","");
  body=Regex.Replace(body,@"(?i)<br\s*/?>|</p>|</div>|<hr[^>]*>","\n");
  answer=WebUtility.HtmlDecode(Regex.Replace(body,@"<[^>]*>","")).Trim();
  answer=Regex.Replace(answer,@"(?:\r?\n[ \t]*){3,}","\n\n").Trim();
  if(answer.Length==0)answer="卡片背面";
  foreach(Match m in Regex.Matches(html,"(?i)(?:src|href)=[\"']data:(image/(?:png|jpe?g)|audio/[a-z0-9.+-]+);base64,([a-zA-Z0-9+/=]+)[\"']")){
   byte[] bytes=Convert.FromBase64String(m.Groups[2].Value);string type=m.Groups[1].Value.ToLowerInvariant();
   if(type.StartsWith("image/")){var tex=new Texture2D(2,2);if(tex.LoadImage(bytes))illustrations.Add(tex);else Destroy(tex);continue;}
   var ext=type.Contains("wav")?".wav":type.Contains("ogg")?".ogg":".mp3";
   string file=Path.Combine(Application.temporaryCachePath,Guid.NewGuid().ToString("N")+ext);
   File.WriteAllBytes(file,bytes);
   try{using(var r=UnityWebRequestMultimedia.GetAudioClip(new Uri(file).AbsoluteUri,ext==".wav"?AudioType.WAV:ext==".ogg"?AudioType.OGGVORBIS:AudioType.MPEG)){
    yield return r.SendWebRequest();if(r.result==UnityWebRequest.Result.Success)recordings.Add(DownloadHandlerAudioClip.GetContent(r));
   }}finally{File.Delete(file);}
  }
  if(recordings.Count>0){if(!voice)voice=gameObject.AddComponent<AudioSource>();voice.clip=recordings[0];voice.Play();}
 }
 void DrawFace(){GUILayout.Label(answer,label);foreach(var image in illustrations)GUILayout.Label(image,GUILayout.Height(120));}
}

