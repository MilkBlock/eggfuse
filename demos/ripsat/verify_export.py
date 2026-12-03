"""Compare exported ONNX logits with the original unpadded eager CEM on public frames."""
import argparse,json,random
from pathlib import Path
import numpy as np
import onnxruntime as ort
import torch
from eggfuse.ripsat.encoding import public_frames
from ripsat_small_v3.data import collate,public
from ripsat_small_v3.model import RipSatSmallV3,gather
from ripsat_small_v3.recipe import primitives,tensors

p=argparse.ArgumentParser()
for key in ['checkpoint','program','capture','onnx']:p.add_argument(key,type=Path)
args=p.parse_args()
torch.set_num_threads(1);ck=torch.load(args.checkpoint,map_location='cpu',weights_only=True)
model=RipSatSmallV3(width=ck['config']['width']).eval()
model.load_state_dict(ck['model'])
ir,arity=tensors(primitives(json.loads(args.program.read_text())),'cpu')
session=ort.InferenceSession(str(args.onnx),providers=['CPUExecutionProvider'])
maximum=0.0
with torch.inference_mode():
    for frame in public_frames(json.loads(args.capture.read_text())['frames']):
        x,codes=collate([public(frame)],random.Random(71),'cpu')
        v=model.snapshot((x,codes),model.encode_catalogue(ir),arity)
        prev=torch.tensor([[-1,3,10]]);selected=torch.tensor([1])
        truth=model.decode(v,prev,selected)[0].numpy()
        n=x.size(1); ids=(2*((codes[...,None]>>model.bits[:32])&1)-1)*(codes!=0)[...,None]
        ident=gather(ids.float(),x[...,10:]).flatten(2)
        nums=torch.cat((x[...,2:4],x[...,7:10]),-1)
        nums=torch.cat((((nums[...,None]>>model.bits)&1).flatten(2),x[...,4:7]),-1).float()
        inputs=dict(prev=prev.numpy(),selected=selected.numpy())
        for k,t in [('table',x[...,1]),('links',x[...,10:]),('ident',ident),('numbers',nums)]:
            a=t.numpy();inputs[k]=np.pad(a,[(0,0),(0,32-n)]+[(0,0)]*(a.ndim-2))
        actual=session.run(None,inputs)[0][:,:,:truth.shape[-1]]
        np.testing.assert_array_equal(np.isfinite(actual),np.isfinite(truth))
        mask=np.isfinite(truth)
        maximum=max(maximum,float(np.max(np.abs(actual[mask]-truth[mask]))))
        np.testing.assert_allclose(actual[mask],truth[mask],atol=2e-4,rtol=1e-5)
print('maximum finite logit absolute difference:',maximum)
