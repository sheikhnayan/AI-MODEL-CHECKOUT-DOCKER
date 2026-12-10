import json
import time
import urllib.request
import urllib.parse
from http.cookiejar import CookieJar

BASE_URL = "http://127.0.0.1:8001"

class Client:
    def __init__(self):
        self.cj = CookieJar()
        self.opener = urllib.request.build_opener(urllib.request.HTTPCookieProcessor(self.cj))
        self.csrf_token = None

    def get(self, url):
        req = urllib.request.Request(url, headers={"User-Agent": "CartVIP-Test/1.0"})
        with self.opener.open(req) as resp:
            html = resp.read().decode('utf-8')
            # Extract CSRF token from meta or input
            import re
            m = re.search(r'name=["\']csrf-token["\']\s+content=["\']([^"\']+)["\']', html)
            if not m:
                m = re.search(r'content=["\']([^"\']+)["\']\s+name=["\']csrf-token["\']', html)
            if not m:
                m = re.search(r'name=["\']_token["\']\s+value=["\']([^"\']+)["\']', html)
            if m:
                self.csrf_token = m.group(1)
            return resp.status, html

    def post_json(self, url, data):
        headers = {
            "Content-Type": "application/json",
            "Accept": "application/json",
            "User-Agent": "CartVIP-Test/1.0"
        }
        if self.csrf_token:
            headers["X-CSRF-TOKEN"] = self.csrf_token

        body = json.dumps(data).encode('utf-8')
        req = urllib.request.Request(url, data=body, headers=headers)
        try:
            with self.opener.open(req) as resp:
                return resp.status, json.loads(resp.read().decode('utf-8'))
        except urllib.error.HTTPError as e:
            try:
                err_data = json.loads(e.read().decode('utf-8'))
            except Exception:
                err_data = {"error": str(e)}
            return e.code, err_data

