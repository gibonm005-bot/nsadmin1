#!/usr/bin/env python3
# -*- coding: utf-8 -*-
# MR TOOL v3 — Web Admin Panel (Standalone — Key System Built-in)
# Developed by @deveyasin11 on Telegram
# Run: python admin_standalone.py  → open http://localhost:5000
# Host on Railway/Render: set env PORT=8080

import os, sys, json, threading, subprocess, time
import random, string, hashlib, requests
from datetime import datetime, timedelta
from pathlib import Path

# ── Auto-install deps ──
def install_deps():
    for pkg in ["flask", "requests", "gunicorn"]:
        try:
            __import__(pkg)
        except ImportError:
            print(f"[*] Installing {pkg}...")
            subprocess.run([sys.executable, "-m", "pip", "install", pkg, "-q"])

install_deps()

from flask import Flask, render_template_string, request, jsonify, send_file

app = Flask(__name__)

# ═══════════════════════════════════════════
#  KEY SYSTEM (built-in — no key_system.py needed)
# ═══════════════════════════════════════════

FIREBASE_URL = os.environ.get(
    "MR_FIREBASE_URL",
    "https://nsfbtool-default-rtdb.firebaseio.com"
)
FIREBASE_SECRET = os.environ.get(
    "MR_FIREBASE_SECRET",
    "bNrIkKJd76rtUQQ26DI21KxlMy4vOltw3mzP8aQp"
)
KEYS_PATH   = "/keys"
LOCAL_CACHE = os.path.join(os.path.dirname(__file__), ".mr_key_cache.json")

# ── Key helpers ──
def _rand_seg(n=4):
    return "".join(random.choices(string.ascii_uppercase + string.digits, k=n))

def generate_key():
    return f"MR-{_rand_seg()}-{_rand_seg()}-{_rand_seg()}"

def _key_id(key: str) -> str:
    return key.replace("-", "_")

# ── Firebase helpers ──
def _fb_url(path=""):
    return f"{FIREBASE_URL}{KEYS_PATH}/{path}.json?auth={FIREBASE_SECRET}"

def _fb_get(path=""):
    try:
        r = requests.get(_fb_url(path), timeout=10)
        if r.status_code == 200:
            return r.json()
    except:
        pass
    return None

def _fb_put(path, data):
    try:
        r = requests.put(_fb_url(path), json=data, timeout=10)
        return r.status_code == 200
    except:
        return False

def _fb_patch(path, data):
    try:
        r = requests.patch(_fb_url(path), json=data, timeout=10)
        return r.status_code == 200
    except:
        return False

def _fb_delete(path):
    try:
        r = requests.delete(_fb_url(path), timeout=10)
        return r.status_code == 200
    except:
        return False

# ── Key operations ──
def create_key(user_name, user_email, days, note="", is_trial=False, hours=0):
    key        = generate_key()
    node       = _key_id(key)
    now        = datetime.utcnow()
    # Support hours-based expiry for free trials
    if hours > 0:
        expires_at = (now + timedelta(hours=hours)).strftime("%Y-%m-%d %H:%M:%S")
        days_val   = round(hours / 24, 2)
    else:
        expires_at = (now + timedelta(days=days)).strftime("%Y-%m-%d %H:%M:%S")
        days_val   = days
    created_at = now.strftime("%Y-%m-%d %H:%M:%S")
    record = {
        "key": key, "user_name": user_name, "user_email": user_email,
        "days": days_val, "created_at": created_at, "expires_at": expires_at,
        "activated": False, "activated_at": "", "device_id": "",
        "revoked": False, "note": note, "is_trial": is_trial,
    }
    ok = _fb_put(node, record)
    if not ok:
        return {"error": "Firebase write failed"}
    return record

def list_keys():
    data = _fb_get()
    if not data or not isinstance(data, dict):
        return []
    keys = []
    for node, record in data.items():
        if isinstance(record, dict):
            keys.append(record)
    keys.sort(key=lambda x: x.get("created_at",""), reverse=True)
    return keys

def revoke_key(key):
    return _fb_patch(_key_id(key), {"revoked": True})

def delete_key(key):
    return _fb_delete(_key_id(key))

def extend_key(key, extra_days):
    node   = _key_id(key)
    record = _fb_get(node)
    if not record:
        return {"error": "Key not found"}
    try:
        old_exp = datetime.strptime(record["expires_at"], "%Y-%m-%d %H:%M:%S")
        new_exp = (old_exp + timedelta(days=extra_days)).strftime("%Y-%m-%d %H:%M:%S")
        _fb_patch(node, {"expires_at": new_exp, "days": record.get("days",0) + extra_days})
        record["expires_at"] = new_exp
        return record
    except Exception as e:
        return {"error": str(e)}

def get_key_info(key):
    """Returns full record for a single key (for admin lookup)."""
    record = _fb_get(_key_id(key.strip().upper()))
    if not record:
        return {"error": "Key not found"}
    return record

# ═══════════════════════════════════════════
#  TOOL RUNNER STATE
# ═══════════════════════════════════════════
panel_state = {
    "running": False, "mode": "", "logs": [], "success": 0,
    "failed": 0, "skipped": 0, "output_files": [],
    "lock": threading.Lock(),
}

TOOL_SCRIPT = os.path.join(os.path.dirname(__file__), "nsfbtool_v3.py")

def add_log(msg, kind="info"):
    ts = datetime.now().strftime("%H:%M:%S")
    with panel_state["lock"]:
        panel_state["logs"].append({"ts": ts, "msg": msg, "kind": kind})
        if len(panel_state["logs"]) > 500:
            panel_state["logs"] = panel_state["logs"][-500:]

def run_tool(mode, numbers_path, country, password, otp_resend,
             anti_mode, proxy_mode, proxy_path, browser, threads,
             threads_forgot, confirm_path, cdr_path):
    panel_state["running"] = True
    panel_state["success"] = 0
    panel_state["failed"]  = 0
    panel_state["skipped"] = 0
    add_log(f"🚀 Starting mode: {mode.upper()}", "success")

    mode_map = {"create":"1","forgot":"2","auto":"3","find_valid":"4","confirm":"5","otp_converter":"6"}
    country_list_sorted = sorted([
        "Algeria","Argentina","Australia","Bahrain","Bangladesh","Brazil",
        "Canada","China","Colombia","Egypt","Ethiopia","France","Germany",
        "Ghana","India","Indonesia","Iran","Iraq","Italy","Japan",
        "Jordan","Kenya","Kuwait","Lebanon","Libya","Malaysia","Mexico",
        "Morocco","Myanmar","Nepal","Netherlands","Nigeria","Oman",
        "Pakistan","Palestine","Philippines","Portugal","Qatar","Russia",
        "Saudi Arabia","Singapore","South Korea","Spain","Sri Lanka",
        "Syria","Tanzania","Thailand","Tunisia","Turkey","UAE","Uganda",
        "UK","Ukraine","USA","Vietnam","Yemen"
    ])
    try:
        country_idx = str(country_list_sorted.index(country) + 1)
    except ValueError:
        country_idx = "1"

    proxy_input = "1"
    if proxy_mode == "file":   proxy_input = "2"
    elif proxy_mode == "auto": proxy_input = "3"
    browser_map = {"mbasic":"1","mobile":"2","desktop":"3"}
    browser_input = browser_map.get(browser, "1")

    answers = []
    answers.append(mode_map.get(mode, "1"))
    if mode == "otp_converter":
        answers += [cdr_path, "0", "y"]
    elif mode == "confirm":
        answers += [confirm_path, password, str(anti_mode), proxy_input]
        if proxy_mode == "file": answers.append(proxy_path)
        answers += [browser_input, str(threads), "y"]
    else:
        answers.append(numbers_path)
        if mode in ("create","auto"):
            answers += [country_idx, password, str(otp_resend)]
        answers += [str(anti_mode), proxy_input]
        if proxy_mode == "file": answers.append(proxy_path)
        answers.append(browser_input)
        if mode == "auto":
            answers += [str(threads), str(threads_forgot)]
        else:
            answers.append(str(threads))
        answers.append("y")

    stdin_text = "\n".join(answers) + "\n"

    try:
        proc = subprocess.Popen(
            [sys.executable, "-u", TOOL_SCRIPT],
            stdin=subprocess.PIPE, stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT, text=True, bufsize=1
        )
        proc.stdin.write(stdin_text)
        proc.stdin.close()
        import re
        for line in iter(proc.stdout.readline, ""):
            clean = re.sub(r'\x1b\[[0-9;]*m', '', line.rstrip())
            if not clean: continue
            if "✅" in clean or "success" in clean.lower(): add_log(clean, "success")
            elif "❌" in clean or "fail" in clean.lower():  add_log(clean, "error")
            elif "⚠️" in clean or "warn" in clean.lower():  add_log(clean, "warn")
            else: add_log(clean, "info")
        proc.wait()
        for f in list(Path(".").glob("NS_*.txt")) + list(Path(".").glob("OTP_Converted_*.txt")):
            fp = str(f)
            if fp not in panel_state["output_files"]:
                panel_state["output_files"].append(fp)
        add_log("✅ Tool finished.", "success")
    except Exception as e:
        add_log(f"❌ Error: {e}", "error")
    panel_state["running"] = False


