import os
import re
import urllib.request
from urllib.parse import urlencode
from django.conf import settings

_ = settings.SECRET_KEY
key = os.getenv("NEXSTREAM_API_KEY")

url = "https://api.codespecters.com/embed/movie/0?" + urlencode({"apikey": key})
req = urllib.request.Request(url, headers={"User-Agent": "AVYLEN-Test/1.0"})

with urllib.request.urlopen(req, timeout=20) as response:
    html = response.read().decode("utf-8", "replace")

html = html.replace(key, "[REDACTED]")
title = re.search(r"<title[^>]*>(.*?)</title>", html, re.I | re.S)

print("PAGE TITLE:", title.group(1).strip() if title else "No title found")
print("\nHTML PREVIEW:")
print(html[:1800])
