# UBFC-rPPG (10 recordings), 2026-12-13

## 30 s windows, step 10 s

| method | coverage | MAE | RMSE | MAPE | r | within5 | ms_per_30s_window |
|---|---|---|---|---|---|---|---|
| GREEN | 100% | 22.04 | 34.21 | 19.5 | 0.07 | 47% | 3.3 |
| CHROM | 100% | 2.40 | 6.48 | 2.1 | 0.93 | 86% | 26.7 |
| POS | 100% | 2.08 | 5.41 | 1.9 | 0.95 | 86% | 86.7 |
| GREEN (SV skin boxes) | 100% | 20.74 | 31.45 | 18.2 | 0.11 | 50% | 3.5 |
| CHROM (SV skin boxes) | 100% | 4.76 | 11.44 | 4.2 | 0.79 | 78% | 26.2 |
| POS (SV skin boxes) | 100% | 3.31 | 7.24 | 3.0 | 0.91 | 78% | 87.3 |
| SonicVitals (raw) | 100% | 2.46 | 5.55 | 2.4 | 0.95 | 86% | 31.5 |
| SonicVitals (gated) | 69% | 1.69 | 2.82 | 1.7 | 0.98 | 88% | 31.5 |
| SonicVitals (display) | 75% | 3.05 | 4.04 | 2.8 | 0.92 | 81% | 31.5 |
| SonicVitals (tracked) | 100% | 2.53 | 5.39 | 2.3 | 0.95 | 86% | – |
| SonicVitals (tracked, high conf.) | 72% | 1.98 | 5.26 | 1.8 | 0.96 | 92% | – |
| TS-CAN [PURE->UBFC-rPPG] | 100% | 1.68 | 4.95 | 1.5 | 0.96 | 89% | 260.7 |
| PhysNet [PURE->UBFC-rPPG] | 100% | 1.90 | 5.00 | 1.9 | 0.95 | 86% | 102.7 |
| EfficientPhys [PURE->UBFC-rPPG] | 100% | 3.88 | 9.09 | 3.6 | 0.88 | 81% | 124.1 |
| TS-CAN [SCAMPS->UBFC-rPPG] | 100% | 2.61 | 5.01 | 2.5 | 0.96 | 78% | 225.2 |
| PhysNet [SCAMPS->UBFC-rPPG] | 100% | 5.30 | 11.27 | 5.1 | 0.83 | 75% | 103.2 |
| EfficientPhys [SCAMPS->UBFC-rPPG] | 100% | 24.34 | 34.91 | 21.5 | -0.01 | 36% | 123.9 |

## whole video

| method | coverage | MAE | RMSE | MAPE | r | within5 | ms_per_30s_window |
|---|---|---|---|---|---|---|---|
| GREEN | 100% | 27.22 | 40.93 | 24.7 | 0.06 | 50% | 3.3 |
| CHROM | 100% | 3.08 | 4.77 | 2.8 | 0.97 | 70% | 26.7 |
| POS | 100% | 1.78 | 4.32 | 1.6 | 0.97 | 90% | 86.7 |
| GREEN (SV skin boxes) | 100% | 19.81 | 31.76 | 17.1 | 0.02 | 50% | 3.5 |
| CHROM (SV skin boxes) | 100% | 5.80 | 12.20 | 5.0 | 0.74 | 70% | 26.2 |
| POS (SV skin boxes) | 100% | 3.15 | 8.02 | 2.8 | 0.88 | 90% | 87.3 |
| SonicVitals (raw) | 100% | 1.43 | 2.15 | 1.4 | 0.99 | 90% | 31.5 |
| SonicVitals (gated) | 50% | 1.85 | 2.78 | 1.8 | 0.95 | 80% | 31.5 |
| TS-CAN [PURE->UBFC-rPPG] | 100% | 0.56 | 1.07 | 0.6 | 1.00 | 100% | 260.7 |
| PhysNet [PURE->UBFC-rPPG] | 100% | 0.60 | 1.12 | 0.7 | 1.00 | 100% | 102.7 |
| EfficientPhys [PURE->UBFC-rPPG] | 100% | 4.15 | 8.55 | 3.8 | 0.88 | 80% | 124.1 |
| TS-CAN [SCAMPS->UBFC-rPPG] | 100% | 5.27 | 7.71 | 4.6 | 0.93 | 60% | 225.2 |
| PhysNet [SCAMPS->UBFC-rPPG] | 100% | 5.52 | 10.22 | 5.2 | 0.83 | 70% | 103.2 |
| EfficientPhys [SCAMPS->UBFC-rPPG] | 100% | 22.94 | 33.23 | 20.0 | 0.00 | 40% | 123.9 |

Coverage = share of windows with an HR output (SonicVitals gated/display withhold low-quality windows; errors are over covered windows only). Latency: median processing time per 30 s window (deep models: forward pass only, per 30 s of video).
