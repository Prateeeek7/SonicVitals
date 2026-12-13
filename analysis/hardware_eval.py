"""Hardware evaluation of the ESP32-S3 edge node from recorded sessions (data/sessions).

1. Synchronised acquisition: timestamp regularity, lost records and node-clock drift of the camera
   (FRAME), skin-colour (RGB) and audio (AUDIO) streams.
2. Raw-pixel skin sums versus JPEG: pulse SNR of the same face at the same time from the node's
   raw-pixel sums (10 Hz, and decimated to the 5 fps video times) and from the decoded JPEG video.
3. Skin-metered exposure: exposure, clipped and dark skin pixels over a session with the controller on.

Uses the engine's own estimator (backend/vitals_dsp.estimate_optical). No reference device was used in
these sessions, so SNR is the estimator's quality measure at its own spectral peak, not an accuracy.
Run: python3 analysis/hardware_eval.py  ->  analysis/hardware_results.json and analysis/figs/*.png
"""
import json
import os
import sys

import numpy as np
import pandas as pd

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(REPO, 'backend'))
import vitals_dsp as dsp  # noqa: E402

SESS = os.path.join(REPO, 'data', 'sessions')
OUT = os.path.join(REPO, 'analysis')
TIMING = ['20261014_144436_AUTHOR01', '20261014_145105_AUTHOR01', '20261014_145611_AUTHOR01',
          '20261014_151513_AUTHOR01', '20261014_152023_AUTHOR01']
ABLATION = ['20261008_233713_AUTHOR01', '20261014_145105_AUTHOR01', '20261014_145611_AUTHOR01',
            '20261014_151513_AUTHOR01']
EXPOSURE = '20261014_151513_AUTHOR01'
WIN_S, STEP_S = 30.0, 5.0


def load(sid, name):
    p = os.path.join(SESS, sid, name)
    return pd.read_csv(p) if os.path.isfile(p) and os.path.getsize(p) > 0 else pd.DataFrame()


def gaps(seq):
    d = np.diff(np.asarray(seq, dtype=np.int64))
    return int(np.sum(d[d > 1] - 1)), int(np.sum(d < 1))


def timing(sid):
    out = dict(session=sid)
    a = load(sid, 'audio_blocks.csv')
    if len(a) > 2:
        dt = np.diff(a.device_t_us.values) / 1e3
        lost, _ = gaps(a.seq)
        # host arrival time against node time: slope gives the clock drift, residual the link jitter
        t_dev = a.device_t_us.values / 1e6
        p = np.polyfit(t_dev - t_dev[0], a.host_time.values - a.host_time.values[0], 1)
        res = (a.host_time.values - a.host_time.values[0]) - np.polyval(p, t_dev - t_dev[0])
        out['audio'] = dict(blocks=len(a), duration_s=round(float(t_dev[-1] - t_dev[0]), 1),
                            period_ms_median=round(float(np.median(dt)), 3), period_ms_sd=round(float(np.std(dt)), 3),
                            lost_blocks=lost, lost_pct=round(100 * lost / (len(a) + lost), 3),
                            drift_ppm=round(float((p[0] - 1) * 1e6), 1),
                            arrival_jitter_ms_median=round(float(np.median(np.abs(res - np.median(res))) * 1e3), 1),
                            arrival_jitter_ms_p95=round(float(np.percentile(np.abs(res - np.median(res)), 95) * 1e3), 1))
    r = load(sid, 'node_rgb.csv')
    if len(r) > 2:
        dt = np.diff(r.device_t.values) * 1e3
        lost, _ = gaps(r.seq)
        out['rgb'] = dict(samples=len(r), interval_ms_median=round(float(np.median(dt)), 2),
                          interval_ms_sd=round(float(np.std(dt)), 2), rate_hz=round(float(1e3 / np.median(dt)), 2))
    f = load(sid, 'frames.csv')
    if len(f) > 2:
        dt = np.diff(f.device_t.values) * 1e3
        out['video'] = dict(frames=len(f), interval_ms_median=round(float(np.median(dt)), 1),
                            interval_ms_sd=round(float(np.std(dt)), 1), fps=round(float(1e3 / np.median(dt)), 2))
    return out


def snr_windows(t, rgb):
    """Estimator SNR (dB) and HR on sliding windows."""
    res = []
    for s in np.arange(t[0], t[-1] - WIN_S + 1e-6, STEP_S):
        m = (t >= s) & (t < s + WIN_S)
        if m.sum() < 20:
            res.append((np.nan, np.nan))
            continue
        e = dsp.estimate_optical(t[m], rgb[m])
        res.append((e['snr'] if e['snr'] is not None else np.nan, e['hr'] if e['hr'] is not None else np.nan))
    return np.array(res)


