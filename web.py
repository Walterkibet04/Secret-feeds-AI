import os
import threading
import logging
from flask import Flask, request, jsonify, render_template_string, send_from_directory
from dotenv import load_dotenv
from generator import (
    call_ai, FORMATS, pick_format, build_rewrite_prompt,
    build_thread_prompt, build_summary_prompt, build_headline_prompt, retry_prompt,
    QUOTE_ANGLES, pick_angle, build_quote_prompt, build_caption_prompt,
    build_speaker_prompt,
)
from checks import (
    check_post, clean_text, clean_pasted, unwrap_quotes,
    word_overlap, overlap_warnings, too_similar,
)
import quotes
import openings
import world_facts

load_dotenv()

log = logging.getLogger(__name__)
app = Flask(__name__)

HTML = """<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="UTF-8">
<meta name="viewport" content="width=device-width, initial-scale=1.0">
<title>Secret Feeds — Tools</title>
<link rel="icon" type="image/png" href="/favicon.png">
<style>
  @import url('https://fonts.googleapis.com/css2?family=Syne:wght@700;800&family=Inter:wght@400;500;600;700;800&display=swap');
  * { box-sizing: border-box; margin: 0; padding: 0; }
  :root {
    /* Light theme taken from the Secret Feeds logo */
    --bg: #FFF6F0; --surface: #FFFFFF; --field: #FFFCFA; --border: #F1DDD1; --border-strong: #E8CBBB;
    --brand: #FF4500;            /* logo orange: fills, borders, focus */
    --accent: #D93A00;           /* darker orange for small text, readable on white */
    --accent-soft: #FFF0E8;      /* tinted backgrounds */
    --line: #FF9A73;             /* logo divider line */
    --text: #1A1A1A; --muted: #75655D;
    --green: #15803D;
    --warn-bg: #FFF8E6; --warn-border: #F3D68C; --warn-text: #7A4B00;
    --err-bg: #FEEDE9; --err-border: #F7C3B7; --err-text: #B42318;
  }
  body { background: radial-gradient(circle at 50% -10%, #FFFFFF 0%, var(--bg) 55%) fixed; background-color: var(--bg); color: var(--text); font-family: 'Inter', sans-serif; min-height: 100vh; }
  header {
    border-bottom: 1px solid var(--border); padding: 10px 24px;
    display: flex; align-items: center; justify-content: space-between; gap: 12px;
    position: sticky; top: 0; background: rgba(255,255,255,0.92); backdrop-filter: blur(8px); z-index: 10;
  }
  .logo { height: 60px; width: auto; display: block; }
  .dot { width:7px;height:7px;border-radius:50%;background:var(--green);box-shadow:0 0 0 3px rgba(21,128,61,0.15);display:inline-block;margin-right:6px; }
  .status { font-size: 0.73rem; color: var(--muted); white-space: nowrap; }
  nav { display: flex; gap: 6px; }
  .nav-btn { padding: 7px 16px; border-radius: 999px; font-size: 0.78rem; font-weight: 600; cursor: pointer; border: 1px solid var(--border); background: var(--surface); color: var(--muted); transition: all 0.2s; font-family: 'Inter', sans-serif; white-space: nowrap; }
  .nav-btn:hover { border-color: var(--line); color: var(--accent); }
  .nav-btn.active { border-color: var(--brand); color: var(--accent); background: var(--accent-soft); }
  main { max-width: 680px; margin: 0 auto; padding: 32px 20px 48px; }
  .tab { display: none; }
  .tab.active { display: block; }
  .page-title { font-family: 'Syne', sans-serif; font-size: 1.6rem; font-weight: 800; margin-bottom: 6px; color: var(--text); }
  .page-sub { color: var(--muted); font-size: 0.88rem; margin-bottom: 20px; line-height: 1.55; }
  .card { background: var(--surface); border: 1px solid var(--border); border-radius: 14px; padding: 20px; margin-bottom: 14px; box-shadow: 0 1px 2px rgba(120,60,20,0.04), 0 6px 20px rgba(120,60,20,0.05); }
  label { display:block; font-size:0.7rem; font-weight:600; text-transform:uppercase; letter-spacing:0.08em; color:var(--muted); margin-bottom:8px; }
  textarea { width: 100%; background: var(--field); border: 1px solid var(--border-strong); border-radius: 10px; color: var(--text); font-family: 'Inter', sans-serif; font-size: 0.92rem; padding: 11px 13px; outline: none; resize: vertical; min-height: 110px; line-height: 1.6; transition: border-color 0.2s, box-shadow 0.2s; }
  textarea::placeholder { color: #A8978E; }
  textarea:focus { border-color: var(--brand); box-shadow: 0 0 0 3px rgba(255,69,0,0.12); }
  textarea.tall { min-height: 160px; }
  .char-count { text-align: right; font-size: 0.7rem; color: var(--muted); margin-top: 5px; }
  .char-count.over { color: var(--err-text); font-weight: 600; }

  /* Toggle */
  .toggle-row { display: flex; align-items: center; gap: 10px; margin-top: 14px; margin-bottom: 2px; }
  .toggle-label { font-size: 0.8rem; color: var(--muted); }
  .toggle { position: relative; display: inline-block; width: 40px; height: 22px; flex-shrink: 0; }
  .toggle input { opacity: 0; width: 0; height: 0; }
  .slider { position: absolute; cursor: pointer; top: 0; left: 0; right: 0; bottom: 0; background: #EADCD3; border-radius: 22px; transition: .3s; border: 1px solid var(--border-strong); }
  .slider:before { position: absolute; content: ""; height: 16px; width: 16px; left: 2px; bottom: 2px; background: #FFFFFF; border-radius: 50%; transition: .3s; box-shadow: 0 1px 2px rgba(0,0,0,0.2); }
  input:checked + .slider { background: var(--brand); border-color: var(--brand); }
  input:checked + .slider:before { transform: translateX(18px); }
  .toggle input:focus-visible + .slider { box-shadow: 0 0 0 3px rgba(255,69,0,0.25); }

  .btn { width: 100%; padding: 12px; border: none; border-radius: 10px; margin-top: 12px; font-family: 'Syne', sans-serif; font-size: 0.9rem; font-weight: 800; letter-spacing: 0.05em; cursor: pointer; background: linear-gradient(135deg, var(--brand), var(--accent)); color: #fff; transition: opacity 0.2s, box-shadow 0.2s; box-shadow: 0 4px 14px rgba(255,69,0,0.25); }
  .btn:hover { box-shadow: 0 6px 18px rgba(255,69,0,0.32); }
  .btn:disabled { opacity: 0.45; cursor: not-allowed; box-shadow: none; }
  .btn:active { transform: scale(0.98); }
  .result-card { background: var(--surface); border: 1px solid var(--border); border-left: 3px solid var(--brand); border-radius: 12px; padding: 18px; margin-top: 14px; display: none; box-shadow: 0 6px 20px rgba(120,60,20,0.05); }
  .result-label { font-size: 0.7rem; font-weight: 600; text-transform: uppercase; letter-spacing: 0.08em; color: var(--accent); margin-bottom: 10px; }
  .result-text { font-size: 0.95rem; line-height: 1.7; color: var(--text); white-space: pre-wrap; }

  /* Thread result */
  .thread-container { display: none; margin-top: 14px; }
  .thread-post { background: var(--surface); border: 1px solid var(--border); border-left: 3px solid var(--brand); border-radius: 12px; padding: 18px; margin-bottom: 10px; box-shadow: 0 6px 20px rgba(120,60,20,0.05); }
  .thread-post-label { font-size: 0.7rem; font-weight: 600; text-transform: uppercase; letter-spacing: 0.08em; color: var(--accent); margin-bottom: 8px; }
  .thread-post-text { font-size: 0.95rem; line-height: 1.7; color: var(--text); white-space: pre-wrap; margin-bottom: 10px; }
  .thread-connector { text-align: center; color: var(--muted); font-size: 0.8rem; margin: 2px 0 10px; }

  .result-meta { display: flex; align-items: center; justify-content: space-between; margin-top: 10px; }
  .result-chars { font-size: 0.7rem; color: var(--muted); }
  .copy-btn { padding: 6px 14px; border-radius: 999px; font-size: 0.75rem; font-weight: 600; cursor: pointer; border: 1px solid var(--border-strong); background: var(--surface); color: var(--text); transition: all 0.2s; font-family: 'Inter', sans-serif; }
  .copy-btn:hover { border-color: var(--brand); color: var(--accent); }
  .copy-btn.copied { color: var(--green); border-color: var(--green); }
  .error { background: var(--err-bg); border: 1px solid var(--err-border); border-radius: 10px; padding: 11px 14px; font-size: 0.83rem; color: var(--err-text); margin-top: 12px; display: none; }
  .spinner { display:none; text-align:center; padding: 14px 0; color: var(--muted); font-size: 0.83rem; }
  .tip { background: var(--accent-soft); border: 1px solid #F8D8C8; border-radius: 10px; padding: 11px 14px; font-size: 0.8rem; color: #5A4A42; line-height: 1.6; margin-bottom: 18px; }
  .tip strong { color: var(--accent); }
  .tip ul { margin: 6px 0 0 18px; }
  .tip li { margin-bottom: 3px; }

  /* Format picker */
  .fmt-row { display: flex; flex-wrap: wrap; gap: 6px; margin-top: 14px; }
  .fmt-btn { padding: 6px 12px; border-radius: 999px; font-size: 0.75rem; font-weight: 600; cursor: pointer; border: 1px solid var(--border-strong); background: var(--surface); color: var(--muted); transition: all 0.2s; font-family: 'Inter', sans-serif; }
  .fmt-btn:hover { border-color: var(--line); color: var(--accent); }
  .fmt-btn.active { border-color: var(--brand); color: #fff; background: var(--brand); }
  .fmt-hint { font-size: 0.72rem; color: var(--muted); margin-top: 7px; line-height: 1.5; }
  .fmt-off { opacity: 0.4; pointer-events: none; }

  /* Warnings from checks.py */
  .warnings { display: none; margin-top: 10px; padding: 10px 12px; border-radius: 10px; background: var(--warn-bg); border: 1px solid var(--warn-border); color: var(--warn-text); font-size: 0.78rem; line-height: 1.55; }
  .warnings ul { margin: 4px 0 0 16px; }
  .note { font-size: 0.75rem; color: var(--muted); margin-top: 8px; }
  .overlap { font-size: 0.74rem; margin-top: 8px; color: var(--green); font-weight: 500; }
  .overlap.high { color: var(--warn-text); }

  /* Result actions */
  .actions { display: flex; gap: 6px; flex-wrap: wrap; justify-content: flex-end; }
  .posted-btn.posted { color: var(--green); border-color: var(--green); background: #F0FAF3; }

  /* Pacing bar and posting log */
  .pace-bar { background: var(--surface); border: 1px solid var(--border); border-radius: 12px; padding: 10px 14px; margin-bottom: 20px; font-size: 0.78rem; color: var(--muted); }
  .pace-row { display: flex; flex-wrap: wrap; align-items: center; gap: 4px 8px; }
  .pace b { color: var(--text); }
  .pace.warn, .pace.warn b { color: var(--warn-text); }
  .pace.bad, .pace.bad b { color: var(--err-text); font-weight: 600; }
  .pace-msg { margin-top: 6px; color: var(--warn-text); line-height: 1.5; }
  .sep { color: var(--border-strong); }
  .link-btn { background: none; border: none; color: var(--accent); font: inherit; font-weight: 600; cursor: pointer; padding: 0 2px; }
  .link-btn:hover { text-decoration: underline; }
  .log-panel { background: var(--surface); border: 1px solid var(--border); border-radius: 12px; padding: 10px 14px; margin: -12px 0 20px; }
  .log-item { display: flex; gap: 10px; align-items: baseline; padding: 6px 0; border-bottom: 1px solid var(--border); font-size: 0.8rem; }
  .log-time { color: var(--muted); font-variant-numeric: tabular-nums; }
  .log-kind { font-size: 0.66rem; text-transform: uppercase; letter-spacing: 0.06em; color: var(--accent); min-width: 38px; }
  .log-text { flex: 1; color: var(--text); overflow-wrap: anywhere; }
  .log-foot { display: flex; justify-content: space-between; align-items: center; padding-top: 8px; }

  /* Bookmarklets */
  .bm-row { display: flex; gap: 8px; flex-wrap: wrap; margin-top: 8px; }
  .bm { display: inline-block; padding: 7px 14px; border-radius: 999px; background: var(--brand); color: #fff; font-weight: 700; font-size: 0.78rem; text-decoration: none; cursor: grab; }

  /* Image card window */
  body.modal-open { overflow: hidden; }
  .modal { position: fixed; inset: 0; background: rgba(40,20,10,0.45); display: flex; align-items: center; justify-content: center; padding: 16px; z-index: 50; }
  .modal[hidden] { display: none; }
  .modal-box { background: var(--surface); border-radius: 16px; padding: 18px; width: min(720px, 100%); max-height: calc(100vh - 32px); overflow: auto; box-shadow: 0 20px 60px rgba(60,20,0,0.25); }
  .modal-head { display: flex; justify-content: space-between; align-items: center; margin-bottom: 10px; }
  .icon-btn { background: none; border: 1px solid var(--border); border-radius: 999px; width: 32px; height: 32px; cursor: pointer; color: var(--muted); font-size: 0.9rem; }
  #card-canvas { max-width: 100%; max-height: 58vh; width: auto; height: auto; display: block; margin: 12px auto; border-radius: 10px; border: 1px solid var(--border); }
  .modal-actions { display: flex; gap: 8px; flex-wrap: wrap; }
  .modal-actions .btn { width: auto; flex: 1; margin-top: 0; padding: 10px 14px; font-size: 0.8rem; }
  .btn.secondary { background: var(--surface); color: var(--accent); border: 1px solid var(--brand); box-shadow: none; }

  /* Paste shortcut at the top of each tab, and the "Post on X" link beside Copy */
  .paste-btn { margin: 0 0 12px; }
  .paste-msg { margin: -4px 0 12px; color: var(--warn-text); line-height: 1.5; }
  a.copy-btn { display: inline-block; text-decoration: none; line-height: normal; }
  .x-btn { border-color: var(--brand); color: var(--accent); }
  .x-btn:hover { background: var(--accent-soft); }
  .posted-btn.nudge { border-color: var(--brand); color: var(--accent); background: var(--accent-soft); }

  /* Photo tab */
  .field { margin-top: 14px; }
  .field label { margin-bottom: 6px; }
  .grid2 { display: grid; grid-template-columns: 1fr 1fr; gap: 12px; }
  input[type=text], input[type=date], select { width: 100%; background: var(--field); border: 1px solid var(--border-strong); border-radius: 10px; color: var(--text); font-family: 'Inter', sans-serif; font-size: 0.9rem; padding: 10px 12px; outline: none; }
  input[type=text]:focus, input[type=date]:focus, select:focus { border-color: var(--brand); box-shadow: 0 0 0 3px rgba(255,69,0,0.12); }
  input[type=range] { width: 100%; accent-color: var(--brand); }
  .drop { display: flex; align-items: center; justify-content: center; text-align: center; min-height: 110px; border: 2px dashed var(--border-strong); border-radius: 12px; background: var(--field); color: var(--muted); font-size: 0.88rem; cursor: pointer; padding: 14px; transition: border-color 0.2s, background 0.2s; }
  .drop:hover, .drop.over { border-color: var(--brand); background: var(--accent-soft); color: var(--accent); }
  .drop input { position: absolute; width: 1px; height: 1px; opacity: 0; }
  .range-row { display: flex; align-items: center; gap: 10px; }
  .range-row span { font-size: 0.78rem; color: var(--muted); min-width: 40px; text-align: right; font-variant-numeric: tabular-nums; }
  #photo-canvas { max-width: 100%; max-height: 62vh; width: auto; height: auto; display: block; margin: 0 auto 10px; border-radius: 10px; cursor: crosshair; background: #F3E6DD; }
  .note-bad { color: var(--err-text); }
  [hidden] { display: none !important; }
  .fineprint { font-size: 0.72rem; color: var(--muted); margin-top: 8px; line-height: 1.5; }
  label.check { display: flex; gap: 8px; align-items: flex-start; text-transform: none; letter-spacing: 0; font-weight: 500; font-size: 0.8rem; color: var(--text); margin: 10px 0 0; cursor: pointer; line-height: 1.45; }
  label.check input { margin-top: 3px; accent-color: var(--brand); flex: none; }
  .finder-out { margin-top: 12px; }
  .finder-status { font-size: 0.82rem; line-height: 1.5; padding: 10px 12px; border-radius: 10px; }
  .finder-status.ok { background: #F0FAF3; border: 1px solid #BFE5CB; color: var(--green); }
  .finder-status.warn { background: var(--warn-bg); border: 1px solid var(--warn-border); color: var(--warn-text); }
  #qc-caption-status { margin-top: 12px; background: var(--field); border: 1px solid var(--border); color: var(--muted); }
  #qc-caption-status.ok { background: #F0FAF3; border-color: #BFE5CB; color: var(--green); }
  #qc-caption-status.warn { background: var(--warn-bg); border-color: var(--warn-border); color: var(--warn-text); }
  #qc-caption-status .link-btn { font-size: inherit; }
  .option-btn { display: block; width: 100%; text-align: left; margin-top: 8px; padding: 9px 12px; border-radius: 10px; border: 1px solid var(--border-strong); background: var(--surface); color: var(--text); font: inherit; font-size: 0.84rem; line-height: 1.45; cursor: pointer; }
  .option-btn:hover { border-color: var(--brand); background: var(--accent-soft); }
  .option-btn.switch-btn { border-color: var(--brand); color: var(--accent); font-weight: 600; }
  .finder-photo { display: flex; gap: 12px; align-items: center; margin-top: 12px; padding: 10px 12px; border: 1px solid var(--border); border-radius: 12px; background: var(--field); font-size: 0.78rem; color: var(--muted); line-height: 1.5; }
  .finder-photo img { width: 64px; height: 64px; object-fit: cover; object-position: top; border-radius: 10px; flex: none; background: #F3E6DD; }
  .finder-who { color: var(--text); font-weight: 600; }
  .finder-acts { display: flex; gap: 12px; flex-wrap: wrap; margin-top: 2px; }
  .finder-photo a, #qc-find-links a { color: var(--accent); font-weight: 600; }
  .note-warn { color: var(--warn-text); }
  .gallery { margin-top: 10px; padding: 12px; border: 1px solid var(--border); border-radius: 12px; background: var(--field); }
  .gallery-head { font-size: 0.78rem; color: var(--muted); line-height: 1.5; margin-bottom: 10px; }
  .gallery-grid { display: grid; grid-template-columns: repeat(auto-fill, minmax(92px, 1fr)); gap: 8px; }
  .thumb { padding: 0; border: 2px solid transparent; border-radius: 10px; background: #F3E6DD; cursor: pointer; aspect-ratio: 1; overflow: hidden; }
  .thumb img { width: 100%; height: 100%; object-fit: cover; display: block; }
  .thumb:hover { border-color: var(--border-strong); }
  .thumb.on { border-color: var(--brand); box-shadow: 0 0 0 2px var(--accent-soft); }
  .gallery-more { margin-top: 10px; width: 100%; }
  .zoom-row { display: flex; align-items: center; gap: 10px; margin: 0 0 8px; }
  .zoom-row label { margin: 0; flex: none; }
  .zoom-row input[type=range] { flex: 1; min-width: 0; accent-color: var(--brand); }
  .zoom-val { font-size: 0.75rem; color: var(--muted); width: 3.2em; text-align: right; flex: none; }
  #photo-canvas.movable { cursor: grab; touch-action: none; }
  #photo-canvas.movable:active { cursor: grabbing; }

  /* Three openings */
  .openings { display: none; margin-top: 14px; }
  .opening-card { background: var(--surface); border: 1px solid var(--border); border-radius: 12px; padding: 14px 16px; margin-bottom: 10px; box-shadow: 0 6px 20px rgba(120,60,20,0.05); }
  .opening-card.picked { border-color: var(--brand); box-shadow: 0 0 0 3px var(--accent-soft); }
  .opening-label { font-size: 0.7rem; font-weight: 600; text-transform: uppercase; letter-spacing: 0.08em; color: var(--accent); margin-bottom: 6px; }
  .opening-text { font-size: 0.93rem; line-height: 1.65; color: var(--text); white-space: pre-wrap; }
  .opening-foot { display: flex; align-items: center; justify-content: space-between; gap: 10px; margin-top: 10px; }
  .opening-foot .copy-btn { white-space: nowrap; flex: none; }

  /* Scores tab */
  .score-row { padding: 12px 0; border-bottom: 1px solid var(--border); }
  .score-row:first-child { padding-top: 0; }
  .score-row:last-child { border-bottom: none; padding-bottom: 0; }
  .score-head { display: flex; flex-wrap: wrap; align-items: center; gap: 6px; font-size: 0.74rem; margin-bottom: 5px; }
  .chip { display: inline-block; padding: 2px 8px; border-radius: 999px; font-size: 0.68rem; font-weight: 600; background: var(--accent-soft); color: #5A4A42; white-space: nowrap; }
  .chip.good { background: #E7F6EC; color: var(--green); }
  .chip.mid { background: var(--warn-bg); color: var(--warn-text); }
  .chip.low { background: var(--err-bg); color: var(--err-text); }
  .chip.early { background: #F1ECE8; color: var(--muted); }
  .score-text { font-size: 0.86rem; line-height: 1.5; color: var(--text); overflow-wrap: anywhere; }
  .score-form { display: flex; flex-wrap: wrap; align-items: center; gap: 8px; margin-top: 8px; }
  input.num { width: 92px; padding: 8px 10px; font-size: 0.88rem; }
  select.img-pick { width: auto; min-width: 132px; padding: 8px 10px; font-size: 0.82rem; }
  .score-form .link-btn, .score-nums .link-btn { font-size: 0.78rem; }
  .score-nums { font-size: 0.8rem; color: var(--muted); margin-top: 6px; }
  .score-nums b { color: var(--text); font-size: 0.95rem; }
  .score-sum { font-size: 0.87rem; line-height: 1.6; color: var(--text); }
  .score-best { margin: 8px 0 0 18px; font-size: 0.83rem; line-height: 1.7; color: #5A4A42; }
  .score-top { font-size: 0.83rem; line-height: 1.5; padding: 5px 0; color: #5A4A42; overflow-wrap: anywhere; }
  .score-top b { color: var(--text); margin-right: 6px; }
  .score-more { display: block; margin-top: 10px; }
  .stat { margin-top: 18px; }
  .stat-title { font-size: 0.7rem; font-weight: 600; text-transform: uppercase; letter-spacing: 0.08em; color: var(--accent); margin-bottom: 6px; }
  .stat-row { display: grid; grid-template-columns: minmax(104px, 1.3fr) 2fr 46px 58px; align-items: center; gap: 10px; padding: 4px 0; font-size: 0.8rem; }
  .stat-row.thin { opacity: 0.45; }
  .stat-name { overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
  .stat-bar { height: 8px; background: #F3E6DD; border-radius: 99px; overflow: hidden; }
  .stat-bar i { display: block; height: 100%; background: var(--brand); border-radius: 99px; }
  .stat-val { text-align: right; font-weight: 600; font-variant-numeric: tabular-nums; }
  .stat-n { color: var(--muted); font-size: 0.72rem; text-align: right; white-space: nowrap; }

  /* Phones: logo and status on one row, tabs on the next */
  @media (max-width: 600px) {
    header { flex-wrap: wrap; padding: 8px 16px; }
    .logo { height: 48px; }
    nav { order: 3; width: 100%; }
    nav { gap: 4px; overflow-x: auto; scrollbar-width: none; -webkit-overflow-scrolling: touch; }
    nav::-webkit-scrollbar { display: none; }
    .nav-btn { flex: 1 0 auto; padding: 7px 12px; font-size: 0.76rem; }
    .grid2 { grid-template-columns: 1fr; }
    .actions .copy-btn { padding: 6px 10px; }
    main { padding: 24px 16px 40px; }
    .stat-row { grid-template-columns: minmax(88px, 1.2fr) 1.4fr 44px 54px; gap: 8px; }
    input.num { width: 84px; }
  }
</style>
</head>
<body>
<header>
  <img class="logo" src="/logo.png" alt="Secret Feeds" width="85" height="60">
  <nav>
    <button class="nav-btn active" id="nav-rewrite" onclick="switchTab('rewrite')">Rewrite</button>
    <button class="nav-btn" id="nav-quote" onclick="switchTab('quote')">Quote</button>
    <button class="nav-btn" id="nav-headline" onclick="switchTab('headline')">Headline</button>
    <button class="nav-btn" id="nav-summarise" onclick="switchTab('summarise')">Summarise</button>
    <button class="nav-btn" id="nav-photo" onclick="switchTab('photo')">Photo</button>
    <button class="nav-btn" id="nav-scores" onclick="switchTab('scores')">Scores</button>
  </nav>
  <span><span class="dot"></span><span class="status">Live</span></span>
</header>

<main>
  <div class="pace-bar" id="pace-bar"></div>
  <div class="log-panel" id="log-panel" hidden><div id="log-list"></div></div>

  <!-- REWRITE TAB -->
  <div class="tab active" id="tab-rewrite">
    <div class="page-title">Rewrite</div>
    <p class="page-sub">Paste any news tweet or quote. Direct quotes are kept exactly — news facts are rewritten in the Secret Feeds voice.</p>
    <div class="tip">
      <strong>Smart detection:</strong> If you paste a direct quote (e.g. <em>Rubio: "Our policy is an eye for an eye"</em>), it's kept word-for-word. News facts are rewritten in a fresh voice. <strong>Auto</strong> rotates between formats so your timeline doesn't repeat the same shape every post.
    </div>
    <div class="card">
      <button class="btn secondary paste-btn" type="button" id="rewrite-paste-btn" onclick="pasteAndRun('rewrite', 4000, doRewrite)">Paste and rewrite</button>
      <div class="note paste-msg" id="rewrite-paste-msg" style="display:none"></div>
      <label>Original Tweet or Quote</label>
      <textarea id="rewrite-input" placeholder='Paste a news tweet or direct quote...' oninput="countChars('rewrite-input','rewrite-count',4000)"></textarea>
      <div class="char-count" id="rewrite-count">0 / 4000</div>

      <div class="fmt-row" id="fmt-row">
        <button class="fmt-btn active" data-format="auto" onclick="pickFormat(this)">Auto (mix it up)</button>
        {% for key, f in formats.items() %}
        <button class="fmt-btn" data-format="{{ key }}" onclick="pickFormat(this)">{{ f.label }}</button>
        {% endfor %}
      </div>
      <div class="fmt-hint" id="fmt-hint">Most posts should be straight news or news + context. Use a question when the story has a real open question.</div>

      <div class="toggle-row">
        <label class="toggle">
          <input type="checkbox" id="thread-toggle" onchange="toggleThread(this)">
          <span class="slider"></span>
        </label>
        <span class="toggle-label">Add a follow-up reply (only your followers see replies; Post 1 must stand alone)</span>
      </div>

      <button class="btn" id="rewrite-btn" onclick="doRewrite()">Rewrite for Secret Feeds</button>
      <button class="btn secondary" type="button" id="openings-btn" onclick="doOpenings()">Three openings to choose from</button>
      <div class="fmt-hint">Three openings writes the same story three ways, each with a different first line. Use the one you would stop scrolling for.</div>
    </div>
    <div class="spinner" id="rewrite-spinner">⏳ Writing...</div>
    <div class="error" id="rewrite-error"></div>

    <!-- Three openings to pick from -->
    <div class="openings" id="openings-result"><div id="openings-list"></div></div>

    <!-- Single post result -->
    <div class="result-card" id="rewrite-result">
      <div class="result-label" id="rewrite-label">Rewritten Post</div>
      <div class="result-text" id="rewrite-output"></div>
      <div class="result-meta">
        <span class="result-chars" id="rewrite-chars"></span>
        <div class="actions">
          <button class="copy-btn" onclick="copyText('rewrite-output', this)">Copy</button>
          <a class="copy-btn x-btn" href="https://x.com/intent/post" target="_blank" rel="noopener" onclick="return postOnX('rewrite-output', this)">Post on X</a>
          <button class="copy-btn" onclick="openCard('rewrite-output')">Image</button>
          <button class="copy-btn posted-btn" onclick="markPosted('rewrite-output', 'post', this)">Mark as posted</button>
        </div>
      </div>
      <div class="note" id="rewrite-note" style="display:none"></div>
      <div class="overlap" id="rewrite-overlap"></div>
      <div class="warnings" id="rewrite-warnings"></div>
    </div>

    <!-- Thread result -->
    <div class="thread-container" id="thread-result">
      <div class="thread-post">
        <div class="thread-post-label">Post 1 — What everyone sees</div>
        <div class="thread-post-text" id="thread-post1"></div>
        <div class="result-meta">
          <span class="result-chars" id="thread-chars1"></span>
          <div class="actions">
          <button class="copy-btn" onclick="copyText('thread-post1', this)">Copy</button>
          <a class="copy-btn x-btn" href="https://x.com/intent/post" target="_blank" rel="noopener" onclick="return postOnX('thread-post1', this)">Post on X</a>
          <button class="copy-btn" onclick="openCard('thread-post1')">Image</button>
          <button class="copy-btn posted-btn" onclick="markPosted('thread-post1', 'post', this)">Mark as posted</button>
        </div>
        </div>
        <div class="overlap" id="thread-overlap"></div>
        <div class="note" id="thread-note" style="display:none"></div>
        <div class="warnings" id="thread-warnings1"></div>
      </div>
      <div class="thread-connector">↓ reply to your own post</div>
      <div class="thread-post">
        <div class="thread-post-label">Post 2 — Reply (followers only)</div>
        <div class="thread-post-text" id="thread-post2"></div>
        <div class="result-meta">
          <span class="result-chars" id="thread-chars2"></span>
          <div class="actions">
          <button class="copy-btn" onclick="copyText('thread-post2', this)">Copy</button>
          <button class="copy-btn posted-btn" onclick="markPosted('thread-post2', 'reply', this)">Mark as posted</button>
        </div>
        </div>
        <div class="warnings" id="thread-warnings2"></div>
      </div>
    </div>

    <div class="tip" style="margin-top:18px">
      <strong>Before you post</strong> (from X's published ranking code)
      <ul>
        <li>Post fast. For You never shows posts older than 48 hours.</li>
        <li>Media flagged as graphic violence is dropped for non-followers. Describe it, or use a non-graphic image.</li>
        <li>Attribute every claim. A predicted report costs a post more than any other action.</li>
        <li>Don't re-upload other accounts' videos or photos. Media removed for copyright (DMCA) takes the post out of For You. Use your own image, or quote-post the original.</li>
        <li>Check names and titles. Heads of state and government come from Wikipedia's list of current leaders, re-read every six hours; add ministers and anyone else you cover often to <em>current_facts.txt</em>.</li>
      </ul>
    </div>
  </div>

  <!-- SUMMARISE TAB -->
  <div class="tab" id="tab-summarise">
    <div class="page-title">Summarise</div>
    <p class="page-sub">Paste a long tweet, thread, or article. Get a single punchy tweet with all key facts.</p>
    <div class="tip">
      <strong>How it works:</strong> Picks the 2-3 most important facts and condenses into one clear tweet in Secret Feeds voice.
    </div>
    <div class="card">
      <button class="btn secondary paste-btn" type="button" id="summarise-paste-btn" onclick="pasteAndRun('summarise', 10000, doSummarise)">Paste and summarise</button>
      <div class="note paste-msg" id="summarise-paste-msg" style="display:none"></div>
      <label>Content to Summarise</label>
      <textarea class="tall" id="summarise-input" placeholder="Paste a long tweet, thread, or article text here..." oninput="countChars('summarise-input','summarise-count',10000)"></textarea>
      <div class="char-count" id="summarise-count">0 / 10000</div>
      <button class="btn" id="summarise-btn" onclick="doSummarise()">Summarise</button>
    </div>
    <div class="spinner" id="summarise-spinner">⏳ Summarising...</div>
    <div class="error" id="summarise-error"></div>
    <div class="result-card" id="summarise-result">
      <div class="result-label">Summary Tweet</div>
      <div class="result-text" id="summarise-output"></div>
      <div class="result-meta">
        <span class="result-chars" id="summarise-chars"></span>
        <div class="actions">
          <button class="copy-btn" onclick="copyText('summarise-output', this)">Copy</button>
          <a class="copy-btn x-btn" href="https://x.com/intent/post" target="_blank" rel="noopener" onclick="return postOnX('summarise-output', this)">Post on X</a>
          <button class="copy-btn" onclick="openCard('summarise-output')">Image</button>
          <button class="copy-btn posted-btn" onclick="markPosted('summarise-output', 'post', this)">Mark as posted</button>
        </div>
      </div>
      <div class="overlap" id="summarise-overlap"></div>
      <div class="note" id="summarise-note" style="display:none"></div>
      <div class="warnings" id="summarise-warnings"></div>
    </div>
  </div>

  <!-- QUOTE TAB -->
  <div class="tab" id="tab-quote">
    <div class="page-title">Quote</div>
    <p class="page-sub">Paste a post you want to quote. Get a short take of your own to post on top of it.</p>
    <div class="tip">
      <strong>Why quote:</strong> a quote post counts as your own post, so X can show it to people who don't follow you. Reposts and replies only reach your followers. Your text is new, so there's no duplicate risk, and the original's author gets credit.
    </div>
    <div class="card">
      <button class="btn secondary paste-btn" type="button" id="quote-paste-btn" onclick="pasteAndRun('quote', 5000, doQuote)">Paste and write quote</button>
      <div class="note paste-msg" id="quote-paste-msg" style="display:none"></div>
      <label>Post to Quote</label>
      <textarea id="quote-input" placeholder="Paste the post you'll quote..." oninput="countChars('quote-input','quote-count',5000)"></textarea>
      <div class="char-count" id="quote-count">0 / 5000</div>
      <div class="fmt-row" id="angle-row">
        <button class="fmt-btn active" data-angle="auto" onclick="pickAngle(this)">Auto</button>
        <button class="fmt-btn" data-angle="context" onclick="pickAngle(this)">Context</button>
        <button class="fmt-btn" data-angle="question" onclick="pickAngle(this)">Question</button>
      </div>
      <div class="fmt-hint">Context adds one fact the original doesn't say. Question asks something both sides could answer.</div>
      <button class="btn" id="quote-btn" onclick="doQuote()">Write Quote Post</button>
    </div>
    <div class="spinner" id="quote-spinner">⏳ Writing...</div>
    <div class="error" id="quote-error"></div>
    <div class="result-card" id="quote-result">
      <div class="result-label" id="quote-label">Quote Post</div>
      <div class="result-text" id="quote-output"></div>
      <div class="result-meta">
        <span class="result-chars" id="quote-chars"></span>
        <div class="actions">
          <button class="copy-btn" onclick="copyText('quote-output', this)">Copy</button>
          <button class="copy-btn posted-btn" onclick="markPosted('quote-output', 'quote', this)">Mark as posted</button>
        </div>
      </div>
      <div class="note">On X: open the original post, tap Repost, choose Quote, paste this.</div>
      <div class="overlap" id="quote-overlap"></div>
      <div class="note" id="quote-note" style="display:none"></div>
      <div class="warnings" id="quote-warnings"></div>
    </div>
  </div>

  <!-- HEADLINE TAB -->
  <div class="tab" id="tab-headline">
    <div class="page-title">Headline</div>
    <p class="page-sub">Paste any tweet or news text. Get a short punchy breaking news headline.</p>
    <div class="tip">
      <strong>Example:</strong> 🇺🇸🇮🇷 US forces target Iranian air defence systems in overnight strikes
    </div>
    <div class="card">
      <button class="btn secondary paste-btn" type="button" id="headline-paste-btn" onclick="pasteAndRun('headline', 5000, doHeadline)">Paste and make headline</button>
      <div class="note paste-msg" id="headline-paste-msg" style="display:none"></div>
      <label>Original Tweet or Text</label>
      <textarea id="headline-input" placeholder="Paste the tweet or news text here..." oninput="countChars('headline-input','headline-count',5000)"></textarea>
      <div class="char-count" id="headline-count">0 / 5000</div>
      <button class="btn" id="headline-btn" onclick="doHeadline()">Make Headline</button>
    </div>
    <div class="spinner" id="headline-spinner">⏳ Writing headline...</div>
    <div class="error" id="headline-error"></div>
    <div class="result-card" id="headline-result">
      <div class="result-label">Headline Tweet</div>
      <div class="result-text" id="headline-output"></div>
      <div class="result-meta">
        <span class="result-chars" id="headline-chars"></span>
        <div class="actions">
          <button class="copy-btn" onclick="copyText('headline-output', this)">Copy</button>
          <a class="copy-btn x-btn" href="https://x.com/intent/post" target="_blank" rel="noopener" onclick="return postOnX('headline-output', this)">Post on X</a>
          <button class="copy-btn" onclick="openCard('headline-output')">Image</button>
          <button class="copy-btn posted-btn" onclick="markPosted('headline-output', 'post', this)">Mark as posted</button>
        </div>
      </div>
      <div class="overlap" id="headline-overlap"></div>
      <div class="note" id="headline-note" style="display:none"></div>
      <div class="warnings" id="headline-warnings"></div>
    </div>
  </div>
  <!-- PHOTO TAB -->
  <div class="tab" id="tab-photo">
    <div class="page-title">Photo</div>
    <p class="page-sub">Add your logo and a credit to a photo, make a quote card (someone's photo with their exact words), or a reported card (their photo with the news in your words). It all happens in your browser: the photo is never uploaded.</p>
    <div class="card">
      <div class="fmt-row" id="photo-mode-row" style="margin:0 0 16px">
        <button class="fmt-btn active" data-value="photo">Photo + caption</button>
        <button class="fmt-btn" data-value="quote">Quote card</button>
        <button class="fmt-btn" data-value="reported">Reported card</button>
      </div>
      <div class="quote-only" hidden style="margin-bottom:18px">
        <label for="qc-paste-input">Paste the post or statement</label>
        <textarea id="qc-paste-input" maxlength="6000" style="min-height:90px" oninput="countChars('qc-paste-input', 'qc-paste-count', 6000)" placeholder="Paste a post from X or a news report. You get who is speaking, their exact words if the text contains them, and a free photo of them."></textarea>
        <div class="char-count" id="qc-paste-count">0 / 6000</div>
        <label class="check"><input type="checkbox" id="qc-own"> This is the speaker's own post or statement (from their account, a transcript or an official release), not a report about it</label>
        <button class="btn" id="qc-find-btn" onclick="findSpeaker()">Find their words and photo</button>
        <div class="error" id="qc-find-error"></div>
        <div class="finder-out" id="qc-find-out" hidden>
          <div class="finder-status" id="qc-find-status"></div>
          <div id="qc-find-options"></div>
          <div class="note" id="qc-find-reported" style="display:none"></div>
          <div class="note" id="qc-find-links" style="display:none"></div>
        </div>
        <div class="finder-photo" id="qc-photo-status" hidden></div>
        <div class="finder-status" id="qc-caption-status" hidden></div>
        <div class="gallery" id="qc-gallery" hidden></div>
        <div class="fmt-hint">On a quote card, only words that appear in your text, inside quotation marks or in the speaker's own post, go on the card. A headline like "Zelensky says Russia fired…" is a reporter's summary, so it has no exact words to take. The caption for X is written at the same time and sits under the card.</div>
      </div>
      <label for="photo-file">Photo</label>
      <label class="drop" id="photo-drop" for="photo-file" style="text-transform:none;letter-spacing:0;font-weight:500;margin:0">
        <input type="file" id="photo-file" accept="image/jpeg,image/png,image/webp,image/heic,image/heif">
        <span id="photo-drop-label">Choose a photo, or drop one here</span>
      </label>

      <div class="field">
        <label for="photo-source">Where is the photo from?</label>
        <select id="photo-source">
          <option value="own">I took it / Secret Feeds made it</option>
          <option value="handout">Official handout (government, army, ministry)</option>
          <option value="licensed">Licensed or Creative Commons</option>
          <option value="commons">Wikimedia Commons (found by the tool)</option>
          <option value="other">News agency or another account</option>
        </select>
        <div class="note" id="photo-source-note"></div>
      </div>

      <div class="grid2">
        <div class="field">
          <label for="photo-credit">Credit</label>
          <input type="text" id="photo-credit" maxlength="80" placeholder="Photo: name / organisation">
        </div>
        <div class="field photo-only">
          <label for="photo-place">Place</label>
          <input type="text" id="photo-place" maxlength="40" placeholder="e.g. Kyiv">
        </div>
      </div>
      <div class="grid2">
        <div class="field">
          <label for="photo-date" id="photo-date-label">Date taken</label>
          <input type="date" id="photo-date">
        </div>
        <div class="field photo-only">
          <label>Crop</label>
          <div class="fmt-row" id="photo-crop-row" style="margin-top:0">
            <button class="fmt-btn active" data-value="original">Original</button>
            <button class="fmt-btn" data-value="wide">16:9</button>
            <button class="fmt-btn" data-value="tall">4:5</button>
            <button class="fmt-btn" data-value="square">1:1</button>
          </div>
        </div>
      </div>
      <div class="quote-only" hidden>
        <div class="field reported-only" hidden>
          <label for="qc-headline">Headline</label>
          <textarea id="qc-headline" maxlength="160" style="min-height:70px" placeholder="e.g. Rubio calls Iran's demands absurd and outrageous"></textarea>
          <div class="char-count" id="qc-headline-count">0 / 160</div>
          <div class="note note-warn" id="qc-headline-check" style="display:none"></div>
          <div class="fmt-hint">Say what they said in your own words, like a news headline. No quote marks: on a news card those mean exact words. "Find" writes a suggestion from the post; check it says what they said and no more.</div>
        </div>
        <div class="field exact-only">
          <label for="qc-quote">Their exact words</label>
          <textarea id="qc-quote" maxlength="600" style="min-height:90px" placeholder="Paste the words exactly as they said or wrote them."></textarea>
          <div class="char-count" id="qc-quote-count">0 characters</div>
          <div class="note note-warn" id="qc-quote-check" style="display:none"></div>
          <div class="fmt-hint">Copy the words from the original post, transcript or video, never from memory. If you shorten a quote, cut at a sentence break and mark the cut with … A misquote is the fastest way to get reported and Community-Noted.</div>
        </div>
        <div class="grid2">
          <div class="field">
            <label for="qc-speaker">Who said it</label>
            <input type="text" id="qc-speaker" maxlength="60" placeholder="e.g. Donald Trump">
          </div>
          <div class="field">
            <label for="qc-title">Their title</label>
            <input type="text" id="qc-title" maxlength="60" placeholder="e.g. US President">
          </div>
        </div>
        <div class="grid2">
          <div class="field">
            <label for="qc-where">Where they said it (optional)</label>
            <input type="text" id="qc-where" maxlength="50" placeholder="e.g. on Truth Social, at a press briefing">
          </div>
          <div class="field">
            <label>Card size</label>
            <div class="fmt-row" id="qc-size-row" style="margin-top:0">
              <button class="fmt-btn active" data-value="square">Square 1:1</button>
              <button class="fmt-btn" data-value="tall">Tall 4:5</button>
            </div>
          </div>
        </div>
        <div class="field">
          <label>Layout</label>
          <div class="fmt-row" id="qc-panel-row" style="margin-top:0">
            <button class="fmt-btn active" data-value="light">Light panel</button>
            <button class="fmt-btn" data-value="dark">Dark panel</button>
            <button class="fmt-btn" data-value="side">Side by side</button>
          </div>
        </div>
        <div class="tip" style="margin:14px 0 0">
          <strong>Photos you can use:</strong> "Find" fills in a free photo from Wikimedia Commons with its credit, when one exists. Otherwise: official photos released by the White House, State House or ministries ("Official handout"); US federal government photos are generally public domain. Wikimedia Commons lists the licence for each photo. Don't use agency photos (Reuters, AP, AFP, Getty) or other outlets' graphics.
        </div>
      </div>

      <div class="field photo-only">
        <label for="photo-caption">Caption on the photo (optional)</label>
        <input type="text" id="photo-caption" maxlength="90" placeholder="Who or what, doing what. Present tense, e.g. Rescuers search a collapsed building">
        <div class="char-count" id="photo-caption-count">0 / 90</div>
      </div>

      <div class="field">
        <label>Logo position</label>
        <div class="fmt-row" id="photo-corner-row" style="margin-top:0">
          <button class="fmt-btn" data-value="tl">Top left</button>
          <button class="fmt-btn" data-value="tr">Top right</button>
          <button class="fmt-btn photo-only" data-value="bl">Bottom left</button>
          <button class="fmt-btn active photo-only" data-value="br">Bottom right</button>
        </div>
      </div>
      <div class="field">
        <label>Logo style</label>
        <div class="fmt-row" id="photo-style-row" style="margin-top:0">
          <button class="fmt-btn active" data-value="auto">Auto</button>
          <button class="fmt-btn" data-value="colour">Colour</button>
          <button class="fmt-btn" data-value="white">White</button>
          <button class="fmt-btn" data-value="plate">On a plate</button>
        </div>
        <div class="fmt-hint">Auto uses the white logo on dark areas and the colour logo on light ones.</div>
      </div>
      <div class="grid2">
        <div class="field">
          <label for="photo-size">Logo size</label>
          <div class="range-row"><input type="range" id="photo-size" min="6" max="22" value="14"><span id="photo-size-val">14%</span></div>
        </div>
        <div class="field">
          <label for="photo-opacity">Logo opacity</label>
          <div class="range-row"><input type="range" id="photo-opacity" min="40" max="100" value="90"><span id="photo-opacity-val">90%</span></div>
        </div>
      </div>
    </div>

    <div class="card" id="photo-preview-card" hidden>
      <canvas id="photo-canvas" aria-label="Preview of your photo"></canvas>
      <div class="zoom-row" id="photo-zoom-row">
        <label for="photo-zoom">Zoom</label>
        <input type="range" id="photo-zoom" min="100" max="300" step="5" value="100">
        <span class="zoom-val" id="photo-zoom-val">100%</span>
        <button class="link-btn" type="button" onclick="resetFrame()">Reset</button>
      </div>
      <div class="result-meta" style="margin-top:0">
        <span class="result-chars" id="photo-info"></span>
        <span class="result-chars" id="photo-frame-hint">Drag the photo to move it</span>
      </div>
      <div class="error" id="photo-export-note"></div>
      <div class="warnings" id="photo-warn"></div>
      <div class="modal-actions" style="margin-top:12px">
        <button class="btn photo-export" onclick="photoDownload()">Download</button>
        <button class="btn secondary photo-export" onclick="photoCopy(this)">Copy image</button>
        <button class="btn secondary photo-export" id="photo-share-btn" onclick="photoShare()" hidden>Share to X</button>
      </div>
      <div class="quote-only" hidden>
        <button class="btn secondary" id="qc-caption-btn" onclick="writeCardCaption()" style="margin-top:14px">Write caption for X</button>
        <div class="error" id="qc-caption-error"></div>
        <div class="result-card" id="qc-caption-result" style="border-left-width:3px">
          <div class="result-label">Caption</div>
          <div class="result-text" id="qc-caption-output"></div>
          <div class="result-meta">
            <span class="result-chars" id="qc-caption-chars"></span>
            <div class="actions">
              <button class="copy-btn" onclick="copyText('qc-caption-output', this)">Copy</button>
              <a class="copy-btn x-btn" href="https://x.com/intent/post" target="_blank" rel="noopener" onclick="return postOnX('qc-caption-output', this)">Post on X</a>
              <button class="copy-btn posted-btn" onclick="markPosted('qc-caption-output', 'post', this)">Mark as posted</button>
            </div>
          </div>
          <div class="note note-warn" id="qc-caption-stale" style="display:none">The card has changed since this caption was written. Press "Write the caption again".</div>
          <div class="note">Post on X opens X with this caption filled in. Add the card there: press Copy image first and paste it into the post, or attach the file you downloaded.</div>
          <div class="note" id="qc-caption-note" style="display:none"></div>
          <div class="warnings" id="qc-caption-warnings"></div>
        </div>
      </div>
      <div class="field">
        <label for="photo-alt">Alt text for X</label>
        <textarea id="photo-alt" maxlength="1000" style="min-height:70px" placeholder="Describe what's in the photo for people who can't see it: who, what, where. Don't start with 'Image of'."></textarea>
        <div class="result-meta">
          <span class="result-chars" id="photo-alt-count">0 / 1000</span>
          <button class="copy-btn" onclick="copyAlt(this)">Copy alt text</button>
        </div>
      </div>
      <p class="fineprint">Quote cards are 1080 px wide. Photos keep their size up to 2048 px on the long side. Saved as a JPEG under X's 5 MB limit. Location data (GPS) and other camera metadata are removed. On X, tap "+Alt" on the image to paste the alt text.</p>
    </div>
  </div>

  <!-- SCORES TAB -->
  <div class="tab" id="tab-scores">
    <div class="page-title">Scores</div>
    <p class="page-sub">About two hours after you post, enter the post's views and likes from X. You get its like rate, and over time which hours, formats and images are doing best.</p>
    <div class="tip">
      <strong>Why two hours:</strong> X gives a new post from an account under 50,000 followers a test run while it is under two hours old and has fewer than 200 Home views. It picks between those posts on likes per view, and starts each one at an assumed 1.5%. Aim for 2 likes per 100 views or better.
    </div>
    <div id="scores-inbox"></div>
    <div class="card">
      <label>Waiting for numbers</label>
      <div id="scores-waiting"></div>
    </div>
    <div class="card">
      <label>What's working</label>
      <div id="scores-insights"></div>
    </div>
    <div class="card">
      <label>Scored posts</label>
      <div id="scores-done"></div>
    </div>
    <div class="tip">
      <strong>One click from X</strong> (on a computer)
      <p style="margin-top:4px">Drag this button to your bookmarks bar. Open one of your posts on x.com and click the bookmark: its views and likes are saved here against the right post.</p>
      <div class="bm-row"><a class="bm bm-numbers" href="#">SF Numbers</a></div>
      <p style="margin-top:12px"><strong>On your phone:</strong> open the post on X, read off its views and likes, and type them in above.</p>
      <p style="margin-top:12px">The numbers are kept in this browser only, so your phone and your computer each have their own. To move them: <button class="link-btn" type="button" onclick="exportLog()">Save a copy</button> on one device, then <button class="link-btn" type="button" onclick="document.getElementById('scores-import').click()">Load a copy</button> on the other.</p>
      <input type="file" id="scores-import" accept="application/json,.json" hidden onchange="importLog(this)">
    </div>
  </div>

  <div class="tip" style="margin-top:28px">
    <strong>One click from X</strong> (on a computer)
    <p style="margin-top:4px">Drag a button to your browser's bookmarks bar. On x.com, select a post's text and click the bookmark: this page opens with the text in and starts writing.</p>
    <div class="bm-row">
      <a class="bm" data-tab="rewrite" href="#">SF Rewrite</a>
      <a class="bm" data-tab="quote" href="#">SF Quote</a>
      <a class="bm" data-tab="headline" href="#">SF Headline</a>
      <a class="bm" data-tab="photo" href="#">SF Quote card</a>
    </div>
    <p style="margin-top:12px"><strong>On your phone:</strong> on X, open a news account's profile, tap the bell and choose All posts, and X alerts you when it posts. Copy the post's text, open this page, tap <em>Paste and rewrite</em>, read the result, then tap <em>Post on X</em>. X opens with the text filled in and you press Post. About two hours later, open <em>Scores</em> and enter the post's views and likes.</p>
  </div>
</main>

<div class="modal" id="card-modal" hidden onclick="if(event.target===this)closeCard()">
  <div class="modal-box" role="dialog" aria-label="Image for your post">
    <div class="modal-head"><strong>Image for your post</strong><button class="icon-btn" onclick="closeCard()" aria-label="Close">✕</button></div>
    <div class="fmt-row" id="card-type-row" style="margin-top:0">
      <button class="fmt-btn active" data-type="headline" onclick="cardType(this)">Headline</button>
      <button class="fmt-btn" data-type="number" onclick="cardType(this)">Number</button>
      <button class="fmt-btn" data-type="map" onclick="cardType(this)">Map</button>
    </div>
    <div id="card-number-fields" hidden>
      <div class="fmt-row" id="card-figures" style="margin-top:10px"></div>
      <div class="fmt-hint" id="card-figures-note"></div>
      <div class="grid2">
        <div class="field">
          <label for="card-figure">Figure</label>
          <input type="text" id="card-figure" maxlength="18" autocomplete="off" placeholder="e.g. 12,000 or $4.2bn">
        </div>
        <div class="field">
          <label for="card-line">Line under it</label>
          <input type="text" id="card-line" maxlength="140" autocomplete="off" placeholder="What the figure is">
        </div>
      </div>
    </div>
    <div id="card-map-fields" hidden>
      <div class="field">
        <label for="card-country">Country to highlight</label>
        <select id="card-country"><option value="">Loading the map…</option></select>
      </div>
      <p class="fineprint" id="card-map-note"></p>
    </div>
    <div class="fmt-row">
      <button class="fmt-btn active" data-size="wide" onclick="cardSize(this)">Wide 16:9</button>
      <button class="fmt-btn" data-size="tall" onclick="cardSize(this)">Tall 4:5</button>
    </div>
    <canvas id="card-canvas"></canvas>
    <div class="modal-actions">
      <button class="btn" onclick="cardDownload()">Download</button>
      <button class="btn secondary" onclick="cardCopy(this)">Copy image</button>
      <button class="btn secondary" id="card-share-btn" onclick="cardShare()" hidden>Share to X</button>
    </div>
    <p class="note">Attach it to your post on X. Tall images usually fill more of the screen on phones.</p>
  </div>
</div>

<script>
function switchTab(name) {
  document.querySelectorAll('.tab').forEach(t => t.classList.remove('active'));
  document.querySelectorAll('.nav-btn').forEach(b => b.classList.remove('active'));
  document.getElementById('tab-' + name).classList.add('active');
  document.getElementById('nav-' + name).classList.add('active');
}

function countChars(inputId, countId, max) {
  const len = document.getElementById(inputId).value.length;
  const el = document.getElementById(countId);
  el.textContent = len + ' / ' + max;
  el.className = 'char-count' + (len > max ? ' over' : '');
}

function copyText(sourceId, btn) {
  const text = document.getElementById(sourceId).textContent;
  const orig = btn.textContent;
  if (navigator.clipboard && window.isSecureContext) {
    navigator.clipboard.writeText(text).then(() => flash(btn, orig));
  } else {
    const ta = document.createElement('textarea');
    ta.value = text; ta.style.position = 'fixed'; ta.style.opacity = '0';
    document.body.appendChild(ta); ta.focus(); ta.select();
    try { document.execCommand('copy'); flash(btn, orig); } catch(e) { btn.textContent = 'Select & Copy'; }
    document.body.removeChild(ta);
  }
}

function flash(btn, orig) {
  btn.textContent = 'Copied!'; btn.classList.add('copied');
  setTimeout(() => { btn.textContent = orig; btn.classList.remove('copied'); }, 2000);
}

let selectedFormat = 'auto';

function pickFormat(btn) {
  btn.parentElement.querySelectorAll('.fmt-btn').forEach(b => b.classList.remove('active'));
  btn.classList.add('active');
  selectedFormat = btn.dataset.format;
}

let selectedAngle = 'auto';

function pickAngle(btn) {
  btn.parentElement.querySelectorAll('.fmt-btn').forEach(b => b.classList.remove('active'));
  btn.classList.add('active');
  selectedAngle = btn.dataset.angle;
}

const FMT_HINT = 'Most posts should be straight news or news + context. Use a question when the story has a real open question.';

function toggleThread(box) {
  document.getElementById('fmt-row').classList.toggle('fmt-off', box.checked);
  document.getElementById('fmt-hint').textContent = box.checked
    ? 'Follow-up mode writes a standalone Post 1 plus a reply, so the format buttons are off.'
    : FMT_HINT;
}

function showOverlap(id, o) {
  const el = document.getElementById(id);
  if (!o) { el.textContent = ''; return; }
  const high = o.percent >= 60 || o.longest_run >= 6;
  const words = o.percent + '% of the words match the tweet you pasted';
  const quotes = (high && o.has_quote) ? ' (the quote has to stay, so add a line of your own)' : '';
  el.className = 'overlap' + (high ? ' high' : '');
  if (high) el.textContent = '⚠ Too similar to the original: ' + words + quotes + '. Change more words or regenerate.';
  else if (o.percent < 40) el.textContent = '✓ Low duplicate risk: only ' + words + quotes + '.';
  else el.textContent = '✓ OK: ' + words + quotes + '. Lower is safer.';
  el.title = 'Duplicate check. X flags posts that use the same words as other posts, in any order. A straight copy scores close to 100%.';
}

function showNote(id, text) {
  const el = document.getElementById(id);
  if (!el) return;
  el.textContent = text || '';
  el.style.display = text ? 'block' : 'none';
}

function showWarnings(id, warnings) {
  const el = document.getElementById(id);
  if (!warnings || !warnings.length) { el.style.display = 'none'; el.innerHTML = ''; return; }
  const ul = document.createElement('ul');
  warnings.forEach(w => { const li = document.createElement('li'); li.textContent = w; ul.appendChild(li); });
  el.innerHTML = '<strong>Check before posting:</strong>';
  el.appendChild(ul);
  el.style.display = 'block';
}

async function doRewrite() {
  const tweet = document.getElementById('rewrite-input').value.trim();
  const asThread = document.getElementById('thread-toggle').checked;
  if (!tweet) return;

  document.getElementById('rewrite-btn').disabled = true;
  document.getElementById('openings-btn').disabled = true;
  document.getElementById('rewrite-spinner').style.display = 'block';
  document.getElementById('rewrite-result').style.display = 'none';
  document.getElementById('thread-result').style.display = 'none';
  document.getElementById('openings-result').style.display = 'none';
  document.getElementById('rewrite-error').style.display = 'none';

  try {
    const resp = await fetch('/rewrite', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ tweet, thread: asThread, format: selectedFormat })
    });
    const data = await resp.json();
    if (data.error) throw new Error(data.error);

    if (data.is_thread && data.post1 && data.post2) {
      document.getElementById('thread-post1').textContent = data.post1;
      document.getElementById('thread-post2').textContent = data.post2;
      document.getElementById('thread-chars1').textContent = data.post1.length + ' / 280 chars';
      document.getElementById('thread-chars2').textContent = data.post2.length + ' chars';
      showOverlap('thread-overlap', data.overlap);
      showNote('thread-note', data.note);
      showWarnings('thread-warnings1', data.warnings1);
      showWarnings('thread-warnings2', data.warnings2);
      document.getElementById('thread-post1').dataset.format = 'Post + reply';
      document.getElementById('thread-result').style.display = 'block';
      afterResult('thread-post1', 'thread-warnings1');
      afterResult('thread-post2', 'thread-warnings2');
    } else {
      document.getElementById('rewrite-label').textContent =
        'Rewritten Post' + (data.format_label ? ' · ' + data.format_label : '');
      document.getElementById('rewrite-output').textContent = data.result;
      document.getElementById('rewrite-chars').textContent = data.result.length + ' / 4000 chars';
      const note = document.getElementById('rewrite-note');
      if (data.note) { note.textContent = data.note; note.style.display = 'block'; }
      else { note.style.display = 'none'; }
      showOverlap('rewrite-overlap', data.overlap);
      showWarnings('rewrite-warnings', data.warnings);
      document.getElementById('rewrite-output').dataset.format = data.format_label || '';
      document.getElementById('rewrite-result').style.display = 'block';
      afterResult('rewrite-output', 'rewrite-warnings');
    }
  } catch(e) {
    const el = document.getElementById('rewrite-error');
    el.textContent = 'Error: ' + e.message;
    el.style.display = 'block';
  } finally {
    document.getElementById('rewrite-btn').disabled = false;
    document.getElementById('openings-btn').disabled = false;
    document.getElementById('rewrite-spinner').style.display = 'none';
  }
}

// Three openings: the same story written three ways. Pick one and it becomes the result,
// with the same checks and buttons as a normal rewrite.
let openingOptions = [];

async function doOpenings() {
  const tweet = document.getElementById('rewrite-input').value.trim();
  if (!tweet) return;
  const buttons = ['rewrite-btn', 'openings-btn'].map(id => document.getElementById(id));
  buttons.forEach(b => { b.disabled = true; });
  document.getElementById('rewrite-spinner').style.display = 'block';
  ['rewrite-result', 'thread-result', 'openings-result', 'rewrite-error'].forEach(id => {
    document.getElementById(id).style.display = 'none';
  });
  try {
    const resp = await fetch('/openings', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ tweet })
    });
    const data = await resp.json();
    if (data.error) throw new Error(data.error);
    openingOptions = data.options;
    const list = document.getElementById('openings-list');
    list.innerHTML = '';
    data.options.forEach((o, i) => {
      const card = document.createElement('div');
      card.className = 'opening-card';
      const label = document.createElement('div');
      label.className = 'opening-label'; label.textContent = o.label;
      const text = document.createElement('div');
      text.className = 'opening-text'; text.textContent = o.text;
      const foot = document.createElement('div');
      foot.className = 'opening-foot';
      const meta = document.createElement('span');
      const close = o.overlap && (o.overlap.percent >= 60 || o.overlap.longest_run >= 6);
      meta.className = 'result-chars' + (close ? ' note-warn' : '');
      meta.textContent = o.text.length + ' chars' + (o.overlap ? ' · ' + o.overlap.percent + '% of words match the original' + (close ? ', too close' : '') : '');
      const use = document.createElement('button');
      use.className = 'copy-btn x-btn'; use.type = 'button'; use.textContent = 'Use this one';
      use.onclick = () => useOpening(i, card);
      foot.append(meta, use);
      card.append(label, text, foot);
      list.appendChild(card);
    });
    document.getElementById('openings-result').style.display = 'block';
  } catch(e) {
    const el = document.getElementById('rewrite-error');
    el.textContent = 'Error: ' + e.message;
    el.style.display = 'block';
  } finally {
    buttons.forEach(b => { b.disabled = false; });
    document.getElementById('rewrite-spinner').style.display = 'none';
  }
}

function useOpening(i, card) {
  const o = openingOptions[i];
  if (!o) return;
  document.querySelectorAll('.opening-card').forEach(c => c.classList.remove('picked'));
  card.classList.add('picked');
  const out = document.getElementById('rewrite-output');
  document.getElementById('rewrite-label').textContent = 'Rewritten Post · ' + o.label;
  out.textContent = o.text;
  document.getElementById('rewrite-chars').textContent = o.text.length + ' / 4000 chars';
  showNote('rewrite-note', '');
  showOverlap('rewrite-overlap', o.overlap);
  showWarnings('rewrite-warnings', o.warnings);
  out.dataset.format = o.format_label;
  document.getElementById('thread-result').style.display = 'none';
  const result = document.getElementById('rewrite-result');
  result.style.display = 'block';
  afterResult('rewrite-output', 'rewrite-warnings');
  result.scrollIntoView({ behavior: 'smooth', block: 'nearest' });
}

async function callEndpoint(endpoint, payload, btnId, spinnerId, errorId, resultId, outputId, charsId, warningsId, limit, formatName) {
  document.getElementById(btnId).disabled = true;
  document.getElementById(spinnerId).style.display = 'block';
  document.getElementById(resultId).style.display = 'none';
  document.getElementById(errorId).style.display = 'none';
  try {
    const resp = await fetch(endpoint, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(payload)
    });
    const data = await resp.json();
    if (data.error) throw new Error(data.error);
    document.getElementById(outputId).textContent = data.result;
    document.getElementById(charsId).textContent = data.result.length + ' / ' + limit + ' chars';
    showOverlap(warningsId.replace('-warnings', '-overlap'), data.overlap);
    showNote(warningsId.replace('-warnings', '-note'), data.note);
    showWarnings(warningsId, data.warnings);
    document.getElementById(outputId).dataset.format = data.angle_label ? 'Quote: ' + data.angle_label : (formatName || '');
    if (data.angle_label) document.getElementById('quote-label').textContent = 'Quote Post · ' + data.angle_label;
    document.getElementById(resultId).style.display = 'block';
    afterResult(outputId, warningsId);
  } catch(e) {
    const el = document.getElementById(errorId);
    el.textContent = 'Error: ' + e.message;
    el.style.display = 'block';
  } finally {
    document.getElementById(btnId).disabled = false;
    document.getElementById(spinnerId).style.display = 'none';
  }
}

function doSummarise() {
  const content = document.getElementById('summarise-input').value.trim();
  if (!content) return;
  return callEndpoint('/summarise', { content }, 'summarise-btn', 'summarise-spinner', 'summarise-error', 'summarise-result', 'summarise-output', 'summarise-chars', 'summarise-warnings', 280, 'Summary');
}

function doHeadline() {
  const content = document.getElementById('headline-input').value.trim();
  if (!content) return;
  return callEndpoint('/headline', { content }, 'headline-btn', 'headline-spinner', 'headline-error', 'headline-result', 'headline-output', 'headline-chars', 'headline-warnings', 280, 'Headline');
}

function copyAlt(btn) {
  const t = document.getElementById('photo-alt').value;
  if (!t) return;
  navigator.clipboard.writeText(t).then(() => flash(btn, 'Copy alt text'));
}

function doQuote() {
  const content = document.getElementById('quote-input').value.trim();
  if (!content) return;
  return callEndpoint('/quote', { content, angle: selectedAngle }, 'quote-btn', 'quote-spinner', 'quote-error', 'quote-result', 'quote-output', 'quote-chars', 'quote-warnings', 280);
}

// One tap: take what you copied (a post from X), put it in the box and start writing.
// Browsers only allow reading the clipboard from a tap or click, and may ask you once.
async function pasteAndRun(name, max, run) {
  const input = document.getElementById(name + '-input');
  const msgId = name + '-paste-msg';
  let text = '';
  try {
    text = (await navigator.clipboard.readText()).trim();
  } catch (e) {
    showNote(msgId, "Couldn't read what you copied. If your browser asked for permission, choose Allow and tap again. Otherwise paste into the box yourself.");
    input.focus();
    return;
  }
  if (!text) { showNote(msgId, "Nothing to paste. Copy the post's text on X first, then tap again."); return; }
  showNote(msgId, '');
  input.value = text;
  countChars(name + '-input', name + '-count', max);
  await run();
  // Bring the result (or the error) into view: on a phone it lands below the fold.
  const shown = [name + '-result', 'thread-result', name + '-error']
    .map(id => document.getElementById(id)).find(el => el && el.offsetParent !== null);
  if (shown) shown.scrollIntoView({ behavior: 'smooth', block: 'nearest' });
}

document.addEventListener('keydown', e => {
  if (e.key === 'Enter' && e.ctrlKey) {
    const active = document.querySelector('.tab.active').id;
    if (active === 'tab-rewrite') doRewrite();
    else if (active === 'tab-summarise') doSummarise();
    else if (active === 'tab-quote') doQuote();
    else if (active === 'tab-headline') doHeadline();
  }
});
</script>
<script>window.SF_V = "{{ v }}";</script>
<script src="/static/extras.js?v={{ v }}"></script>
<script src="/static/scores.js?v={{ v }}"></script>
<script src="/static/cards.js?v={{ v }}"></script>
<script src="/static/speaker.js?v={{ v }}"></script>
<script src="/static/photo.js?v={{ v }}"></script>
</body>
</html>"""


