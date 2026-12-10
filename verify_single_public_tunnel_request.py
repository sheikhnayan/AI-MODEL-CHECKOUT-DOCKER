import json
import time
import urllib.request
import urllib.parse
from http.cookiejar import CookieJar

COOKIE_JAR = CookieJar()
OPENER = urllib.request.build_opener(urllib.request.HTTPCookieProcessor(COOKIE_JAR))

def run_single_authenticated_request():
    base_url = "http://127.0.0.1:8001"
    slug = "cats-nola"
    checkout_url = f"{base_url}/{slug}/ai-upsell/checkout"
    recommend_url = f"{base_url}/{slug}/ai-upsell/recommend"

    print("=" * 80)
    print("STAGE 7.12B: SINGLE AUTHENTICATED PUBLIC TUNNEL REQUEST")
    print("=" * 80)
    print(f"Target Venue: {slug} (Cats Meow New Orleans)")
    print(f"Checkout URL: {checkout_url}")
    print(f"Recommend Endpoint: {recommend_url}")

    # 1. Initialize checkout session and grab CSRF token
    req = urllib.request.Request(checkout_url, headers={"User-Agent": "CartVIP-Audit/1.0"})
    with OPENER.open(req) as resp:
        html = resp.read().decode("utf-8")
        status = resp.status

    csrf_token = ""
    for line in html.splitlines():
        if 'name="csrf-token"' in line or 'name="_token"' in line:
            import re
            m = re.search(r'content="([^"]+)"', line)
            if m:
                csrf_token = m.group(1)
                break
            m = re.search(r'value="([^"]+)"', line)
            if m:
                csrf_token = m.group(1)
                break

    print(f"Session Initialized (HTTP {status}) | CSRF Token: {'Found (' + csrf_token[:10] + '...)' if csrf_token else 'Missing'}")

    payload = {
        "message": "We have 4 guests and our budget is $2,000. We want the best VIP experience. What do you recommend?",
        "package_id": 71,
        "guests": 4
    }

    req_data = json.dumps(payload).encode("utf-8")
    req = urllib.request.Request(
        recommend_url,
        data=req_data,
        headers={
            "Content-Type": "application/json",
            "Accept": "application/json",
            "X-CSRF-TOKEN": csrf_token,
            "X-Requested-With": "XMLHttpRequest",
            "User-Agent": "CartVIP-Audit/1.0"
        }
    )

    print("\nDispatching single authenticated request through Laravel AiUpsellServiceClient...")
    t0 = time.time()
    try:
        with OPENER.open(req, timeout=60) as resp:
            raw_body = resp.read().decode("utf-8")
            status_code = resp.status
    except urllib.error.HTTPError as e:
        status_code = e.code
        raw_body = e.read().decode("utf-8")
    except Exception as e:
        status_code = 0
        raw_body = str(e)

    latency = round(time.time() - t0, 3)

    print(f"\nResponse Received:")
    print(f"HTTP Status: {status_code}")
    print(f"Round-trip Latency: {latency}s")

    try:
        data = json.loads(raw_body)
        print("\nJSON Response Payload:")
        print(json.dumps(data, indent=2))
    except Exception:
        print("\nRaw Body (Non-JSON):")
        print(raw_body)

if __name__ == "__main__":
    run_single_authenticated_request()

