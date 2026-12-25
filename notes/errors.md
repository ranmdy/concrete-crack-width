# Errors and snags

Dev diary for the crack width project. Newest at the bottom.

## 2026-12-09 - Python 3.14 has no torch wheels I can rely on

The system python3 is 3.14.8 and has no torch, cv2 or skimage. I didn't want to fight wheel availability on 3.14, so I made a project venv on 3.12 with uv (`uv venv --python 3.12 .venv`). Fixed.

## 2026-12-09 - package install and dataset download are very slow

`uv pip install torch torchvision transformers opencv-contrib-python-headless scikit-image ...` ran past 10 minutes. Same story with the DeepCrack zip from GitHub: about 5.7 MB of 67.7 MB after 6 minutes, so roughly 15-25 KB/s. Other projects in this folder are downloading at the same time, so the connection is shared.

2026-12-10: the zip did finish (67,708,808 bytes, matches the GitHub API) and unpacks to 300 train and 237 test image/label pairs. The install didn't: it was still running when I stopped for the day and got killed, so `.venv` was empty the next morning. Reran it in two parts. The light packages took 25 s and torch came out of the uv cache. Both fixed.

## 2026-12-09 - SAM 3 weights are gated, and there is no HF token on this machine

`facebook/sam3` on Hugging Face asks you to accept Meta's license and share contact details before you can download it. There's no `~/.cache/huggingface/token` and no HF_TOKEN in the environment. Checked on 2026-12-10: `config.json` comes back 401 without a token, and the API lists the repo as `gated: manual`, so someone at Meta approves each request by hand. People on the model's discussion board say some requests get rejected. This one has to come from me: request access, then `hf auth login`.

There's also a user report on the repo (discussion #263) saying the text-encoder weights in the published checkpoint are stored under a different key prefix than `Sam3Model` expects. If that's true, the text encoder loads with random weights and text prompts like "crack" do nothing useful. Not confirmed. If text prompts give garbage, check this first and fall back to point prompts with `Sam3TrackerModel`.

Still open. The SAM 3 code (`segment.py`) follows the transformers docs but hasn't run against real weights. The classical method works without it, so nothing else waits on this.

## 2026-12-10 - conflicting EC2 crack width limits for XD/XS

Two web sources disagreed on the recommended w_max for XD and XS exposure in RC members: one said 0.3 mm, a French one said 0.2 mm, and a third said 0.2 mm for X0/XC1. I didn't want to cite from memory, so I read the table itself as reproduced in the TU Delft CIE lecture notes (chapter 15, "Crack width control", Table 15-II, which is EN 1992-1-1 Table 7.1N). It says 0.4 for X0/XC1 (appearance only, note 1), 0.3 for XC2-XC4 and XD/XS, and 0.2 / decompression for bonded prestressed. The 0.2 for XD/XS is most likely a national annex value. I went with the base EN values and say in the code and README that annexes change them.

ACI 224R-01 Table 4.1: I confirmed all five rows in inches through the UFC 3-310-02A reproduction, and the table number through ACI's own FAQ. The UFC rounds the mm differently (0.40 and 0.20 where ACI says 0.41 and 0.18), so I list the inch values as the primary numbers.

## 2026-12-10 - width from distance transform was half a pixel low on average

First version used width = 2d - 1, where d is the distance transform value on the skeleton. On binary test lines it was exact for odd pixel widths and 1 px short for even ones, because the skeleton can't sit between two pixels. Diagonal bands at 20 and 45 degrees were 0.2-0.7 px short. For a 0.3 mm crack at 12 px/mm (3.6 px wide), that's an error of 15-20%, which is too much.

Fixed in two steps. The edge map is now upsampled (linear interpolation, up to 4x) before thresholding, so edges land between photo pixels. On that grid I use 2d - 0.5, which is unbiased on average and never more than half a grid pixel out. On analytic bands at 0/20/45 degrees the error dropped to about 0.1 photo px.

## 2026-12-10 - rendering the 600 dpi print sheet ran out of memory

`make_test_pattern.py --print` evaluated the whole A4 page (about 35 Mpx) at 3x3 sub-samples in one go, as float64 arrays, and was still going after 5 minutes with the machine swapping. I killed it. It now renders in strips of 128 rows and only renders the 175 x 70 mm pattern area, then pastes it onto a white page. Fixed.

## 2026-12-10 - report crashed writing JSON