def _static_version() -> str:
    """A stamp that changes whenever a file in /static changes. It goes on the script addresses,
    so after an update a browser never pairs the new page with scripts it saved earlier."""
    folder = os.path.join(os.path.dirname(os.path.abspath(__file__)), "static")
    try:
        files = [os.path.join(folder, f) for f in os.listdir(folder)]
        return f"{max(int(os.path.getmtime(f)) for f in files):x}{sum(os.path.getsize(f) for f in files):x}"
    except (OSError, ValueError):
        return "0"


STATIC_VERSION = _static_version()

RETRIED_NOTE = "The first draft copied too much of the tweet you pasted, so it was rewritten again."
STILL_CLOSE_NOTE = "Tried twice and it's still close to the tweet you pasted. Edit it by hand or press the button again."


def _tidy(text: str) -> str:
    return unwrap_quotes(clean_text(text))


def _generate(prompt: str, source: str, thread: bool = False) -> tuple[str, str]:
    """Call the AI and tidy the result. If it's too close to the pasted tweet
    (X would see a duplicate), ask once more with the first draft attached."""
    first_post = lambda r: r.split("---THREAD---", 1)[0] if thread else r
    result = _tidy(call_ai(prompt))
    o = word_overlap(source, first_post(result))
    if not too_similar(o):
        return result, ""
    try:
        second = _tidy(call_ai(retry_prompt(prompt, first_post(result), o["percent"])))
    except Exception as e:
        log.warning(f"Retry after a too-similar draft failed: {e}")
        return result, STILL_CLOSE_NOTE
    o2 = word_overlap(source, first_post(second))
    if o2["percent"] < o["percent"]:
        return second, (STILL_CLOSE_NOTE if too_similar(o2) else RETRIED_NOTE)
    return result, STILL_CLOSE_NOTE


