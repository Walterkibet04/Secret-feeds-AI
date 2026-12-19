/* Secret Feeds: branded image cards for posts.
 *
 * Three kinds, all drawn in the browser (no server work):
 *   Headline  the post's first line on a card with your logo
 *   Number    the story's key figure in large type with one line under it
 *   Map       a locator map with the country highlighted, next to the headline
 *
 * Why: a photo people tap and a post they stop to read both count in X's ranking
 * (photo_expand and dwell time in home-mixer/params/param.rs), the actions with the biggest
 * weights are the ones where a reader passes a post on (copy link, send in a message, quote),
 * and your own image can't be dropped as a copy of the source account's media
 * (vm-ranker/scoring/content_dedup.rs removes the lower-scored of two posts with the same file).
 *
 * The map outlines are Natural Earth's (public domain), packed into /static/worldmap.json.
 * Its "borders" line says how disputed areas are drawn.
 */
(function () {
  const SIZES = { wide: [1200, 675], tall: [1080, 1350] };
  const BRAND = { orange: '#FF4500', orangeText: '#D93A00', ink: '#1A1A1A', body: '#4F423B',
                  muted: '#75655D', line: '#FF9A73', bgIn: '#FFF9F5', bgOut: '#FFE7D6',
                  sea: '#DCE8EE', land: '#F8F2EC', border: '#D6C8BD', hiEdge: '#C73600', mapLabel: '#8B7C73' };
  const FONT = 'Inter, "Helvetica Neue", Arial, sans-serif';
  // Emojis (flags included) don't draw reliably on every computer, so they're left off the card.
  const EMOJI = /[\p{Extended_Pictographic}\u{1F1E6}-\u{1F1FF}\u{FE0F}\u{200D}\u{20E3}]/gu;
  const TYPE_NAMES = { headline: 'Headline card', number: 'Number card', map: 'Map card' };

  const state = { text: '', outputId: '', size: 'wide', type: 'headline', blob: null,
                  figure: '', line: '', lineEdited: false, iso: '', drawId: 0 };
  const logo = new Image();
  logo.src = '/logo.png';
  const $ = id => document.getElementById(id);

  // ── text helpers ─────────────────────────────────────────────────────────
  function flagCodes(text) {
    const ri = Array.from(text).map(c => c.codePointAt(0)).filter(c => c >= 0x1F1E6 && c <= 0x1F1FF);
    const codes = [];
    for (let i = 0; i + 1 < ri.length; i += 2) {
      codes.push(String.fromCharCode(65 + ri[i] - 0x1F1E6, 65 + ri[i + 1] - 0x1F1E6));
    }
    return Array.from(new Set(codes));
  }

  function countries(text) {
    let names = null;
    try { names = new Intl.DisplayNames(['en'], { type: 'region' }); } catch (e) { /* old browser */ }
    return flagCodes(text).map(c => { try { return names ? names.of(c) : c; } catch (e) { return c; } });
  }

  function split(text) {
    const paras = text.split(/\n\s*\n/)
      .map(p => p.replace(EMOJI, '').replace(/\s+/g, ' ').trim())
      .filter(Boolean);
    return { head: paras[0] || '', body: paras.slice(1).join(' ') };
  }

  function wrap(ctx, text, maxW) {
    const words = text.split(' ');
    const lines = [];
    let line = '';
    for (const w of words) {
      const test = line ? line + ' ' + w : w;
      if (ctx.measureText(test).width > maxW && line) { lines.push(line); line = w; }
      else line = test;
    }
    if (line) lines.push(line);
    return lines;
  }

  // Largest font size (between max and min) at which the text fits the box.
  function fit(ctx, text, weight, maxW, maxH, maxSize, minSize, lh) {
    for (let size = maxSize; size >= minSize; size -= 2) {
      ctx.font = `${weight} ${size}px ${FONT}`;
      const lines = wrap(ctx, text, maxW);
      if (lines.length * size * lh <= maxH) return { size, lines };
    }
    ctx.font = `${weight} ${minSize}px ${FONT}`;
    let lines = wrap(ctx, text, maxW);
    const maxLines = Math.max(1, Math.floor(maxH / (minSize * lh)));
    if (lines.length > maxLines) {
      lines = lines.slice(0, maxLines);
      lines[maxLines - 1] = lines[maxLines - 1].replace(/\s*\S*$/, '') + '…';
    }
    return { size: minSize, lines };
  }

  const today = () => new Date().toLocaleDateString('en-GB', { day: 'numeric', month: 'short', year: 'numeric' }).toUpperCase();

  // ── the figures in a post (for the number card) ──────────────────────────
  const MONTHS = 'jan|feb|mar|apr|may|jun|jul|aug|sep|sept|oct|nov|dec|january|february|march|april|june|july|august|september|october|november|december';
  const DATE_AFTER = new RegExp('^\\s?(?:' + MONTHS + ')\\b', 'i');
  const DATE_BEFORE = new RegExp('\\b(?:' + MONTHS + ')\\.?\\s$', 'i');
  function unitText(u) {
    u = (u || '').trim().toLowerCase();
    if (!u) return '';
    if (u === '%' || u === 'percent' || u === 'per cent') return '%';
    if (u === 'bn' || u === 'mn' || u === 'm' || u === 'k') return u;
    return ' ' + u;
  }
  // Numbers worth putting on a card, best first: money, percentages and large counts ahead of
  // small ones. Years, dates, times, ordinals and model names (F-16, G7) are left out.
  function figures(text) {
    const t = text.replace(EMOJI, ' ').replace(/\s+/g, ' ');
    const re = /((?:US|A|C|HK|NZ|S)?[$€£¥₹]\s?|(?:KSh|Ksh|USD|EUR|GBP|Rs\.?)\s?)?(\d{1,3}(?:,\d{3})+|\d+)(\.\d+)?(\s?(?:%|percent\b|per cent\b|(?:million|billion|trillion|thousand)\b|bn\b|mn\b|[mk]\b))?/g;
    const found = [];
    let m;
    while ((m = re.exec(t))) {
      const [, cur, whole, dec, unit] = m;
      const before = t.slice(Math.max(0, m.index - 12), m.index);
      const after = t.slice(re.lastIndex, re.lastIndex + 12);
      const n = parseFloat(whole.replace(/,/g, '') + (dec || ''));
      if (/[A-Za-z]-?$/.test(before)) continue;                       // F-16, G7, Covid-19
      if (!cur && !unit) {
        if (/^(19|20)\d\d$/.test(whole) && !dec) continue;            // a year
        if (/^[:.]\d/.test(after) || /\d[:.,]$/.test(before)) continue; // a time, or the tail of a longer number
        if (DATE_AFTER.test(after) || DATE_BEFORE.test(before)) continue;
        if (/^(?:st|nd|rd|th)\b/i.test(after)) continue;              // an ordinal
        if (n < 2) continue;
      }
      const label = ((cur || '').replace(/\s/g, '') + whole + (dec || '') + unitText(unit)).trim();
      const score = (cur ? 3 : 0) + (unit ? 2 : 0) + (n >= 1000 ? 1 : 0) + (n >= 10 ? 0.5 : 0);
      if (!found.some(f => f.label === label)) found.push({ label, score, at: m.index });
    }
    return found.sort((a, b) => b.score - a.score || a.at - b.at).slice(0, 5).map(f => f.label);
  }

  // ── shared pieces of every card ──────────────────────────────────────────
  function background(ctx, W, H) {
    // The logo's cream, a little lighter in the middle.
    const g = ctx.createRadialGradient(W * 0.45, H * 0.35, 0, W * 0.45, H * 0.35, Math.max(W, H) * 0.85);
    g.addColorStop(0, BRAND.bgIn); g.addColorStop(1, BRAND.bgOut);
    ctx.fillStyle = g; ctx.fillRect(0, 0, W, H);
  }
  const topBar = (ctx, W, H) => { ctx.fillStyle = BRAND.orange; ctx.fillRect(0, 0, W, Math.round(H * 0.012) + 4); };

  // Top row: where the story is (from the post's flags) on the left, today's date on the right.
  function topRow(ctx, text, W, H, pad) {
    const small = Math.round(Math.min(W, H) * 0.036);
    const places = countries(text);
    ctx.textBaseline = 'top';
    ctx.font = `700 ${small}px ${FONT}`;
    if ('letterSpacing' in ctx) ctx.letterSpacing = '2px';
    ctx.fillStyle = BRAND.orangeText; ctx.textAlign = 'left';
    ctx.fillText((places.length ? places.slice(0, 3).join('  ·  ') : 'World news').toUpperCase(), pad, pad);
    ctx.fillStyle = BRAND.muted; ctx.textAlign = 'right';
    ctx.fillText(today(), W - pad, pad);
    if ('letterSpacing' in ctx) ctx.letterSpacing = '0px';
    ctx.textAlign = 'left';
    return small;
  }

  // Bottom: divider and logo. Returns the y of the divider.
  function footer(ctx, left, right, H, pad, logoH) {
    const logoW = logo.naturalWidth ? Math.round(logoH * logo.naturalWidth / logo.naturalHeight) : 0;
    const footTop = H - pad - logoH;
    ctx.strokeStyle = BRAND.line; ctx.lineWidth = 2;
    ctx.beginPath(); ctx.moveTo(left, footTop - 28); ctx.lineTo(right, footTop - 28); ctx.stroke();
    if (logoW) ctx.drawImage(logo, left, footTop, logoW, logoH);
    return footTop - 28;
  }

  // ── headline card ────────────────────────────────────────────────────────
  function drawHeadline(ctx, W, H) {
    const pad = Math.round(Math.min(W, H) * 0.1);
    const { head, body } = split(state.text);
    background(ctx, W, H); topBar(ctx, W, H);
    const small = topRow(ctx, state.text, W, H, pad);
    const rule = footer(ctx, pad, W - pad, H, pad, Math.round(Math.min(W, H) * 0.13));

    // Middle: headline, then the rest of the post if it fits.
    const top = pad + small + Math.round(H * 0.06);
    const bottom = rule - Math.round(H * 0.05);
    const maxW = W - pad * 2;
    const room = bottom - top;
    const headRoom = body ? room * 0.66 : room;
    const big = state.size === 'tall' ? 92 : 74;
    const h = fit(ctx, head, 800, maxW, headRoom, big, 34, 1.16);
    ctx.fillStyle = BRAND.ink; ctx.font = `800 ${h.size}px ${FONT}`;
    let ty = top;
    h.lines.forEach(line => { ctx.fillText(line, pad, ty); ty += h.size * 1.16; });

    const left = bottom - ty - Math.round(H * 0.03);
    if (body && left > 60) {
      ty += Math.round(H * 0.03);
      const b = fit(ctx, body, 500, maxW, left, state.size === 'tall' ? 40 : 32, 24, 1.4);
      ctx.fillStyle = BRAND.body; ctx.font = `500 ${b.size}px ${FONT}`;
      b.lines.forEach(line => { ctx.fillText(line, pad, ty); ty += b.size * 1.4; });
    }
  }

  // ── number card ──────────────────────────────────────────────────────────
  function drawNumber(ctx, W, H) {
    const pad = Math.round(Math.min(W, H) * 0.1);
    const tall = state.size === 'tall';
    background(ctx, W, H); topBar(ctx, W, H);
    const small = topRow(ctx, state.text, W, H, pad);
    const rule = footer(ctx, pad, W - pad, H, pad, Math.round(Math.min(W, H) * 0.13));

    const top = pad + small + Math.round(H * 0.05);
    const bottom = rule - Math.round(H * 0.04);
    const maxW = W - pad * 2;
    const figure = state.figure.trim() || '?';
    const line = state.line.trim();

    // The figure: one line, as large as the card allows. Digits are about 0.74 of the font size tall.
    const figRoom = (bottom - top) * (line ? (tall ? 0.42 : 0.56) : 0.8);
    let size = tall ? 340 : 260;
    for (; size > 72; size -= 4) {
      ctx.font = `800 ${size}px ${FONT}`;
      if (ctx.measureText(figure).width <= maxW && size * 0.74 <= figRoom) break;
    }
    const figH = size * 0.74;
    // A comma or a "$" hangs below the digits; leave room so it clears the line underneath.
    ctx.font = `800 ${size}px ${FONT}`;
    ctx.textBaseline = 'alphabetic';           // measure the hang from the line the digits stand on
    const hang = Math.max(0, ctx.measureText(figure).actualBoundingBoxDescent || 0);
    const gap = Math.round(H * 0.04 + hang * 0.85);
    const under = line ? fit(ctx, line, 600, maxW, Math.max(48, bottom - top - figH - gap), tall ? 58 : 44, 24, 1.3) : null;
    const underH = under ? under.lines.length * under.size * 1.3 : 0;
    let y = top + Math.max(0, (bottom - top - figH - (under ? gap + underH : 0)) / 2);

    ctx.textAlign = 'left'; ctx.textBaseline = 'alphabetic';
    ctx.fillStyle = BRAND.orange; ctx.font = `800 ${size}px ${FONT}`;
    if ('letterSpacing' in ctx) ctx.letterSpacing = Math.round(-size * 0.025) + 'px';
    ctx.fillText(figure, pad - Math.round(size * 0.035), y + figH);     // pulled left so the digit's edge lines up with the text
    if ('letterSpacing' in ctx) ctx.letterSpacing = '0px';
    const baseline = y + figH;
    y += figH + gap;
    const lineTop = y;
    if (under) {
      ctx.textBaseline = 'top'; ctx.fillStyle = BRAND.ink; ctx.font = `600 ${under.size}px ${FONT}`;
      under.lines.forEach(l => { ctx.fillText(l, pad, y); y += under.size * 1.3; });
    }
    state.lastNumber = { top, baseline, hang, lineTop, lineBottom: y, rule, size };   // for the page's own checks
  }

  // ── map card ─────────────────────────────────────────────────────────────
  let mapData = null, mapLoading = null;
  function loadMap() {
    if (mapData) return Promise.resolve(mapData);
    if (!mapLoading) {
      mapLoading = fetch('/static/worldmap.json?v=' + (window.SF_V || ''))
        .then(r => { if (!r.ok) throw new Error('map ' + r.status); return r.json(); })
        .then(d => {
          d.byIso = {};
          d.countries.forEach(c => {
            // Each ring is stored as its first point and then the steps between points, in hundredths of a degree.
            c.rings = c.p.map(r => {
              const xy = new Float32Array(r.length);
              let x = 0, y = 0, w = 1e9, e = -1e9, s = 1e9, n = -1e9;
              for (let i = 0; i < r.length; i += 2) {
                x = i ? x + r[i] : r[0]; y = i ? y + r[i + 1] : r[1];
                const lon = x / 100, lat = y / 100;
                xy[i] = lon; xy[i + 1] = lat;
                if (lon < w) w = lon; if (lon > e) e = lon; if (lat < s) s = lat; if (lat > n) n = lat;
              }
              return { xy, box: [w, s, e, n] };
            });
            delete c.p;
            c.main = c.rings.reduce((a, r) => ((r.box[2] - r.box[0]) * (r.box[3] - r.box[1]) > (a.box[2] - a.box[0]) * (a.box[3] - a.box[1]) ? r : a), c.rings[0]);
            c.short = c.s.length < c.n.length ? c.s : c.n;
            if (c.iso) d.byIso[c.iso] = c;
          });
          mapData = d;
          return d;
        })
        .catch(e => { mapLoading = null; throw e; });
    }
    return mapLoading;
  }

  // How much of the world to show around a country. Small countries get a region about 2,400 km
  // across so a reader can place them; large ones fill more of the frame.
  const MIN_SPAN = 22;                       // degrees of latitude, or the same distance east to west
  function viewFor(c, pw, ph, widen) {
    const [w, s, e, n] = c.f;
    const cx = (w + e) / 2;
    let cy = (s + n) / 2;
    const k = Math.cos(cy * Math.PI / 180);  // a degree of longitude is this much shorter than one of latitude here
    const ux = Math.max((e - w) * k, 0.01), uy = Math.max(n - s, 0.01);
    const share = Math.min(0.9, 0.42 + Math.max(ux, uy) / 130);   // big countries fill more of the frame
    const least = MIN_SPAN * (widen || 1);
    let vw = Math.max(ux / share, least), vh = Math.max(uy / share, least * ph / pw);
    if (vw / vh < pw / ph) vw = vh * pw / ph; else vh = vw * ph / pw;
    const shrink = Math.min(1, 360 * k / vw, 150 / vh);     // never wider than the world, never past the poles
    vw *= shrink; vh *= shrink;
    cy = Math.min(90 - vh / 2, Math.max(-62 + vh / 2, cy));
    return { cx, cy, k, scale: pw / vw };
  }
  function worldView(pw, ph) {
    return { cx: 12, cy: 18, k: 1, scale: Math.max(pw / 360, ph / 150) };
  }

  const overlap = (a, b) => a.x < b.x + b.w && b.x < a.x + a.w && a.y < b.y + b.h && b.y < a.y + a.h;

  function inRing(xy, lon, lat) {
    let inside = false;
    for (let i = 0, j = xy.length - 2; i < xy.length; j = i, i += 2) {
      const xi = xy[i], yi = xy[i + 1], xj = xy[j], yj = xy[j + 1];
      if ((yi > lat) !== (yj > lat) && lon < (xj - xi) * (lat - yi) / (yj - yi) + xi) inside = !inside;
    }
    return inside;
  }

  // Is there enough other land in view to place the country by? Two countries that each take
  // up a visible part of the frame, or one large one. A remote island with nothing around it
  // tells a reader nothing, so its view is widened until this is true.
  function placeable(data, c, v, pw, ph) {
    const halfW = pw / 2 / (v.k * v.scale), halfH = ph / 2 / v.scale;
    let count = 0, biggest = 0;
    for (const k of data.countries) {
      if (k === c) continue;
      let share = 0;
      for (const r of k.rings) {
        const b = r.box, shift = Math.round((v.cx - (b[0] + b[2]) / 2) / 360) * 360;
        const w = Math.min(b[2] + shift, v.cx + halfW) - Math.max(b[0] + shift, v.cx - halfW);
        const h = Math.min(b[3], v.cy + halfH) - Math.max(b[1], v.cy - halfH);
        if (w > 0 && h > 0) share = Math.max(share, w * v.k * v.scale * h * v.scale / (pw * ph));
      }
      if (share >= 0.01) count++;
      if (share > biggest) biggest = share;
    }
    return count >= 2 || biggest >= 0.04;
  }

  function paintMap(ctx, P, data, c) {
    let v = c ? viewFor(c, P.w, P.h, 1) : worldView(P.w, P.h);
    if (c) {
      for (const widen of [2.4, 5]) {
        if (placeable(data, c, v, P.w, P.h)) break;
        v = viewFor(c, P.w, P.h, widen);
      }
    }
    const X = lon => P.x + P.w / 2 + (lon - v.cx) * v.k * v.scale;
    const Y = lat => P.y + P.h / 2 - (lat - v.cy) * v.scale;
    const lonAt = x => v.cx + (x - P.x - P.w / 2) / (v.k * v.scale);
    const latAt = y => v.cy - (y - P.y - P.h / 2) / v.scale;
    const west = v.cx - P.w / 2 / (v.k * v.scale), east = v.cx + P.w / 2 / (v.k * v.scale);
    const south = v.cy - P.h / 2 / v.scale, north = v.cy + P.h / 2 / v.scale;
    // A shape is drawn on whichever side of the 180th meridian is nearer the middle of the view.
    const turn = lon => Math.round((v.cx - lon) / 360) * 360;
    const u = Math.min(P.w, P.h) / 640;      // size unit: 1 on the wide card's map
    state.lastMap = { X: lon => X(lon + turn(lon)), Y };   // where a place lands on the picture, for the page's own checks

    ctx.save();
    ctx.beginPath(); ctx.rect(P.x, P.y, P.w, P.h); ctx.clip();
    ctx.fillStyle = BRAND.sea; ctx.fillRect(P.x, P.y, P.w, P.h);
    ctx.lineJoin = 'round';

    function trace(country) {
      let any = false;
      ctx.beginPath();
      for (const r of country.rings) {
        const shift = turn((r.box[0] + r.box[2]) / 2);
        if (r.box[2] + shift < west || r.box[0] + shift > east || r.box[3] < south || r.box[1] > north) continue;
        any = true;
        const xy = r.xy;
        ctx.moveTo(X(xy[0] + shift), Y(xy[1]));
        for (let i = 2; i < xy.length; i += 2) ctx.lineTo(X(xy[i] + shift), Y(xy[i + 1]));
        ctx.closePath();
      }
      return any;
    }

    const seen = [];
    for (const k of data.countries) {
      if (k === c || !trace(k)) continue;
      ctx.fillStyle = BRAND.land; ctx.fill('evenodd');
      ctx.strokeStyle = BRAND.border; ctx.lineWidth = 1.5 * u; ctx.stroke();
      seen.push(k);
    }
    if (c && trace(c)) {
      ctx.fillStyle = BRAND.orange; ctx.fill('evenodd');
      ctx.strokeStyle = BRAND.hiEdge; ctx.lineWidth = 2 * u; ctx.stroke();
    }

    if (state.shapesOnly) { ctx.restore(); return; }       // checks look at the shapes without names over them
    const placed = [];
    ctx.textAlign = 'left'; ctx.textBaseline = 'middle';
    const edge = 14 * u;
    function write(lines, x, y, size, weight, colour, halo) {
      ctx.font = `${weight} ${size}px ${FONT}`;
      lines.forEach((l, i) => {
        const ly = y + (i - (lines.length - 1) / 2) * size * 1.12;
        ctx.lineWidth = halo; ctx.strokeStyle = 'rgba(255,255,255,0.92)'; ctx.strokeText(l, x, ly);
        ctx.fillStyle = colour; ctx.fillText(l, x, ly);
      });
    }

    if (c) {
      // The country's name. If the country is too small to see at this scale, ring it and write beside it.
      const size = Math.round(30 * u);
      ctx.font = `800 ${size}px ${FONT}`;
      let lines = [c.n];
      if (ctx.measureText(c.n).width > P.w * 0.5 && c.n.includes(' ')) {
        const words = c.n.split(' ');
        let best = 1, gap = 1e9;
        for (let i = 1; i < words.length; i++) {
          const d = Math.abs(words.slice(0, i).join(' ').length - words.slice(i).join(' ').length);
          if (d < gap) { gap = d; best = i; }
        }
        lines = [words.slice(0, best).join(' '), words.slice(best).join(' ')];
      }
      const bw = Math.max(...lines.map(l => ctx.measureText(l).width)), bh = lines.length * size * 1.12;
      const px = X(c.l[0] + turn(c.l[0])), py = Y(c.l[1]);
      const fw = (c.f[2] - c.f[0]) * v.k * v.scale, fh = (c.f[3] - c.f[1]) * v.scale;
      const tiny = Math.max(fw, fh) < 34 * u;
      const fShift = turn((c.f[0] + c.f[2]) / 2);
      let lx, ly = py;
      if (!tiny && fw < bw * 1.5) {
        // Narrower than its own name (Israel, Chile, Togo): write beside it, not across it.
        lx = X(c.f[2] + fShift) + 12 * u;
        if (lx + bw > P.x + P.w - edge) lx = X(c.f[0] + fShift) - 12 * u - bw;
        ly = Y((c.f[1] + c.f[3]) / 2);
      } else if (tiny) {
        const r = 22 * u;
        ctx.beginPath(); ctx.arc(px, py, 5 * u, 0, Math.PI * 2); ctx.fillStyle = BRAND.orange; ctx.fill();
        ctx.beginPath(); ctx.arc(px, py, r, 0, Math.PI * 2);
        ctx.lineWidth = 7 * u; ctx.strokeStyle = 'rgba(255,255,255,0.9)'; ctx.stroke();
        ctx.lineWidth = 4 * u; ctx.strokeStyle = BRAND.orange; ctx.stroke();
        placed.push({ x: px - r, y: py - r, w: 2 * r, h: 2 * r });
        lx = px + r + 12 * u;
        if (lx + bw > P.x + P.w - edge) lx = px - r - 12 * u - bw;      // no room on the right: write on the left
      } else {
        lx = px - bw / 2;
      }
      lx = Math.min(P.x + P.w - edge - bw, Math.max(P.x + edge, lx));
      ly = Math.min(P.y + P.h - edge - bh / 2, Math.max(P.y + edge + bh / 2, ly));
      write(lines, lx, ly, size, 800, BRAND.ink, 7 * u);
      placed.push({ x: lx - 6 * u, y: ly - bh / 2 - 4 * u, w: bw + 12 * u, h: bh + 8 * u });
    }

    // Neighbours, largest on screen first, wherever the name fits inside the country and clear of other names.
    const size = Math.round(15 * u);
    ctx.font = `600 ${size}px ${FONT}`;
    if ('letterSpacing' in ctx) ctx.letterSpacing = '1px';
    const cands = [];
    for (const k of seen) {
      if (!k.iso) continue;
      const b = k.main.box, shift = turn((b[0] + b[2]) / 2);
      const x0 = Math.max(P.x, X(b[0] + shift)), x1 = Math.min(P.x + P.w, X(b[2] + shift));
      const y0 = Math.max(P.y, Y(b[3])), y1 = Math.min(P.y + P.h, Y(b[1]));
      if (x1 - x0 < 64 * u || y1 - y0 < 26 * u) continue;
      cands.push({ k, x0, x1, y0, y1, area: (x1 - x0) * (y1 - y0) });
    }
    cands.sort((a, b) => b.area - a.area);
    // Keep names off the map credit in the corner.
    placed.push({ x: P.x + P.w - 150 * u, y: P.y + P.h - 30 * u, w: 150 * u, h: 30 * u });
    let count = 0;
    for (const q of cands) {
      if (count >= 10) break;
      const name = q.k.short.toUpperCase();
      const tw = ctx.measureText(name).width;
      if (tw > (q.x1 - q.x0) * 1.1) continue;
      const ring = q.k.main.xy, shift = turn((q.k.main.box[0] + q.k.main.box[2]) / 2);
      const within = (x, y) => inRing(ring, lonAt(x) - shift, latAt(y));
      // Try the country's own label point first, then a grid of spots across the part of it in view.
      const spots = [[X(q.k.l[0] + turn(q.k.l[0])), Y(q.k.l[1])]];
      const midX = (q.x0 + q.x1) / 2, midY = (q.y0 + q.y1) / 2, grid = [];
      for (let gx = 1; gx < 8; gx++) for (let gy = 1; gy < 6; gy++) grid.push([q.x0 + (q.x1 - q.x0) * gx / 8, q.y0 + (q.y1 - q.y0) * gy / 6]);
      grid.sort((a, b) => Math.hypot(a[0] - midX, a[1] - midY) - Math.hypot(b[0] - midX, b[1] - midY));
      for (const [cxp, cyp] of spots.concat(grid)) {
        const box = { x: cxp - tw / 2 - 5 * u, y: cyp - size * 0.7, w: tw + 10 * u, h: size * 1.4 };
        if (box.x < P.x + edge || box.x + box.w > P.x + P.w - edge || box.y < P.y + edge || box.y + box.h > P.y + P.h - edge) continue;
        const dx = tw * 0.42, dy = size * 0.3;
        if (!(within(cxp, cyp) && within(cxp - dx, cyp - dy) && within(cxp + dx, cyp - dy) && within(cxp - dx, cyp + dy) && within(cxp + dx, cyp + dy))) continue;
        if (placed.some(p => overlap(p, box))) continue;
        write([name], cxp - tw / 2, cyp, size, 600, BRAND.mapLabel, 3.5 * u);
        placed.push(box); count++;
        break;
      }
    }
    if ('letterSpacing' in ctx) ctx.letterSpacing = '0px';

    ctx.font = `500 ${Math.round(13 * u)}px ${FONT}`;
    ctx.textAlign = 'right'; ctx.textBaseline = 'alphabetic';
    ctx.fillStyle = 'rgba(90,74,66,0.6)';
    ctx.fillText('Map: Natural Earth', P.x + P.w - 12 * u, P.y + P.h - 10 * u);
    ctx.restore();
    ctx.textAlign = 'left';
  }

  function drawMap(ctx, W, H, data, failed) {
    const wide = state.size === 'wide';
    const pad = Math.round(Math.min(W, H) * 0.085);
    const P = wide ? { x: Math.round(W * 0.47), y: 0, w: W - Math.round(W * 0.47), h: H }
                   : { x: 0, y: 0, w: W, h: Math.round(H * 0.5) };
    const c = data ? data.byIso[state.iso] : null;
    background(ctx, W, H);
    if (data) paintMap(ctx, P, data, c);
    else { ctx.fillStyle = BRAND.sea; ctx.fillRect(P.x, P.y, P.w, P.h); }
    if (!c) {
      ctx.textAlign = 'center'; ctx.textBaseline = 'middle';
      ctx.font = `600 ${Math.round(Math.min(P.w, P.h) / 640 * 26)}px ${FONT}`;
      const msg = failed ? "The map didn't load. Check your connection and press Map again." : (data ? 'Choose a country' : 'Loading the map…');
      ctx.lineWidth = 6; ctx.strokeStyle = 'rgba(255,255,255,0.9)'; ctx.strokeText(msg, P.x + P.w / 2, P.y + P.h / 2);
      ctx.fillStyle = BRAND.ink; ctx.fillText(msg, P.x + P.w / 2, P.y + P.h / 2);
      ctx.textAlign = 'left';
    }
    topBar(ctx, W, H);

    // Text: the country, the headline, and the logo with the date beside it.
    const left = pad, right = wide ? P.x - Math.round(pad * 0.75) : W - pad;
    const maxW = right - left;
    const logoH = Math.round(Math.min(W, H) * 0.115);
    const rule = footer(ctx, left, right, H, pad, logoH);
    const small = Math.round(Math.min(W, H) * 0.034);
    ctx.textAlign = 'right'; ctx.textBaseline = 'alphabetic';
    ctx.font = `700 ${Math.round(small * 0.86)}px ${FONT}`; ctx.fillStyle = BRAND.muted;
    if ('letterSpacing' in ctx) ctx.letterSpacing = '1.5px';
    ctx.fillText(today(), right, H - pad - Math.round(logoH * 0.22));

    let y = (wide ? pad : P.h + Math.round(pad * 0.75));
    ctx.textAlign = 'left'; ctx.textBaseline = 'top';
    const where = (c ? c.n : (countries(state.text)[0] || 'World news')).toUpperCase();
    let ws = small;
    if ('letterSpacing' in ctx) ctx.letterSpacing = '2px';
    for (; ws > small * 0.62; ws -= 1) { ctx.font = `700 ${ws}px ${FONT}`; if (ctx.measureText(where).width <= maxW) break; }
    ctx.fillStyle = BRAND.orangeText; ctx.fillText(where, left, y);
    if ('letterSpacing' in ctx) ctx.letterSpacing = '0px';
    y += ws + Math.round(H * (wide ? 0.045 : 0.03));

    const head = split(state.text).head;
    const h = fit(ctx, head, 800, maxW, rule - Math.round(H * 0.04) - y, wide ? 54 : 70, 26, 1.17);
    ctx.fillStyle = BRAND.ink; ctx.font = `800 ${h.size}px ${FONT}`;
    h.lines.forEach(l => { ctx.fillText(l, left, y); y += h.size * 1.17; });
  }

  // ── drawing, and saving the picture ─────────────────────────────────────
  async function draw() {
    const id = ++state.drawId;               // a newer draw replaces this one
    const canvas = $('card-canvas');
    const [W, H] = SIZES[state.size];
    try {
      await Promise.all([document.fonts.load(`800 60px Inter`), document.fonts.load(`500 30px Inter`),
                         document.fonts.load(`700 24px Inter`), document.fonts.load(`600 30px Inter`)]);
    } catch (e) { /* falls back to Arial */ }
    if (!logo.complete) await new Promise(r => { logo.onload = logo.onerror = r; });
    let data = null, failed = false;
    if (state.type === 'map') {
      try { data = await loadMap(); } catch (e) { failed = true; }
    }
    if (id !== state.drawId) return;
    canvas.width = W; canvas.height = H;
    const ctx = canvas.getContext('2d');
    if (state.type === 'number') drawNumber(ctx, W, H);
    else if (state.type === 'map') drawMap(ctx, W, H, data, failed);
    else drawHeadline(ctx, W, H);
    const blob = await new Promise(r => canvas.toBlob(r, 'image/png'));
    if (id === state.drawId) state.blob = blob;
  }
  let timer = null;
  const drawSoon = () => { clearTimeout(timer); timer = setTimeout(draw, 160); };

  function fileName() {
    const slug = split(state.text).head.normalize('NFKD').replace(/[\u0300-\u036f]/g, '').toLowerCase()
      .replace(/[^a-z0-9]+/g, '-').slice(0, 40).replace(/^-+|-+$/g, '');
    const kind = state.type === 'headline' ? '' : state.type + '-';
    return `secret-feeds-${kind}${slug || 'post'}.png`;
  }
  // Remember which card went out with this post, so the Scores tab can compare them.
  const used = () => { if (window.sfImageUsed && state.outputId) window.sfImageUsed[state.outputId] = TYPE_NAMES[state.type]; };

  // ── the controls for each kind of card ──────────────────────────────────
  function setType(type) {
    state.type = type;
    document.querySelectorAll('#card-type-row .fmt-btn').forEach(b => b.classList.toggle('active', b.dataset.type === type));
    $('card-number-fields').hidden = type !== 'number';
    $('card-map-fields').hidden = type !== 'map';
    if (type === 'number') setupNumber();
    if (type === 'map') setupMap();
    draw();
  }

  // The line under the figure: the post's first sentence. If that sentence opens with the
  // figure ("12 missiles hit…"), the figure is dropped so it reads on from the big number.
  function defaultLine() {
    const head = split(state.text).head, f = state.figure.trim();
    const rest = f && head.toLowerCase().startsWith(f.toLowerCase() + ' ') ? head.slice(f.length).trim() : head;
    return rest.slice(0, 140);
  }
  function freshLine() {
    if (state.lineEdited) return;
    state.line = defaultLine();
    $('card-line').value = state.line;
  }

  function setupNumber() {
    const found = figures(state.text);
    if (!state.figure) state.figure = found[0] || '';
    freshLine();
    $('card-figure').value = state.figure;
    $('card-line').value = state.line;
    const row = $('card-figures');
    row.innerHTML = '';
    found.forEach(f => {
      const b = document.createElement('button');
      b.type = 'button'; b.className = 'fmt-btn' + (f === state.figure ? ' active' : ''); b.textContent = f;
      b.onclick = () => {
        state.figure = f; $('card-figure').value = f;
        row.querySelectorAll('.fmt-btn').forEach(x => x.classList.toggle('active', x === b));
        freshLine();
        draw();
      };
      row.appendChild(b);
    });
    $('card-figures-note').textContent = found.length
      ? 'Figures found in the post. Pick one, or type your own.'
      : "No figure found in this post. Type one, or use the Headline card.";
  }

  async function setupMap() {
    const select = $('card-country');
    let data;
    try { data = await loadMap(); } catch (e) { $('card-map-note').textContent = "The map didn't load. Check your connection and press Map again."; return; }
    $('card-map-note').textContent = 'Borders: ' + data.borders;
    const fill = story => {
      select.innerHTML = '';
      const add = (parent, c) => { const o = document.createElement('option'); o.value = c.iso; o.textContent = c.n; parent.appendChild(o); };
      const blank = document.createElement('option'); blank.value = ''; blank.textContent = 'Choose a country'; select.appendChild(blank);
      if (story.length) {
        const g = document.createElement('optgroup'); g.label = 'In this story';
        story.forEach(c => add(g, c)); select.appendChild(g);
      }
      const all = document.createElement('optgroup'); all.label = 'All countries and territories';
      data.countries.filter(c => c.iso).forEach(c => add(all, c)); select.appendChild(all);
      select.value = state.iso;
    };
    // First the flags in the post, then any country its text names (the server knows the names).
    let story = flagCodes(state.text).map(code => data.byIso[code]).filter(Boolean);
    if (!state.iso && story.length) state.iso = story[0].iso;
    fill(story);
    if (state.iso) draw();
    const text = state.text;
    try {
      const r = await fetch('/countries', { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ text }) });
      const named = ((await r.json()).countries || []).map(c => data.byIso[c.iso]).filter(Boolean);
      if (text !== state.text || state.type !== 'map') return;        // the window moved on while we waited
      named.forEach(c => { if (!story.includes(c)) story.push(c); });
      const picked = !!state.iso;
      if (!picked && story.length) state.iso = story[0].iso;
      fill(story);
      if (!picked && state.iso) draw();
    } catch (e) { /* the list of all countries is still there */ }
  }

  window.openCard = function (outputId) {
    const el = $(outputId);
    state.text = (el && el.textContent || '').trim();
    if (!state.text) return;
    state.outputId = outputId;
    state.figure = ''; state.line = ''; state.lineEdited = false; state.iso = '';
    $('card-modal').hidden = false;
    document.body.classList.add('modal-open');
    const share = $('card-share-btn');
    share.hidden = !(navigator.canShare && navigator.canShare({ files: [new File([''], 'x.png', { type: 'image/png' })] }));
    setType('headline');
  };
  window.closeCard = function () {
    $('card-modal').hidden = true;
    document.body.classList.remove('modal-open');
  };
  window.cardType = function (btn) { setType(btn.dataset.type); };
  window.cardSize = function (btn) {
    btn.parentElement.querySelectorAll('.fmt-btn').forEach(b => b.classList.remove('active'));
    btn.classList.add('active');
    state.size = btn.dataset.size;
    draw();
  };
  window.cardDownload = function () {
    if (!state.blob) return;
    const a = document.createElement('a');
    a.href = URL.createObjectURL(state.blob);
    a.download = fileName();
    document.body.appendChild(a); a.click(); a.remove();
    setTimeout(() => URL.revokeObjectURL(a.href), 5000);
    used();
  };
  window.cardCopy = async function (btn) {
    try {
      await navigator.clipboard.write([new ClipboardItem({ 'image/png': state.blob })]);
      flash(btn, 'Copy image');
      used();
    } catch (e) {
      btn.textContent = 'Copy not supported here, use Download';
    }
  };
  window.cardShare = async function () {
    try {
      await navigator.share({ files: [new File([state.blob], fileName(), { type: 'image/png' })], text: state.text });
      used();
    } catch (e) { /* cancelled */ }
  };

  document.addEventListener('DOMContentLoaded', () => {
    $('card-figure').addEventListener('input', e => {
      state.figure = e.target.value;
      document.querySelectorAll('#card-figures .fmt-btn').forEach(b => b.classList.toggle('active', b.textContent === state.figure.trim()));
      freshLine();
      drawSoon();
    });
    $('card-line').addEventListener('input', e => { state.line = e.target.value; state.lineEdited = true; drawSoon(); });
    $('card-country').addEventListener('change', e => { state.iso = e.target.value; draw(); });
  });
  document.addEventListener('keydown', e => { if (e.key === 'Escape') closeCard(); });

  // For the page's own checks.
  window.sfCards = { figures, state, loadMap, viewFor, fileName,
                     pixelAt: (lon, lat) => (state.lastMap ? [state.lastMap.X(lon), state.lastMap.Y(lat)] : null) };
})();
