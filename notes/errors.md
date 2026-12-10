# Errors and snags

Dev diary for the crack width project. Newest at the bottom.

## 2026-12-09 - Python 3.14 has no torch wheels I can rely on

The system python3 is 3.14.8 and has no torch, cv2 or skimage. I didn't want to fight wheel availability on 3.14, so I made a project venv on 3.12 with uv (`uv venv --python 3.12 .venv`). Fixed.

## 2026-12-09 - package install and dataset download are very slow

`uv pip install torch torchvision transformers opencv-contrib-python-headless scikit-image ...` ran past 10 minutes. Same story with the DeepCrack zip from GitHub: about 5.7 MB of 67.7 MB after 6 minutes, so roughly 15-25 KB/s. Other projects in this folder are downloading at the same time, so the connection is shared. Torch is already in the uv cache (2.15.0), so the install should finish without downloading it again.

Still open. Both jobs were left running in the background. Before using them, check that `.venv` imports torch, cv2 and skimage, and that `data/raw/DeepCrack.zip` is the full 67,708,808 bytes (the size the GitHub API reports).

## 2026-12-09 - SAM 3 weights are gated, and there is no HF token on this machine

`facebook/sam3` on Hugging Face asks you to accept Meta's license and share contact details before you can download it. There's no `~/.cache/huggingface/token` and no HF_TOKEN in the environment, so I can't pull the weights. This one has to come from me: log in with `hf auth login` after access is granted. People on the model's discussion board say some access requests get rejected, so this could take a while. The checkpoint is several GB, which at the current download speed would take days.

There's also a user report on the repo (discussion #263) saying the text-encoder weights in the published checkpoint are stored under a different key prefix than `Sam3Model` expects. If that's true, the text encoder loads with random weights and text prompts like "crack" do nothing useful. I haven't confirmed it. If text prompts give garbage, check this first and fall back to point prompts with `Sam3TrackerModel`.

Still open. The plan is to keep SAM 3 behind a single function and have the classical baseline work on its own, so the rest of the pipeline doesn't wait on the weights.
