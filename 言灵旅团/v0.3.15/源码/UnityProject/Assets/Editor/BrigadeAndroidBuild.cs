using System;
using System.IO;
using UnityEditor;
using UnityEditor.Build;
using UnityEditor.Build.Reporting;
using UnityEditor.Android;
using UnityEditor.SceneManagement;
using UnityEngine;

public static class BrigadeAndroidBuild {
 public static void Export(){
  string output=Environment.GetEnvironmentVariable("YL_ANDROID_EXPORT");
  if(string.IsNullOrEmpty(output))throw new Exception("Isolated Android export directory required");
  AndroidExternalToolsSettings.jdkRootPath=@"C:\Yanling-Android-20261205\tools\jdk";
  AndroidExternalToolsSettings.sdkRootPath=@"C:\Yanling-Android-20261205\tools\sdk";
  AndroidExternalToolsSettings.ndkRootPath=@"C:\Yanling-Android-20261205\tools\android-ndk-r27c";
  string package=Environment.GetEnvironmentVariable("YL_ANDROID_PACKAGE")??"com.yanlingbrigade.gameacceptance";
  if(package!="com.yanlingbrigade.gameacceptance"&&package!="com.yanlingbrigade.gamecandidate")throw new Exception("Unknown Android target package");
  PlayerSettings.SetApplicationIdentifier(NamedBuildTarget.Android,package);
  PlayerSettings.productName=package.EndsWith("gameacceptance")?"言灵旅团·安卓验收":"言灵旅团·学习成长体验版";
  PlayerSettings.bundleVersion="0.3.15";
  PlayerSettings.Android.bundleVersionCode=28;
  PlayerSettings.Android.minSdkVersion=(AndroidSdkVersions)30;
  PlayerSettings.Android.targetSdkVersion=(AndroidSdkVersions)36;
  PlayerSettings.SetScriptingBackend(NamedBuildTarget.Android,ScriptingImplementation.IL2CPP);
  PlayerSettings.Android.targetArchitectures=AndroidArchitecture.ARM64;
  PlayerSettings.SetManagedStrippingLevel(NamedBuildTarget.Android,ManagedStrippingLevel.Low);
  PlayerSettings.defaultInterfaceOrientation=UIOrientation.LandscapeLeft;
  PlayerSettings.runInBackground=false;
  EditorUserBuildSettings.exportAsGoogleAndroidProject=true;
  EditorUserBuildSettings.androidBuildSystem=AndroidBuildSystem.Gradle;
  var scene=EditorSceneManager.NewScene(NewSceneSetup.EmptyScene);
  new GameObject("旅团").AddComponent<Brigade>();
  EditorSceneManager.SaveScene(scene,"Assets/MobileCamp.unity");
  Directory.CreateDirectory(output);
  var report=BuildPipeline.BuildPlayer(new[]{"Assets/MobileCamp.unity"},output,BuildTarget.Android,BuildOptions.Development);
  if(report.summary.result!=BuildResult.Succeeded)throw new Exception("Android export failed: "+report.summary.result);
 }
}
