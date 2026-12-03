"""Visual spot-check sheet: for each accepted match, the video pane with the matched box (green) and the
radar-predicted bearing column (red), next to the Eagle BEV at the synced scan."""
import json, sys
from pathlib import Path
import cv2, numpy as np
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from fusion import gaussian_matcher as gm, pane_classifier as pc, stages
from fusion.common import OUT, discover, read_frames

def inv_bearing(theta, pane, psi, k):
    us = np.linspace(-1.2, 1.2, 481)
    b = gm.pixel_to_bearing(us, pane, psi, k)
    j = int(np.argmin(np.abs(gm.wrap(b - theta))))
    return us[j], float(abs(gm.wrap(b[j] - theta)))

def main(ids, out_path):
    caps = {c.id: c for c in discover()}
    tiles = []
    for cid in ids:
        r = json.loads((OUT / f'{cid}.json').read_text())
        c = caps[cid]
        frames = read_frames(c.combined, size=(960, 540))
        panes = [pc.Pane(**p) for p in r['panes']]
        clips = {cl.sensor: cl for cl in stages.radar_clips(c)}
        eagle = {s: read_frames(c.eagle[s], size=(540, 540)) for s in clips}
        fps = r['video']['fps']
        for s, rec in r['sensors'].items():
            if rec['score_status'] != 'scored':
                continue
            objs = {o['id']: o for o in gm.radar_objects(clips[s], r['sync']['alpha'])}
            for m in rec.get('matches', [])[:2]:
                o = objs.get(m['radar'])
                vf = [fr for fr in r['viewer']['frames'] if any(b['id'] == m['video'] for b in fr['boxes'])]
                if o is None or not vf:
                    continue
                fr = vf[len(vf) // 2]
                bx = next(b for b in fr['boxes'] if b['id'] == m['video'])
                p = panes[bx['pane']]
                cal = rec['calibration'][str(p.index)]
                scan = (fr['t'] - rec['beta_used']) / r['sync']['alpha']
                th = float(np.interp(scan, o['scan'], np.degrees(np.unwrap(np.radians(o['bearing'])))))
                u, err = inv_bearing(th, p, cal['psi_deg'], cal['k'])
                img = frames[min(int(round(fr['t'] * fps)), len(frames) - 1)].copy()
                x0, y0, w, h = p.box
                x1, y1, x2, y2 = [int(v) for v in bx['box']]
                cv2.rectangle(img, (x0 + x1, y0 + y1), (x0 + x2, y0 + y2), (0, 255, 0), 2)
                ux = int(x0 + w / 2 + u * w / 2)
                cv2.line(img, (ux, y0), (ux, y0 + h), (255, 0, 0), 2)
                cv2.putText(img, f'{cid[-11:]} {s} {m["radar"]}<->{m["video"]} t={fr["t"]:.2f}s c={m["confidence"]:.2f}', (8, 22), 0, 0.6, (255, 255, 0), 2)
                e = eagle[s][int(np.clip(round(scan), 0, len(eagle[s]) - 1))]
                tiles.append(np.hstack([img, np.pad(e, ((0, 0), (0, 0), (0, 0)))]))
    if tiles:
        cv2.imwrite(str(out_path), cv2.cvtColor(np.vstack(tiles), cv2.COLOR_RGB2BGR))
    print(len(tiles), 'tiles')

if __name__ == '__main__':
    main(sys.argv[2:], Path(sys.argv[1]))
