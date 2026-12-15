#!/usr/bin/env python3
"""Quality-focused, free RSS collector for SiliconScope."""
import json
import re
import time
import hashlib
import urllib.request
import urllib.parse
import xml.etree.ElementTree as ET

from datetime import datetime, timezone, timedelta
from pathlib import Path
from email.utils import parsedate_to_datetime
from html import unescape

ROOT = Path(__file__).resolve().parent.parent
OUT = ROOT / "data" / "news.json"

MAX_ITEMS = 200
MAX_PER_PUBLISHER = 20
LOOKBACK_DAYS = 14

# Broad industry intelligence: significant events, not general chatter.
QUERIES = [
    ('semiconductor chipmaker announces new chip OR processor OR semiconductor product', 'launch'),
    ('semiconductor HBM memory DRAM NAND technology announcement', 'launch'),
    ('semiconductor advanced packaging chiplet technology breakthrough', 'launch'),
    ('semiconductor fabrication plant fab investment expansion capacity', 'investment'),
    ('TSMC Samsung Intel semiconductor fab manufacturing investment', 'investment'),
    ('semiconductor acquisition merger strategic partnership', 'business'),
    ('semiconductor company quarterly results revenue forecast market', 'market'),
    ('semiconductor supply chain shortage allocation lead time memory pricing', 'supply'),
    ('semiconductor equipment wafer fab ASML Applied Materials Lam Research announcement', 'industry'),
    ('automotive semiconductor ADAS power semiconductor SiC GaN announcement', 'launch'),
    ('semiconductor export controls trade restrictions industry', 'policy'),

    # Component engineering: lifecycle and product-change signals.
    ('electronic components manufacturer product discontinuance EOL', 'lifecycle'),
    ('semiconductor manufacturer last time buy LTB NRND notice', 'lifecycle'),
    ('semiconductor product change notification PCN manufacturer', 'pcn'),
    ('electronic component PCN product change notification manufacturer', 'pcn'),
    ('semiconductor RoHS REACH SVHC compliance manufacturer notice', 'compliance'),

    # Manufacturer-specific discovery searches.
    ('site:ti.com product change notification PCN discontinuance', 'pcn'),
    ('site:nxp.com product discontinuance PCN last time buy', 'lifecycle'),
    ('site:st.com product change notification PCN discontinuance', 'pcn'),
    ('site:infineon.com product change notification discontinuance', 'pcn'),
    ('site:renesas.com product discontinuance PCN last time buy', 'lifecycle'),
    ('site:microchip.com product change notification discontinuance', 'pcn'),
    ('site:onsemi.com product discontinuance PCN', 'lifecycle'),
    ('site:murata.com product change notification electronic components', 'pcn'),
    ('site:tdk.com product change notification electronic components', 'pcn'),
    ('site:vishay.com product change notification discontinuance', 'pcn'),
    ('site:littelfuse.com product change notification discontinuance', 'pcn'),
    ('site:molex.com product change notification PCN', 'pcn'),
    ('site:te.com product change notification electronic components', 'pcn'),
    ('site:micron.com HBM DRAM NAND memory announcement', 'launch'),
    ('site:news.samsung.com semiconductor memory announcement', 'launch'),
    ('site:news.skhynix.com HBM DRAM NAND announcement', 'launch'),
]

# Publisher names that can be classified as manufacturer-originated.
OFFICIAL_PUBLISHERS = [
    'texas instruments', 'ti.com', 'nxp', 'stmicroelectronics',
    'stmicroelectronics', 'infineon', 'renesas', 'microchip',
    'onsemi', 'on semiconductor', 'murata', 'tdk', 'vishay',
    'littelfuse', 'molex', 'te connectivity', 'micron',
    'samsung semiconductor', 'samsung electronics', 'sk hynix',
    'tsmc', 'intel', 'amd', 'qualcomm', 'broadcom',
    'analog devices', 'adi', 'rohm', 'yageo', 'kemet',
    'avx', 'kyocera', 'nexperia', 'diodes incorporated',
    'monolithic power systems', 'mps', 'asm international',
]

# Remove noise that is not an industry announcement or formal notice.
BLOCKED_SOURCE_TERMS = [
    'forum', 'community', 'support forum', 'developer community',
    'careers', 'career', 'jobs', 'job board',
]

BLOCKED_TITLE_TERMS = [
    'how do i', 'how to access', 'anyone know', 'please help',
    'different behavior', 'not working', 'discussion',
    'forum', 'community question', 'job opening',
    'job vacancy', 'hiring', 'salary', 'senior manager',
    'director of', 'engineer jobs', 'career opportunity',
    'internship', 'webinar registration',
]

SIGNAL_TERMS = [
    'announces', 'announced', 'launches', 'launched', 'unveils',
    'introduces', 'introduction', 'breakthrough', 'first to ship',
    'mass production', 'volume production', 'investment',
    'acquisition', 'acquires', 'merger', 'partnership',
    'manufacturing', 'fab expansion', 'capacity expansion',
    'technology roadmap', 'record revenue', 'forecast',
    'hbm', 'dram', 'nand', 'chiplet', 'advanced packaging',
    'silicon carbide', 'gan', 'sic', 'wafer',
    'product discontinuance', 'discontinued', 'end of life',
    'last time buy', 'nrnd', 'product change notification',
    'pcn', 'rohs', 'reach', 'svhc',
    'allocation', 'lead time', 'shortage', 'price increase',
]

