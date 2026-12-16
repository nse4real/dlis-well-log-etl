// dlis-etl: engineer feeds a binary 206.dlis well log into dlisio, cranks out Parquet, and lands 102,627 rows into Azure SQL.
// Guided by nilbuild/stick-scene (MIT license). Load after stick.js.
(function () {
  const SC = (window.SCENES = window.SCENES || {});
  const R = window.RIG;
  const {
    C, E, P, mix, legs, walkSeg, fig, inkFill, rr, ln, circle, text,
    seg, breathe, lp, sparks, tickBadge, bubble, words, held, arcPt, arrow, lerp
  } = R;

  const TAU = Math.PI * 2;
  const HOME = -76;
  const AT = -42;

  function dlisSheet(g, cx, cy, rot, kind) {
    const isPq = kind === 'parquet';
    const w = isPq ? 48 : 38;
    const h = isPq ? 44 : 40;
    g.save();
    g.translate(cx, cy);
    g.rotate(rot || 0);
    rr(g, -w / 2, -h / 2, w, h, 2.5);
    inkFill(g, isPq ? '#eef4ff' : C.paper, 1.3);
    if (isPq) {
      text(g, 'parquet', 0, -h / 2 + 12, 8.5, '#1d4ed8');
      ln(g, -w / 2 + 6, -h / 2 + 16, w / 2 - 6, -h / 2 + 16, 1, C.faint);
      text(g, '47 ch', 0, -h / 2 + 27, 8, '#3d3d3d');
      text(g, '0.1in>m', 0, -h / 2 + 37, 7.5, '#047857');
    } else {
      text(g, '.DLIS', 0, -h / 2 + 12, 8.5, C.amber);
      ln(g, -w / 2 + 6, -h / 2 + 16, w / 2 - 6, -h / 2 + 16, 1, C.faint);
      text(g, '206/5a', 0, -h / 2 + 27, 8, '#3d3d3d');
      text(g, '540KB', 0, -h / 2 + 37, 7.5, C.muted);
    }
    g.restore();
  }

  function dlisioMachine(g, shake, gear, light, crank) {
    // Legs down to ground y=0
    ln(g, -4, -24, -8, 0, 2.4);
    ln(g, 52, -24, 56, 0, 2.4);

    g.save();
    g.translate(shake, 0);
    rr(g, -12, -88, 72, 64, 6);
    inkFill(g, C.steel, 1.6);

    // Top feed hopper rim
    rr(g, 4, -92, 40, 5, 1.5);
    inkFill(g, '#3a3a3a', 1.1);

    // Display nameplate
    rr(g, -4, -79, 44, 14, 2.5);
    inkFill(g, C.paper, 1.2);
    text(g, 'dlisio', 18, -69, 9, '#192136');

    // Contract status indicator bulb
    circle(g, 50, -72, 3.6);
    inkFill(g, light ? C.butterHi : C.faint, 1.1);

    // Gear wheel inside chassis window
    g.save();
    g.translate(22, -45);
    g.rotate(gear);
    g.beginPath();
    for (let i = 0; i < 16; i++) {
      const a = (i / 16) * TAU;
      const r = i % 2 ? 8.5 : 11.5;
      g.lineTo(Math.cos(a) * r, Math.sin(a) * r);
    }
    g.closePath();
    inkFill(g, C.butterSoft, 1.2);
    circle(g, 0, 0, 2.8);
    inkFill(g, C.paper, 1);
    g.restore();

    // Vent louvers
    ln(g, 44, -38, 54, -38, 1.4, C.muted);
    ln(g, 44, -33, 50, -33, 1.4, C.muted);

    // Left hand crank axle
    ln(g, -12, -68, -19, -68, 2.6);
    circle(g, -19, -68, 3);
    inkFill(g, C.paper, 1.2);
    ln(g, -19, -68, crank[0], crank[1], 2.6);
    g.restore();
  }

  function sqlCabinet(g, loadK, doneK) {
    const x = 96, y = -98, w = 78, h = 98;
    // Pedestal legs
    ln(g, x + 10, -10, x + 6, 0, 2.2);
    ln(g, x + w - 10, -10, x + w - 6, 0, 2.2);

    // Main Azure SQL cabinet
    rr(g, x, y, w, h - 8, 5);
    inkFill(g, C.paper, 1.6);
    text(g, 'Azure SQL', x + w / 2, y + 15, 9, '#192136');
    ln(g, x + 8, y + 21, x + w - 8, y + 21, 1, C.faint);

    words(g, x + 10, y + 32, w - 20, 2, C.faint, 1.4);

    // Highlighted target ledger row
    rr(g, x + 8, y + 54, w - 16, 26, 3);
    inkFill(g, loadK > 0.2 ? C.green : C.sky, 1.1);
    text(g, loadK > 0.2 ? '102,627 rows' : 'log_readings', x + w / 2, y + 66, 8, loadK > 0.2 ? C.greenInk : C.muted);
    text(g, loadK > 0.2 ? 'SCD2 OK' : 'waiting', x + w / 2, y + 76, 7.5, loadK > 0.2 ? C.greenInk : C.muted);

    tickBadge(g, x + w - 4, y + 4, doneK, 9, C.green, C.greenInk);
  }

  SC['dlis-etl'] = {
    dur: 6.4,
    width: 340,
    label: 'An engineer feeds a binary DLIS well log into dlisio, cranks out normalized Parquet, and loads 102,627 rows into Azure SQL.',
    draw(g, S) {
      const T = S.on ? S.u * this.dur : -1;
      const READ = P({ hF: [28, -80], hB: [22, -76], head: [7, -113] });
      const FEED = (hy, xx) => P({ hF: lp([8, hy], xx, 0), hB: [-3, -52], head: [9, -115], chest: [3, -90] });
      const PICK = P({ hB: lp([-118, -68], HOME, 0), hF: [6, -54], chest: [-5, -89], head: [-7, -114] });

      let x = HOME;
      let pose;
      let sheetMode = null;
      let sheetIn = null;
      let pqPos = null;
      let pqRot = 0.04;
      let ca = -Math.PI / 2;
      let gear = S.t * 0.35;
      let shake = 0;
      let light = Math.sin(S.t * 2) > 0.6;
      let loadK = 0;
      let doneK = 0;
      let arrowK = 0;
      let pickK = -1;

      const knob = () => [-19 + Math.cos(ca) * 8, -68 + Math.sin(ca) * 8];

      if (T < 0) {
        pose = breathe(READ, S.t);
        pose.head = [7, -113 + Math.sin(S.t * 1.4) * 1.4];
        sheetMode = 'hand';
      } else {
        const fade = 1 - seg(T, 5.7, 6.4);
        if (T < 0.65) {
          const w = walkSeg(T, 0, 0.65, HOME, AT);
          x = w.x;
          pose = legs(READ, w.ph, w.amp, { stride: w.stride });
          sheetMode = 'hand';
        } else if (T < 1.2) {
          x = AT;
          const up = E.soft(seg(T, 0.65, 0.9));
          const dn = E.in(seg(T, 0.9, 1.15));
          pose = mix(READ, FEED(lerp(-104, -88, dn), x), up);
          sheetMode = 'hand';
          if (dn > 0) {
            sheetMode = null;
            sheetIn = [24, lerp(-104, -46, dn)];
          }
        } else if (T < 1.45) {
          x = AT;
          sheetIn = [24, lerp(-46, -42, E.in(seg(T, 1.2, 1.45)))];
          pose = mix(
            FEED(-88, x),
            P({ hF: lp(knob(), x, 0), hB: [-3, -52], head: [8, -114] }),
            E.soft(seg(T, 1.2, 1.45))
          );
        } else if (T < 2.8) {
          x = AT;
          const k = E.io(seg(T, 1.45, 2.75));
          ca = -Math.PI / 2 + k * TAU * 2.5;
          gear = S.t * 0.35 + k * 14;
          shake = Math.sin(T * 50) * 0.75 * Math.sin(Math.PI * k);
          light = Math.sin(T * 18) > 0;
          pose = P({
            hF: lp(knob(), x, 0),
            hB: [-3, -52],
            head: [8, -114],
            chest: [3 + Math.cos(ca) * 1.4, -90],
          });
        } else if (T < 3.55) {
          x = AT;
          ca = Math.PI / 2;
          gear = S.t * 0.35 + 14;
          light = true;
          const pop = E.back(seg(T, 2.8, 3.15));
          pqPos = [24, lerp(-68, -124, pop)];
          arrowK = seg(T, 3.05, 3.45);
          const k = E.soft(seg(T, 2.8, 3.2));
          pose = mix(
            P({ hF: lp(knob(), x, 0), hB: [-3, -52], head: [8, -114] }),
            P({ hF: [12, -122], hB: [-3, -52], head: [10, -118] }),
            k
          );
          pose = mix(pose, P({ hF: [10, -60], hB: [-3, -52], head: [6, -116] }), E.soft(seg(T, 3.25, 3.55)));
        } else if (T < 4.25) {
          x = AT;
          ca = Math.PI / 2;
          gear = S.t * 0.35 + 14;
          light = true;
          const fly = E.io(seg(T, 3.55, 4.05));
          pqPos = fly < 1 ? arcPt([24, -124], [134, -76], 36, fly) : null;
          pqRot = lerp(0.04, 0.25, fly);
          arrowK = 1 - seg(T, 4.0, 4.25);
          loadK = seg(T, 3.95, 4.18);
          doneK = seg(T, 4.02, 4.25);
          const cheer = E.back(seg(T, 3.95, 4.2));
          pose = mix(
            P({ hF: [10, -60], hB: [-3, -52], head: [6, -116] }),
            P({ hF: [14, -130], hB: [-10, -126], head: [4, -118] }),
            cheer
          );
        } else if (T < 4.95) {
          ca = Math.PI / 2;
          gear = S.t * 0.35 + 14;
          loadK = fade;
          doneK = fade;
          const w = walkSeg(T, 4.25, 4.95, AT, HOME);
          x = w.x;
          pose = legs(P({ hF: [10, -60], hB: [-3, -52], head: [5, -116] }), -w.ph, w.amp, { stride: w.stride });
        } else {
          ca = Math.PI / 2;
          gear = S.t * 0.35 + 14;
          loadK = fade;
          doneK = fade;
          const a = E.soft(seg(T, 4.95, 5.4));
          const b = E.soft(seg(T, 5.7, 6.35));
          pose = mix(mix(P({ hF: [10, -60], hB: [-3, -52], head: [5, -116] }), PICK, a), breathe(READ, S.t), b);
          pickK = T > 5.4 ? b : -1;
        }
      }

      // Left bench with queued DLIS files (label cleanly above stack)
      rr(g, -144, -60, 40, 4, 1.5);
      inkFill(g, C.wood, 1.3);
      ln(g, -124, -56, -124, 0, 2.6);
      ln(g, -134, 0, -114, 0, 2.6);
      for (let i = 0; i < 3; i++) {
        rr(g, -140 + i * 2, -74 + i * 1.5, 28, 14, 1.5);
        inkFill(g, C.paper, 1);
      }
      text(g, 'raw/', -124, -84, 8.5, C.muted);

      if (arrowK > 0) {
        arrow(g, [[48, -122], [84, -124], [116, -104]], { lw: 1.7, col: '#1d4ed8', head: 6.5, k: arrowK });
      }

      // Clip zone above dlisio hopper for entering/exiting sheets (drawn over guide arrow)
      g.save();
      g.beginPath();
      g.rect(-60, -185, 260, 120);
      g.clip();
      if (sheetIn) {
        dlisSheet(g, sheetIn[0], sheetIn[1], 0, 'dlis');
      }
      if (pqPos) {
        dlisSheet(g, pqPos[0], pqPos[1], pqRot, 'parquet');
      }
      g.restore();

      dlisioMachine(g, shake, gear, light, knob());
      sqlCabinet(g, loadK, doneK);

      if (T >= 2.8 && T < 3.7) {
        sparks(g, 24, -148, seg(T, 2.9, 3.6), 16, 5, C.amber);
      }

      fig(g, pose, x, 0, {
        wave: S.wave,
        wt: S.wt,
        held: (gg, J) => held(gg, J, (hf, hb) => {
          if (sheetMode === 'hand') {
            const up = T >= 0.65 && T < 1.2 ? E.soft(seg(T, 0.65, 0.9)) : 0;
            dlisSheet(gg, hf[0] + lerp(4, 18, up), hf[1] + lerp(2, -16, up), lerp(-0.08, 0, up), 'dlis');
          } else if (pickK >= 0) {
            const p = [lerp(hb[0] + 2, hf[0] + 4, pickK), lerp(hb[1] - 6, hf[1] + 2, pickK)];
            dlisSheet(gg, p[0], p[1], lerp(-0.4, -0.08, pickK), 'dlis');
          }
        }),
      });

      // Crank knob drawn over figure's near hand for solid grip
      circle(g, knob()[0] + shake, knob()[1], 2.8);
      inkFill(g, C.wood, 1.2);

      if (T >= 3.85 && T < 4.75) {
        bubble(g, x - 18, -134, 'loaded!', seg(T, 3.85, 4.05) * (1 - seg(T, 4.5, 4.75)), { tail: 14 });
      }
    },
  };
})();
