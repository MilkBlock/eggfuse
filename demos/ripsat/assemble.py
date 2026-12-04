"""Build the static browser asset directory from the exported model and WASI executable."""
import argparse, hashlib,json,shutil
from pathlib import Path
p=argparse.ArgumentParser()
for name in ['export','wasm','program','reference','output']:p.add_argument(name,type=Path)
args=p.parse_args();root=Path(__file__).parent;out=args.output;out.mkdir(parents=True,exist_ok=True)
for source,name in [(args.wasm,'runtime.wasm'),(args.program,'program.json'),(args.export/'policy.onnx','policy.onnx'),(root/'worker.mjs','worker.mjs')]:shutil.copyfile(source,out/name)
meta=json.loads((args.export/'policy.json').read_text())
rows=json.loads(args.reference.read_text())['final']
(out/'reference-rows.json').write_text(json.dumps(rows,separators=(',',':'),ensure_ascii=False))
meta['referenceDigest']=hashlib.sha256(json.dumps(rows,separators=(',',':'),ensure_ascii=False).encode()).hexdigest()
(out/'policy.json').write_text(json.dumps(meta))
mods=root/'node_modules'
shutil.copytree(mods/'@bjorn3/browser_wasi_shim/dist',out/'wasi',dirs_exist_ok=True)
for name in ['ort.wasm.min.mjs','ort-wasm-simd-threaded.mjs','ort-wasm-simd-threaded.wasm']:
 shutil.copyfile(mods/'onnxruntime-web/dist'/name,out/name)
