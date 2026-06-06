import urllib.request
import json

r = urllib.request.urlopen('http://localhost:8000/nav/status')
d = json.loads(r.read())
matched = [f for f in d if f['scheme_matched']]
unmatched = [f for f in d if not f['scheme_matched']]
print(f"Total: {len(d)} funds, Matched: {len(matched)}, Unmatched: {len(unmatched)}")
print(f"\n--- MATCHED ({len(matched)}) ---")
for f in matched:
    print(f"  {f['fund_name']:<40} scheme={f['scheme_code']:<10} navs={f['nav_record_count']}")
print(f"\n--- UNMATCHED ({len(unmatched)}) ---")
for f in unmatched:
    print(f"  {f['fund_name']:<40} navs={f['nav_record_count']}")
