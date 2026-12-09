using UnityEditor;
using UnityEngine;
public class BattleAnimationImporter:AssetPostprocessor {
 void OnPreprocessTexture(){
  if(!assetPath.StartsWith("Assets/Resources/BattleAnimated/"))return;
  var t=(TextureImporter)assetImporter;t.textureType=TextureImporterType.Default;t.alphaIsTransparency=true;
  // 角色小人在战场是 1333x936 源图缩到 ~155px 高显示。
  // 关闭 mip 时 bilinear 只采 4 个像素，造成严重模糊；开启 mip + 三线性可让 GPU 自动选最清晰的一级。
  t.mipmapEnabled=true;
  t.isReadable=false;t.npotScale=TextureImporterNPOTScale.None;t.wrapMode=TextureWrapMode.Clamp;
  bool lossless=assetPath.Contains("/mob") || assetPath.Contains("/pecorine/") || assetPath.Contains("/kokkoro/") || assetPath.Contains("/kyaru/");
  t.filterMode=FilterMode.Trilinear;
  t.textureCompression=lossless?TextureImporterCompression.Uncompressed:TextureImporterCompression.Compressed;
  t.compressionQuality=100;
  // 清晰度关键：旧构建陈旧导入设置把贴图卡在 512px 且无 mipmap，
  // 而 enemy rig 的 1333x936 画布实际要绘制到 567~963px —— 属于放大，必然糊。
  // 保持源图全尺寸 + mip 链 + 三线性，GPU 才能按实际绘制尺寸选到合适的 mip level。
  t.maxTextureSize=2048;
 }
}