# ═══════════════════════════════════════════
#  ROUTES — TOOL
# ═══════════════════════════════════════════
@app.route("/")
def index():
    return render_template_string(HTML)

@app.route("/api/start", methods=["POST"])
def api_start():
    if panel_state["running"]:
        return jsonify({"ok": False, "msg": "Already running"})
    d = request.json
    panel_state["logs"] = []
    panel_state["output_files"] = []
    t = threading.Thread(target=run_tool, kwargs={
        "mode": d.get("mode","create"), "numbers_path": d.get("numbers_path",""),
        "country": d.get("country","Bangladesh"), "password": d.get("password",""),
        "otp_resend": int(d.get("otp_resend",0)), "anti_mode": int(d.get("anti_mode",1)),
        "proxy_mode": d.get("proxy_mode","none"), "proxy_path": d.get("proxy_path",""),
        "browser": d.get("browser","mbasic"), "threads": int(d.get("threads",1)),
        "threads_forgot": int(d.get("threads_forgot",1)),
        "confirm_path": d.get("confirm_path",""), "cdr_path": d.get("cdr_path",""),
    }, daemon=True)
    t.start()
    return jsonify({"ok": True})

@app.route("/api/status")
def api_status():
    with panel_state["lock"]:
        logs = list(panel_state["logs"])
    return jsonify({"running": panel_state["running"], "logs": logs[-100:], "files": panel_state["output_files"]})

@app.route("/api/download")
def api_download():
    path = request.args.get("f","")
    if path and os.path.exists(path):
        return send_file(path, as_attachment=True)
    return "Not found", 404

@app.route("/api/stop", methods=["POST"])
def api_stop():
    panel_state["running"] = False
    add_log("⚠️ Stop requested", "warn")
    return jsonify({"ok": True})

# ═══════════════════════════════════════════
#  ROUTES — KEY MANAGEMENT
# ═══════════════════════════════════════════
@app.route("/api/keys", methods=["GET"])
def api_keys_list():
    try:
        return jsonify({"ok": True, "keys": list_keys()})
    except Exception as e:
        return jsonify({"ok": False, "msg": str(e)})

@app.route("/api/keys/create", methods=["POST"])
def api_keys_create():
    d = request.json
    user_name  = d.get("user_name","").strip()
    user_email = d.get("user_email","").strip()
    days       = int(d.get("days", 30))
    note       = d.get("note","").strip()
    if not user_name:
        return jsonify({"ok": False, "msg": "user_name required"})
    try:
        record = create_key(user_name, user_email, days, note)
        if "error" in record:
            return jsonify({"ok": False, "msg": record["error"]})
        return jsonify({"ok": True, "record": record})
    except Exception as e:
        return jsonify({"ok": False, "msg": str(e)})

@app.route("/api/keys/revoke", methods=["POST"])
def api_keys_revoke():
    key = request.json.get("key","")
    return jsonify({"ok": revoke_key(key)})

@app.route("/api/keys/delete", methods=["POST"])
def api_keys_delete():
    key = request.json.get("key","")
    return jsonify({"ok": delete_key(key)})

@app.route("/api/keys/extend", methods=["POST"])
def api_keys_extend():
    d = request.json
    key = d.get("key","")
    extra_days = int(d.get("days", 7))
    result = extend_key(key, extra_days)
    if "error" in result:
        return jsonify({"ok": False, "msg": result["error"]})
    return jsonify({"ok": True, "record": result})

@app.route("/api/keys/trial", methods=["POST"])
def api_keys_trial():
    d          = request.json
    user_name  = d.get("user_name","").strip()
    user_email = d.get("user_email","").strip()
    trial_type = d.get("trial_type","days")   # "days" or "hours" or "custom"
    days       = int(d.get("days", 1))
    hours      = int(d.get("hours", 0))
    note       = d.get("note","Free Trial").strip()
    if not user_name:
        return jsonify({"ok": False, "msg": "user_name required"})
    try:
        if trial_type == "hours":
            record = create_key(user_name, user_email, days=0, note=note, is_trial=True, hours=hours)
        else:
            record = create_key(user_name, user_email, days=days, note=note, is_trial=True)
        if "error" in record:
            return jsonify({"ok": False, "msg": record["error"]})
        return jsonify({"ok": True, "record": record})
    except Exception as e:
        return jsonify({"ok": False, "msg": str(e)})

@app.route("/api/keys/lookup", methods=["POST"])
def api_keys_lookup():
    key = request.json.get("key","").strip().upper()
    if not key:
        return jsonify({"ok": False, "msg": "key required"})
    result = get_key_info(key)
    if "error" in result:
        return jsonify({"ok": False, "msg": result["error"]})
    return jsonify({"ok": True, "record": result})

