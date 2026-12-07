Shader "Brigade/IconReconstruction" {
 Properties { _MainTex("Icon",2D)="white"{} }
 SubShader { Pass {
 ZTest Always Cull Off ZWrite Off
 CGPROGRAM
 #pragma vertex vert_img
 #pragma fragment frag
 #include "UnityCG.cginc"
 sampler2D _MainTex;
 float4 _MainTex_TexelSize;
 float4 weights(float t) {
  float t2=t*t,t3=t*t2;
  return float4(-.5*t+t2-.5*t3,1-2.5*t2+1.5*t3,.5*t+2*t2-1.5*t3,-.5*t2+.5*t3);
 }
 float4 frag(v2f_img i):SV_Target {
  float2 size=_MainTex_TexelSize.zw;
  float2 p=i.uv*size-.5;
  float2 base=floor(p);
  float4 wx=weights(frac(p.x)),wy=weights(frac(p.y)),sum=0;
  [unroll] for(int y=0;y<4;y++) [unroll] for(int x=0;x<4;x++) {
   float2 uv=(clamp(base+float2(x-1,y-1),0,size-1)+.5)/size;
   float4 c=tex2D(_MainTex,uv);
   sum+=float4(c.rgb*c.a,c.a)*wx[x]*wy[y];
  }
  return float4(saturate(sum.rgb/max(sum.a,.001)),saturate(sum.a));
 }
 ENDCG
 } }
}
