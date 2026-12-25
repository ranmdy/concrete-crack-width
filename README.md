# Concrete crack width from a photo

This takes one photo of a concrete crack with a small printed ArUco marker stuck next to it and gives back the crack width in millimetres along the crack: max, 95th percentile, mean and the full distribution. It also writes an annotated image and a short report that compares the max against the usual crack width limits (EC2 Table 7.1N and ACI 224R-01 Table 4.1).

On site, crack width is usually read off a crack comparator card or a crack microscope at the one spot that looks widest. That is quick, but it's one number at one point, it depends on who's holding the card, and it leaves no record. I wanted to see how far a phone photo can go: same width check, but along the whole crack, with a picture you can come back to later. Width matters because most serviceability and durability limits for RC are written in terms of it, and 0.3 mm is the number most people have in their head.

Status, honestly: the pipeline works and I've validated it on rendered photos of a test pattern with known widths, and scored the crack segmentation on the public DeepCrack dataset. I have since tested it on public measurements of real cracks, with mixed results: good on sharp scans above about 0.2 mm, not good enough yet on phone photos (see [Real cracks](#real-cracks-public-data)). The SAM 3 part hasn't run because the weights are gated.

## How it works

**Scale and perspective.** A 30 mm ArUco marker (OpenCV `DICT_4X4_50`) goes flat on the concrete right next to the crack. The script finds its four corners to sub-pixel accuracy and computes the homography that maps the marker to a square. That warps the whole photo so the concrete surface is seen square-on, at a known mm per pixel. This only holds for things in the same plane as the marker, which is why the marker has to sit flat on the surface and not be held up in front of it. A ruler (`--ruler x1 y1 x2 y2 mm`) or a known mm/px also work, but without the perspective correction.

**Finding the crack.** The default is a classical method. A black-hat filter (morphological closing minus the image) picks out things darker and narrower than their surroundings. Hysteresis thresholding then keeps faint parts of a crack connected to its strong parts. Last comes a shape filter that throws out pieces too short, or not elongated enough, to be a crack (air voids, stains). Thresholds are in units of the median absolute deviation of the black-hat image, so one set of numbers works on dull and contrasty photos. The other option is Meta's SAM 3, with a text prompt ("crack") or clicked points; see the SAM 3 section.

**Edges.** A crack in a photo has no sharp edge, because the lens blurs it. I put the edge where the pixel is half as dark (relative to the local background) as the darkest point across the crack. For a crack that's wide compared with the blur, this lands on the true edge. The half-depth map is upsampled (up to 4x) before thresholding so edges can fall between pixels, and small enclosed holes get filled. Both of those came out of bugs, see `notes/errors.md`.

**Width.** I skeletonize the mask, prune the short whiskers a skeleton always grows, and trim the tapering ends. At each skeleton pixel the distance transform gives the distance d to the nearest background pixel, and the width is taken as 2d - 0.5 on the upsampled grid. The usual 2d - 1 is exact for an odd number of pixels and one pixel short for an even number, because a skeleton can't sit between two pixels. Using 2d - 0.5 is unbiased on average, and on a 4x grid it's never more than an eighth of a photo pixel out. I checked this on analytic bands at 0, 20 and 45 degrees.

**Report.** Max, p95, mean and median width, a CSV with every skeleton point and its width, and an annotated image. The skeleton is coloured by width, the widest point is circled, and there's a scale bar. The max is checked against the limits below.

## Crack width limits used

