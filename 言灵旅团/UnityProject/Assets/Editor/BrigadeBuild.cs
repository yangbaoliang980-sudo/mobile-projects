using UnityEditor;
using UnityEditor.Build.Reporting;
using UnityEditor.SceneManagement;
using UnityEngine;
public static class BrigadeBuild {
 // Recompile a compatible Windows Mono player without re-packing unchanged scene resources.
 public static void CompileWorkshopPlayerScripts(){
  string folder=System.Environment.GetEnvironmentVariable("YL_WORKSHOP_PLAYER_SCRIPTS");
  if(string.IsNullOrWhiteSpace(folder))throw new System.ArgumentException("指定隔离程序集输出目录");
  var settings=new UnityEditor.Build.Player.ScriptCompilationSettings{
   target=BuildTarget.StandaloneWindows64,group=BuildTargetGroup.Standalone,
   options=UnityEditor.Build.Player.ScriptCompilationOptions.None};
  UnityEditor.Build.Player.PlayerBuildInterface.CompilePlayerScripts(settings,folder);
  if(!System.IO.File.Exists(System.IO.Path.Combine(folder,"Assembly-CSharp.dll")))
   throw new System.InvalidOperationException("Windows Player 程序集编译失败");
 }
 [MenuItem("旅团/重新导入战斗动画贴图")]
 public static void ReimportBattleActors(){
  // 按 BattleAnimationImporter 的最新设置（mip maps + 三线性）重导入所有战斗动画帧。
  foreach(var guid in AssetDatabase.FindAssets("t:Texture2D",new[]{"Assets/Resources/BattleAnimated"})){
   var path=AssetDatabase.GUIDToAssetPath(guid);
   AssetDatabase.ImportAsset(path,ImportAssetOptions.ForceUpdate);
  }
  AssetDatabase.Refresh();
  Debug.Log("BattleAnimated 贴图已按新设置重新导入。");
 }
 [MenuItem("旅团/构建 Windows 游戏")]
 public static void Build(){
  var scene=EditorSceneManager.NewScene(NewSceneSetup.EmptyScene);
  new GameObject("旅团").AddComponent<Brigade>();
  EditorSceneManager.SaveScene(scene,"Assets/Camp.unity");
  PlayerSettings.productName="言灵旅团";PlayerSettings.fullScreenMode=FullScreenMode.Windowed;
  PlayerSettings.defaultIsNativeResolution=false;PlayerSettings.resizableWindow=true;
  PlayerSettings.defaultScreenWidth=1280;PlayerSettings.defaultScreenHeight=800;
  PlayerSettings.insecureHttpOption=InsecureHttpOption.AlwaysAllowed;
  BrigadePresentationChecks.Run();
  string output=System.Environment.GetEnvironmentVariable("YL_UNITY_BUILD_DIR");
  if(string.IsNullOrEmpty(output))throw new System.Exception("请通过构建脚本指定独立输出目录，避免覆盖正在运行的游戏");
  System.IO.Directory.CreateDirectory(output);
  bool isolated=System.Environment.GetEnvironmentVariable("YL_UNITY_ISOLATED_BUILD")=="1";
  bool clean=System.Environment.GetEnvironmentVariable("YL_UNITY_CLEAN_BUILD")=="1";
  BuildReport report;
  try {
   if(isolated)PlayerSettings.productName="言灵旅团候选 "+System.IO.Path.GetFileName(output);
   report=BuildPipeline.BuildPlayer(new[]{"Assets/Camp.unity"},System.IO.Path.Combine(output,"Brigade.exe"),
    BuildTarget.StandaloneWindows64,clean?BuildOptions.CleanBuildCache:BuildOptions.None);
  }finally{
   if(isolated){PlayerSettings.productName="言灵旅团";AssetDatabase.SaveAssets();}
  }
  if(report.summary.result!=BuildResult.Succeeded)throw new System.Exception("Windows 构建失败");
 }
}
