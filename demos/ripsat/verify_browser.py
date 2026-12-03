"""Exercise the actual dashboard, then replay all browser-proposed requests in a desktop receiver."""
import argparse,json,subprocess,tempfile
from pathlib import Path
from playwright.sync_api import sync_playwright

p=argparse.ArgumentParser()
p.add_argument("program",type=Path); p.add_argument("receiver",type=Path)
p.add_argument("--url",default="http://127.0.0.1:8735/reference?page=browser-ripsat&review=off")
args=p.parse_args()
with sync_playwright() as pw:
    browser=pw.chromium.launch(channel="chrome")
    page=browser.new_page()
    # Observe the worker messages without changing proposals or returning evaluation data.
    page.add_init_script("""window.messages=[]; const W=window.Worker;window.Worker=class extends W{constructor(...args){super(...args);if(String(args[0]).endsWith('/ripsat/worker.mjs'))this.addEventListener('message', e=>window.messages.push(e.data))}}""")
    page.goto(args.url)
    page.get_by_role("button",name="加载模型，开始推理").click()
    page.get_by_role("button",name="推理下一轮").wait_for()
    tape=[]; checked=[]
    with tempfile.TemporaryDirectory() as tmp:
        for n in range(1,10):
            page.get_by_role("button",name="推理下一轮").click()
            page.wait_for_function(f"window.messages.length>{n}")
            update=page.evaluate("window.messages.at(-1)")
            assert not update.get("error"),update
            tape.extend(update["requests"])
            packet={"initial":json.loads(args.program.read_text())["initial"],"requests":tape,"through":update["round"]}
            output=subprocess.run([args.receiver,args.program,Path(tmp)/"frames","--propose"],input=json.dumps(packet)+"\n",text=True,capture_output=True,check=True)
            receipt=json.loads(output.stdout)
            assert update["counts"]==receipt["counts"] and update["ops"]==sum(receipt["credit"]["signed_external"])
            checked.append([update["round"],len(update["frame"]["rows"]),update["ops"],update["reason"]])
            if update["stopped"]:break
    assert update["match"] and update["stopped"] and len(tape)>0
    assert page.get_by_role("button",name="重新开始").count()==1
    page.get_by_role("button",name="DOT 图").click()
    page.locator(".tg-view svg g.node").first.wait_for()
    print(json.dumps(checked,ensure_ascii=False));browser.close()