def ablation(sid):
    f = load(sid, 'frames.csv')
    r = load(sid, 'node_rgb.csv')
    f = f[(f.gated == 1) & f.R.notna()]
    r = r[r.used == 1]
    t0 = max(f.device_t.iloc[0], r.device_t.iloc[0])
    t1 = min(f.device_t.iloc[-1], r.device_t.iloc[-1])
    f = f[(f.device_t >= t0) & (f.device_t <= t1)]
    r = r[(r.device_t >= t0) & (r.device_t <= t1)]
    tj, cj = f.device_t.values, f[['R', 'G', 'B']].values.astype(float)
    tr, cr = r.device_t.values, r[['R', 'G', 'B']].values.astype(float)
    # raw sums at the video frame times (same 5 fps sampling as the JPEG stream)
    idx = np.clip(np.searchsorted(tr, tj), 0, len(tr) - 1)
    cr5 = cr[idx]
    jpeg, raw5, raw10 = snr_windows(tj, cj), snr_windows(tj, cr5), snr_windows(tr, cr)
    n = min(len(jpeg), len(raw5), len(raw10))
    jpeg, raw5, raw10 = jpeg[:n], raw5[:n], raw10[:n]
    ok = ~np.isnan(jpeg[:, 0]) & ~np.isnan(raw10[:, 0]) & ~np.isnan(raw5[:, 0])
    return dict(session=sid, duration_s=round(float(t1 - t0), 1), windows=int(ok.sum()),
                snr_jpeg_5fps=round(float(np.median(jpeg[ok, 0])), 2),
                snr_raw_5fps=round(float(np.median(raw5[ok, 0])), 2),
                snr_raw_10hz=round(float(np.median(raw10[ok, 0])), 2),
                gain_raw5_vs_jpeg=round(float(np.median(raw5[ok, 0] - jpeg[ok, 0])), 2),
                gain_raw10_vs_jpeg=round(float(np.median(raw10[ok, 0] - jpeg[ok, 0])), 2),
                windows_raw10_better=int(np.sum(raw10[ok, 0] > jpeg[ok, 0])),
                gate_pass_jpeg=int(np.sum(jpeg[ok, 0] >= -2)), gate_pass_raw10=int(np.sum(raw10[ok, 0] >= -2)))


def exposure(sid):
    r = load(sid, 'node_rgb.csv')
    r = r[r.used == 1].copy()
    r['t'] = r.device_t - r.device_t.iloc[0]
    r['clip_pct'] = 100 * r.n_clipped / (r.n_pixels + r.n_clipped + r.n_dark)
    r['dark_pct'] = 100 * r.n_dark / (r.n_pixels + r.n_clipped + r.n_dark)
    r['level'] = r[['R', 'G', 'B']].max(axis=1)
    changes = r[r.exposure.diff().fillna(0) != 0]
    first, last = r[r.t < 3], r[r.t > r.t.iloc[-1] - 30]
    out = dict(session=sid, duration_s=round(float(r.t.iloc[-1]), 1), exposure_changes=int(len(changes)),
               exposure_start=int(r.exposure.iloc[0]), exposure_end=int(r.exposure.iloc[-1]),
               clip_pct_first3s=round(float(first.clip_pct.mean()), 2), clip_pct_last30s=round(float(last.clip_pct.mean()), 2),
               dark_pct_first3s=round(float(first.dark_pct.mean()), 2), dark_pct_last30s=round(float(last.dark_pct.mean()), 2),
               level_first3s=round(float(first.level.mean()), 1), level_last30s=round(float(last.level.mean()), 1),
               settle_s=round(float(changes.t.iloc[-1]), 1) if len(changes) else 0.0)
    return out, r


def figures(exp_df, abl):
    import matplotlib
    matplotlib.use('Agg')
    import matplotlib.pyplot as plt
    os.makedirs(os.path.join(OUT, 'figs'), exist_ok=True)
    fig, ax = plt.subplots(1, 2, figsize=(7.2, 3.0))
    ax0 = ax[0]
    ax0.plot(exp_df.t, exp_df.clip_pct, color='#B85430', lw=1.4, label='clipped skin pixels (%)')
    ax0.plot(exp_df.t, exp_df.level / 2.55, color='#0F6A4A', lw=1.4, label='skin level (% of 255)')
    ax0.axhline(165 / 2.55, color='#0F6A4A', ls='--', lw=0.8)
    ax0.text(exp_df.t.iloc[-1], 165 / 2.55 + 1.5, 'target 165/255', ha='right', fontsize=7.5, color='#0F6A4A')
    ax0.set_xlabel('time (s)')
    ax0.set_ylabel('%')
    ax0.legend(frameon=False, fontsize=7.5)
    ax0.set_title('(a) skin-metered exposure', fontsize=9, loc='left')
    ax1 = ax[1]
    x = np.arange(len(abl))
    w = 0.27
    for k, (key, lab, col) in enumerate((('snr_jpeg_5fps', 'JPEG, 5 fps', '#B9E8D2'), ('snr_raw_5fps', 'raw sums, 5 fps', '#3DB487'),
                                         ('snr_raw_10hz', 'raw sums, 10 Hz', '#0F6A4A'))):
        ax1.bar(x + (k - 1) * w, [a[key] for a in abl], w, color=col, label=lab)
    ax1.axhline(-2, color='k', ls='--', lw=0.8)
    ax1.set_xticks(x, [f'S{i + 1}' for i in range(len(abl))])
    ax1.text(len(abl) - 0.45, -1.85, 'gate', fontsize=7.5, ha='right')
    ax1.set_ylabel('median pulse SNR (dB)')
    ax1.legend(frameon=False, fontsize=7.5, ncol=3, loc='upper center', bbox_to_anchor=(0.5, -0.16), handlelength=1.2, columnspacing=0.8)
    ax1.set_title('(b) raw-pixel sums vs JPEG', fontsize=9, loc='left')
    for a in ax:
        a.spines[['top', 'right']].set_visible(False)
    fig.tight_layout()
    fig.savefig(os.path.join(OUT, 'figs', 'hardware_eval.png'), dpi=300)


def main():
    res = dict(timing=[timing(s) for s in TIMING], ablation=[ablation(s) for s in ABLATION])
    res['exposure'], exp_df = exposure(EXPOSURE)
    json.dump(res, open(os.path.join(OUT, 'hardware_results.json'), 'w'), indent=1)
    figures(exp_df, res['ablation'])
    print(json.dumps(res, indent=1))


if __name__ == '__main__':
    main()
