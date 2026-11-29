# Dileep Explains -> Instagram Reels (26 Nov 2026). Same idea as shorts_daily.py (YouTube):
#   python ig_daily.py <te|hi|en>     env: IG_TOKEN, DRY (1 = test, default), PER_RUN (Reels to post this run, default 1), R2 secrets
# Queue: data/ig/queue_<lang>.json (built on the laptop by E:/mb_builds/shorts_v1/ig_queue.py from the YouTube queue + trending extras).
# Each item: id, r2 (video key), caption (Instagram style). Never posts twice: a Reel is skipped if a post on the account already
# starts with the same first caption line. Official Instagram API (Instagram Login): container -> wait FINISHED -> publish.
# 29 Nov 2026 (owner changes captions to a new hook style): a Reel ALSO counts as posted when its queue id is in data/ig/posted_<lang>.json
# (queue id -> Instagram media id, written on the laptop), so a changed caption never makes it post again. DRY runs also list the
# account's posted Reels (POSTED_MEDIA lines: media id, permalink, first caption line) so the laptop can keep that map complete, and try
# the caption edits in data/ig/caption_probe.json (media id -> caption), reading the caption back to see if the API really changed it.
# Logs show only channel, time, first caption line and status; never tokens or links.
import json, os, sys, time, urllib.parse, urllib.request, urllib.error
import boto3
from botocore.config import Config
lang = sys.argv[1]; TOK = os.environ["IG_TOKEN"]; DRY = os.environ.get("DRY", "1") != "0"
PER_RUN = max(1, int(os.environ.get("PER_RUN") or 1)); G = "https://graph.facebook.com/v21.0"
# 26 Nov: Unified-login system-user tokens (EAA...) work on graph.facebook.com with the Instagram user id (never expire)
IGID = {"te": "17841480380999841", "hi": "17841471261573957", "en": "17841455959333714"}[lang]
S3 = boto3.client("s3", endpoint_url=os.environ["CF_R2_ENDPOINT"], aws_access_key_id=os.environ["CF_R2_ACCESS_KEY_ID"],
                  aws_secret_access_key=os.environ["CF_R2_SECRET_ACCESS_KEY"], region_name="auto", config=Config(signature_version="s3v4"))
def log(*a): print("RESULT", lang, *a, flush=True)
def call(method, path, params=None):
    params = dict(params or {}, access_token=TOK); url = G + path
    if method == "GET": req = urllib.request.Request(url + "?" + urllib.parse.urlencode(params))
    else: req = urllib.request.Request(url, data=urllib.parse.urlencode(params).encode(), method="POST")
    try:
        with urllib.request.urlopen(req, timeout=120) as r: return json.loads(r.read())
    except urllib.error.HTTPError as e:
        msg = e.read().decode("utf-8", "ignore")
        try: msg = json.loads(msg)["error"].get("message", msg)
        except Exception: pass
        raise RuntimeError(f"HTTP {e.code}: {str(msg)[:160]}") from None
me = call("GET", f"/{IGID}", {"fields": "username,media_count"}); log("account", me.get("username"), "posts", me.get("media_count"))
posted = set(); F = "caption,permalink,timestamp,media_product_type" if DRY else "caption"; nxt = {"fields": F, "limit": 100}
for _ in range(5):
    r = call("GET", f"/{IGID}/media", nxt)
    for m in r.get("data", []):
        posted.add((m.get("caption") or "").split("\n")[0].strip())
        if DRY: print("POSTED_MEDIA", lang, m["id"], m.get("permalink", ""), m.get("timestamp", ""), m.get("media_product_type", ""), "|", (m.get("caption") or "").split("\n")[0][:90], flush=True)
    cur = r.get("paging", {}).get("cursors", {}).get("after")
    if not cur or not r.get("paging", {}).get("next"): break
    nxt = {"fields": F, "limit": 100, "after": cur}
q = json.load(open(f"data/ig/queue_{lang}.json", encoding="utf-8"))["items"]
_pm = f"data/ig/posted_{lang}.json"                       # 29 Nov: queue id -> media id of every Reel already posted
posted_ids = json.load(open(_pm, encoding="utf-8")).get("items", {}) if os.path.exists(_pm) else {}
todo = [i for i in q if i["id"] not in posted_ids and i["caption"].split("\n")[0].strip() not in posted]
if DRY and os.path.exists("data/ig/caption_probe.json"):   # 29 Nov: can the API edit a published Reel's caption? (try, then read back)
    for mid, cap in json.load(open("data/ig/caption_probe.json", encoding="utf-8")).get(lang, {}).items():
        if cap == "__SAME__":                                  # no-op probe: re-send the caption it already has
            cap = call("GET", f"/{mid}", {"fields": "caption"}).get("caption") or ""
        try: res = call("POST", f"/{mid}", {"caption": cap})
        except Exception as e: res = str(e)[:160]
        try: now = (call("GET", f"/{mid}", {"fields": "caption"}).get("caption") or "")
        except Exception as e: now = "read failed " + str(e)[:80]
        log("CAPTION_PROBE", mid, "| API answer:", str(res)[:160], "| caption changed:", now.strip() == cap.strip(), "| first line now:", now.split("\n")[0][:70])
log(f"queue {len(q)}, already posted {len(q) - len(todo)}, left {len(todo)}")
done = 0
for it in todo:
    if done >= PER_RUN: break
    first = it["caption"].split("\n")[0][:70]
    if DRY: log("DRY would post |", first, "|", it["r2"].split("/")[-1]); done += 1; continue
    url = S3.generate_presigned_url("get_object", Params={"Bucket": "eduorbex-media", "Key": it["r2"]}, ExpiresIn=6 * 3600)
    try:
        body = {"media_type": "REELS", "video_url": url, "caption": it["caption"], "share_to_feed": "true", "is_ai_generated": "true"}   # 26 Nov: AI-content label (owner rule: disclose AI voice)
        try: c = call("POST", f"/{IGID}/media", body)
        except RuntimeError as e:
            if "is_ai_generated" not in str(e) and "param" not in str(e).lower(): raise
            body.pop("is_ai_generated"); log("AI label not accepted by the API, posting without it |", str(e)[:100]); c = call("POST", f"/{IGID}/media", body)
        cid = c["id"]; st = ""
        for _ in range(60):                                  # Instagram downloads + processes the video (usually 1-3 min)
            time.sleep(15); st = call("GET", f"/{cid}", {"fields": "status_code,status"}).get("status_code", "")
            if st in ("FINISHED", "ERROR", "EXPIRED"): break
        if st != "FINISHED": log("NOT POSTED", first, "| container status", st); continue
        p = call("POST", f"/{IGID}/media_publish", {"creation_id": cid})
        log("POSTED", first, "| media", p.get("id")); done += 1
    except Exception as e:
        log("ERROR", first, "|", str(e)[:200])
        if "limit" in str(e).lower(): break                  # publishing limit (50 per 24 h) -> stop for today
log("done", done, "| still waiting", max(0, len(todo) - done))
