DeepCrack test split, 237 images. Classical params from train: kernel 31 px, k_high 6.0, k_low 3.0, min length 40 px.

| method                                |   images |   precision |   recall |   F1 (pooled) |   IoU (pooled) |   mean F1 per image |   mean F1 @2px |   width bias px (pred - gt, median) |   width MAE px |   s per image |
|:--------------------------------------|---------:|------------:|---------:|--------------:|---------------:|--------------------:|---------------:|------------------------------------:|---------------:|--------------:|
| classical (detect only)               |      237 |       0.781 |    0.611 |         0.686 |          0.522 |               0.703 |          0.803 |                               0.371 |          3.718 |         0.120 |
| classical (detect + half-depth edges) |      237 |       0.820 |    0.606 |         0.697 |          0.535 |               0.709 |          0.801 |                              -0.968 |          3.479 |         0.188 |

SAM 3 not run: Could not load facebook/sam3. The checkpoint is gated on Hugging Face: request access on the model page, then run `hf auth login` on this machine.