`TypeError: Object of type float32 is not JSON serializable`. The ArUco corners are float32, so mm/px came out as a numpy float32 and json refused it. Cast to float in `scale.py`. Fixed.

## 2026-12-10 - validation results ended up in src/outputs

I ran `validate.py` from inside `src/`, and it used a relative output path. Output paths in `validate.py`, `eval_deepcrack.py` and `make_test_pattern.py` are now anchored to the project root. Moved that run's files. Fixed.

## 2026-12-10 - 2.0 mm crack on fake concrete measured as 1.59 mm

Every other case read within a few percent at 2.0 mm, so this one looked wrong. The 2 mm crack had about 2500 skeleton points where about 1700 were expected, and the width dipped to 0.4-0.9 mm at two spots along it. A dark air void drawn inside the crack raised the local "peak depth". The crack floor around it then fell below half of that, so the mask got a hole, and the skeleton went round both sides of the hole and reported two thin cracks.

Real cracks get dark debris and deeper spots too, so I fixed this in the method, not the test data. `refine_edges` now fills enclosed holes smaller than (widest expected crack)^2. Afterwards the same crack reads 1.92 mm with the right point count, and the paper cases didn't change. Fixed.

## 2026-12-10 - marker measured as a 6 mm crack when scale came from --mm-per-px

The marker is only blanked out of the crack search when it's used for scale. With `--mm-per-px` or `--ruler`, the marker's black square edges went through the black-hat filter as a crack and the report said max 6.3 mm. Now the script always looks for a marker and blanks it if there is one, whatever the scale source. Same photo afterwards: max 2.00 mm, which is the widest line. Fixed.

## 2026-12-10 - DeepCrack width error dominated by a few very wide cracks

The full test run gave a width mean absolute error of 3.5 px, which didn't fit with a median error of about 1 px. Sorting by error, the worst images all have labelled cracks 37 to 50 px wide, while the black-hat kernel tuned on train is 31 px. A closing can't fill a dark area wider than its kernel, so only the two edges of those cracks come through. Checked on 11301-3: kernel 31 gives F1 0.37, kernel 61 gives 0.79, kernel 121 gives 0.91.

Not fixed. For photos, the kernel is set from mm/px and `--max-crack-mm` (default 3 mm), so it scales with the image. For DeepCrack (no scale) the fix would be a multi-scale black-hat, or the max over a few kernels. I didn't retune on the test set. The numbers in the README are from the single run with train-picked parameters, and the README explains the outliers. Open.

## 2026-12-25 - --roi flooded the result with noise

Found in a final smoke test of the less-used options. With `--roi` on a photo where the box covered only part of the cracks, the script returned 137,409 skeleton points instead of about 16,000, and a max of 1.04 mm with a p95 of 0.27 mm. The cause: I zeroed the excluded pixels in the black-hat image and then took the median and MAD of the whole thing. With most of the image at zero the MAD collapses to about nothing, so the threshold sits on the noise floor and every speck passes. The same thing happens, more mildly, with the marker blanking and with the empty corners left by perspective correction. Noise level now comes only from pixels inside the search area. Same photo with the ROI: 9,346 points, max 0.51 mm. Full-frame results didn't change on that photo (2.002 mm max, 17,580 points before and after), and I reran the whole synthetic validation afterwards: all 110 crack/case results kept the same found or missed status and no median moved by more than 0.002 mm, so the tables in the README stand. Fixed.

## 2026-12-25 - "no marker found" crashed instead of explaining

On a photo cropped so the marker was cut off, the script died with `ValueError: attempt to get argmax of an empty sequence` instead of saying no marker was found. OpenCV 5 returns an empty array for the ids, not None, and I only checked for None. Now both are handled and the message says to check the marker is in frame, flat, in focus and free of glare. Fixed.

## 2026-12-25 - README pass

Re-read the README against the outputs. Changed: the concrete underestimate is 3 to 6 %, not 3 to 5 % (the 1.0 mm crack reads 0.943 to 0.957), and the explanation for it is now marked as a guess because I never tested it; the tilt advice now says why I'd stay under 30 degrees even though 35 worked on synthetic photos; the ACI row names are marked as quoted from secondary sources, since I have only seen reproductions of the table; added licence and status sections. Nothing else in the README disagreed with the CSVs. Closed with the SAM 3 weights and real-photo validation still open.
