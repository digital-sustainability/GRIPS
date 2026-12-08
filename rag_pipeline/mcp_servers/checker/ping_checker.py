"""Step 1 of web lane — check if a URL is reachable."""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parents[3]))

import httpx
from config import HTTP_USER_AGENT
from shared.logging_config import get_logger

logger = get_logger("ping-checker")


async def ping_url(url: str, timeout: float = 10.0) -> bool:
    """
    Check if a URL is reachable.

    Uses GET (not HEAD) because many government servers reject or
    misbehave on HEAD requests. Streams the response so the full body
    is never downloaded — we only need the status code.

    Args:
        url: URL to check
        timeout: Request timeout in seconds

    Returns:
        True if URL responds with status < 400, False otherwise
    """
    try:
        async with httpx.AsyncClient(
            follow_redirects=True,
            timeout=timeout,
            headers={"User-Agent": HTTP_USER_AGENT},
        ) as client:
            async with client.stream("GET", url) as response:
                logger.info("Ping %s → %d", url, response.status_code)
                return response.status_code < 400
    except (httpx.RequestError, httpx.TimeoutException) as e:
        logger.warning("Ping failed for %s: %s: %s", url, type(e).__name__, e)
        return False
