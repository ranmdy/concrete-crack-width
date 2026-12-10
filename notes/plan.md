# Where this stands and what's next

Stopped on 2026-12-09 partway through setup. No code written yet.

Done so far: project folders, a Python 3.12 venv (install may still be finishing), DeepCrack download started into `data/raw/`, and the SAM 3 API checked against the transformers docs.

## SAM 3 calls (from the transformers docs, not run yet)

Text prompt: `Sam3Model` / `Sam3Processor` from "facebook/sam3", `processor(images=img, text="crack", return_tensors="pt")`, then `processor.post_process_instance_segmentation(outputs, threshold=0.5, mask_threshold=0.5, target_sizes=inputs.get("original_sizes").tolist())[0]` gives a dict with `masks`, `boxes`, `scores`. Union of the masks = crack mask.

Point prompt: `Sam3TrackerModel` / `Sam3TrackerProcessor`, `input_points=[[[[x, y], ...]]]`, `input_labels=[[[1, ...]]]`, `model(**inputs, multimask_output=False)`, then `processor.post_process_masks(outputs.pred_masks.cpu(), inputs["original_sizes"])[0]`.

## Still to build

- `src/segment.py`: classical baseline (black-hat morphology + Otsu, small blobs removed) and the SAM 3 wrapper.
- `src/width.py`: skeletonize, distance transform, width = 2*d - 1 px along the skeleton (check that correction on the synthetic lines), prune short spurs, report max/mean/percentiles.
- `src/scale.py`: ArUco (DICT_4X4_50) marker of known side length gives mm/px, plus an optional homography to rectify the plane. A manual ruler two-point option too.
- `src/measure_crack.py`: one photo in, widths in mm, annotated image and a short report out.
- `src/make_test_pattern.py` + `src/validate.py`: lines of known width (0.1 to 2 mm) with a marker, rendered with blur, noise and a perspective tilt. The validation table compares measured and true widths. The same pattern can be printed at 600 dpi and photographed.
- `src/eval_deepcrack.py`: IoU/F1 of classical vs SAM 3 on the DeepCrack test split.
- README, requirements.txt.

## Sources to verify before citing

I haven't checked these against the documents yet.
- EN 1992-1-1:2004 Table 7.1N, recommended w_max: 0.3 mm for most exposure classes, 0.4 mm for X0/XC1, 0.2 mm for bonded prestressed.
- ACI 224R-01, Table 4.1, reasonable crack widths: 0.41 / 0.30 / 0.18 / 0.15 / 0.10 mm going from dry air to water-retaining structures.
- Liu et al. 2019, DeepCrack, Neurocomputing 338, 139-153. The dataset is in github.com/yhlleo/DeepCrack and is licensed for non-commercial research only.
- Carion et al. 2025, SAM 3: Segment Anything with Concepts (arXiv).
- Garrido-Jurado et al. 2014, ArUco, Pattern Recognition 47(6).
- Cha, Choi & Büyüköztürk 2017, CACAIE 32(5), 361-378.

## Need from the user

1. A Hugging Face account with access granted to facebook/sam3, then `hf auth login` on this Mac.
2. Whether they can photograph real cracks with a ruler or crack-width card next to them. If not, validation stays on the synthetic/printed pattern and the README says so.
