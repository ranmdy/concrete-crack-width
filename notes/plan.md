# Where this stands

Updated 2026-12-10.

Working: `src/measure_crack.py` takes one photo, finds the ArUco marker, corrects perspective, segments the crack (classical black-hat method), measures width along the skeleton and writes the annotated image plus a report. Validated on rendered photos of a pattern with known widths (`src/validate.py`), and segmentation is scored on the DeepCrack test split (`src/eval_deepcrack.py`).

Not done, and why:

- SAM 3 has not run. The weights are gated and approved by hand (see errors.md). The code path is written against the transformers docs. Once access is granted: `hf auth login`, then `python src/eval_deepcrack.py --sam3` and `--method sam3-text` on photos.
- No real photos yet. Everything in mm is validated on synthetic photos only. The next step is to print `data/test_pattern/crack_width_pattern_A4_600dpi.png`, check the 100 mm bar with a ruler, photograph it at a few distances and angles, and run `measure_crack.py` on those. After that, real cracks with a crack-width card next to them.

Ideas I haven't tried:

- A per-crack report (label each connected crack, width per crack) instead of one number per photo.
- Lens distortion. Phone JPEGs come out already corrected, but a raw or wide-angle shot would need a calibration.
- Using SAM 3 point prompts to pick one crack out of a crowded surface, then the half-depth edges for width.
