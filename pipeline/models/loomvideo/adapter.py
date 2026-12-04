#!/usr/bin/env python3
"""Use the pinned official entry point without modifying model code."""
import sys
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[2]/'shared'))
sys.path.insert(0,str(Path(__file__).resolve().parents[3]))
from adapter_util import absolute_inputs,input_records,geometry_from_settings
from pipeline.models.loomvideo.build_plan import validate_job
NAME='loomvideo'

def prepare(job,ctx):
    validate_job(job)
    paths=absolute_inputs(job,ctx['project_root'])
    derived=[dict(
                    role='source_video',source=paths['source_video'],in_memory=True,
                    transform='official load_video: first five seconds resampled to 24fps/121frames, bilinear resize and centre crop832x480; VLM temporal downsample15')]
    if not paths['source_video']:derived=[]
    derived += [dict(role='reference_image',source=p,in_memory=True,
                     transform='official load_images: RGB conversion, bilinear resize and centre crop832x480; reference order unchanged')
                for p in paths['references']]
    return dict(inputs=paths,input_records=input_records(job),mask_used=None,
                reference_order=job['reference_order'],derived_inputs=derived)

def command(job,ctx,prepared):
    root=ctx['artifact_root'];s=job['settings']
    argv=[str(root/'env/bin/python'),'scripts/inference/generate.py',
          '--config_path','configs/inference/generation.yaml',
          '--ckpt_path',str(root/'model/loom/RL'),'--task',job['task'],
          '--prompt',job['prompt'],'--height',str(s['height']),'--width',str(s['width']),
          '--num_frames',str(s['num_frames']),'--num_inference_steps','50',
          '--guidance_scale',str(s['guidance_scale']),'--guidance_scale_visual','1.5',
          '--seed',str(job['seed']),'--fps','24','--output_path',str(ctx['output'])]
    if prepared['inputs']['source_video']:argv+=['--source_video_path',prepared['inputs']['source_video']]
    if prepared['inputs']['references']:argv+=['--ref_image_paths',*prepared['inputs']['references']]
    return dict(argv=argv,cwd=str(root/'code'),env=dict(PYTHONUNBUFFERED='1',HF_HUB_OFFLINE='1',
                TRANSFORMERS_OFFLINE='1',LD_PRELOAD='/apps/gcc/14.2.0/lib64/libstdc++.so.6'))

def expected_output(job):return geometry_from_settings(job['settings'])
