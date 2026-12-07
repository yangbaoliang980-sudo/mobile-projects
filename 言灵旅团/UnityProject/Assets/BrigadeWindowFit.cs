using System;
using System.Runtime.InteropServices;
using UnityEngine;

public partial class Brigade {
 readonly string demoLabel=Environment.GetEnvironmentVariable("YL_DEMO_LABEL")??"";
 bool demoTitleApplied;
#if UNITY_STANDALONE_WIN && !UNITY_EDITOR
 [StructLayout(LayoutKind.Sequential)] struct NativeRect{public int left,top,right,bottom;}
 [StructLayout(LayoutKind.Sequential)] struct MonitorArea{public int size;public NativeRect bounds,work;public int flags;}
 [DllImport("user32.dll")] static extern bool GetWindowRect(IntPtr hwnd,out NativeRect rect);
 [DllImport("user32.dll")] static extern IntPtr MonitorFromWindow(IntPtr hwnd,uint flags);
 [DllImport("user32.dll",CharSet=CharSet.Unicode)] static extern bool GetMonitorInfo(IntPtr monitor,ref MonitorArea info);
 [DllImport("user32.dll")] static extern bool IsIconic(IntPtr hwnd);
 [DllImport("user32.dll")] static extern bool IsZoomed(IntPtr hwnd);
 [DllImport("user32.dll")] static extern bool SetWindowPos(IntPtr hwnd,IntPtr after,int x,int y,int w,int h,uint flags);
 [DllImport("user32.dll",CharSet=CharSet.Unicode)] static extern bool SetWindowText(IntPtr hwnd,string text);
#endif
 void KeepPlayerOnScreen(){
#if UNITY_STANDALONE_WIN && !UNITY_EDITOR
  if(Screen.fullScreen)return;
  using(var process=System.Diagnostics.Process.GetCurrentProcess()){
   var window=process.MainWindowHandle;
   if(window!=IntPtr.Zero&&!demoTitleApplied&&demoLabel!="")demoTitleApplied=SetWindowText(window,"言灵旅团 · 隔离演示 · "+demoLabel);
   if(window==IntPtr.Zero||IsIconic(window)||IsZoomed(window)||!GetWindowRect(window,out var r))return;
   var monitor=new MonitorArea{size=Marshal.SizeOf(typeof(MonitorArea))};
   if(!GetMonitorInfo(MonitorFromWindow(window,2),ref monitor))return;
   var area=monitor.work;if(r.left>=area.left&&r.right<=area.right&&r.top>=area.top&&r.bottom<=area.bottom)return;
   int w=Math.Min(r.right-r.left,area.right-area.left),h=Math.Min(r.bottom-r.top,area.bottom-area.top);
   if(w<=0||h<=0)return;
   SetWindowPos(window,IntPtr.Zero,Mathf.Clamp(r.left,area.left,area.right-w),Mathf.Clamp(r.top,area.top,area.bottom-h),w,h,0x0014);
  }
#endif
 }
}
