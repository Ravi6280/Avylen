import os
import re
import json
import urllib.request
import urllib.error
from urllib.parse import urlencode
from django.conf import settings

# Ensure Django settings and .env configuration are loaded.
_ = settings.SECRET_KEY

API_KEY = os.getenv("NEXSTREAM_API_KEY")
BASE_URL = "https://api.codespecters.com"

if not API_KEY:
    print("ERROR: NEXSTREAM_API_KEY not found.")
    raise SystemExit(1)

print("NEXSTREAM API KEY: Configured (hidden)")

def probe(name, path):
    url = BASE_URL + path + "?" + urlencode({"apikey": API_KEY})
    request = urllib.request.Request(
        url,
        headers={"Accept": "application/json", "User-Agent": "AVYLEN-API-Test/1.0"}
    )

    try:
        response = urllib.request.urlopen(request, timeout=20)
        status = response.status
        content_type = response.headers.get("Content-Type", "")
        body = response.read(5000).decode("utf-8", "replace")
    except urllib.error.HTTPError as error:
        status = error.code
        content_type = error.headers.get("Content-Type", "")
        body = error.read(2000).decode("utf-8", "replace")
    except Exception as error:
        print(f"\n{name}: CONNECTION ERROR - {type(error).__name__}: {error}")
        return

    body = body.replace(API_KEY, "[REDACTED]")
    print(f"\n--- {name} ---")
    print("HTTP STATUS:", status)
    print("CONTENT TYPE:", content_type)
    print("RESPONSE LENGTH:", len(body))

    try:
        data = json.loads(body)
        print("RESPONSE FORMAT: JSON")
        print("TOP-LEVEL KEYS:", list(data.keys()) if isinstance(data, dict) else type(data).__name__)
        if isinstance(data, dict):
            print("ERROR FIELD PRESENT:", any(k.lower() in ("error", "errors") for k in data))
    except ValueError:
        print("RESPONSE FORMAT: Non-JSON")
        print("HTML RESPONSE:", "<html" in body.lower() or "<iframe" in body.lower())
        print("VIDEO TAG PRESENT:", "<video" in body.lower())
        print("IFRAME PRESENT:", "<iframe" in body.lower())
        print("HLS REFERENCE PRESENT:", ".m3u8" in body.lower())
        print("DASH REFERENCE PRESENT:", ".mpd" in body.lower())

probe("MOVIE ENDPOINT", "/embed/movie/0")
probe("TV EPISODE ENDPOINT", "/embed/tv/0/0/0")
