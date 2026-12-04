"""Blocks torchcodec for the judge (see judge_v2.py): venv129 has a CUDA 13 build of it."""
raise ImportError("torchcodec is blocked for the judge: the venv129 build needs CUDA 13")