def _with_overlap(payload: dict, original: str, text: str, key: str = "warnings") -> dict:
    """Add the duplicate check (words shared with the pasted original) to a response."""
    o = word_overlap(original, text)
    payload["overlap"] = o
    payload[key] = overlap_warnings(o) + payload.get(key, [])
    return payload


@app.route("/")
def index():
    return render_template_string(HTML, formats=FORMATS, v=STATIC_VERSION)


@app.route("/favicon.png")
def favicon():
    return send_from_directory(
        os.path.dirname(os.path.abspath(__file__)),
        "favicon.png",
        mimetype="image/png"
    )


@app.route("/logo.png")
def logo():
    return send_from_directory(
        os.path.dirname(os.path.abspath(__file__)),
        "logo.png",
        mimetype="image/png"
    )


@app.route("/rewrite", methods=["POST"])
def rewrite_endpoint():
    data = request.get_json()
    tweet = clean_pasted((data or {}).get("tweet", ""))
    as_thread = (data or {}).get("thread", False)
    requested_format = (data or {}).get("format", "auto")
    if not tweet:
        return jsonify({"error": "No tweet provided"}), 400
    if len(tweet) > 5000:
        return jsonify({"error": "Text too long"}), 400
    try:
        if as_thread:
            result, retried = _generate(build_thread_prompt(tweet), tweet, thread=True)
            parts = result.split("---THREAD---", 1)
            post1 = _tidy(parts[0])
            post2 = _tidy(parts[1]) if len(parts) > 1 else ""
            if post2:
                return jsonify(_with_overlap({
                    "result": result,
                    "post1": post1,
                    "post2": post2,
                    "is_thread": True,
                    "note": retried,
                    "warnings1": check_post(post1, limit=280, standalone=True),
                    "warnings2": check_post(post2),
                }, tweet, post1, key="warnings1"))
            # The prompt tells the model to skip Post 2 when the input has nothing
            # more to say. Use Post 1 as a single post instead of spending a second call.
            return jsonify(_with_overlap({
                "result": post1,
                "is_thread": False,
                "note": "No follow-up: the source didn't have enough for a second post, so this is a single post."
                        + (" " + retried if retried else ""),
                "warnings": check_post(post1, limit=280, standalone=True),
            }, tweet, post1))
        fmt = pick_format(requested_format)
        result, retried = _generate(build_rewrite_prompt(tweet, fmt), tweet)
        return jsonify(_with_overlap({
            "result": result,
            "is_thread": False,
            "format": fmt,
            "format_label": FORMATS[fmt]["label"],
            "note": retried,
            "warnings": check_post(result),
        }, tweet, result))
    except Exception as e:
        log.error(f"Rewrite error: {e}")
        return jsonify({"error": "AI rate limit reached. Please wait 1-2 minutes and try again."}), 500


