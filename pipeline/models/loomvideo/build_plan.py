#!/usr/bin/env python3
"""Frozen native LoomVideo qualification under D237."""
import argparse
import hashlib
import json
from pathlib import Path

MODEL='MSALab/LoomVideo'
REVISION='c0635a307d33fbab2dbbab999c5bc9badc8a92aa'
CODE_COMMIT='5d196bbe4ae04b9c3e5c3e2f4c63d605b5442a04'
TASKS={'T2V':'t2v','MRVG':'mi2v','TVE':'edit','RVE':'ref_edit','TAE':'edit'}
SELECTED={'T2V-Inverse-04','MRVG-Commutativity-03','TVE-LWW-04','RVE-Idempotence-03','TAE-NonCommutativity-03'}

def settings(family):
    edit=family in ('TVE','RVE','TAE')
    return dict(width=832,height=480,num_frames=121 if edit else 81,fps=24,
                num_inference_steps=50,guidance_scale=2.5 if edit else 5.0,
                guidance_scale_visual=1.5,negative_prompt='official_generation_yaml',
                precision='bf16',cpu_offload=False,vae_tiling=False,
                checkpoint_file='RL/gen_model.pth')

def validate_job(job):
    family=job['family']
    if family not in TASKS or job['task']!=TASKS[family]:raise ValueError('Unsupported Loom task')
    if job['model']!={'id':MODEL,'revision':REVISION} or job['code_commit']!=CODE_COMMIT:raise ValueError('Loom identity mismatch')
    if job['settings']!=settings(family) or job['seed'] not in ((1,2,0) if job.get('ablation_arm') else (0,)):raise ValueError('Loom native settings/seed mismatch')
    if job.get('mask') or job.get('prompt_enhancement'):raise ValueError('Loom takes no masks/enhancement')
    if hashlib.sha256(job['prompt'].encode()).hexdigest()!=job['prompt_sha256']:raise ValueError('Prompt hash mismatch')
    refs=job.get('reference_images') or []
    if bool(job.get('source_video'))!=(family in ('TVE','RVE','TAE')):raise ValueError('Source input mismatch')
    if (family=='RVE' and len(refs)!=1) or (family=='MRVG' and len(refs)<2) or (family in ('T2V','TVE','TAE') and refs):raise ValueError('Reference input mismatch')
    if [r['asset_slug'] for r in refs]!=job['reference_order']:raise ValueError('Reference order mismatch')

def build(source):
    rows=[json.loads(l) for l in Path(source).read_text(encoding='utf8').splitlines() if l]
    jobs=[]
    for r in rows:
        if r['parent_id'] not in SELECTED or r['seed']!=0:continue
        j=dict(schema_version=1,job_id=r['job_id'],family=r['category'],program_id=r['parent_id'],
               path=r['path'],seed=0,task=TASKS[r['category']],prompt=r['prompt'],
               prompt_sha256=hashlib.sha256(r['prompt'].encode()).hexdigest(),
               source_video=r['source_video'],reference_images=r['reference_images'],reference_order=r['reference_order'],
               mask=None,prompt_enhancement=False,model=dict(id=MODEL,revision=REVISION),
               code_commit=CODE_COMMIT,settings=settings(r['category']),status='planned_not_run')
        validate_job(j);jobs.append(j)
    assert len(jobs)==7 and {j['family'] for j in jobs}==set(TASKS)
    return jobs

if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('--source',required=True);p.add_argument('--output',required=True);a=p.parse_args()
    Path(a.output).write_text(''.join(json.dumps(j,sort_keys=True)+'\n' for j in build(a.source)),encoding='utf8')