def clean(value):
    value = unescape(value or '')
    value = re.sub(r'<[^>]*>', ' ', value)
    return re.sub(r'\s+', ' ', value).strip()

def category_for(title, default):
    t = title.lower()

    if any(x in t for x in [
        'last time buy', 'end of life', 'discontinuance',
        'discontinued', 'nrnd', 'eol'
    ]):
        return 'lifecycle'

    if any(x in t for x in ['pcn', 'product change notification']):
        return 'pcn'

    if any(x in t for x in ['rohs', 'reach', 'svhc']):
        return 'compliance'

    if any(x in t for x in [
        'shortage', 'lead time', 'allocation', 'supply chain',
        'price increase'
    ]):
        return 'supply'

    return default

def is_official_publisher(source):
    s = source.lower()
    return any(name in s for name in OFFICIAL_PUBLISHERS)

def is_noise(title, source):
    t = title.lower()
    s = source.lower()

    if any(x in s for x in BLOCKED_SOURCE_TERMS):
        return True

    if any(x in t for x in BLOCKED_TITLE_TERMS):
        return True

    return False

def parse_item(item, default_category):
    title = clean(item.findtext('title'))
    link = (item.findtext('link') or '').strip()
    description = clean(item.findtext('description'))

    source_node = item.find('source')
    publisher = clean(source_node.text if source_node is not None else '')

    if not title or not link or is_noise(title, publisher):
        return None

    combined = (title + ' ' + description).lower()

    if not any(term in combined for term in SIGNAL_TERMS):
        return None

    # Avoid treating ordinary job/forum pages as manufacturer notices.
    official = is_official_publisher(publisher)

    pub = item.findtext('pubDate') or ''
    try:
        dt = parsedate_to_datetime(pub).astimezone(timezone.utc)
        ts = int(dt.timestamp())
        published = dt.isoformat()

        if dt < datetime.now(timezone.utc) - timedelta(days=LOOKBACK_DAYS):
            return None
    except Exception:
        ts = 0
        published = ''

    category = category_for(title, default_category)

    identity_text = re.sub(r'[^a-z0-9]+', ' ', title.lower()).strip()
    identity = hashlib.sha256(identity_text.encode()).hexdigest()[:20]

    return {
        'id': identity,
        'title': title,
        'url': link,
        'source': publisher or 'Unknown publisher',
        'published': published,
        'published_ts': ts,
        'snippet': description[:700],
        'category': category,
        'source_type': 'manufacturer' if official else 'industry',
        'discovered_at': datetime.now(timezone.utc).isoformat(),
        'verification': 'unverified'
    }

def fetch(query, category):
    url = 'https://news.google.com/rss/search?' + urllib.parse.urlencode({
        'q': query + ' when:14d',
        'hl': 'en-IN',
        'gl': 'IN',
        'ceid': 'IN:en'
    })

    request = urllib.request.Request(
        url,
        headers={'User-Agent': 'Mozilla/5.0 SiliconScope/2.0'}
    )

    try:
        with urllib.request.urlopen(request, timeout=25) as response:
            root = ET.fromstring(response.read())
    except Exception as exc:
        print('Feed warning:', query, str(exc)[:150])
        return []

    results = []

    for node in root.findall('.//item'):
        record = parse_item(node, category)
        if record:
            results.append(record)

    return results

def main():
    print('SiliconScope quality collector started.')

    records = {}
    fetched = 0
    rejected_or_filtered = 0

    for query, category in QUERIES:
        results = fetch(query, category)
        fetched += len(results)

        for record in results:
            key = record['id']

            # Keep one copy of repeated headlines.
            old = records.get(key)
            if old is None or (
                record['source_type'] == 'manufacturer'
                and old['source_type'] != 'manufacturer'
            ):
                records[key] = record

        print('Completed:', query[:75], '| accepted:', len(results))
        time.sleep(0.7)

    # Prefer manufacturer-originated notices, then newest industry news.
    items = sorted(
        records.values(),
        key=lambda x: (
            x['source_type'] == 'manufacturer',
            x['published_ts']
        ),
        reverse=True
    )

    # Prevent one publisher from dominating the dashboard.
    publisher_counts = {}
    selected = []

    for item in items:
        publisher = item['source'].lower()
        if publisher_counts.get(publisher, 0) >= MAX_PER_PUBLISHER:
            continue

        publisher_counts[publisher] = publisher_counts.get(publisher, 0) + 1
        selected.append(item)

        if len(selected) >= MAX_ITEMS:
            break

    OUT.parent.mkdir(parents=True, exist_ok=True)

    payload = {
        'generated_at': datetime.now(timezone.utc).isoformat(),
        'item_count': len(selected),
        'items': selected,
        'notice': (
            'Quality-filtered RSS discovery. All records remain unverified. '
            'Confirm lifecycle, PCN, LTB, MPN and compliance claims against '
            'the original manufacturer document.'
        )
    }

    OUT.write_text(
        json.dumps(payload, ensure_ascii=False, indent=2),
        encoding='utf-8'
    )

    print('')
    print('Collection complete.')
    print('Accepted feed records:', fetched)
    print('Unique headlines stored:', len(selected))
    print('Database:', OUT)

if __name__ == '__main__':
    main()