@app.route("/summarise", methods=["POST"])
def summarise_endpoint():
    data = request.get_json()
    content = clean_pasted((data or {}).get("content", ""))
    if not content:
        return jsonify({"error": "No content provided"}), 400
    if len(content) > 15000:
        return jsonify({"error": "Content too long — paste a shorter section"}), 400
    try:
        result, retried = _generate(build_summary_prompt(content), content)
        return jsonify(_with_overlap({"result": result, "note": retried,
                                      "warnings": check_post(result, limit=280)}, content, result))
    except Exception as e:
        log.error(f"Summarise error: {e}")
        return jsonify({"error": "AI rate limit reached. Please wait 1-2 minutes and try again."}), 500


@app.route("/headline", methods=["POST"])
def headline_endpoint():
    data = request.get_json()
    content = clean_pasted((data or {}).get("content", ""))
    if not content:
        return jsonify({"error": "No content provided"}), 400
    if len(content) > 10000:
        return jsonify({"error": "Content too long"}), 400
    try:
        result, retried = _generate(build_headline_prompt(content), content)
        return jsonify(_with_overlap({"result": result, "note": retried,
                                      "warnings": check_post(result, limit=280)}, content, result))
    except Exception as e:
        log.error(f"Headline error: {e}")
        return jsonify({"error": "AI rate limit reached. Please wait 1-2 minutes and try again."}), 500


