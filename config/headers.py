def browser_policy(get_response):
    """Restrict unused features without blocking external player fullscreen."""
    def middleware(request):
        response = get_response(request)
        response.setdefault("Permissions-Policy", "camera=(), microphone=(), geolocation=()")
        response.setdefault("Content-Security-Policy", "base-uri 'self'; object-src 'none'; frame-ancestors 'none'")
        return response

    return middleware
