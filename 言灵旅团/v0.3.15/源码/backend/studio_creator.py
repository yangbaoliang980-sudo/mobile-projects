"""Local generation and confirmation of a single cloud generation request."""
import json
import os
from pathlib import Path
import re
from secrets import token_hex
import subprocess
import sys
import time
from urllib.error import URLError
from urllib.parse import urlencode
from urllib.request import Request, build_opener, ProxyHandler, HTTPRedirectHandler


def configured_script(variable):
    value=os.getenv(variable,"")
    path=Path(value)
    return path if path.is_absolute() and path.suffix.lower()==".py" and path.is_file() else None


def invoke(script,job,directory):
    result=subprocess.run([sys.executable,"-I","-B","-X","utf8",str(script)],
                          input=json.dumps(job,ensure_ascii=False),capture_output=True,text=True,
                          encoding="utf-8",timeout=150,cwd=directory,creationflags=getattr(subprocess,"CREATE_NO_WINDOW",0))
    if result.returncode or len(result.stdout)>30*1024*1024:
        raise ValueError("生成工具执行失败，当前素材保留。")
    payload=json.loads(result.stdout)
    if not isinstance(payload,dict):
        raise ValueError("生成工具须返回设计和文件列表")
    return payload


class CloudPlan:
    def __init__(self):
        self.pending={}

    def confirmable(self, payload, scope):
        script=configured_script("YL_STUDIO_CLOUD_CREATOR_SCRIPT")
        if not script:
            raise ValueError("云端生成服务尚未配置。可继续选择本机生成。")
        self.pending={k:v for k,v in self.pending.items() if time.monotonic()-v[0]<600}
        if len(self.pending)>=30:
            raise ValueError("已有多项待确认请求，请关闭后逐项生成")
        token=token_hex(16)
        self.pending[token]=(time.monotonic(),str(script),payload,scope)
        return {"confirmation":token,"service":os.getenv("YL_STUDIO_CLOUD_CREATOR_NAME","已配置的云端适配器"),
                "cost":os.getenv("YL_STUDIO_CLOUD_CREATOR_COST","可能由服务账户计费。费用由所选云端服务计算。"),
                "prompt":payload["slots"][0]["prompt"],"brief":payload["brief"],
                "asset":payload.get("reference",{}).get("name"),"slot":payload["slots"][0]["label"]}

    def consume(self, token, expected, scope):
        plan=self.pending.get(token)
        script=configured_script("YL_STUDIO_CLOUD_CREATOR_SCRIPT")
        if (not plan or not script or time.monotonic()-plan[0]>=600 or plan[1]!=str(script)
                or plan[2]!=expected or plan[3]!=scope):
            raise ValueError("提示词、选中素材或服务配置已变化，请重新确认")
        del self.pending[token]
        return script


def base_url():
    value=os.getenv("YL_STUDIO_COMFY_URL","http://127.0.0.1:8188").rstrip("/")
    if not re.fullmatch(r"http://127\.0\.0\.1:\d{1,5}",value):
        raise ValueError("本机 ComfyUI 只接受 127.0.0.1 的地址")
    return value


def local_call(path, value=None, timeout=3):
    # Loopback only, independent of the user's browser proxy or cloud choices.
    class NoRedirect(HTTPRedirectHandler):
        def redirect_request(self, req, fp, code, msg, headers, newurl):
            return None
    opener=build_opener(ProxyHandler({}),NoRedirect())
    url=base_url()+path
    request=(Request(url,json.dumps(value).encode("utf-8"),{"Content-Type":"application/json"})
             if value is not None else Request(url))
    with opener.open(request,timeout=timeout) as response:
        data=response.read(32*1024*1024+1)
    if len(data)>32*1024*1024:
        raise ValueError("本机生成响应太大，请降低输出尺寸")
    return data


def checkpoint():
    models=json.loads(local_call("/models/checkpoints"))
    chosen=os.getenv("YL_STUDIO_COMFY_CHECKPOINT")
    if chosen and chosen not in models:
        raise ValueError("本机模型目录没有所选 checkpoint")
    if not models:
        raise ValueError("ComfyUI 可连接，等待已授权图像模型")
    return chosen or models[0]


def local_status():
    try:
        return {"ready":True,"model":checkpoint()}
    except (URLError,OSError,ValueError):
        return {"ready":False,"model":None}


def local_image(spec,prompt,seed):
    model=checkpoint()
    width,height=spec["size"]
    scale=min(1,768/max(width,height))
    clipped=lambda value:max(128,round(value*scale/64)*64)
    workflow={
        "1":{"class_type":"CheckpointLoaderSimple","inputs":{"ckpt_name":model}},
        "2":{"class_type":"CLIPTextEncode","inputs":{"text":prompt,"clip":["1",1]}},
        "3":{"class_type":"CLIPTextEncode","inputs":{"text":"text, watermark, crowded composition, noise","clip":["1",1]}},
        "4":{"class_type":"EmptyLatentImage","inputs":{"width":clipped(width),"height":clipped(height),"batch_size":1}},
        "5":{"class_type":"KSampler","inputs":{"seed":seed,"steps":16,"cfg":7,"sampler_name":"euler",
            "scheduler":"normal","denoise":1,"model":["1",0],"positive":["2",0],"negative":["3",0],"latent_image":["4",0]}},
        "6":{"class_type":"VAEDecode","inputs":{"samples":["5",0],"vae":["1",2]}},
        "7":{"class_type":"SaveImage","inputs":{"images":["6",0],"filename_prefix":"YanlingStudio"}},
    }
    queued=json.loads(local_call("/prompt",{"prompt":workflow})).get("prompt_id")
    if not isinstance(queued,str) or not re.fullmatch(r"[a-zA-Z0-9-]{1,64}",queued):
        raise ValueError("本机生成服务未接受此次提示词")
    deadline=time.monotonic()+160
    while time.monotonic()<deadline:
        result=json.loads(local_call("/history/"+queued)).get(queued,{})
        if result.get("status",{}).get("status_str")=="error":
            raise ValueError("本机模型执行失败，请查看生成工具的队列状态")
        for output in result.get("outputs",{}).values():
            images=output.get("images",[])
            if images:
                image=images[0]
                return local_call("/view?"+urlencode({k:image[k] for k in ("filename","subfolder","type")}))
        time.sleep(.45)
    raise ValueError("本机模型仍在运行或等待队列。目前素材保持原样。")