@app.route("/quote", methods=["POST"])
def quote_endpoint():
    """A short take to post as a quote of the original (X shows the original underneath)."""
    data = request.get_json()
    content = clean_pasted((data or {}).get("content", ""))
    if not content:
        return jsonify({"error": "No post provided"}), 400
    if len(content) > 5000:
        return jsonify({"error": "Text too long"}), 400
    try:
        angle = pick_angle((data or {}).get("angle", "auto"))
        result, retried = _generate(build_quote_prompt(content, angle), content)
        return jsonify(_with_overlap({
            "result": result,
            "angle": angle,
            "angle_label": QUOTE_ANGLES[angle]["label"],
            "note": retried,
            "warnings": check_post(result, limit=280),
        }, content, result))
    except Exception as e:
        log.error(f"Quote error: {e}")
        return jsonify({"error": "AI rate limit reached. Please wait 1-2 minutes and try again."}), 500


@app.route("/caption", methods=["POST"])
def caption_endpoint():
    """X caption for a quote card or reported card. The card shows the words; the caption says who and what about."""
    data = request.get_json() or {}
    field = lambda k, n: clean_text(str(data.get(k, ""))).strip()[:n]
    quote, speaker = field("quote", 1000), field("speaker", 120)
    kind = "reported" if data.get("kind") == "reported" else "quote"
    if not quote or not speaker:
        return jsonify({"error": "Add the headline and who said it" if kind == "reported" else "Add the quote and who said it"}), 400
    try:
        result, retried = _generate(
            build_caption_prompt(quote, speaker, field("title", 120), field("where", 120), field("date", 40), kind),
            quote,
        )
        return jsonify(_with_overlap({"result": result, "note": retried,
                                      "warnings": check_post(result, limit=280)}, quote, result))
    except Exception as e:
        log.error(f"Caption error: {e}")
        return jsonify({"error": "AI rate limit reached. Please wait 1-2 minutes and try again."}), 500