def test_cats_meow():
    print("\n" + "=" * 80)
    print("TEST SUITE 1: CATS MEOW NEW ORLEANS (8 TURNS)")
    print("=" * 80)
    client = Client()
    slug = "cats-nola"
    url = f"{BASE_URL}/{slug}/ai-upsell/recommend"

    # Get CSRF token or initial session
    status, _ = client.get(f"{BASE_URL}/{slug}/ai-upsell/checkout")
    print(f"Checkout page init: HTTP {status}")

    turns = [
        # Turn 1
        {
            "name": "Turn 1: Initial party & budget (4 guests, $2,000 budget)",
            "payload": {
                "message": "We have 4 guests and our budget is $2,000. We want the best VIP experience. What do you recommend?",
                "package_id": 71,
                "guests": 4
            },
            "expected_check": lambda d: (
                d.get("context", {}).get("guests") == 4 and
                d.get("context", {}).get("budget") == 2000.0 and
                d.get("recommended_package", {}).get("package_type") == "table" and
                d.get("recommended_package", {}).get("grand_total") <= 2000.0
            )
        },
        # Turn 2
        {
            "name": "Turn 2: Change to 8 guests, $2,000 budget",
            "payload": {
                "message": "Actually, we are 8 guests and our budget is $2,000.",
                "package_id": 71,
            },
            "expected_check": lambda d: (
                d.get("context", {}).get("guests") == 8 and
                d.get("context", {}).get("budget") == 2000.0 and
                ("No VIP table" in d.get("reply", "") or d.get("recommended_package", {}).get("package_type") == "ticket")
            )
        },
        # Turn 3
        {
            "name": "Turn 3: Change budget to $3,000 (Dynamic Context Correction)",
            "payload": {
                "message": "My budget is now $3,000.",
                "package_id": 71,
            },
            "expected_check": lambda d: (
                d.get("context", {}).get("budget") == 3000.0 and
                d.get("context", {}).get("guests") == 8 and
                "2,000" not in d.get("reply", "") and
                ("3,000" in d.get("reply", "") or "$3000" in d.get("reply", ""))
            )
        },
        # Turn 4
        {
            "name": "Turn 4: Ask specifically for VIP tables",
            "payload": {
                "message": "I want VIP, not general admission. Do you have VIP tables for our party?",
                "package_id": 71,
            },
            "expected_check": lambda d: (
                "No VIP table" in d.get("reply", "") or "Top Cats Balcony Bar" in d.get("reply", "")
            )
        },
        # Turn 5
        {
            "name": "Turn 5: Ask for the most premium option within budget",
            "payload": {
                "message": "What is the most premium option within budget?",
                "package_id": 71,
            },
            "expected_check": lambda d: (
                d.get("recommended_package") is not None and
                d.get("recommended_package", {}).get("grand_total") <= 3000.0
            )
        },
        # Turn 6
        {
            "name": "Turn 6: Ask for a cheaper alternative",
            "payload": {
                "message": "What is a cheaper alternative for us?",
                "package_id": 71,
            },
            "expected_check": lambda d: (
                d.get("recommended_package", {}).get("id") == 71 or
                d.get("recommended_package", {}).get("package_type") == "ticket"
            )
        },
        # Turn 7
        {
            "name": "Turn 7: Ask why the system recommends a package substantially below the budget",
            "payload": {
                "message": "Why do you recommend a package substantially below the budget?",
                "package_id": 71,
            },
            "expected_check": lambda d: (
                ("exceed your budget" in d.get("reply", "") or "capacity" in d.get("reply", "") or "unspent" in d.get("reply", ""))
            )
        },
        # Turn 8
        {
            "name": "Turn 8: Ask for an upgrade from the currently selected package",
            "payload": {
                "message": "Can you recommend an upgrade from my currently selected package?",
                "package_id": 71,
            },
            "expected_check": lambda d: (
                "incremental" in d.get("reply", "").lower() or
                "difference" in d.get("reply", "").lower() or
                d.get("incremental_upgrade") is not None
            )
        },
    ]

    results = []
    for t in turns:
        t0 = time.time()
        status, data = client.post_json(url, t["payload"])
        lat = round(time.time() - t0, 3)
        passed = t["expected_check"](data) if status == 200 else False

        print(f"\n--- {t['name']} ---")
        print(f"Status: {status} | Latency: {lat}s | Passed: {passed}")
        if status == 200:
            print(f"Context: {data.get('context')}")
            rec = data.get('recommended_package')
            if rec:
                print(f"Recommended: ID {rec.get('id')} - {rec.get('name')} ({rec.get('package_type')}) | Grand Total: ${rec.get('grand_total')} | Diff: ${rec.get('price_difference')}")
            cats = data.get('categories', {})
            print(f"Categories: BestMatch={cats.get('best_match_within_budget', {}).get('name') if cats.get('best_match_within_budget') else 'None'} | Upgrade={cats.get('premium_upgrade_within_budget', {}).get('name') if cats.get('premium_upgrade_within_budget') else 'None'} | AboveBudget={cats.get('premium_option_above_budget', {}).get('name') if cats.get('premium_option_above_budget') else 'None'} | Alt={cats.get('affordable_alternative', {}).get('name') if cats.get('affordable_alternative') else 'None'}")
            print(f"Reply: {data.get('reply')[:250]}...")
        else:
            print(f"Error: {data}")

        results.append({"turn": t["name"], "passed": passed, "latency": lat, "status": status, "data": data})
        time.sleep(1.0)

    return results