| source | case | w (mm) |
|---|---|---|
| EN 1992-1-1:2004 Table 7.1N | RC and unbonded prestressed, X0 / XC1 (appearance only) | 0.4 |
| EN 1992-1-1:2004 Table 7.1N | RC and unbonded prestressed, XC2-XC4, XD1-XD2, XS1-XS3 | 0.3 |
| EN 1992-1-1:2004 Table 7.1N | Bonded prestressed, X0-XC4 (frequent combination; XC2-XC4 also need a decompression check) | 0.2 |
| ACI 224R-01 Table 4.1 | Dry air or protective membrane | 0.41 (0.016 in.) |
| ACI 224R-01 Table 4.1 | Humidity, moist air, soil | 0.30 (0.012 in.) |
| ACI 224R-01 Table 4.1 | Deicing chemicals | 0.18 (0.007 in.) |
| ACI 224R-01 Table 4.1 | Seawater and seawater spray, wetting and drying | 0.15 (0.006 in.) |
| ACI 224R-01 Table 4.1 | Water-retaining structures | 0.10 (0.004 in.) |

Both tables are design limits. They cap a calculated crack width under a stated load combination (quasi-permanent for RC in EC2), and EC2's values are only recommended ones that national annexes change. ACI itself calls its table a guide to "reasonable" widths and says a portion of cracks in a structure can be expected to exceed them. A width measured on the surface of an existing member at some unknown load is a different quantity. So the report says "exceeds" or "within" as a flag to look closer, not as a code check.

The ACI row names above are as I found them quoted in secondary sources; I haven't had ACI 224R-01 itself open, only reproductions of the table. I read Table 7.1N in the TU Delft CIE lecture notes on crack width control, which reproduce it. Web sources disagreed on the XD/XS value and the 0.2 mm figure seems to come from a national annex (details in `notes/errors.md`). I checked the ACI rows in inches against the reproduction in UFC 3-310-02A; ACI's FAQ confirms it is Table 4.1.

## Taking the photo

This is the procedure I'd follow, based on the validation below. It hasn't been checked on site yet.

1. Print the marker at 100 % (no fit to page; the PDF in `data/test_pattern/` has one, as id 7) and check its printed side with a ruler. The scale comes entirely from that number, so a print that is 1 % off makes every width 1 % off. Glue it to card so it stays flat.
2. Stick or hold it flat on the concrete, in the same plane as the crack and within a few centimetres of it. If the marker sits on something thick, say a 5 mm block, the scale is off by roughly that thickness over the camera distance: 5 mm at 200 mm is 2.5 %.
3. Get close enough that the thinnest crack you care about is at least about 3 pixels wide. Below that, blur makes it read wider than it is (see the validation). A phone main camera has a focal length of roughly 3000 px at 4000 px image width. That's my assumption for a typical 12 MP phone, and the script prints the actual mm/px from the marker. With that focal length, distance ≈ 3000 / (px per mm), so 15 px/mm, enough to resolve 0.2 mm, means about 20 cm. Use the 1x lens, not ultra-wide (more distortion) and not digital zoom (no extra detail).
4. Hold the camera roughly square to the surface. The perspective correction handles tilt, and the synthetic cases up to 35° were fine. The far side of the photo gets fewer pixels per mm as tilt grows, and real lenses and surfaces are messier than my renders, so I'd stay under about 30° until I've checked it on real photos.
5. Use soft, even light: overcast daylight or shade. Avoid direct flash, which glares on the marker and flattens the crack shadow. Avoid low raking sun, which throws a shadow off one lip of the crack that reads as extra width.
6. Tap to focus on the crack, and take two or three shots.

## Running it

```bash
uv venv --python 3.12 .venv
uv pip install --python .venv/bin/python -r requirements.txt
```

Measure one photo (marker side in mm):

```bash
.venv/bin/python src/measure_crack.py photo.jpg --marker-mm 30
```

