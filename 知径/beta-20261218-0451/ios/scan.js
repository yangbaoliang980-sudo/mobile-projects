/* Decode a picture in memory. No photo leaves the phone. */
window.readZhijingCode=async function(file) {
  if (!file || file.size>30*1024*1024) throw Error('请重新拍摄二维码，或粘贴配对码。');
  const url=URL.createObjectURL(file);
  try {
    const img=new Image();
    await new Promise((resolve,reject)=>{
      img.onload=resolve;
      img.onerror=()=>reject(Error('无法读取照片，请重拍或粘贴配对码。'));
      img.src=url;
    });
    const canvas=document.createElement('canvas');
    const scale=Math.min(1,1500/Math.max(img.naturalWidth,img.naturalHeight));
    canvas.width=Math.max(1,Math.round(img.naturalWidth*scale));
    canvas.height=Math.max(1,Math.round(img.naturalHeight*scale));
    const ctx=canvas.getContext('2d');
    ctx.drawImage(img,0,0,canvas.width,canvas.height);
    const pixels=ctx.getImageData(0,0,canvas.width,canvas.height);
    canvas.width=canvas.height=1;
    const found=window.jsQR(pixels.data,pixels.width,pixels.height,{inversionAttempts:'dontInvert'});
    if(!found)throw Error('没有识别到二维码。请拍清楚完整方框或粘贴配对码。');
    window.ZhijingPeers.parse(found.data);
    return found.data;
  } finally {URL.revokeObjectURL(url);}
};
