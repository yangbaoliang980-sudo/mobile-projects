using System;
using System.Collections.Generic;
using System.IO;
using UnityEngine;

// Attached only to the listener of a disposable UB acceptance session.
public sealed class BrigadeUbProofAudio : MonoBehaviour {
 readonly object gate=new object();
 readonly List<byte[]> fragments=new List<byte[]>();
 bool recording;
 int channels;
 public long FirstCallbackClock {get;private set;}
 public double FirstDsp {get;private set;}
 public int FirstBufferFrames {get;private set;}
 public void Begin(){
  lock(gate)recording=true;
 }
 void OnAudioFilterRead(float[] data,int count){
  lock(gate){
   if(!recording)return;
   if(FirstCallbackClock==0){
    FirstCallbackClock=System.Diagnostics.Stopwatch.GetTimestamp();FirstDsp=AudioSettings.dspTime;
    FirstBufferFrames=data.Length/count;
   }
   channels=count;
   var bytes=new byte[data.Length*sizeof(float)];
   Buffer.BlockCopy(data,0,bytes,0,bytes.Length);
   fragments.Add(bytes);
  }
 }
 public int Save(string filename){
  lock(gate){
   recording=false;
   using(var output=File.Create(filename))
    foreach(var fragment in fragments)output.Write(fragment,0,fragment.Length);
   fragments.Clear();
   return channels;
  }
 }
}
