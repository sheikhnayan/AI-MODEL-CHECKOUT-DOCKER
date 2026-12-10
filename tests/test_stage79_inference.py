import urllib.request
import re
import json
import time
from http.cookiejar import CookieJar

def test_inference(slug="vegashustlerclub", prompt="We have 4 guests visiting this Friday for a bachelor celebration with a $1500 budget. What is the best VIP table?"):
    cj = CookieJar()
    opener = urllib.request.build_opener(urllib.request.HTTPCookieProcessor(cj))

    checkout_url = f"http://127.0.0.1:8001/{slug}/ai-upsell/checkout"
    rec_url = f"http://127.0.0.1:8001/{slug}/ai-upsell/recommend"

    # 1. Fetch checkout page to initialize session and get CSRF token
    with opener.open(checkout_url) as resp:
        html = resp.read().decode('utf-8')

    m = re.search(r'<meta\s+name=["\']csrf-token["\']\s+content=["\'](.*?)["\']', html)
    csrf_token = m.group(1) if m else None
    print(f"[*] Initialized Session for {slug}. CSRF token found: {bool(csrf_token)}")

    payload = {
        "message": prompt,
        "guests": 4,
        "context": {
            "guests": 4,
            "budget": 2000,
            "preference": "vip"
        }
    }

    req = urllib.request.Request(
        rec_url,
        data=json.dumps(payload).encode('utf-8'),
        headers={
            "Content-Type": "application/json",
            "Accept": "application/json",
            "X-CSRF-TOKEN": csrf_token
        }
    )

    print(f"\n[*] Sending request to Laravel for '{slug}': '{prompt}'")
    start_time = time.time()
    try:
        with opener.open(req) as resp:
            elapsed = time.time() - start_time
            status_code = resp.status
            body = resp.read().decode('utf-8')
            data = json.loads(body)

        print(f"[*] Response received in {elapsed:.2f} seconds (HTTP {status_code})")
        print("\n--- RESPONSE SUMMARY ---")
        print(f"Success: {data.get('success')}")
        print(f"Reply: {data.get('reply')}")
        rec = data.get('suggested_package') or data.get('recommended_package')
        if rec:
            print(f"Recommended Package ID: {rec.get('id')}")
            print(f"Recommended Package Name: {rec.get('name')}")
            print(f"Grand Total: ${rec.get('grand_total')}")
        print(f"Context: {data.get('context')}")

        return True, elapsed
    except urllib.error.HTTPError as e:
        elapsed = time.time() - start_time
        print(f"HTTP Error {e.code} after {elapsed:.2f}s: {e.read().decode('utf-8')}")
        return False, elapsed

if __name__ == '__main__':
    print("=== TEST 1: Vegas Hustler Club ===")
    test_inference("vegashustlerclub", "We have 4 guests visiting this Friday for a bachelor celebration with a $1500 budget. What is the best VIP table?")
    print("\n=== TEST 2: Cats Meow New Orleans ===")
    test_inference("cats-nola", "We have 4 guests for a birthday VIP celebration with a $2000 budget.")