@app.route("/speaker", methods=["POST"])
def speaker_endpoint():
    """Quote card helper: who is speaking in a pasted post, and their exact words.
    A quote is only returned if it is in the pasted text word for word (see quotes.py)."""
    data = request.get_json() or {}
    text = clean_pasted(str(data.get("text", "")))
    own_words = bool(data.get("own_words"))
    if not text:
        return jsonify({"error": "Paste the post or the speaker's statement first."}), 400
    if len(text) > quotes.MAX_TEXT:
        return jsonify({"error": "Text too long. Paste just the part with the quote."}), 400
    try:
        reply = call_ai(build_speaker_prompt(text, own_words))
    except Exception as e:
        log.error(f"Speaker error: {e}")
        return jsonify({"error": "AI rate limit reached. Please wait 1-2 minutes and try again."}), 500
    result = quotes.analyse(text, reply, own_words)
    if not result["speaker"]:
        result["note"] = "I couldn't tell who is speaking. Type their name in the Who said it box. " + result["note"]
    return jsonify(result)


@app.route("/openings", methods=["POST"])
def openings_endpoint():
    """The same story written three ways, each with a different first line (see openings.py)."""
    data = request.get_json() or {}
    tweet = clean_pasted(str(data.get("tweet", "")))
    if not tweet:
        return jsonify({"error": "No tweet provided"}), 400
    if len(tweet) > 5000:
        return jsonify({"error": "Text too long"}), 400
    try:
        reply = call_ai(openings.build_prompt(tweet))
    except Exception as e:
        log.error(f"Openings error: {e}")
        return jsonify({"error": "AI rate limit reached. Please wait 1-2 minutes and try again."}), 500
    options = []
    for key, label, log_label, text in openings.parse(reply):
        text = _tidy(text)
        if text:
            options.append(_with_overlap({"key": key, "label": label, "format_label": log_label,
                                          "text": text, "warnings": check_post(text)}, tweet, text))
    if len(options) < 2:
        log.warning("Openings: the reply did not contain separate versions")
        return jsonify({"error": "That didn't come back as three versions. Press the button again."}), 502
    return jsonify({"options": options})


