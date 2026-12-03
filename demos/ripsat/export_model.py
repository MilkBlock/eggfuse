"""Export one frozen primitive-only v3 policy. One eight-rule page proposes one Cell."""
import argparse
import hashlib
import json
from pathlib import Path

import torch
from torch import nn
from torch.nn import functional as F
from ripsat_small_v3.model import RipSatSmallV3, View, gather
from ripsat_small_v3.recipe import primitives, tensors

MAX_PORTS = 32


class BrowserPolicy(nn.Module):
    def __init__(self, model, program):
        super().__init__()
        self.m = model
        ir, arities = tensors(primitives(program), "cpu")
        with torch.no_grad():
            instructions, mask = model.encode_catalogue(ir)
        self.register_buffer("instructions", instructions)
        self.register_buffer("mask", mask)
        self.register_buffer("arities", arities)

    def forward(self, table, ident, numbers, links, prev, selected):
        m = self.m
        valid = table != 0
        h = m.kind(valid.long()) + m.table(table) + m.edge(ident) + m.numeric(numbers)
        ix = links.reshape(1, -1, 1)
        msg = m.send(h).reshape(1, -1, m.width) * (ix != 0)
        objs = h.new_zeros(1, 1 + MAX_PORTS*5, m.width).scatter_add(1, ix.expand_as(msg), msg)
        h = h + m.receive((gather(objs, links) * (links != 0)[..., None]).flatten(2))
        visible = F.pad(valid, (1, 0), value=True)
        public = m.memory_encoder(torch.cat((m.controls.weight[2].reshape(1,1,-1), h), 1), src_key_padding_mask=~visible)
        static = torch.cat((m.controls.weight[:2], self.instructions[:,0]), 0)[None]
        view = View(torch.cat((static, public[:,1:]+m.port_input(ident)),1),
                    torch.cat((static, m.key(public[:,1:])+m.port_key(ident)),1),
                    public, visible, self.instructions, self.mask, self.arities, visible[:,0])
        return m.decode(view, prev, selected)[0]


def main():
    p=argparse.ArgumentParser()
    for name in ("checkpoint","program","output"):p.add_argument(name,type=Path)
    args=p.parse_args()
    torch.backends.mha.set_fastpath_enabled(False)
    ck=torch.load(args.checkpoint,map_location="cpu",weights_only=True)
    model=RipSatSmallV3(width=ck["config"]["width"]).eval()
    model.load_state_dict(ck["model"])
    program=json.loads(args.program.read_text())
    net=BrowserPolicy(model,program).eval()
    x=[torch.ones((1,MAX_PORTS),dtype=torch.long),torch.zeros(1,MAX_PORTS,160),torch.zeros(1,MAX_PORTS,323),torch.zeros((1,MAX_PORTS,5),dtype=torch.long),torch.tensor([[-1,2,10]]),torch.tensor([0])]
    out=args.output; out.mkdir(exist_ok=True,parents=True)
    torch.onnx.export(net,tuple(x),out/"policy.onnx",input_names=["table","ident","numbers","links","prev","selected"],output_names=["logits"],opset_version=17,dynamo=False)
    # ORT Web WASM has no boolean Where kernel. Use its exact boolean identity.
    import onnx
    from onnx import helper
    path=out/"policy.onnx"
    graph=onnx.shape_inference.infer_shapes(onnx.load(path))
    types={v.name:v.type.tensor_type.elem_type for v in graph.graph.value_info}
    nodes=[]
    for n in graph.graph.node:
        if n.op_type=="Where" and types.get(n.output[0])==onnx.TensorProto.BOOL:
            cond,left,right=n.input
            a,b,c=[n.name+suffix for suffix in ("_a","_b","_c")]
            nodes.extend([helper.make_node("And",[cond,left],[a]),helper.make_node("Not",[cond],[b]),helper.make_node("And",[b,right],[c]),helper.make_node("Or",[a,c],n.output)])
        else:nodes.append(n)
    del graph.graph.node[:]
    graph.graph.node.extend(nodes)
    onnx.checker.check_model(graph)
    onnx.save(graph,path)
    info=dict(parameters=sum(w.numel() for w in model.parameters()),checkpoint=args.checkpoint.name,exposures=ck["exposures"],sha256=hashlib.sha256(args.checkpoint.read_bytes()).hexdigest(),rules=[e.native_rule for e in primitives(program)],arities=net.arities.tolist(),maxPorts=MAX_PORTS)
    (out/"policy.json").write_text(json.dumps(info))
    print(info)
if __name__=="__main__":main()
