using UnityEditor;
using UnityEngine;
public class DawnMonsterImporter:AssetPostprocessor {
 void OnPreprocessTexture(){
  if(assetPath!="Assets/Resources/Dawn/monster-atlas-v1.png")return;
  var t=(TextureImporter)assetImporter;t.textureType=TextureImporterType.Default;
  t.alphaIsTransparency=true;t.mipmapEnabled=false;t.isReadable=false;
  t.npotScale=TextureImporterNPOTScale.None;t.wrapMode=TextureWrapMode.Clamp;
  t.filterMode=FilterMode.Bilinear;t.textureCompression=TextureImporterCompression.Uncompressed;t.maxTextureSize=2048;
 }
}