# ═══════════════════════════════════════════
#  HTML
# ═══════════════════════════════════════════
HTML = """
<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1,viewport-fit=cover">
<title>NS TOOL Admin</title>
<link rel="stylesheet" href="https://fonts.googleapis.com/css2?family=Inter:wght@400;500;600;700;800&family=JetBrains+Mono:wght@400;500&display=swap">
<style>
:root {
  --bg:#08090d; --bg2:#0f1117; --bg3:#161b25; --bg4:#1c2130;
  --border:#1f2535; --border2:#2a3347;
  --fg:#e8ecf4; --fg2:#7a86a0; --fg3:#4a5568;
  --accent:#6c5ce7; --accent2:#a29bfe; --accent3:#8b7cf8;
  --pink:#e84393; --pink2:#ff6eb4;
  --green:#00d68f; --green2:#00f5a0;
  --red:#ff4757; --red2:#ff6b81;
  --yellow:#ffd32a; --yellow2:#ffdd59;
  --cyan:#00cec9; --cyan2:#55efc4;
  --orange:#fd9644; --orange2:#feca57;
  --grad1:linear-gradient(135deg,#6c5ce7,#a29bfe);
  --grad2:linear-gradient(135deg,#e84393,#ff6eb4);
  --grad3:linear-gradient(135deg,#00d68f,#00cec9);
  --grad4:linear-gradient(135deg,#fd9644,#ffd32a);
  --grad5:linear-gradient(135deg,#0984e3,#74b9ff);
  --radius:14px; --radius-sm:10px; --radius-xs:7px;
  --mono:'JetBrains Mono',monospace;
  --sans:'Inter',system-ui,sans-serif;
  color-scheme:dark;
}
/* ── RESET ── */
*,*::before,*::after{box-sizing:border-box;margin:0;padding:0}
html{height:100%;background:var(--bg);color-scheme:dark}
body{min-height:100%;background:var(--bg);color:var(--fg);font-family:var(--sans);font-size:14px;-webkit-font-smoothing:antialiased;padding-bottom:env(safe-area-inset-bottom,0)}

/* ── MOBILE SHELL ── */
.app{display:flex;flex-direction:column;min-height:100dvh;max-width:480px;margin:0 auto;position:relative}

/* ── HEADER ── */
.hdr{position:sticky;top:0;z-index:100;background:rgba(8,9,13,.92);backdrop-filter:blur(20px);-webkit-backdrop-filter:blur(20px);border-bottom:1px solid var(--border);padding:12px 16px;padding-top:calc(12px + env(safe-area-inset-top,0px))}
.hdr-inner{display:flex;align-items:center;gap:10px}
.hdr-logo{flex:1;display:flex;align-items:center;gap:8px}
.hdr-logo .logo-text{font-size:18px;font-weight:800;letter-spacing:-.5px;background:linear-gradient(135deg,var(--accent2),var(--cyan));-webkit-background-clip:text;-webkit-text-fill-color:transparent}
.hdr-logo .logo-badge{font-size:10px;font-family:var(--mono);background:linear-gradient(135deg,rgba(108,92,231,.3),rgba(162,155,254,.2));color:var(--accent2);border:1px solid rgba(162,155,254,.3);border-radius:5px;padding:2px 6px;font-weight:600}
.status-pill{display:flex;align-items:center;gap:5px;background:var(--bg3);border:1px solid var(--border2);border-radius:20px;padding:4px 10px;font-size:11px;font-weight:600;color:var(--fg2)}
.status-dot{width:7px;height:7px;border-radius:50%;background:var(--red);box-shadow:0 0 6px var(--red);transition:all .3s;flex-shrink:0}
.status-dot.on{background:var(--green);box-shadow:0 0 8px var(--green);animation:pulse-dot 1.5s infinite}
@keyframes pulse-dot{0%,100%{opacity:1}50%{opacity:.5}}

/* ── BOTTOM NAV ── */
.bnav{position:fixed;bottom:0;left:50%;transform:translateX(-50%);width:100%;max-width:480px;background:rgba(8,9,13,.95);backdrop-filter:blur(20px);-webkit-backdrop-filter:blur(20px);border-top:1px solid var(--border);padding:8px 4px;padding-bottom:calc(8px + env(safe-area-inset-bottom,0px));display:flex;z-index:100}
.bnav-btn{flex:1;display:flex;flex-direction:column;align-items:center;gap:3px;background:none;border:none;cursor:pointer;padding:6px 2px;border-radius:10px;transition:all .2s;color:var(--fg3);font-family:var(--sans)}
.bnav-btn .bicon{font-size:20px;line-height:1}
.bnav-btn .blabel{font-size:9px;font-weight:600;letter-spacing:.3px;text-transform:uppercase}
.bnav-btn.active{color:var(--accent2)}
.bnav-btn.active .bicon{filter:drop-shadow(0 0 6px var(--accent))}

/* ── CONTENT AREA ── */
.content{flex:1;overflow-y:auto;padding:16px 14px;padding-bottom:calc(80px + env(safe-area-inset-bottom,0px))}
.tab{display:none}.tab.active{display:block}

/* ── SECTION HEADER ── */
.sec-hdr{display:flex;align-items:center;gap:10px;margin-bottom:16px}
.sec-hdr h2{font-size:17px;font-weight:700;color:var(--fg)}
.sec-hdr .sec-icon{width:36px;height:36px;border-radius:10px;display:flex;align-items:center;justify-content:center;font-size:18px;flex-shrink:0}

/* ── CARDS ── */
.card{background:var(--bg3);border:1px solid var(--border2);border-radius:var(--radius);padding:14px;margin-bottom:12px}
.card-title{font-size:11px;font-weight:700;letter-spacing:.8px;text-transform:uppercase;color:var(--fg2);margin-bottom:12px;display:flex;align-items:center;gap:6px}

/* ── STATS GRID ── */
.stats-grid{display:grid;grid-template-columns:repeat(3,1fr);gap:8px;margin-bottom:16px}
.stat-card{background:var(--bg3);border:1px solid var(--border2);border-radius:var(--radius-sm);padding:12px 10px;text-align:center;position:relative;overflow:hidden}
.stat-card::before{content:'';position:absolute;inset:0;opacity:.05;border-radius:inherit}
.stat-card:nth-child(1)::before{background:var(--green)}
.stat-card:nth-child(2)::before{background:var(--red)}
.stat-card:nth-child(3)::before{background:var(--yellow)}
.stat-num{font-size:26px;font-weight:800;line-height:1;font-variant-numeric:tabular-nums}
.stat-card:nth-child(1) .stat-num{color:var(--green)}
.stat-card:nth-child(2) .stat-num{color:var(--red)}
.stat-card:nth-child(3) .stat-num{color:var(--yellow)}
.stat-lbl{font-size:10px;color:var(--fg2);font-weight:600;margin-top:3px;text-transform:uppercase;letter-spacing:.5px}

/* ── FIELDS ── */
.field{display:flex;flex-direction:column;gap:5px;margin-bottom:10px}
.field:last-child{margin-bottom:0}
label{font-size:11px;font-weight:600;color:var(--fg2);text-transform:uppercase;letter-spacing:.5px}
input,select{background:var(--bg4);border:1px solid var(--border2);color:var(--fg);font-family:var(--sans);font-size:13px;border-radius:var(--radius-xs);padding:10px 12px;outline:none;transition:border-color .15s,box-shadow .15s;width:100%;-webkit-appearance:none}
input:focus,select:focus{border-color:var(--accent);box-shadow:0 0 0 3px rgba(108,92,231,.15)}
input::placeholder{color:var(--fg3)}
select{background-image:url("data:image/svg+xml,%3Csvg xmlns='http://www.w3.org/2000/svg' width='12' height='12' viewBox='0 0 12 12'%3E%3Cpath fill='%237a86a0' d='M6 8L1 3h10z'/%3E%3C/svg%3E");background-repeat:no-repeat;background-position:right 12px center;padding-right:32px}
select option{background:var(--bg4)}

/* ── SEG CONTROL ── */
.seg{display:flex;gap:3px;background:var(--bg4);border:1px solid var(--border2);border-radius:var(--radius-xs);padding:3px;margin-bottom:12px}
.seg button{flex:1;padding:7px 4px;border:none;border-radius:6px;background:none;color:var(--fg2);font-family:var(--sans);font-size:12px;font-weight:500;cursor:pointer;transition:all .2s}
.seg button.on{background:var(--grad1);color:#fff;font-weight:700;box-shadow:0 2px 8px rgba(108,92,231,.4)}

/* ── BUTTONS ── */
.btn-prim{display:flex;align-items:center;justify-content:center;gap:8px;width:100%;padding:13px;background:var(--grad1);border:none;border-radius:var(--radius-sm);cursor:pointer;color:#fff;font-family:var(--sans);font-size:14px;font-weight:700;box-shadow:0 4px 15px rgba(108,92,231,.4);transition:opacity .2s,transform .1s;letter-spacing:.2px}
.btn-prim:active{opacity:.85;transform:scale(.98)}
.btn-danger{display:flex;align-items:center;justify-content:center;gap:6px;padding:11px;background:rgba(255,71,87,.12);border:1px solid rgba(255,71,87,.3);border-radius:var(--radius-sm);cursor:pointer;color:var(--red);font-family:var(--sans);font-size:13px;font-weight:600;transition:all .2s}
.btn-action{display:flex;align-items:center;justify-content:center;gap:8px;width:100%;padding:12px;border:none;border-radius:var(--radius-sm);cursor:pointer;font-family:var(--sans);font-size:13px;font-weight:700;transition:all .2s;letter-spacing:.2px}
.btn-green{background:var(--grad3);color:#000;box-shadow:0 4px 15px rgba(0,214,143,.3)}
.btn-pink{background:var(--grad2);color:#fff;box-shadow:0 4px 15px rgba(232,67,147,.3)}
.btn-orange{background:var(--grad4);color:#000;box-shadow:0 4px 15px rgba(253,150,68,.3)}
.btn-row{display:flex;gap:8px;margin-top:14px}
.btn-row .btn-prim,.btn-row .btn-danger{flex:1}

/* ── BADGE PILLS ── */
.badge{display:inline-flex;align-items:center;gap:4px;border-radius:20px;padding:3px 8px;font-size:10px;font-weight:700;letter-spacing:.3px}
.badge-ok{background:rgba(0,214,143,.12);color:var(--green);border:1px solid rgba(0,214,143,.25)}
.badge-rev{background:rgba(255,71,87,.12);color:var(--red);border:1px solid rgba(255,71,87,.25)}
.badge-exp{background:rgba(255,211,42,.12);color:var(--yellow);border:1px solid rgba(255,211,42,.25)}
.badge-trial{background:rgba(0,206,201,.12);color:var(--cyan);border:1px solid rgba(0,206,201,.25)}

/* ── KEY CARDS ── */
.key-card{background:var(--bg3);border:1px solid var(--border2);border-radius:var(--radius);padding:14px;margin-bottom:10px;position:relative;overflow:hidden}
.key-card::before{content:'';position:absolute;top:0;left:0;right:0;height:2px}
.key-card.ok::before{background:var(--grad3)}
.key-card.expired::before{background:var(--grad2)}
.key-card.revoked::before{background:linear-gradient(90deg,var(--red),var(--red2))}
.key-card.trial::before{background:linear-gradient(90deg,var(--cyan),var(--cyan2))}
.key-val{font-family:var(--mono);font-size:13px;color:var(--accent2);letter-spacing:1px;font-weight:600;margin-bottom:8px;word-break:break-all}
.key-meta{display:flex;flex-wrap:wrap;gap:6px;align-items:center;margin-bottom:10px}
.key-info{font-size:11px;color:var(--fg2)}
.key-actions{display:flex;gap:6px;flex-wrap:wrap}
.btn-sm{padding:5px 10px;border-radius:6px;border:none;cursor:pointer;font-size:11px;font-family:var(--sans);font-weight:600;transition:all .15s}
.btn-sm.del{background:rgba(255,71,87,.15);color:var(--red)}
.btn-sm.rev{background:rgba(255,211,42,.15);color:var(--yellow)}
.btn-sm.ext{background:rgba(0,206,201,.15);color:var(--cyan)}
.btn-sm.cpy{background:rgba(108,92,231,.2);color:var(--accent2)}

/* ── RESULT BOX ── */
.result-box{background:rgba(0,214,143,.06);border:1px solid rgba(0,214,143,.2);border-radius:var(--radius);padding:14px;margin-bottom:14px;display:none}
.result-key{font-family:var(--mono);font-size:16px;color:var(--green);letter-spacing:2px;margin-bottom:8px;word-break:break-all}
.result-info{font-size:12px;color:var(--fg2);line-height:1.8}

/* ── INFO BOX ── */
.info-box{background:rgba(108,92,231,.08);border:1px solid rgba(108,92,231,.2);border-radius:var(--radius-sm);padding:10px 12px;font-size:12px;color:var(--fg2);margin-bottom:12px;line-height:1.6}
.info-box b{color:var(--accent2)}

/* ── LOG AREA ── */
.log-wrap{position:fixed;bottom:calc(60px + env(safe-area-inset-bottom,0px));left:50%;transform:translateX(-50%);width:100%;max-width:480px;z-index:90;transition:height .3s}
.log-wrap.collapsed{height:40px}
.log-wrap.expanded{height:220px}
.log-toggle{background:var(--bg3);border:1px solid var(--border2);border-radius:var(--radius-sm) var(--radius-sm) 0 0;padding:8px 14px;display:flex;align-items:center;gap:8px;cursor:pointer;font-size:12px;font-weight:600;color:var(--fg2)}
.log-toggle .log-ct{margin-left:auto;font-family:var(--mono);color:var(--accent2);font-size:11px}
.log-toggle .toggle-icon{transition:transform .3s;font-size:14px}
.log-wrap.expanded .toggle-icon{transform:rotate(180deg)}
.log-body{background:var(--bg2);border:1px solid var(--border);border-top:none;height:calc(100% - 36px);overflow-y:auto;font-family:var(--mono);font-size:11px;padding:6px 10px;display:none}
.log-wrap.expanded .log-body{display:block}
.log-line{display:flex;gap:6px;padding:1px 0;line-height:1.5}
.log-ts{color:var(--fg3);flex-shrink:0}
.log-line.success .log-msg{color:var(--green)}
.log-line.error .log-msg{color:var(--red)}
.log-line.warn .log-msg{color:var(--yellow)}
.log-line.info .log-msg{color:var(--fg2)}

/* ── FILE CHIPS ── */
.file-chip{display:inline-flex;align-items:center;gap:5px;background:var(--bg4);border:1px solid rgba(0,206,201,.3);border-radius:6px;padding:5px 10px;font-size:11px;font-family:var(--mono);color:var(--cyan);text-decoration:none;cursor:pointer;transition:border-color .15s}
.files-row{display:flex;flex-wrap:wrap;gap:6px;margin-top:10px}

/* ── LOOKUP BOX ── */
.lookup-result{margin-top:10px;font-size:12px;line-height:2;padding:10px;background:var(--bg4);border-radius:var(--radius-xs);border:1px solid var(--border2);display:none}

/* ── PROXY FILE ROW ── */
#proxy-file-row{display:none}

/* ── SEP ── */
.sep{border:none;border-top:1px solid var(--border);margin:14px 0}

/* ── SCROLL ── */
::-webkit-scrollbar{width:3px;height:3px}
::-webkit-scrollbar-track{background:transparent}
::-webkit-scrollbar-thumb{background:var(--border2);border-radius:2px}
</style>
</head>
<body>
<div class="app">

<!-- HEADER -->
<div class="hdr">
  <div class="hdr-inner">
    <div class="hdr-logo">
      <div class="logo-text">⚡ NS TOOL</div>
      <div class="logo-badge">ADMIN v3</div>
    </div>
    <div class="status-pill">
      <div class="status-dot" id="runDot"></div>
      <span id="statusText">Idle</span>
    </div>
  </div>
</div>

<!-- CONTENT -->
<div class="content">

<!-- ══ TAB: KEYS ══ -->
<div class="tab active" id="tab-keys">
  <div class="sec-hdr">
    <div class="sec-icon" style="background:linear-gradient(135deg,rgba(108,92,231,.2),rgba(162,155,254,.1))">🗝️</div>
    <h2>Key Management</h2>
  </div>

  <!-- GENERATE KEY -->
  <div class="card">
    <div class="card-title">⭐ Generate Premium Key</div>
    <div class="field"><label>User Name *</label><input id="k-name" placeholder="e.g. Rahim Uddin"></div>
    <div class="field"><label>Contact / Gmail</label><input id="k-email" placeholder="e.g. rahim@gmail.com or @telegram"></div>
    <div class="field"><label>Validity</label>
      <select id="k-days">
        <option value="1">1 Day</option>
        <option value="3">3 Days</option>
        <option value="7">7 Days</option>
        <option value="15">15 Days</option>
        <option value="30" selected>30 Days</option>
        <option value="60">60 Days</option>
        <option value="90">90 Days</option>
        <option value="180">6 Months</option>
        <option value="365">1 Year</option>
      </select>
    </div>
    <div class="field"><label>Note (optional)</label><input id="k-note" placeholder="e.g. bKash 01XXXXXXXXX"></div>
    <button class="btn-action btn-green" onclick="createKey()" style="margin-top:4px">🔑 Generate Key</button>
  </div>

  <!-- RESULT -->
  <div class="result-box" id="k-result">
    <div style="font-size:10px;color:var(--green);font-weight:700;text-transform:uppercase;letter-spacing:.5px;margin-bottom:6px">✅ Key Generated — Send to User</div>
    <div class="result-key" id="k-result-key"></div>
    <div class="result-info" id="k-result-info"></div>
    <button class="btn-sm cpy" style="margin-top:8px" onclick="copyKey()">📋 Copy Key</button>
  </div>

  <!-- FREE TRIAL -->
  <div class="card">
    <div class="card-title" style="color:var(--cyan)">🆓 Free Trial Key</div>
    <div class="field"><label>User Name *</label><input id="t-name" placeholder="Trial user name"></div>
    <div class="field"><label>Contact</label><input id="t-email" placeholder="Telegram or Gmail"></div>
    <div class="field"><label>Trial Duration</label>
      <select id="t-type" onchange="toggleTrialHours()">
        <option value="days">Days</option>
        <option value="hours">Hours (custom)</option>
      </select>
    </div>
    <div class="field" id="t-days-row"><label>Days</label>
      <select id="t-days"><option value="1" selected>1 Day</option><option value="2">2 Days</option><option value="3">3 Days</option><option value="7">7 Days</option></select>
    </div>
    <div class="field" id="t-hours-row" style="display:none"><label>Hours</label>
      <input id="t-hours" type="number" placeholder="e.g. 6" min="1" max="72">
    </div>
    <button class="btn-action btn-pink" onclick="createTrial()" style="margin-top:4px">🆓 Generate Trial Key</button>
  </div>

  <!-- RESULT TRIAL -->
  <div class="result-box" id="t-result" style="border-color:rgba(0,206,201,.2);background:rgba(0,206,201,.05)">
    <div style="font-size:10px;color:var(--cyan);font-weight:700;text-transform:uppercase;letter-spacing:.5px;margin-bottom:6px">✅ Trial Key Generated</div>
    <div class="result-key" id="t-result-key" style="color:var(--cyan)"></div>
    <div class="result-info" id="t-result-info"></div>
    <button class="btn-sm cpy" style="margin-top:8px;background:rgba(0,206,201,.15);color:var(--cyan)" onclick="copyTrialKey()">📋 Copy Trial Key</button>
  </div>

  <!-- LOOKUP -->
  <div class="card">
    <div class="card-title">🔍 Key Lookup</div>
    <div style="display:flex;gap:8px">
      <input id="k-lookup" placeholder="MR-XXXX-XXXX-XXXX" style="font-family:var(--mono);flex:1">
      <button class="btn-action" style="width:auto;padding:10px 14px;background:var(--grad5);color:#fff;border-radius:var(--radius-xs);white-space:nowrap;font-size:12px" onclick="lookupKey()">Search</button>
    </div>
    <div class="lookup-result" id="k-lookup-result"></div>
  </div>

  <!-- KEY LIST -->
  <div style="display:flex;align-items:center;justify-content:space-between;margin-bottom:10px">
    <div style="font-size:13px;font-weight:700;color:var(--fg)">All Keys</div>
    <button class="btn-sm ext" onclick="loadKeys()">↻ Refresh</button>
  </div>
  <div id="k-list">
    <div style="text-align:center;color:var(--fg2);padding:20px;font-size:13px">Tap Refresh to load keys</div>
  </div>
</div>

<!-- ══ TAB: CREATE ══ -->
<div class="tab" id="tab-create">
  <div class="sec-hdr">
    <div class="sec-icon" style="background:linear-gradient(135deg,rgba(0,214,143,.2),rgba(0,206,201,.1))">➕</div>
    <h2>Create Account</h2>
  </div>
  <div class="stats-grid">
    <div class="stat-card"><div class="stat-num" id="s-success">0</div><div class="stat-lbl">Success</div></div>
    <div class="stat-card"><div class="stat-num" id="s-failed">0</div><div class="stat-lbl">Failed</div></div>
    <div class="stat-card"><div class="stat-num" id="s-skipped">0</div><div class="stat-lbl">Skipped</div></div>
  </div>
  <div class="card">
    <div class="field"><label>Numbers File Path</label><input id="c-numbers" placeholder="/storage/emulated/0/nstool/numbers.txt"></div>
    <div class="field"><label>Country</label><select id="c-country">
      <option>Bangladesh</option><option>India</option><option>Pakistan</option><option>Malaysia</option>
      <option>Saudi Arabia</option><option>UAE</option><option>Indonesia</option><option>Philippines</option>
      <option>Vietnam</option><option>Nigeria</option><option>Ghana</option><option>Egypt</option>
      <option>Turkey</option><option>Russia</option><option>USA</option><option>UK</option>
    </select></div>
    <div class="field"><label>Password (blank = auto)</label><input id="c-pass" type="password" placeholder="Leave blank to auto-generate"></div>
    <div class="field"><label>OTP Resend (0–5)</label>
      <select id="c-resend"><option>0</option><option>1</option><option>2</option><option>3</option><option>4</option><option>5</option></select>
    </div>
    <div class="field"><label>Threads</label>
      <select id="c-threads"><option>1</option><option>2</option><option>3</option><option>4</option><option>5</option><option>6</option><option>8</option><option>10</option></select>
    </div>
  </div>
  <div class="card">
    <div class="card-title">🛡️ Anti-Detection</div>
    <div class="seg">
      <button class="on" onclick="setSeg(this,'anti','1')">Basic</button>
      <button onclick="setSeg(this,'anti','2')">Medium</button>
      <button onclick="setSeg(this,'anti','3')">Max</button>
    </div>
    <div class="card-title" style="margin-top:4px">🌐 Proxy</div>
    <div class="seg">
      <button class="on" onclick="setSeg(this,'proxy','none')">None</button>
      <button onclick="setSeg(this,'proxy','file')">File</button>
      <button onclick="setSeg(this,'proxy','auto')">Auto</button>
    </div>
    <div class="field" id="proxy-file-row"><label>Proxy File</label><input id="proxy-path" placeholder="/storage/emulated/0/nstool/proxy.txt"></div>
    <div class="card-title" style="margin-top:4px">📱 Browser Mode</div>
    <div class="seg" style="margin-bottom:0">
      <button class="on" onclick="setSeg(this,'browser','mbasic')">mbasic</button>
      <button onclick="setSeg(this,'browser','mobile')">mobile</button>
      <button onclick="setSeg(this,'browser','desktop')">desktop</button>
    </div>
  </div>
  <div class="btn-row">
    <button class="btn-prim" onclick="startTool('create')">▶ Start Create</button>
    <button class="btn-danger" onclick="stopTool()">■ Stop</button>
  </div>
</div>

<!-- ══ TAB: FORGOT ══ -->
<div class="tab" id="tab-forgot">
  <div class="sec-hdr">
    <div class="sec-icon" style="background:linear-gradient(135deg,rgba(232,67,147,.2),rgba(255,110,180,.1))">🔑</div>
    <h2>Forgot Password</h2>
  </div>
  <div class="card">
    <div class="field"><label>Numbers File Path</label><input id="f-numbers" placeholder="/storage/emulated/0/nstool/numbers.txt"></div>
    <div class="field"><label>Threads</label>
      <select id="f-threads"><option>1</option><option>2</option><option>3</option><option>5</option><option>8</option><option>10</option></select>
    </div>
  </div>
  <div class="card">
    <div class="card-title">🛡️ Anti-Detection</div>
    <div class="seg">
      <button class="on" onclick="setSeg(this,'anti','1')">Basic</button>
      <button onclick="setSeg(this,'anti','2')">Medium</button>
      <button onclick="setSeg(this,'anti','3')">Max</button>
    </div>
    <div class="card-title" style="margin-top:4px">📱 Browser Mode</div>
    <div class="seg" style="margin-bottom:0">
      <button class="on" onclick="setSeg(this,'browser','mbasic')">mbasic</button>
      <button onclick="setSeg(this,'browser','mobile')">mobile</button>
      <button onclick="setSeg(this,'browser','desktop')">desktop</button>
    </div>
  </div>
  <div class="btn-row">
    <button class="btn-prim" style="background:var(--grad2);box-shadow:0 4px 15px rgba(232,67,147,.4)" onclick="startTool('forgot')">▶ Start Forgot</button>
    <button class="btn-danger" onclick="stopTool()">■ Stop</button>
  </div>
</div>

<!-- ══ TAB: TOOLS ══ -->
<div class="tab" id="tab-tools">
  <div class="sec-hdr">
    <div class="sec-icon" style="background:linear-gradient(135deg,rgba(253,150,68,.2),rgba(255,211,42,.1))">🔧</div>
    <h2>Tools</h2>
  </div>

  <!-- AUTO DETECT -->
  <div class="card">
    <div class="card-title" style="color:var(--cyan)">🤖 Auto Detect</div>
    <div class="field"><label>Numbers File</label><input id="a-numbers" placeholder="/storage/emulated/0/nstool/numbers.txt"></div>
    <div class="field"><label>Country</label><select id="a-country">
      <option>Bangladesh</option><option>India</option><option>Pakistan</option><option>Malaysia</option>
      <option>Saudi Arabia</option><option>UAE</option><option>Indonesia</option>
    </select></div>
    <div class="field"><label>Password (blank = auto)</label><input id="a-pass" type="password" placeholder="auto-generate"></div>
    <div class="field"><label>OTP Resend</label>
      <select id="a-resend"><option>0</option><option>1</option><option>2</option></select>
    </div>
    <div style="display:grid;grid-template-columns:1fr 1fr;gap:8px">
      <div class="field"><label>Create Threads</label>
        <select id="a-threads-c"><option>1</option><option>2</option><option>3</option><option>5</option></select>
      </div>
      <div class="field"><label>Forgot Threads</label>
        <select id="a-threads-f"><option>1</option><option>2</option><option>3</option><option>5</option></select>
      </div>
    </div>
    <button class="btn-action btn-orange" onclick="startTool('auto')" style="margin-top:4px">🤖 Start Auto Detect</button>
  </div>

  <!-- FIND VALID -->
  <div class="card">
    <div class="card-title" style="color:var(--green2)">🔍 Find Valid Accounts</div>
    <div class="field"><label>Numbers File</label><input id="v-numbers" placeholder="/storage/emulated/0/nstool/numbers.txt"></div>
    <div class="field"><label>Threads</label>
      <select id="v-threads"><option>1</option><option>2</option><option>3</option><option>5</option><option>8</option><option>10</option></select>
    </div>
    <button class="btn-action btn-green" onclick="startTool('find_valid')" style="margin-top:4px">🔍 Start Find Valid</button>
  </div>

  <!-- CONFIRM -->
  <div class="card">
    <div class="card-title" style="color:var(--accent2)">✅ Confirm Accounts</div>
    <div class="info-box"><b>Format:</b> +number|otp (one per line)</div>
    <div class="field"><label>Confirm File Path</label><input id="cf-path" placeholder="/storage/emulated/0/nstool/OTP_Converted.txt"></div>
    <div class="field"><label>New Password</label><input id="cf-pass" type="password" placeholder="Set account password"></div>
    <div class="field"><label>Threads</label>
      <select id="cf-threads"><option>1</option><option>2</option><option>3</option><option>5</option></select>
    </div>
    <button class="btn-prim" onclick="startTool('confirm')" style="margin-top:4px">✅ Start Confirm</button>
  </div>

  <!-- OTP CONVERTER -->
  <div class="card">
    <div class="card-title" style="color:var(--orange)">🔄 OTP Converter</div>
    <div class="info-box"><b>Input:</b> CDR / SMS log file<br><b>Output:</b> OTP_Converted_*.txt</div>
    <div class="field"><label>CDR File Path</label><input id="cdr-path" placeholder="/storage/emulated/0/nstool/cdr.txt"></div>
    <button class="btn-action btn-orange" onclick="startTool('otp_converter')" style="margin-top:4px">🔄 Convert CDR</button>
  </div>

  <!-- ANTI / BROWSER -->
  <div class="card">
    <div class="card-title">⚙️ Global Settings</div>
    <div class="card-title" style="margin-top:0;font-size:10px">🛡️ ANTI-DETECTION</div>
    <div class="seg">
      <button class="on" onclick="setSeg(this,'anti','1')">Basic</button>
      <button onclick="setSeg(this,'anti','2')">Medium</button>
      <button onclick="setSeg(this,'anti','3')">Max</button>
    </div>
    <div class="card-title" style="font-size:10px">📱 BROWSER MODE</div>
    <div class="seg" style="margin-bottom:0">
      <button class="on" onclick="setSeg(this,'browser','mbasic')">mbasic</button>
      <button onclick="setSeg(this,'browser','mobile')">mobile</button>
      <button onclick="setSeg(this,'browser','desktop')">desktop</button>
    </div>
  </div>

  <button class="btn-danger" onclick="stopTool()" style="width:100%;margin-top:4px">■ Stop All</button>

  <!-- OUTPUT FILES -->
  <div id="files-section" style="margin-top:14px;display:none">
    <div class="card-title" style="margin-bottom:8px">📁 Output Files</div>
    <div class="files-row" id="files-list"></div>
  </div>
</div>

</div><!-- /content -->

<!-- LOG BAR -->
<div class="log-wrap collapsed" id="logWrap">
  <div class="log-toggle" onclick="toggleLog()">
    <span>🖥 Live Logs</span>
    <span class="log-ct" id="log-count">0 lines</span>
    <span class="toggle-icon">▲</span>
  </div>
  <div class="log-body" id="logScroll"></div>
</div>

<!-- BOTTOM NAV -->
<div class="bnav">
  <button class="bnav-btn active" id="bnav-keys" onclick="switchTab('keys')">
    <span class="bicon">🗝️</span><span class="blabel">Keys</span>
  </button>
  <button class="bnav-btn" id="bnav-create" onclick="switchTab('create')">
    <span class="bicon">➕</span><span class="blabel">Create</span>
  </button>
  <button class="bnav-btn" id="bnav-forgot" onclick="switchTab('forgot')">
    <span class="bicon">🔑</span><span class="blabel">Forgot</span>
  </button>
  <button class="bnav-btn" id="bnav-tools" onclick="switchTab('tools')">
    <span class="bicon">🔧</span><span class="blabel">Tools</span>
  </button>
</div>

</div><!-- /app -->

<script>
// ── STATE ──
const segs={anti:"1",proxy:"none",browser:"mbasic"}
let curTab="keys",polling=null,logExpanded=false,lastLogLen=0
let _lastGenKey="",_lastTrialKey=""

// ── TABS ──
function switchTab(name){
  document.querySelectorAll(".tab").forEach(t=>t.classList.remove("active"))
  document.querySelectorAll(".bnav-btn").forEach(b=>b.classList.remove("active"))
  document.getElementById("tab-"+name).classList.add("active")
  document.getElementById("bnav-"+name).classList.add("active")
  curTab=name
}

// ── SEG CONTROLS ──
function setSeg(btn,group,val){
  segs[group]=val
  btn.closest(".seg").querySelectorAll("button").forEach(b=>b.classList.remove("on"))
  btn.classList.add("on")
  if(group==="proxy")
    document.getElementById("proxy-file-row").style.display=val==="file"?"block":"none"
}

// ── LOG TOGGLE ──
function toggleLog(){
  logExpanded=!logExpanded
  document.getElementById("logWrap").className="log-wrap "+(logExpanded?"expanded":"collapsed")
}

// ── HELPERS ──
function g(id){return(document.getElementById(id)||{}).value||""}
function escHtml(s){return s.replace(/&/g,"&amp;").replace(/</g,"&lt;").replace(/>/g,"&gt;")}

function addLocalLog(msg,kind="info"){
  const el=document.getElementById("logScroll")
  const ts=new Date().toTimeString().slice(0,8)
  el.insertAdjacentHTML("beforeend",`<div class="log-line ${kind}"><span class="log-ts">${ts}</span><span class="log-msg">${escHtml(msg)}</span></div>`)
  el.scrollTop=el.scrollHeight
}

// ── TOOL START/STOP ──
function startTool(mode){
  const payload={
    mode,anti_mode:segs.anti,proxy_mode:segs.proxy,proxy_path:g("proxy-path"),browser:segs.browser,
    numbers_path:g("c-numbers")||g("f-numbers")||g("a-numbers")||g("v-numbers"),
    country:g("c-country")||g("a-country")||"Bangladesh",
    password:g("c-pass")||g("a-pass")||"",
    otp_resend:g("c-resend")||g("a-resend")||"0",
    threads:g("c-threads")||g("f-threads")||g("v-threads")||g("a-threads-c")||"1",
    threads_forgot:g("a-threads-f")||"1",
    confirm_path:g("cf-path"),cdr_path:g("cdr-path"),
  }
  if(mode==="confirm"){payload.password=g("cf-pass");payload.threads=g("cf-threads")}
  fetch("/api/start",{method:"POST",headers:{"Content-Type":"application/json"},body:JSON.stringify(payload)})
    .then(r=>r.json()).then(d=>{
      if(!d.ok){alert(d.msg);return}
      // auto expand log
      logExpanded=true
      document.getElementById("logWrap").className="log-wrap expanded"
      startPolling()
    })
}

function stopTool(){
  fetch("/api/stop",{method:"POST"}).then(()=>addLocalLog("⚠️ Stop requested","warn"))
}

// ── POLLING ──
function startPolling(){if(polling)clearInterval(polling);polling=setInterval(poll,800)}
function poll(){
  fetch("/api/status").then(r=>r.json()).then(d=>{
    const dot=document.getElementById("runDot")
    const stxt=document.getElementById("statusText")
    dot.classList.toggle("on",d.running)
    stxt.textContent=d.running?"Running...":"Idle"
    const el=document.getElementById("logScroll")
    const newLogs=d.logs.slice(lastLogLen<d.logs.length?lastLogLen:0)
    if(lastLogLen>d.logs.length){el.innerHTML="";lastLogLen=0}
    newLogs.forEach(l=>{
      el.insertAdjacentHTML("beforeend",`<div class="log-line ${l.kind}"><span class="log-ts">${l.ts}</span><span class="log-msg">${escHtml(l.msg)}</span></div>`)
    })
    lastLogLen=d.logs.length
    el.scrollTop=el.scrollHeight
    document.getElementById("log-count").textContent=lastLogLen+" lines"
    if(d.files&&d.files.length){
      document.getElementById("files-section").style.display="block"
      const fl=document.getElementById("files-list");fl.innerHTML=""
      d.files.forEach(f=>{
        const a=document.createElement("a");a.className="file-chip"
        a.textContent="📄 "+f.split("/").pop();a.href="/api/download?f="+encodeURIComponent(f)
        fl.appendChild(a)
      })
    }
    if(!d.running)clearInterval(polling)
  })
}
startPolling()

// ── TRIAL HOURS TOGGLE ──
function toggleTrialHours(){
  const v=g("t-type")
  document.getElementById("t-days-row").style.display=v==="hours"?"none":"block"
  document.getElementById("t-hours-row").style.display=v==="hours"?"block":"none"
}

// ── KEY CREATE ──
function createKey(){
  const name=g("k-name").trim(),email=g("k-email").trim()
  const days=parseInt(g("k-days"))||30,note=g("k-note").trim()
  if(!name){alert("User name is required");return}
  fetch("/api/keys/create",{method:"POST",headers:{"Content-Type":"application/json"},
    body:JSON.stringify({user_name:name,user_email:email,days,note})})
  .then(r=>r.json()).then(d=>{
    if(!d.ok){alert("Error: "+d.msg);return}
    const rec=d.record;_lastGenKey=rec.key
    const box=document.getElementById("k-result")
    box.style.display="block"
    document.getElementById("k-result-key").textContent=rec.key
    document.getElementById("k-result-info").innerHTML=
      `👤 ${escHtml(rec.user_name)} &nbsp;|&nbsp; ✉️ ${escHtml(rec.user_email||"—")}<br>⏳ ${rec.days} days &nbsp;|&nbsp; 📅 ${rec.expires_at.slice(0,10)}`
    document.getElementById("k-name").value=document.getElementById("k-email").value=document.getElementById("k-note").value=""
    loadKeys()
  })
}

function copyKey(){
  if(!_lastGenKey)return
  navigator.clipboard.writeText(_lastGenKey).then(()=>{
    const btn=document.querySelector("#k-result .cpy")
    btn.textContent="✅ Copied!";setTimeout(()=>{btn.textContent="📋 Copy Key"},2000)
  })
}

// ── TRIAL CREATE ──
function createTrial(){
  const name=g("t-name").trim(),email=g("t-email").trim()
  const type=g("t-type")
  if(!name){alert("User name required");return}
  let payload={user_name:name,user_email:email,trial_type:type,note:"Free Trial"}
  if(type==="hours"){
    const h=parseInt(g("t-hours"))||6
    payload.hours=h
  } else {
    payload.days=parseInt(g("t-days"))||1
  }
  fetch("/api/keys/trial",{method:"POST",headers:{"Content-Type":"application/json"},body:JSON.stringify(payload)})
  .then(r=>r.json()).then(d=>{
    if(!d.ok){alert("Error: "+d.msg);return}
    const rec=d.record;_lastTrialKey=rec.key
    document.getElementById("t-result").style.display="block"
    document.getElementById("t-result-key").textContent=rec.key
    document.getElementById("t-result-info").innerHTML=
      `👤 ${escHtml(rec.user_name)} &nbsp;|&nbsp; 🆓 Free Trial<br>📅 Expires: ${rec.expires_at.slice(0,16)}`
    document.getElementById("t-name").value=document.getElementById("t-email").value=""
    loadKeys()
  })
}

function copyTrialKey(){
  if(!_lastTrialKey)return
  navigator.clipboard.writeText(_lastTrialKey).then(()=>{
    const btn=document.querySelector("#t-result .cpy")
    btn.textContent="✅ Copied!";setTimeout(()=>{btn.textContent="📋 Copy Trial Key"},2000)
  })
}

// ── KEY LIST ──
function loadKeys(){
  fetch("/api/keys").then(r=>r.json()).then(d=>{
    const list=document.getElementById("k-list")
    if(!d.ok){list.innerHTML=`<div style="color:var(--red);padding:10px">${escHtml(d.msg)}</div>`;return}
    if(!d.keys.length){list.innerHTML=`<div style="text-align:center;color:var(--fg2);padding:20px;font-size:13px">No keys yet</div>`;return}
    const now=new Date()
    list.innerHTML=d.keys.map(k=>{
      const exp=new Date(k.expires_at+" UTC"),left=Math.ceil((exp-now)/86400000)
      const isTrial=k.is_trial
      let statusBadge=k.revoked?`<span class="badge badge-rev">Revoked</span>`:
        left<0?`<span class="badge badge-exp">Expired</span>`:
        isTrial?`<span class="badge badge-trial">🆓 ${left}d Trial</span>`:
        `<span class="badge badge-ok">⭐ ${left}d left</span>`
      const cardClass=k.revoked?"revoked":left<0?"expired":isTrial?"trial":"ok"
      const actv=k.activated
        ?`<span style="color:var(--green);font-size:11px">✅ ${(k.activated_at||"").slice(0,10)}</span>`
        :`<span style="color:var(--fg3);font-size:11px">Not activated</span>`
      return `<div class="key-card ${cardClass}">
        <div class="key-val">${escHtml(k.key)} <button class="btn-sm cpy" onclick="cpyRaw('${escHtml(k.key)}')">📋</button></div>
        <div class="key-meta">
          ${statusBadge}
          <span class="key-info">👤 ${escHtml(k.user_name||"—")}</span>
          <span class="key-info">📅 ${(k.expires_at||"").slice(0,10)}</span>
        </div>
        <div style="margin-bottom:8px">${actv}</div>
        ${k.note?`<div style="font-size:11px;color:var(--fg2);margin-bottom:8px">📝 ${escHtml(k.note)}</div>`:""}
        <div class="key-actions">
          <button class="btn-sm ext" onclick="extKey('${escHtml(k.key)}')">+Days</button>
          <button class="btn-sm rev" onclick="revKey('${escHtml(k.key)}')">Revoke</button>
          <button class="btn-sm del" onclick="delKey('${escHtml(k.key)}')">🗑 Del</button>
        </div>
      </div>`
    }).join("")
  })
}

function cpyRaw(key){
  navigator.clipboard.writeText(key).then(()=>{
    const tmp=document.createElement("div")
    tmp.style.cssText="position:fixed;top:50%;left:50%;transform:translate(-50%,-50%);background:var(--green);color:#000;padding:10px 20px;border-radius:10px;font-weight:700;z-index:9999;font-size:13px"
    tmp.textContent="✅ Copied!"
    document.body.appendChild(tmp)
    setTimeout(()=>tmp.remove(),1500)
  })
}

function revKey(key){
  if(!confirm("Revoke: "+key+"?"))return
  fetch("/api/keys/revoke",{method:"POST",headers:{"Content-Type":"application/json"},body:JSON.stringify({key})})
    .then(r=>r.json()).then(d=>{if(d.ok)loadKeys();else alert("Error: "+d.msg)})
}
function delKey(key){
  if(!confirm("DELETE: "+key+"?"))return
  fetch("/api/keys/delete",{method:"POST",headers:{"Content-Type":"application/json"},body:JSON.stringify({key})})
    .then(r=>r.json()).then(d=>{if(d.ok)loadKeys();else alert("Error: "+d.msg)})
}
function extKey(key){
  const days=parseInt(prompt("Add days:","7"))
  if(!days||isNaN(days))return
  fetch("/api/keys/extend",{method:"POST",headers:{"Content-Type":"application/json"},body:JSON.stringify({key,days})})
    .then(r=>r.json()).then(d=>{if(d.ok)loadKeys();else alert("Error: "+d.msg)})
}

function lookupKey(){
  const key=g("k-lookup").trim().toUpperCase()
  if(!key){alert("Enter a key");return}
  const el=document.getElementById("k-lookup-result")
  el.style.display="block";el.textContent="Loading..."
  fetch("/api/keys/lookup",{method:"POST",headers:{"Content-Type":"application/json"},body:JSON.stringify({key})})
    .then(r=>r.json()).then(d=>{
      if(!d.ok){el.innerHTML=`<span style="color:var(--red)">❌ ${escHtml(d.msg)}</span>`;return}
      const rec=d.record,now=new Date()
      const exp=new Date(rec.expires_at+" UTC"),left=Math.ceil((exp-now)/86400000)
      const st=rec.revoked?"<span class='badge badge-rev'>Revoked</span>":
        left<0?"<span class='badge badge-exp'>Expired</span>":
        rec.is_trial?`<span class='badge badge-trial'>🆓 ${left}d Trial</span>`:
        `<span class='badge badge-ok'>⭐ ${left}d left</span>`
      el.innerHTML=`
        <div style="font-family:var(--mono);color:var(--accent2);font-size:12px;margin-bottom:6px">${escHtml(rec.key)}</div>
        ${st}<br>
        👤 ${escHtml(rec.user_name||"—")} &nbsp; ✉️ ${escHtml(rec.user_email||"—")}<br>
        📅 ${(rec.created_at||"").slice(0,10)} → ${(rec.expires_at||"").slice(0,10)}<br>
        ${rec.activated?`✅ Active since ${(rec.activated_at||"").slice(0,10)}`:`⭕ Not activated`}
        ${rec.note?`<br>📝 ${escHtml(rec.note)}`:""}
      `
    })
}
</script>
</body>
</html>
"""

if __name__ == "__main__":
    port = int(os.environ.get("PORT", 5000))
    print(f"\n  ⚡ MR TOOL Admin Panel (Standalone)")
    print(f"  Developed by @deveyasin11 on Telegram")
    print(f"  → Open in browser: http://localhost:{port}")
    print(f"\n  To host on Railway/Render:")
    print(f"    Set env: PORT=8080")
    print(f"    Start command: python admin_standalone.py\n")
    app.run(host="0.0.0.0", port=port, debug=False, threaded=True)
