# pii-shield-india

Work in progress.

<!-- RESULTS:START -->
Seed 1234, 5000 generated texts (macro-F1 on generated data; see limits in RESULTS.md).

| system | entities | macro-F1 exact | macro-F1 overlap |
|---|---|---:|---:|
| pii_shield | all six | 0.930 | 0.930 |
| regex baseline | all six | 0.916 | 0.916 |
| pii_shield | PAN, AADHAAR, EMAIL | 0.985 | 0.985 |
| regex baseline | PAN, AADHAAR, EMAIL | 0.924 | 0.924 |
| Presidio (cutoff 0.0) | PAN, AADHAAR, EMAIL | 0.871 | 0.871 |
| Presidio (cutoff 0.4) | PAN, AADHAAR, EMAIL | 0.985 | 0.985 |

| system | 1 KB p50 ms | 100 KB p50 ms |
|---|---:|---:|
| pii_shield | 0.225 | 21.250 |
| regex baseline | 0.162 | 16.320 |
| Presidio (cutoff 0.0) | 25.457 | 4842.264 |
<!-- RESULTS:END -->
