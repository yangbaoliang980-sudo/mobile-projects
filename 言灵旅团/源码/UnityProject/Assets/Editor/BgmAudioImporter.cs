using UnityEditor;
using UnityEngine;
public class BgmAudioImporter:AssetPostprocessor {
 void OnPreprocessAudio(){
  if(!assetPath.StartsWith("Assets/Resources/BGM/"))return;
  var importer=(AudioImporter)assetImporter;
  var settings=importer.defaultSampleSettings;
  // 长曲 BGM：流式加载（不整首解码进内存），Vorbis 压缩，循环点干净。
  settings.loadType=AudioClipLoadType.Streaming;
  settings.compressionFormat=AudioCompressionFormat.Vorbis;
  settings.quality=.7f;
  settings.sampleRateSetting=AudioSampleRateSetting.PreserveSampleRate;
  settings.preloadAudioData=false; // 流式音频不需要预载
  importer.defaultSampleSettings=settings;
  importer.loadInBackground=true;    // 后台加载，不卡启动
  importer.forceToMono=false;        // BGM 保留立体声
 }
}