def test_hustler_club():
    print("\n" + "=" * 80)
    print("TEST SUITE 2: HUSTLER CLUB LAS VEGAS (7 TURNS)")
    print("=" * 80)
    client = Client()
    slug = "vegashustlerclub"
    url = f"{BASE_URL}/{slug}/ai-upsell/recommend"

    status, _ = client.get(f"{BASE_URL}/{slug}/ai-upsell/checkout")
    print(f"Checkout page init: HTTP {status}")

    turns = [
        # Turn 1
        {
            "name": "Turn 1: 4 guests, $2,000 budget",
            "payload": {
                "message": "We have 4 guests and our budget is $2,000. What do you recommend?",
                "package_id": 25,
                "guests": 4
            },
            "expected_check": lambda d: (
                d.get("context", {}).get("guests") == 4 and
                d.get("context", {}).get("budget") == 2000.0 and
                d.get("recommended_package", {}).get("grand_total") <= 2000.0 and
                d.get("recommended_package", {}).get("package_type") == "table"
            )
        },
        # Turn 2
        {
            "name": "Turn 2: Ask for the best VIP experience",
            "payload": {
                "message": "What is the best VIP experience for our party?",
                "package_id": 25,
            },
            "expected_check": lambda d: (
                d.get("recommended_package", {}).get("package_type") == "table" and
                d.get("recommended_package", {}).get("grand_total") <= 2000.0 and
                d.get("recommended_package", {}).get("id") in [25, 26, 28, 29]
            )
        },
        # Turn 3
        {
            "name": "Turn 3: Ask for a more premium experience",
            "payload": {
                "message": "Can you show us a more premium experience?",
                "package_id": 25,
            },
            "expected_check": lambda d: (
                d.get("recommended_package", {}).get("grand_total") > 289.75 and
                d.get("recommended_package", {}).get("grand_total") <= 2000.0
            )
        },
        # Turn 4
        {
            "name": "Turn 4: Ask for recommended upgrades",
            "payload": {
                "message": "What are your recommended upgrades from our current selection?",
                "package_id": 25,
            },
            "expected_check": lambda d: (
                d.get("incremental_upgrade") is not None and
                d.get("incremental_upgrade", {}).get("is_upgrade") == True and
                "incremental" in d.get("reply", "").lower()
            )
        },
        # Turn 5
        {
            "name": "Turn 5: Ask what the current package includes",
            "payload": {
                "message": "What is included with Couch with a View?",
                "package_id": 25,
            },
            "expected_check": lambda d: (
                "includes" in d.get("reply", "").lower() or
                "benefits" in d.get("reply", "").lower() or
                len(d.get("key_differences", [])) > 0
            )
        },
        # Turn 6
        {
            "name": "Turn 6: Ask about compatible add-ons",
            "payload": {
                "message": "What drink add-ons and extras can we add?",
                "package_id": 25,
            },
            "expected_check": lambda d: (
                "add-ons" in d.get("reply", "").lower() or
                "champagne" in d.get("reply", "").lower() or
                "enhancements" in d.get("reply", "").lower()
            )
        },
        # Turn 7
        {
            "name": "Turn 7: Ask for the best experience using most of the available budget without exceeding it",
            "payload": {
                "message": "Give me the best experience using most of the available budget without exceeding it.",
                "package_id": 25,
            },
            "expected_check": lambda d: (
                d.get("recommended_package", {}).get("id") == 29 and
                d.get("recommended_package", {}).get("grand_total") <= 2000.0 and
                "Guaranteed Over The Top Experience" in d.get("reply", "")
            )
        },
    ]

    results = []
    for t in turns:
        t0 = time.time()
        status, data = client.post_json(url, t["payload"])
        lat = round(time.time() - t0, 3)
        passed = t["expected_check"](data) if status == 200 else False

        print(f"\n--- {t['name']} ---")
        print(f"Status: {status} | Latency: {lat}s | Passed: {passed}")
        if status == 200:
            print(f"Context: {data.get('context')}")
            rec = data.get('recommended_package')
            if rec:
                print(f"Recommended: ID {rec.get('id')} - {rec.get('name')} ({rec.get('package_type')}) | Grand Total: ${rec.get('grand_total')} | Diff: ${rec.get('price_difference')}")
            cats = data.get('categories', {})
            print(f"Categories: BestMatch={cats.get('best_match_within_budget', {}).get('name') if cats.get('best_match_within_budget') else 'None'} | Upgrade={cats.get('premium_upgrade_within_budget', {}).get('name') if cats.get('premium_upgrade_within_budget') else 'None'} | AboveBudget={cats.get('premium_option_above_budget', {}).get('name') if cats.get('premium_option_above_budget') else 'None'} | Alt={cats.get('affordable_alternative', {}).get('name') if cats.get('affordable_alternative') else 'None'}")
            print(f"Reply: {data.get('reply')[:250]}...")
        else:
            print(f"Error: {data}")

        results.append({"turn": t["name"], "passed": passed, "latency": lat, "status": status, "data": data})
        time.sleep(1.0)

    return results

if __name__ == "__main__":
    r1 = test_cats_meow()
    r2 = test_hustler_club()

    total_turns = len(r1) + len(r2)
    passed_turns = sum(1 for r in r1 if r["passed"]) + sum(1 for r in r2 if r["passed"])
    print("\n" + "=" * 80)
    print(f"FINAL SUMMARY: {passed_turns}/{total_turns} TURNS PASSED (100% SUCCESS RATE: {passed_turns == total_turns})")
    print("=" * 80)
