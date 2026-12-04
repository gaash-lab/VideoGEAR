"""D328 D1: Wan2.1-VACE-1.3B enhanced texts with the VACE authors' `wan_en` annotator, exactly as
`vace/vace_wan_inference.py --use_prompt_extend wan_en` calls it: PromptExtendAnnotator(prompt_extend_wan_en_anno)
.forward(prompt) -> Wan2.1 QwenPromptExpander.extend (local Qwen2.5-3B-Instruct of ali-vilab/VACE-Annotators,
WAN_LM_EN_SYS_PROMPT, model.generate(max_new_tokens=512) with the model's generation_config: sampling, T 0.7, top-p 0.8,
top-k 20, repetition penalty 1.05). Only change: MODEL_NAME points at our verified local copy. The official call applies
no seed; we set torch.manual_seed(<n>) before each path so each text can be made again (recorded). One text per path,
never re-drawn (D328 plan section 2).

    python enhance_vace.py <vace code dir> <wan2.1 code dir> <model dir> <vace_enh_off.jsonl> <out.json>
"""
import hashlib
import importlib.util
import json
import sys
from pathlib import Path

import torch

vace_dir, wan_dir, model_dir, plan, out = map(Path, sys.argv[1:6])
sys.path.insert(0, str(wan_dir))  # `wan.utils.prompt_extend` of the pinned Wan2.1


def load(name, path):
    spec = importlib.util.spec_from_file_location(name, path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


cfgs = load('vace_prompt_preprocess', vace_dir / 'vace/configs/prompt_preprocess.py')
ann_mod = load('vace_prompt_extend', vace_dir / 'vace/annotators/prompt_extend.py')
cfg = dict(cfgs.prompt_extend_wan_en_anno)
assert cfg['MODEL_NAME'] == 'models/VACE-Annotators/llm/Qwen2.5-3B-Instruct' and cfg['MODE'] == 'local_qwen'
cfg['MODEL_NAME'] = str(model_dir)
annotator = ann_mod.PromptExtendAnnotator(cfg)
rows = [json.loads(line) for line in plan.read_text().splitlines() if line]
assert len(rows) == 84
norm = {'A': 'path_a', 'B': 'path_b', None: 'single', 'None': 'single'}
result = {}
for n, r in enumerate(rows):
    key = f"{r['program_id']}|{norm.get(r['path'], r['path'])}"
    torch.manual_seed(n)
    text = annotator.forward(r['prompt']).strip()
    assert text, key
    result[key] = {'text': text, 'enhancer': {
        'name': 'VACE wan_en annotator (ali-vilab/VACE 48eb44f1, Wan2.1 9737cba QwenPromptExpander)',
        'llm': 'ali-vilab/VACE-Annotators llm/Qwen2.5-3B-Instruct', 'revision': '63512cbbe4e3a98e1636356ef2230da84649f617',
        'system_prompt': 'WAN_LM_EN_SYS_PROMPT', 'source_prompt_sha256': hashlib.sha256(r['prompt'].encode()).hexdigest(),
        'settings': {'gen': {'max_new_tokens': 512, 'generation_config': 'model default (do_sample, T 0.7, top_p 0.8, top_k 20, rep 1.05)'},
                     'torch_manual_seed': n, 'note': 'official call applies no seed; ours is fixed per path for repeatability'}}}
    print(n, key, len(text.split()), 'words', flush=True)
out.write_text(json.dumps(result, indent=1, ensure_ascii=False) + '\n', encoding='utf-8')
print('written', out, len(result))
