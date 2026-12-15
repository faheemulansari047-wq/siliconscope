#!/usr/bin/env python3
"""Free RSS collector for SiliconScope. Uses Python standard library only."""
import json, re, time, hashlib, urllib.request, urllib.parse, xml.etree.ElementTree as ET
from datetime import datetime, timezone
from pathlib import Path
from email.utils import parsedate_to_datetime

ROOT = Path(__file__).resolve().parent.parent
OUT = ROOT / "data" / "news.json"
MAX_ITEMS = 500
QUERIES = [
    ("semiconductor product launch OR new chip OR processor announcement", "launch", "industry"),
    ('semiconductor EOL OR "end of life" OR NRND OR "last time buy"', "lifecycle", "industry"),
    ('semiconductor PCN OR "product change notification" OR discontinuation', "pcn", "industry"),
    ('component shortage OR semiconductor lead time OR allocation OR pricing', "supply", "industry"),
    ('electronics RoHS OR REACH SVHC semiconductor component compliance', "compliance", "industry"),
    ('counterfeit semiconductor components electronics alert', "counterfeit", "industry"),
    ('site:ti.com "product change notification" OR PCN semiconductor', "pcn", "manufacturer"),
    ('site:nxp.com PCN OR product discontinuance OR last time buy', "lifecycle", "manufacturer"),
    ('site:st.com PCN OR product discontinuance OR product change', "pcn", "manufacturer"),
    ('site:infineon.com PCN OR product discontinuance OR last time buy', "lifecycle", "manufacturer"),
    ('site:renesas.com PCN OR product discontinuance OR last time buy', "lifecycle", "manufacturer"),
    ('site:microchip.com PCN OR product change OR end of life semiconductor', "pcn", "manufacturer"),
    ('site:onsemi.com PCN OR product discontinuance OR end of life', "lifecycle", "manufacturer"),
    ('site:murata.com PCN OR product discontinuance electronic components', "pcn", "manufacturer"),
    ('site:tdk.com PCN OR product discontinuance electronic components', "pcn", "manufacturer"),
    ('site: Vishay.com PCN OR product discontinuance', "pcn", "manufacturer"),
    ('site: samsung.com semiconductor new memory product announcement', "launch", "manufacturer"),
    ('site: micron.com memory product announcement semiconductor', "launch", "manufacturer"),
]
def clean(s):
    return re.sub(r"\s+", " ", re.sub(r"<[^>]+>", " ", s or "")).strip()
def categorize(title, default):
    t = title.lower()
    if any(x in t for x in ["last time buy","end of life","eol","nrnd","discontinu"]): return "lifecycle"
    if any(x in t for x in ["pcn","product change notification","product change"]): return "pcn"
    if any(x in t for x in ["rohs","reach","svhc","compliance"]): return "compliance"
    if any(x in t for x in ["counterfeit","fake component"]): return "counterfeit"
    if any(x in t for x in ["shortage","lead time","allocation","supply chain","price increase"]): return "supply"
    if any(x in t for x in ["launch","introduc","unveil","announces","announced","new chip","processor"]): return "launch"
    return default
def fetch(query, category, source_type):
    url = "https://news.google.com/rss/search?" + urllib.parse.urlencode({"q": query, "hl":"en-IN", "gl":"IN", "ceid":"IN:en"})
    req = urllib.request.Request(url, headers={"User-Agent":"Mozilla/5.0 SiliconScopeFreeNewsCollector/1.0"})
    try:
        with urllib.request.urlopen(req, timeout=25) as response:
            xml = response.read()
        root = ET.fromstring(xml)
    except Exception as exc:
        print("Feed failed:", query, str(exc)[:180]); return []
    out=[]
    for item in root.findall(".//item"):
        title=clean(item.findtext("title"))
        link=(item.findtext("link") or "").strip()
        pub=(item.findtext("pubDate") or "").strip()
        desc=clean(item.findtext("description"))
        source_el=item.find("source")
        publisher=clean(source_el.text if source_el is not None else "")
        if not title or not link: continue
        try:
            dt=parsedate_to_datetime(pub).astimezone(timezone.utc)
            ts=int(dt.timestamp()); published=dt.isoformat()
        except Exception:
            ts=0; published=""
        # Google News RSS sometimes wraps original publisher URL in the article URL.
        identity=hashlib.sha256((title.lower()+"|"+link).encode()).hexdigest()[:20]
        out.append({"id":identity,"title":title,"url":link,"source":publisher or "Google News RSS","published":published,"published_ts":ts,"snippet":desc[:500],"category":categorize(title,category),"source_type":source_type,"discovered_at":datetime.now(timezone.utc).isoformat(),"verification":"unverified"})
    return out

def main():
    existing={}
    if OUT.exists():
        try:
            old=json.loads(OUT.read_text(encoding="utf-8"))
            existing={x.get("id"):x for x in old.get("items",[]) if x.get("id")}
        except Exception: pass
    found=0
    for query,cat,source_type in QUERIES:
        for item in fetch(query,cat,source_type):
            # Never upgrade a Google News discovery to confirmed merely because query targets a manufacturer domain.
            existing[item["id"]]=item; found+=1
        time.sleep(1.0)
    items=sorted(existing.values(),key=lambda x:x.get("published_ts",0),reverse=True)[:MAX_ITEMS]
    OUT.parent.mkdir(parents=True,exist_ok=True)
    payload={"generated_at":datetime.now(timezone.utc).isoformat(),"item_count":len(items),"items":items,"notice":"Discovery feed only. Verify EOL, PCN, LTB, MPN and compliance claims against the original manufacturer document."}
    OUT.write_text(json.dumps(payload,ensure_ascii=False,indent=2),encoding="utf-8")
    print(f"Collected {found} feed entries; stored {len(items)} unique items.")

if __name__=="__main__": main()
