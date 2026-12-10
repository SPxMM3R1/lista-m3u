"""Unlimited-SVG (baidu/Unlimited-SVG) en CPU. Uso: python infer_cpu.py in out primero paso limite_seg"""
import re, sys, time, glob, os
from pathlib import Path
from tempfile import TemporaryDirectory
import torch
from huggingface_hub import snapshot_download
from transformers import AutoModel, AutoTokenizer

src, out = Path(sys.argv[1]), Path(sys.argv[2]); out.mkdir(exist_ok=True, parents=True)
first, step, budget = int(sys.argv[3]), int(sys.argv[4]), float(sys.argv[5])
t0 = time.time()
model_path = snapshot_download("baidu/Unlimited-SVG")
for f in glob.glob(os.path.join(model_path, "*.py")):
    real = os.path.realpath(f)
    s = open(real, encoding="utf-8").read()
    s2 = s.replace(".cuda()", ".to('cpu')").replace('"cuda"', '"cpu"').replace("'cuda'", "'cpu'")
    if s2 != s:
        open(real, "w", encoding="utf-8").write(s2)
        print("parcheado", os.path.basename(f), flush=True)
torch.set_num_threads(os.cpu_count())
tokenizer = AutoTokenizer.from_pretrained(model_path, trust_remote_code=True)
from safetensors import safe_open
from safetensors.torch import load_file
options = {"low_cpu_mem_usage": True}
weights = list(Path(model_path).glob("model*.safetensors"))
if len(weights) == 1:
    with safe_open(weights[0], framework="pt", device="cpu") as shard:
        if shard.metadata() is None:
            options = {"low_cpu_mem_usage": False, "state_dict": load_file(weights[0])}
model = AutoModel.from_pretrained(model_path, trust_remote_code=True, use_safetensors=True,
    torch_dtype=torch.bfloat16, attn_implementation="eager", **options).eval()
orig = model.generate
def generate(*a, **k):
    k.pop("temperature", None)
    k.update(max_new_tokens=int(os.environ.get("MAX_TOK", "12000")), no_repeat_ngram_size=0, do_sample=False, repetition_penalty=1)
    return orig(*a, **k)
model.generate = generate
print("modelo cargado", f"{time.time()-t0:.0f}s", flush=True)
for img in sorted(src.glob("*.png"))[first::step]:
    if time.time() - t0 > budget:
        print("sin tiempo, quedan sin hacer desde", img.stem, flush=True); break
    t = time.time()
    with TemporaryDirectory() as d, torch.inference_mode():
        raw = model.infer(tokenizer, prompt="<image> SVG:", image_file=str(img), output_path=d,
                          base_size=2048, image_size=2048, crop_mode=False, eval_mode=True)
    (out / (img.stem + ".txt")).write_text(raw or "", encoding="utf-8")
    m = re.search(r"<svg\b.*?</svg>", raw or "", re.DOTALL)
    if m:
        (out / (img.stem + ".svg")).write_text(m.group(), encoding="utf-8")
    print(img.stem, "ok" if m else "SIN SVG", len(raw or ""), "chars", f"{time.time()-t:.0f}s", flush=True)
print("LISTO")
