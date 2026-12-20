import os
import webbrowser
from urllib.parse import urlencode
from django.conf import settings

_ = settings.SECRET_KEY
key = os.getenv("NEXSTREAM_API_KEY")

if not key:
    raise SystemExit("NEXSTREAM_API_KEY not found")

# TMDB ID 238: The Godfather (1972)
url = "https://api.codespecters.com/embed/movie/238?" + urlencode({"apikey": key})

print("Opening NexStream Player...")
webbrowser.open(url)
