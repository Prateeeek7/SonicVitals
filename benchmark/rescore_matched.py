"""Fair re-scoring of a benchmark run from its per_window.csv (written by run_benchmark.py).

The quality-gated SonicVitals output covers only the windows its gate accepts, so its errors are not
directly comparable with baselines scored on every window. This script reports:
  1. every method on the SAME windows (the windows the gate accepted), next to the all-window scores;
  2. an error-versus-coverage curve: SonicVitals raw thresholded by its own SNR at many coverages;
  3. 95 % bootstrap confidence intervals (resampling subjects, so windows of one subject stay together);
  4. per-subject MAE and a Bland-Altman analysis of the gated estimate.
Usage: python3 benchmark/rescore_matched.py <per_window.csv> --out <folder>
"""
import argparse
import os

import numpy as np
import pandas as pd

GATED, RAW = 'SonicVitals (gated)', 'SonicVitals (raw)'
SHOW = ['GREEN', 'CHROM', 'POS', 'TS-CAN [PURE->UBFC-rPPG]', 'PhysNet [PURE->UBFC-rPPG]',
        'EfficientPhys [PURE->UBFC-rPPG]', RAW, GATED]


def metrics(g):
    e = (g.hr_pred - g.hr_gt).values
    if len(e) == 0:
        return dict(n=0, mae=np.nan, rmse=np.nan, r=np.nan, within5=np.nan)
    r = np.corrcoef(g.hr_pred, g.hr_gt)[0, 1] if len(e) > 2 else np.nan
    return dict(n=len(e), mae=np.mean(np.abs(e)), rmse=np.sqrt(np.mean(e ** 2)), r=r, within5=100 * np.mean(np.abs(e) <= 5))


def boot_ci(g, stat, n_boot=2000, seed=0):
    """Subject-level bootstrap of a metric."""
    rng = np.random.default_rng(seed)
    subs = g.subject.unique()
    by = {s: g[g.subject == s] for s in subs}
    vals = []
    for _ in range(n_boot):
        pick = rng.choice(subs, len(subs), replace=True)
        vals.append(metrics(pd.concat([by[s] for s in pick]))[stat])
    return np.nanpercentile(vals, [2.5, 97.5])


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('per_window')
    ap.add_argument('--out', default='rescored')
    a = ap.parse_args()
    os.makedirs(a.out, exist_ok=True)
    df = pd.read_csv(a.per_window)
    df = df[df.level == 'window'] if 'level' in df else df
    key = ['rec', 'start', 'end']
    gated = df[(df.method == GATED) & df.hr_pred.notna()]
    kept = set(map(tuple, gated[key].values))
    total = df[df.method == RAW][key].drop_duplicates().shape[0]

    rows = []
    for m in [x for x in SHOW if x in set(df.method)]:
        g = df[(df.method == m) & df.hr_pred.notna()]
        gm = g[[tuple(k) in kept for k in g[key].values]]
        allw, same = metrics(g), metrics(gm)
        lo, hi = boot_ci(gm, 'mae')
        rows.append(dict(method=m, coverage_pct=round(100 * len(g) / max(total, 1), 1),
                         mae_all=round(allw['mae'], 2), rmse_all=round(allw['rmse'], 2),
                         mae_gated_windows=round(same['mae'], 2), mae_ci95=f'{lo:.2f}-{hi:.2f}',
                         rmse_gated_windows=round(same['rmse'], 2), r_gated_windows=round(same['r'], 3),
                         within5_gated_windows=round(same['within5'], 1), n_gated_windows=same['n']))
    tab = pd.DataFrame(rows)
    tab.to_csv(os.path.join(a.out, 'matched_windows.csv'), index=False)
    print(tab.to_string(index=False))

    # error versus coverage: keep the windows with the highest SNR
    raw = df[(df.method == RAW) & df.hr_pred.notna()].copy()
    raw['err'] = (raw.hr_pred - raw.hr_gt).abs()
    raw = raw.sort_values('snr', ascending=False)
    curve = []
    for cov in np.arange(10, 101, 5):
        k = max(1, int(round(len(raw) * cov / 100)))
        sel = raw.iloc[:k]
        curve.append(dict(coverage_pct=cov, mae=sel.err.mean(), rmse=np.sqrt((sel.err ** 2).mean()), snr_threshold=sel.snr.min()))
    curve = pd.DataFrame(curve)
    curve.to_csv(os.path.join(a.out, 'error_vs_coverage.csv'), index=False)

    # per subject and Bland-Altman of the gated estimate
    per_sub = gated.assign(err=(gated.hr_pred - gated.hr_gt).abs()).groupby('subject').agg(
        windows=('err', 'size'), mae=('err', 'mean')).round(2)
    per_sub.to_csv(os.path.join(a.out, 'per_subject_gated.csv'))
    d = gated.hr_pred - gated.hr_gt
    mean = (gated.hr_pred + gated.hr_gt) / 2
    bias, sd = d.mean(), d.std(ddof=1)
    ba = dict(bias=round(bias, 2), loa_low=round(bias - 1.96 * sd, 2), loa_high=round(bias + 1.96 * sd, 2), n=len(d))
    pd.Series(ba).to_csv(os.path.join(a.out, 'bland_altman_gated.csv'))
    print('Bland-Altman (gated):', ba)

    import matplotlib
    matplotlib.use('Agg')
    import matplotlib.pyplot as plt
    fig, ax = plt.subplots(1, 2, figsize=(7.2, 2.7))
    ax[0].plot(curve.coverage_pct, curve.mae, 'o-', color='#0F6A4A', ms=3, label='SonicVitals, SNR-ranked')
    for m, c in (('CHROM', '#B85430'), ('POS', '#D98C00'), ('TS-CAN [PURE->UBFC-rPPG]', '#2E86C1')):
        if m in set(tab.method):
            row = tab[tab.method == m].iloc[0]
            ax[0].plot(100, row.mae_all, 's', color=c, label=f'{m.split(" ")[0]} (all windows)')
    ax[0].set_xlabel('coverage (%)')
    ax[0].set_ylabel('MAE (BPM)')
    ax[0].legend(frameon=False, fontsize=7)
    ax[0].set_title('(a) error versus coverage', fontsize=9, loc='left')
    ax[1].scatter(mean, d, s=8, color='#0F6A4A')
    for y, ls in ((bias, '-'), (bias - 1.96 * sd, '--'), (bias + 1.96 * sd, '--')):
        ax[1].axhline(y, color='k', ls=ls, lw=0.8)
    ax[1].set_xlabel('mean of estimate and reference (BPM)')
    ax[1].set_ylabel('estimate - reference (BPM)')
    ax[1].set_title('(b) Bland-Altman, gated', fontsize=9, loc='left')
    for x in ax:
        x.spines[['top', 'right']].set_visible(False)
    fig.tight_layout()
    fig.savefig(os.path.join(a.out, 'coverage_bland_altman.png'), dpi=300)


if __name__ == '__main__':
    main()