@app.route("/countries", methods=["POST"])
def countries_endpoint():
    """Which countries a post is about, most mentioned first. The map card uses it to pick a country."""
    data = request.get_json() or {}
    text = clean_pasted(str(data.get("text", "")))[:6000]
    try:
        found = world_facts.countries_in(text)
    except Exception:
        found = []
    return jsonify({"countries": [{"iso": c["iso"], "name": c["country"]} for c in found if c.get("iso")]})


@app.route("/facts")
def facts_status():
    """Check the world-leaders data from a browser: /facts?q=Hungarian+PM+resigns"""
    q = request.args.get("q", "")
    return jsonify({
        "world_leaders_updated": world_facts._cache.get("fetched_at"),
        "countries_loaded": len(world_facts._cache.get("countries", [])),
        "source": world_facts._cache.get("source"),
        "last_error": world_facts._cache.get("last_error"),
        "matched_for_q": world_facts.facts_for(q) if q else "add ?q=some headline to test matching",
    })


@app.route("/health")
def health():
    return jsonify({"status": "ok"})


def start_web():
    world_facts.start_background_refresh()
    port = int(os.getenv("PORT", 5000))
    log.info(f"🌐 Web interface running on port {port}")
    app.run(host="0.0.0.0", port=port, debug=False, use_reloader=False)


def run_web_in_background():
    thread = threading.Thread(target=start_web, daemon=True)
    thread.start()
