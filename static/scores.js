/* Secret Feeds: the Scores tab.
 *
 * About two hours after a post goes out you enter its views and likes from X. The page works
 * out the like rate and, once there are enough posts, shows which hours, formats and images
 * are doing best.
 *
 * Why likes per view: X gives a fresh post from an account under 50,000 followers a test slot
 * while it is under two hours old and has fewer than 200 Home views, and chooses between such
 * posts on likes divided by views, starting each one at an assumed 1.5% (0.75 likes per 50
 * views). See home-mixer/scorers/author_cold_start.rs and ColdStartBetaAlpha0 / Beta0 in
 * home-mixer/params/param.rs in xai-org/x-algorithm.
 *
 * Everything is kept in this browser, in the same posting log extras.js uses.
 */
(function () {
  const L = window.sfLog;
  if (!L) return;
  const MIN = 60e3, HOUR = 60 * MIN, DAY = 24 * HOUR;
  const A0 = 0.75, B0 = 49.25;         // X's starting assumption for a new post
  const BAR = 0.02;                    // the target: clearly above the 1.5% starting rate
  const NEAR = 0.012;
  const MIN_VIEWS = 50;                // below this a post hasn't been seen enough to judge
  const MIN_ROW = 3;                   // rows with fewer posts are shown greyed out
  const MIN_BEST = 5;                  // and a row needs this many before it is called the best
  const IMAGES = ['', 'Headline card', 'Number card', 'Map card', 'Quote card', 'Reported card', 'Photo', 'Video'];
  const esc = L.esc;
  const $ = id => document.getElementById(id);

  let moreWaiting = false, moreDone = false, editing = '', inbox = null, notice = '';

  // ── numbers ──────────────────────────────────────────────────────────────
  const hasScore = e => typeof e.views === 'number' && typeof e.likes === 'number';
  const rate = e => (e.views > 0 ? e.likes / e.views : 0);
  // What X's test slot would make of the post: its starting assumption plus what it has seen.
  const estimate = e => (A0 + e.likes) / (A0 + B0 + e.views);
  const pct = x => (x * 100).toFixed(x < 0.0995 ? 1 : 0) + '%';
  const num = n => Number(n).toLocaleString('en');
  const plural = (n, one, many) => num(n) + ' ' + (n === 1 ? one : many);

  // "1,204", "1204", "12.5K" and "1.2m" are all accepted.
  function parseCount(v) {
    const s = String(v == null ? '' : v).trim().toLowerCase().replace(/\s+/g, '');
    const m = s.match(/^(\d[\d.,]*)([km])?$/);
    if (!m) return null;
    const n = m[2] ? parseFloat(m[1].replace(/,/g, '.')) * (m[2] === 'k' ? 1e3 : 1e6)
                   : parseInt(m[1].replace(/[.,]/g, ''), 10);
    return Number.isFinite(n) ? Math.round(n) : null;
  }

  function verdict(e) {
    const est = estimate(e);
    if (est >= BAR) return ['good', 'Above the bar'];
    if (e.views < MIN_VIEWS) return ['early', 'Too few views yet'];
    if (est >= NEAR) return ['mid', 'Near the starting rate'];
    return ['low', 'Below the starting rate'];
  }

  // ── text ─────────────────────────────────────────────────────────────────
  function when(ms) {
    const d = new Date(ms);
    const day = d.toDateString() === new Date().toDateString() ? 'Today'
      : d.toLocaleDateString('en-GB', { weekday: 'short', day: 'numeric', month: 'short' });
    return day + ' ' + L.hhmm(ms);
  }
  function snippet(t, n) {
    t = (t || '').replace(/\s+/g, ' ').trim();
    return t.length > n ? t.slice(0, n - 1) + '…' : t;
  }
  function flagNames(text) {
    const ri = Array.from(text || '').map(c => c.codePointAt(0)).filter(c => c >= 0x1F1E6 && c <= 0x1F1FF);
    const codes = [];
    for (let i = 0; i + 1 < ri.length; i += 2) codes.push(String.fromCharCode(65 + ri[i] - 0x1F1E6, 65 + ri[i + 1] - 0x1F1E6));
    let names = null;
    try { names = new Intl.DisplayNames(['en'], { type: 'region' }); } catch (e) { /* old browser */ }
    return Array.from(new Set(codes)).map(c => { try { return names ? names.of(c) : c; } catch (e) { return c; } });
  }
  // How much of the shorter text's key words are in the longer one. X may show only the start
  // of a long post, so a prefix has to count as a match.
  function contained(a, b) {
    const A = new Set(L.keyWords(a)), B = new Set(L.keyWords(b));
    const small = A.size <= B.size ? A : B, big = small === A ? B : A;
    if (small.size < 3) return 0;
    let shared = 0;
    small.forEach(w => { if (big.has(w)) shared++; });
    return shared / small.size;
  }

  // ── which posts ──────────────────────────────────────────────────────────
  const posts = log => L.originals(log).slice().sort((a, b) => b.t - a.t);
  const waiting = (log, now) => posts(log).filter(e => !hasScore(e) && !e.skip && now - e.t < 7 * DAY);
  const scored = log => posts(log).filter(hasScore);

  // ── rows ─────────────────────────────────────────────────────────────────
  function chips(e) {
    return [e.format, e.image].filter(Boolean).map(t => `<span class="chip">${esc(t)}</span>`).join('');
  }
  function editor(e, now) {
    const ready = now - e.t >= L.SCORE_AFTER;
    const images = IMAGES.map(i => `<option value="${i}"${(e.image || '') === i ? ' selected' : ''}>${i || 'No image'}</option>`).join('');
    return `<div class="score-row" data-id="${e.id}">
      <div class="score-head"><span class="log-time">${esc(when(e.t))}</span>` +
        (ready ? '' : `<span class="chip early">ready at ${L.hhmm(e.t + L.SCORE_AFTER)}</span>`) + (e.format ? `<span class="chip">${esc(e.format)}</span>` : '') + `</div>
      <div class="score-text">${esc(snippet(e.text, 150))}</div>
      <div class="score-form">
        <input class="num" type="text" inputmode="numeric" autocomplete="off" id="sv-${e.id}" placeholder="Views" aria-label="Views" value="${hasScore(e) ? e.views : ''}">
        <input class="num" type="text" inputmode="numeric" autocomplete="off" id="sl-${e.id}" placeholder="Likes" aria-label="Likes" value="${hasScore(e) ? e.likes : ''}">
        <select class="img-pick" id="si-${e.id}" aria-label="Image used">${images}</select>
        <button class="copy-btn x-btn" onclick="saveScore('${e.id}')">Save</button>
        ` + (hasScore(e) ? `<button class="link-btn" onclick="editScore('')">Cancel</button>`
                         : `<button class="link-btn" title="Leave this post out of the scores" onclick="skipScore('${e.id}')">Skip</button>`) + `
      </div>
      <div class="note note-bad" id="se-${e.id}" style="display:none"></div>
    </div>`;
  }
  function doneRow(e) {
    const [cls, label] = verdict(e);
    return `<div class="score-row" data-id="${e.id}">
      <div class="score-head"><span class="log-time">${esc(when(e.t))}</span><span class="chip ${cls}">${label}</span>${chips(e)}</div>
      <div class="score-text">${esc(snippet(e.text, 150))}</div>
      <div class="score-nums"><b>${pct(rate(e))}</b> like rate <span class="sep">·</span> ${plural(e.likes, 'like', 'likes')} on ${plural(e.views, 'view', 'views')}
        <button class="link-btn" onclick="editScore('${e.id}')">Edit</button></div>
    </div>`;
  }

  // ── what's working ───────────────────────────────────────────────────────
  function groups(entries, keysOf) {
    const map = new Map();
    entries.forEach(e => {
      [].concat(keysOf(e)).forEach(k => {
        if (k == null || k === '') return;
        const g = map.get(k) || { k, n: 0, views: 0, likes: 0 };
        g.n++; g.views += e.views; g.likes += e.likes;
        map.set(k, g);
      });
    });
    return Array.from(map.values());
  }
  const pooled = g => (g.views > 0 ? g.likes / g.views : 0);
  const byCount = (a, b) => b.n - a.n || pooled(b) - pooled(a);
  function table(title, rows) {
    if (!rows.length) return '';
    const top = Math.max(1e-6, ...rows.map(pooled));
    return `<div class="stat"><div class="stat-title">${title}</div>` + rows.map(g =>
      `<div class="stat-row${g.n < MIN_ROW ? ' thin' : ''}"><span class="stat-name" title="${esc(String(g.k))}">${esc(String(g.k))}</span>` +
      `<span class="stat-bar"><i style="width:${Math.round(100 * pooled(g) / top)}%"></i></span>` +
      `<span class="stat-val">${pct(pooled(g))}</span><span class="stat-n">${plural(g.n, 'post', 'posts')}</span></div>`).join('') + '</div>';
  }
  const pad2 = n => String(n).padStart(2, '0');
  function hourBlock(ms) {
    const h = Math.floor(new Date(ms).getHours() / 3) * 3;
    return pad2(h) + ':00 to ' + pad2((h + 3) % 24) + ':00';
  }
  // The best row of a table, said in a sentence, when at least two rows have enough posts to compare.
  function best(rows, what) {
    const solid = rows.filter(g => g.n >= MIN_BEST && g.views > 0).sort((a, b) => pooled(b) - pooled(a));
    if (solid.length < 2 || pooled(solid[0]) === pooled(solid[1])) return '';
    return `<li>${what}: <b>${esc(String(solid[0].k))}</b>, ${pct(pooled(solid[0]))} over ${plural(solid[0].n, 'post', 'posts')}</li>`;
  }

  function insights(done) {
    if (!done.length) {
      return '<p class="note" style="margin-top:0">Nothing scored yet. Once a post has been up for two hours, enter its views and likes above.</p>';
    }
    const all = done.reduce((a, e) => ({ v: a.v + e.views, l: a.l + e.likes }), { v: 0, l: 0 });
    const over = done.filter(e => estimate(e) >= BAR).length;
    let html = `<p class="score-sum"><b>${plural(done.length, 'post', 'posts')}</b> scored. Like rate overall <b>${pct(all.v ? all.l / all.v : 0)}</b> ` +
      `(${plural(all.l, 'like', 'likes')} on ${plural(all.v, 'view', 'views')}). <b>${over}</b> of ${done.length} above the 2% bar.</p>`;
    if (done.length < 5) {
      return html + `<p class="note">Score ${5 - done.length} more to start seeing patterns. Two weeks of numbers gives a picture you can rely on.</p>`;
    }
    const hours = groups(done, e => hourBlock(e.t)).sort((a, b) => a.k.localeCompare(b.k));
    const formats = groups(done, e => e.format || 'Not recorded').sort(byCount);
    const images = groups(done, e => e.image || 'No image').sort(byCount);
    const places = groups(done, e => flagNames(e.text)).sort(byCount).slice(0, 6);
    const lines = best(hours, 'Best time so far') + best(formats, 'Best format so far') + best(images, 'Best image so far');
    if (lines) html += `<ul class="score-best">${lines}</ul>`;
    html += table('By time of day (your local time)', hours) + table('By format', formats) + table('By image', images) +
      table('By country', places);
    const tops = done.filter(e => e.views >= MIN_VIEWS).sort((a, b) => estimate(b) - estimate(a)).slice(0, 3);
    if (tops.length) {
      html += '<div class="stat"><div class="stat-title">Best three</div>' + tops.map(e =>
        `<div class="score-top"><b>${pct(rate(e))}</b> ${esc(snippet(e.text, 120))}</div>`).join('') + '</div>';
    }
    return html + '<p class="fmt-hint" style="margin-top:14px">Each rate is the likes divided by the views of all the posts in that row. ' +
      'Greyed rows have fewer than 3 posts. Treat a gap between two rows as real only once each has ten or so.</p>';
  }

  // ── numbers that arrived from the bookmark ───────────────────────────────
  function inboxHtml(log, now) {
    let html = notice ? `<div class="finder-status ok" style="margin-bottom:14px">${esc(notice)}</div>` : '';
    if (!inbox) return html;
    // Posts from the last week, the closest wording first, then the newest.
    const options = posts(log).filter(e => !e.skip && now - e.t < 7 * DAY)
      .map(e => ({ e, s: inbox.text ? contained(inbox.text, e.text) : 0 }))
      .sort((a, b) => b.s - a.s || b.e.t - a.e.t).slice(0, 6)
      .map(({ e }) => `<button class="option-btn" onclick="assignInbox('${e.id}')">${esc(when(e.t))} · ${esc(snippet(e.text, 100))}` +
        (hasScore(e) ? ' <span class="chip">has numbers</span>' : '') + '</button>').join('');
    return html + `<div class="card"><label>Numbers from X</label>
      <p class="note" style="margin-top:0"><b>${plural(inbox.views, 'view', 'views')}</b> and <b>${plural(inbox.likes, 'like', 'likes')}</b>` +
      (inbox.text ? ` for “${esc(snippet(inbox.text, 90))}”` : '') + `. This doesn't match a post in your log. ` +
      (options ? 'Which post is it?' : 'Add it as a new post?') + `</p>${options}
      <button class="option-btn switch-btn" onclick="assignInbox('new')">It isn't in the log. Add it as a new post</button>
      <button class="link-btn" style="margin-top:10px" onclick="assignInbox('')">Discard these numbers</button></div>`;
  }

  // ── drawing the tab ──────────────────────────────────────────────────────
  window.renderScores = function (force) {
    const tab = $('tab-scores');
    if (!tab) return;
    const active = document.activeElement;
    // The page refreshes itself every minute. Don't pull the form out from under someone typing.
    if (!force && active && tab.contains(active) && /^(INPUT|SELECT)$/.test(active.tagName)) return;
    const typed = {};
    tab.querySelectorAll('input.num').forEach(i => { if (i.value) typed[i.id] = i.value; });

    const log = L.load(), now = Date.now();
    const wait = waiting(log, now), done = scored(log);
    const beingEdited = editing && done.find(e => e.id === editing);

    $('scores-inbox').innerHTML = inboxHtml(log, now);
    const shownWait = moreWaiting ? wait : wait.slice(0, 8);
    $('scores-waiting').innerHTML = (wait.length
      ? shownWait.map(e => editor(e, now)).join('') +
        (wait.length > shownWait.length ? `<button class="link-btn score-more" onclick="moreScores('waiting')">Show ${wait.length - shownWait.length} older</button>` : '')
      : '<p class="note" style="margin-top:0">Nothing waiting. Posts appear here after you press "Mark as posted".</p>');
    $('scores-insights').innerHTML = insights(done);
    const shownDone = moreDone ? done : done.slice(0, 10);
    $('scores-done').innerHTML = (done.length
      ? shownDone.map(e => (beingEdited && e.id === editing ? editor(e, now) : doneRow(e))).join('') +
        (done.length > shownDone.length ? `<button class="link-btn score-more" onclick="moreScores('done')">Show all ${done.length}</button>` : '')
      : '<p class="note" style="margin-top:0">No scored posts yet.</p>');

    Object.keys(typed).forEach(id => { const i = $(id); if (i && !i.value) i.value = typed[id]; });
  };

  function fail(id, msg) {
    const el = $('se-' + id);
    if (el) { el.textContent = msg; el.style.display = msg ? 'block' : 'none'; }
  }

  window.saveScore = function (id) {
    const views = parseCount($('sv-' + id).value), likes = parseCount($('sl-' + id).value);
    if (views == null || likes == null) return fail(id, 'Enter both numbers as they appear on X, for example 1,204 and 35.');
    if (likes > views) return fail(id, "Likes can't be higher than views. Check the two aren't swapped.");
    const log = L.load();
    const e = log.find(x => x.id === id);
    if (!e) return;
    e.views = views; e.likes = likes; e.st = Date.now();
    e.image = $('si-' + id).value;
    L.save(log);
    ['sv-', 'sl-'].forEach(p => { $(p + id).value = ''; });
    editing = ''; notice = '';
    L.render(); window.renderScores(true);
  };
  window.editScore = function (id) { editing = id; window.renderScores(true); if (id && $('sv-' + id)) $('sv-' + id).focus(); };
  window.skipScore = function (id) {
    const log = L.load();
    const e = log.find(x => x.id === id);
    if (e) { e.skip = true; L.save(log); }
    L.render(); window.renderScores(true);
  };
  window.moreScores = function (which) {
    if (which === 'waiting') moreWaiting = true; else moreDone = true;
    window.renderScores(true);
  };

  window.assignInbox = function (id) {
    if (inbox && id) {
      const log = L.load();
      let e = id === 'new' ? null : log.find(x => x.id === id);
      if (id === 'new') {
        const t = inbox.when || Date.now();
        e = { id: t.toString(36) + Math.random().toString(36).slice(2, 6), t, text: inbox.text || '(post added from X)', kind: 'post', format: '', image: '' };
        log.push(e);
        log.sort((a, b) => a.t - b.t);
      }
      if (e) {
        e.views = inbox.views; e.likes = inbox.likes; e.st = Date.now();
        L.save(log);
        notice = `Saved: ${plural(e.views, 'view', 'views')}, ${plural(e.likes, 'like', 'likes')}, a like rate of ${pct(rate(e))}.`;
      }
    }
    inbox = null;
    L.render(); window.renderScores(true);
  };

  // ── arriving from the bookmark on x.com ──────────────────────────────────
  // A post's id on X holds the time it was posted.
  function postedAt(url) {
    const m = /status\/(\d{6,20})/.exec(url || '');
    if (!m || typeof BigInt !== 'function') return 0;
    const t = Number((BigInt(m[1]) >> 22n) + 1288834974657n);
    return t > Date.now() - 90 * DAY && t <= Date.now() + HOUR ? t : 0;
  }
  function fromBookmark() {
    const p = new URLSearchParams(location.search);
    if (p.get('tab') !== 'scores') return;
    if (typeof switchTab === 'function') switchTab('scores');
    history.replaceState(null, '', location.pathname);       // a reload won't apply the numbers twice
    if (!p.has('v')) return;
    const views = parseCount(p.get('v')), likes = parseCount(p.get('l'));
    if (views == null || likes == null || likes > views) {
      notice = "The numbers from X didn't come through properly. Type them in below.";
      return;
    }
    const text = (p.get('text') || '').trim();
    const log = L.load();
    let match = null;
    // Only a near-identical text is filed without asking. A different post on the same story
    // shares many words too, and its numbers must not land on the wrong post.
    L.originals(log).forEach(e => { const s = contained(text, e.text); if (s >= 0.8 && (!match || s > match.s)) match = { s, e }; });
    if (match) {
      match.e.views = views; match.e.likes = likes; match.e.st = Date.now();
      L.save(log);
      notice = `Saved for “${snippet(match.e.text, 70)}”: ${plural(views, 'view', 'views')}, ${plural(likes, 'like', 'likes')}, a like rate of ${pct(rate(match.e))}.`;
    } else {
      inbox = { views, likes, text, when: postedAt(p.get('u')) };
    }
  }

  // The bookmark itself. It runs on x.com when you click it, reads the open post's counts
  // from the page and opens this tab with them. It must stay free of comments and of anything
  // that needs a line break, because it is stored on one line.
  function bookmark(origin) {
    var m = location.pathname.match(/status\/(\d+)/), id = m && m[1];
    var arts = [].slice.call(document.querySelectorAll('article')), art = null, i;
    for (i = 0; i < arts.length && !art; i++) { if (id && arts[i].querySelector('a[href*="/status/' + id + '"]')) { art = arts[i]; } }
    art = art || arts[0];
    var labels = [], text = '';
    if (art) {
      [].forEach.call(art.querySelectorAll('[aria-label]'), function (el) { labels.push(el.getAttribute('aria-label')); });
      var body = art.querySelector('[data-testid="tweetText"]');
      text = body ? (body.innerText || body.textContent || '') : '';
    }
    var all = labels.join(' | ');
    function grab(word) { var r = new RegExp('(\\d[\\d.,]*)\\s*([KkMm])?\\s+' + word, 'i').exec(all); return r ? r[1].replace(/[.,]$/, '') + (r[2] || '') : ''; }
    var v = grab('views?'), l = grab('likes?');
    if (v && !l) { l = prompt(v + ' views. How many likes? (X shows no number when there are none.)', '0'); if (l === null) { return; } }
    if (!v) {
      var typed = prompt("Couldn't read the numbers on this page. Type the views, a space, then the likes. For example: 1200 35");
      if (!typed) { return; }
      var parts = typed.trim().split(/[\s;\/]+/); v = parts[0] || ''; l = parts[1] || '';
    }
    window.open(origin + '/?tab=scores&v=' + encodeURIComponent(v) + '&l=' + encodeURIComponent(l) + '&u=' + encodeURIComponent(location.href.split('?')[0]) + '&text=' + encodeURIComponent(text.slice(0, 400)), 'secretfeeds');
  }
  window.sfNumbersBookmark = bookmark;
  function setupBookmark() {
    const code = 'javascript:(' + bookmark.toString().replace(/\s*\n\s*/g, ' ') + ')(' + JSON.stringify(location.origin) + ');';
    document.querySelectorAll('a.bm-numbers').forEach(a => {
      a.href = code;
      a.addEventListener('click', ev => {
        ev.preventDefault();
        alert('Drag this button to your bookmarks bar. Then open one of your posts on x.com and click the bookmark.');
      });
    });
  }

  // ── moving the log to another device ─────────────────────────────────────
  window.exportLog = function () {
    const blob = new Blob([JSON.stringify({ app: 'secret-feeds', saved: new Date().toISOString(), log: L.load() }, null, 1)], { type: 'application/json' });
    const a = document.createElement('a');
    a.href = URL.createObjectURL(blob);
    a.download = 'secret-feeds-log-' + new Date().toISOString().slice(0, 10) + '.json';
    document.body.appendChild(a); a.click(); a.remove();
    setTimeout(() => URL.revokeObjectURL(a.href), 5000);
  };
  // A log entry rebuilt from a file, keeping only what an entry can hold. Anything odd is dropped.
  function clean(e) {
    if (!e || typeof e.id !== 'string' || !/^[A-Za-z0-9]{1,24}$/.test(e.id) || !Number.isFinite(e.t) || typeof e.text !== 'string') return null;
    const out = { id: e.id, t: e.t, text: e.text.slice(0, 5000), kind: ['post', 'reply', 'quote'].includes(e.kind) ? e.kind : 'post',
                  format: typeof e.format === 'string' ? e.format.slice(0, 40) : '', image: IMAGES.includes(e.image) ? e.image : '' };
    if (Number.isFinite(e.next)) out.next = e.next;
    if (e.skip === true) out.skip = true;
    if (Number.isInteger(e.views) && Number.isInteger(e.likes) && e.likes >= 0 && e.likes <= e.views) {
      out.views = e.views; out.likes = e.likes; out.st = Number.isFinite(e.st) ? e.st : 0;
    }
    return out;
  }

  window.importLog = function (input) {
    const file = input.files && input.files[0];
    if (!file) return;
    const reader = new FileReader();
    reader.onload = () => {
      let added = 0, updated = 0;
      try {
        const data = JSON.parse(reader.result);
        const incoming = (Array.isArray(data) ? data : data.log).map(clean).filter(Boolean);
        const log = L.load();
        const byId = new Map(log.map(e => [e.id, e]));
        incoming.forEach(e => {
          const mine = byId.get(e.id);
          if (!mine) { log.push(e); byId.set(e.id, e); added++; }
          // The same post on both devices: keep whichever has numbers, and the newer numbers if both do.
          else if (hasScore(e) && (!hasScore(mine) || (e.st || 0) > (mine.st || 0))) { Object.assign(mine, e); updated++; }
        });
        log.sort((a, b) => a.t - b.t);
        L.save(log);
        notice = `Loaded: ${plural(added, 'post', 'posts')} added, ${updated} updated.`;
      } catch (e) {
        notice = "That file isn't a Secret Feeds log. Use the file made by Save a copy.";
      }
      input.value = '';
      L.render(); window.renderScores(true);
    };
    reader.readAsText(file);
  };

  document.addEventListener('DOMContentLoaded', () => {
    setupBookmark();
    fromBookmark();
    window.renderScores(true);
    // Enter in a number box saves that row.
    $('tab-scores').addEventListener('keydown', ev => {
      if (ev.key !== 'Enter' || !ev.target.classList || !ev.target.classList.contains('num')) return;
      const row = ev.target.closest('.score-row');
      if (row) { ev.preventDefault(); ev.stopPropagation(); window.saveScore(row.dataset.id); }
    });
  });

  // For the page's own checks.
  window.sfScores = { parseCount, estimate, rate, verdict, contained, postedAt };
})();
