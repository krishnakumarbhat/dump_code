#!/usr/bin/env python3
"""Retired fleet-replay figure, replaced by an explicit quarantine placeholder.

The previous version of this script drew a chart labelled
"Real Vehicle Log Verification - 155 Fleet Scans" from unseeded
``numpy.random`` calls. It was a synthetic illustration, never a measurement of
fleet data, and it must not be presented as verification. See
APTIV_RADAR_VERIFICATION.md section 3.

Only the placeholder below is generated now. Set ``APRISM_FLEET_FIG_OUT`` to
override the output path (used by the Linux verification run).
"""
import os

import matplotlib.pyplot as plt

plt.rcParams['text.color'] = '#FFFFFF'
plt.rcParams['axes.labelcolor'] = '#FFFFFF'
plt.rcParams['xtick.color'] = '#9FB4C2'
plt.rcParams['ytick.color'] = '#9FB4C2'
plt.rcParams['figure.facecolor'] = '#0B131B'
plt.rcParams['axes.facecolor'] = '#12202C'
plt.rcParams['axes.edgecolor'] = '#1F3547'
plt.rcParams['grid.color'] = '#1F3547'

OUT = os.environ.get(
    'APRISM_FLEET_FIG_OUT',
    r'C:\Users\ouymc2\Desktop\aprism_figs\plot_fleet_replay.png',
)

fig = plt.figure(figsize=(9, 3.8), dpi=300)
ax = fig.add_axes([0, 0, 1, 1])
ax.set_xlim(0, 1)
ax.set_ylim(0, 1)
ax.set_facecolor('#0B131B')
ax.axis('off')

ax.text(0.5, 0.68, 'UNVERIFIED', color='#FFB74D', fontsize=30,
        fontweight='bold', ha='center', va='center')
ax.text(0.5, 0.52, 'synthetic illustration, not fleet data', color='#FFFFFF',
        fontsize=16, fontweight='bold', ha='center', va='center')
ax.text(0.5, 0.33,
        'The retired "Real Vehicle Log Verification - 155 Fleet Scans" chart\n'
        'was drawn with unseeded numpy.random. No measured fleet series exists.',
        color='#9FB4C2', fontsize=10, ha='center', va='center', linespacing=1.6)
ax.text(0.5, 0.12, 'See APTIV_RADAR_VERIFICATION.md section 3',
        color='#41B6FF', fontsize=9, style='italic', ha='center', va='center')

fig.savefig(OUT, dpi=300, bbox_inches='tight', facecolor='#0B131B',
            edgecolor='none')
plt.close()
print(f'UNVERIFIED fleet-figure placeholder saved to: {OUT}')
