using UnityEditor;
using UnityEngine;
public class BattleAudioImporter:AssetPostprocessor {
 void OnPreprocessAudio(){
  if(!assetPath.StartsWith("Assets/Resources/BattleAudio/"))return;
  var importer=(AudioImporter)assetImporter;
  var settings=importer.defaultSampleSettings;
  // 短音效：解压后常驻内存，触发零延迟（滑卡音效要跟手）。
  settings.loadType=AudioClipLoadType.DecompressOnLoad;
  settings.compressionFormat=AudioCompressionFormat.PCM;
  settings.quality=1f;
  settings.sampleRateSetting=AudioSampleRateSetting.PreserveSampleRate;
  settings.preloadAudioData=true;   // 短音效预载，触发零延迟
  importer.defaultSampleSettings=settings;
  importer.loadInBackground=false;
  importer.forceToMono=true; // 战场音效单声道足够，省一半内存
 }
}
