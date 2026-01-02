"""API key authentication middleware."""

from fastapi import HTTPException, Security, status
from fastapi.security import APIKeyHeader

from config.settings import settings

api_key_header = APIKeyHeader(name="X-API-Key", auto_error=False)


async def verify_api_key(api_key: str | None = Security(api_key_header)) -> str:
    """Verify the API key from request header.

    Args:
        api_key: API key from X-API-Key header.

    Returns:
        The verified API key.

    Raises:
        HTTPException: If API key is missing or invalid.
    """
    # If no API keys configured, allow all requests (dev mode)
    if not settings.api_keys:
        return "dev-mode"

    if api_key is None:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Missing API key. Include X-API-Key header.",
        )

    if api_key not in settings.api_keys:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Invalid API key.",
        )

    return api_key