Other options: `--ruler x1 y1 x2 y2 mm` for a ruler in the frame, `--mm-per-px`, `--roi x0 y0 x1 y1` to restrict the search (a ruler's tick marks look like cracks to the classical detector, so keep it out of the ROI), and `--method sam3-text` or `--method sam3-points --points x y ...` once SAM 3 access is sorted. Output goes to `outputs/<photo>_annotated.png`, `_report.md`, `_report.json` and `_widths.csv`.

Test pattern, fake photos and validation:

```bash
.venv/bin/python src/make_test_pattern.py --print --examples
.venv/bin/python src/validate.py
```

DeepCrack evaluation (needs the dataset, see below):

```bash
.venv/bin/python src/eval_deepcrack.py
```

## Data

**DeepCrack** (Liu et al., 2019): 537 crack images, 544 x 384 (47 of them in portrait, 384 x 544), with hand-labelled masks, split into 300 train and 237 test images. It comes from the authors' repository at https://github.com/yhlleo/DeepCrack (`dataset/DeepCrack.zip`, 67.7 MB). The images and labels are not in this repo. The authors own the copyright to part of the images and all the annotations, and they restrict use to non-commercial research and education. To reproduce, download the zip into `data/raw/` and unzip it into `data/deepcrack/`, so you get `train_img`, `train_lab`, `test_img` and `test_lab`. `data/deepcrack/README.md` is the authors' own readme with the citation.

**Test pattern.** `src/make_test_pattern.py` defines ten cracks of 0.10 to 2.00 mm as gentle arcs at 0 and ±12 degrees, plus the marker, all analytically in mm. The fake photos are rendered from that through a pinhole camera model, with 4x4 sub-pixel sampling, optical blur, uneven lighting, sensor noise and JPEG compression. The "concrete" variant adds a blotchy texture and dark air voids, which are the classic false positive for crack detectors. `data/test_pattern/crack_width_pattern_A4_600dpi.pdf` (and a PNG tagged 600 dpi) is the same pattern as an A4 sheet to print, with the marker and a 100 mm bar to check the printer's scaling. Printers spread ink, so the 0.10 and 0.15 mm lines will likely print wider than drawn. If I use the print for validation, the line widths have to be measured under a loupe or crack microscope first; I won't trust the nominal values for those.

## Results

Example output on the fake concrete photo taken at a 20° tilt. The marker is outlined in green, and each crack's skeleton is coloured by width from blue (narrow) to red (wide). The max is circled. The 0.10 mm crack on the far left was too faint to find at this resolution.

![annotated example](outputs/examples/fake_concrete_tilt20_annotated.jpg)

The reported max of the whole frame is 2.06 mm for a 2.00 mm crack. The max is the single widest skeleton point, so it picks up a bit of noise; the p95 (1.95 mm) is steadier. I report both.

### Width accuracy on the synthetic test pattern

Eleven fake-photo cases, ten cracks each (0.10 to 2.00 mm). The numbers are the median width measured along each crack, in mm; full tables including the p95 are in `outputs/validation/`. Everything except "no rect" uses the marker with perspective correction, and blur is 0.8 px (in focus) unless it says soft focus (1.6 px).

| true (mm) | paper 8 px/mm | paper 12 px/mm | paper 20 px/mm | paper 12, soft focus | paper 12, tilt 35 | paper 12, tilt 35, no rect | concrete 12 px/mm | concrete 20 px/mm | concrete 12, tilt 20 |
|---|---|---|---|---|---|---|---|---|---|
| 0.10 | 0.264 | 0.198 | 0.138 | 0.323 | 0.212 | 0.212 | missed | 0.138 | missed |
| 0.15 | 0.297 | 0.202 | 0.146 | 0.334 | 0.212 | 0.217 | 0.233 | 0.138 | 0.206 |
| 0.20 | 0.297 | 0.240 | 0.188 | 0.365 | 0.257 | 0.257 | 0.240 | 0.188 | 0.244 |
| 0.30 | 0.360 | 0.293 | 0.288 | 0.386 | 0.302 | 0.314 | 0.293 | 0.288 | 0.298 |
| 0.40 | 0.422 | 0.407 | 0.388 | 0.449 | 0.391 | 0.436 | 0.407 | 0.388 | 0.374 |
| 0.50 | 0.489 | 0.490 | 0.488 | 0.517 | 0.483 | 0.525 | 0.490 | 0.462 | 0.464 |
| 0.70 | 0.673 | 0.699 | 0.688 | 0.699 | 0.704 | 0.726 | 0.673 | 0.668 | 0.669 |
| 1.00 | 0.986 | 0.990 | 0.984 | 0.991 | 0.978 | 0.993 | 0.957 | 0.943 | 0.945 |
| 1.50 | 1.486 | 1.491 | 1.488 | 1.492 | 1.470 | 1.561 | 1.449 | 1.446 | 1.455 |
| 2.00 | 1.988 | 1.985 | 1.979 | 1.985 | 1.973 | 2.179 | 1.924 | 1.941 | 1.930 |

The tilt 20 cases (paper, with and without correction) are in the CSVs too; they sit between the 0 and 35 degree results.

What I take from it:

The error depends on how many pixels wide the crack is, not on how many mm. Over all in-focus, perspective-corrected cases, with the median width as the estimate:

| crack width in the photo | cases | mean error | worst error |
|---|---|---|---|
| under 2 px | 13 | +70 % | +164 % (0.10 mm at 8 px/mm) |
| 2 to 3 px | 8 | +15 % | +29 % |
| 3 to 4 px | 9 | -2 % | 6 % |
| 4 px and up | 48 | -3 % | 8 % |

So the rule is at least 3 px across the crack. For 0.3 mm that means 10 px/mm or better; for 0.2 mm, 15 px/mm. Under that the method still finds the crack, but blur sets the width it reports, so read the number as an upper bound. Soft focus makes it worse: 0.3 mm read as 0.39 at 1.6 px blur.

For 0.3 mm and up at 12 px/mm or better, every case was within 0.08 mm (7.6 %) of the true width, including the fake concrete and 35° of tilt. Wide cracks on concrete read 3 to 6 % narrow. My guess is that texture inside the crack lifts the darkest point, which moves the half-depth edge in a little, but I haven't tested that.

Perspective: with correction, 20° and 35° of tilt made no visible difference. Without it (scale from the marker's mean side length only), the 2.0 mm crack read 2.05 at 20° and 2.18 at 35°, and the 1.5 mm crack 1.56 at 35°. That's about the size you'd expect. The tilt shortens the marker in one direction only, so its average side in pixels is short by about (1 + cos θ)/2 and the mm/px comes out too big by the inverse of that for widths measured across the tilt axis: about 3 % at 20° and 10 % at 35°, close to the 2.5 % and 9 % measured. For cracks running the other way the error flips sign, so a no-correction number can be off either way. That's why the marker is used for the full homography and not just as a ruler.

The 0.10 mm crack on fake concrete at 12 px/mm (1.2 px wide) wasn't found at all. It's below the void and texture noise. At 20 px/mm it was found.

### Segmentation on DeepCrack (test split, 237 images)

The classical method's parameters were picked by grid search on 80 train images (best: black-hat kernel 31 px, high threshold 6 MAD, low 3 MAD, minimum length 40 px, train F1 0.59), then frozen and run once on the 237 test images. SAM 3 wasn't run, see below.

| method | precision | recall | F1 (pooled) | IoU (pooled) | mean F1 per image | mean F1, 2 px tolerance | median width error (px) | s / image |
|---|---|---|---|---|---|---|---|---|
| classical, detection only | 0.781 | 0.611 | 0.686 | 0.522 | 0.703 | 0.803 | +0.37 | 0.12 |
| classical + half-depth edges | 0.820 | 0.606 | 0.697 | 0.535 | 0.709 | 0.801 | -0.97 | 0.19 |
| SAM 3, text "crack" | not run | | | | | | | |

"Pooled" means TP/FP/FN summed over all test pixels. The 2 px tolerance version counts a pixel as right if it's within 2 px of the other mask; hand labels of thin cracks aren't better than that, so a strict pixel score undersells any method a bit. I'd expect trained networks such as the one in the DeepCrack paper to score higher than a hand-tuned filter. I haven't copied their numbers in here because I haven't checked them against the paper, and they report ODS/OIS over thresholds, which isn't the same setup as mine.

Width: for each test image I compared the median skeleton width from the predicted mask with the one from the label. The half-depth edges come out about 1 px narrower than the labels (median), and 1 px is also the median absolute difference on the 197 images with F1 above 0.5. My guess is that the labels take in the dark rim around the crack, but I haven't checked that image by image. The mean absolute error is 3.5 px, but a handful of images drive that. Their cracks are 37 to 50 px wide in the label, wider than the 31 px kernel, so the closing can't fill them in and only the two edges get detected. On one of them (11301-3) a 121 px kernel takes F1 from 0.37 to 0.91. In `measure_crack.py` the kernel is set from the photo's scale and `--max-crack-mm`, so this only bites on DeepCrack, which has no scale. A multi-scale kernel would fix it there, but I haven't done that, and I didn't retune on the test set to make the table look better.

### SAM 3

SAM 3 (Carion et al., 2025) is wired in (`segment.py`: `detect_sam3_text`, with optional tiling for big photos, and `detect_sam3_points`). The code follows the transformers `Sam3Model` / `Sam3TrackerModel` docs. It has not run, because `facebook/sam3` on Hugging Face is gated with manual approval and this machine has no access yet: the model files come back 401. So there are no SAM 3 numbers here, and I'm not going to guess any. Once access is granted:

```bash
hf auth login
.venv/bin/python src/eval_deepcrack.py --sam3
```

Two things I'd watch for. SAM 3 works at about 1000 px, so a hairline in a 12 MP photo needs `--sam-tile`. And there is an open user report on the model repo (discussion #263) that the text-encoder weights load under the wrong key prefix in transformers. I haven't confirmed it, but if text prompts give nonsense, that's the first suspect, and point prompts are the fallback.

## Limitations

The tables above come from synthetic photos. Real cracks have rough, spalled lips, dirt, and depth that changes how dark they look. A rendered stripe doesn't have any of that, and the next section shows how much it matters.

Thin cracks read wide. Once a crack is under about 2 to 3 pixels wide, the blur sets the apparent width, not the crack. The script can still find such a crack, but the number it reports is an upper bound. Get closer.

The width is the visible surface opening, measured perpendicular to the skeleton. It says nothing about width at the bar, and nothing about whether the crack is still moving.

The marker gives scale only in its own plane. A curved surface, a crack running round a corner, or a marker on a different face than the crack breaks the assumption. Lens distortion isn't modelled either. Phone JPEGs come out already corrected, which is fine near the centre of the frame but less so at the edges.

The classical detector will also pick up formwork lines, joint edges, scratches and ruler tick marks. The shape filter removes blobs but not other long dark lines. Use `--roi`, or SAM point prompts once they work.

## Licence

The code is MIT (see `LICENSE`). The DeepCrack images and labels are not mine and are not in the repo; they stay under the authors' non-commercial research and education terms. Meta's SAM 3 weights have their own licence on the model page.

## Real cracks, public data

In December 2026 I ran the unchanged tool on two public data sets measured by other people.

**Scans at 6400 dpi** (krkCMd, Jakubowski and Tomczak 2024, [doi:10.5281/zenodo.14568863](https://doi.org/10.5281/zenodo.14568863)), against widths read by a person. The width step reads 0.046 mm too wide in the middle case. After removing a fixed offset of 0.054 mm, measured on other images, the middle error is 0.024 mm. Share of cracks within 20 % of the right width, offset removed:

| width (mm) | 0–0.05 | 0.05–0.1 | 0.1–0.2 | 0.2–0.3 | 0.3–0.4 | over 0.4 |
|---|---|---|---|---|---|---|
| within 20 % | 12 % | 22 % | 55 % | 80 % | 91 % | 96 % |

The search step did badly on these strips: it missed 42 % of the cracks and reported a crack on 28 % of the healed ones. The strips are only 2 mm wide, which leaves too little plain concrete to judge the noise from.

**Phone photos of a cracked beam** (CrackQuant, Krefft et al. 2026, [doi:10.5281/zenodo.18770146](https://doi.org/10.5281/zenodo.18770146)), about 0.05 mm per pixel, against digital image correlation. The tool found 26 % of the spots under 0.1 mm, 68 % of those between 0.2 and 0.3 mm, and all of those over 0.4 mm. It reads cracks over 0.4 mm about 0.22 mm too narrow, though part of that may be the reference, which measures movement and not the visible gap.

So on phone photos I would use it to find cracks above about 0.3 mm, and not yet to report their width. The offset is not built into the tool, because it was measured on scans.

## Status and next steps

Finished: the one-photo script (marker scale, perspective correction, classical segmentation, skeleton widths, annotated image and report with the code limits), the synthetic test pattern with its validation table, the printable A4 sheet, and the DeepCrack comparison for the classical method. It has also been run on two public sets of real cracks.

Open:

- SAM 3 has not run. The weights are gated on Hugging Face with manual approval and I don't have access, so the SAM 3 row in the DeepCrack table is empty and `--method sam3-text` / `sam3-points` are untested against real weights.
- Wide cracks read too narrow on real phone photos. I need photos of my own with the marker and a crack-width card at a known spot, to find out how much of that is the tool and how much is the reference.
- The search step needs enough plain concrete around the crack. It should say so when there isn't any.
- DeepCrack has a few very wide cracks the fixed 31 px kernel can't handle (see the results section). A multi-scale kernel would fix that.
- Not done: per-crack reporting (one width summary per separate crack), and a lens distortion check for wide-angle shots.

What I need to supply to close these: access to `facebook/sam3` (request it on the model page, then `hf auth login`), a printer and a phone for the test sheet, and a few real cracks with a card in frame.

## References

- CEN (2004). EN 1992-1-1:2004 Eurocode 2: Design of concrete structures, Part 1-1: General rules and rules for buildings. Section 7.3, Table 7.1N.
- ACI Committee 224 (2001). ACI 224R-01, Control of Cracking in Concrete Structures. American Concrete Institute. Table 4.1.
- TU Delft, Civil Engineering lecture notes, chapter 15 "Crack width control" (Table 15-II reproduces EN 1992-1-1 Table 7.1N). https://tudelft-citg.github.io/pre-for-cem/_downloads/120411905e745016e440eade4129f348/Ch_15_EC_Crack_width_control_CRB_07_V2018.pdf
- US DoD, UFC 3-310-02A, Table 4-3, which reproduces the ACI 224 crack width table. Used to check the ACI rows.
- Liu, Y., Yao, J., Lu, X., Xie, R. and Li, L. (2019). DeepCrack: A deep hierarchical feature learning architecture for crack segmentation. Neurocomputing 338, 139-153. doi:10.1016/j.neucom.2019.01.036
- Carion, N. et al. (2025). SAM 3: Segment Anything with Concepts. arXiv:2511.16719 (ICLR 2026).
- Garrido-Jurado, S., Muñoz-Salinas, R., Madrid-Cuevas, F.J. and Marín-Jiménez, M.J. (2014). Automatic generation and detection of highly reliable fiducial markers under occlusion. Pattern Recognition 47(6), 2280-2292. doi:10.1016/j.patcog.2014.01.005
- Cha, Y.-J., Choi, W. and Büyüköztürk, O. (2017). Deep learning-based crack damage detection using convolutional neural networks. Computer-Aided Civil and Infrastructure Engineering 32(5), 361-378. doi:10.1111/mice.12263. Crack detection with a CNN; background for the segmentation side, not used directly here.

Dev diary of everything that went wrong is in `notes/errors.md`, and what's left to do is in `notes/plan.md`.
