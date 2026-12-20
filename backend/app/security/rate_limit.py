import hashlib
import hmac

from fastapi import HTTPException, Request, status
from redis import Redis
from redis.exceptions import RedisError

from app.core.config import settings

signup_rate_limiter = Redis.from_url(
    str(settings.REDIS_URL),
    socket_connect_timeout=1,
    socket_timeout=1,
    decode_responses=True,
)

_INCREMENT_WITH_EXPIRY = """
local count = redis.call('INCR', KEYS[1])
if count == 1 then
    redis.call('EXPIRE', KEYS[1], ARGV[1])
end
return {count, redis.call('TTL', KEYS[1])}
"""


def enforce_signup_rate_limit(request: Request) -> None:
    client = request.client
    if client is None:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Signup protection is temporarily unavailable",
        )

    client_hash = hmac.new(
        settings.SECRET_KEY.encode(),
        client.host.encode(),
        hashlib.sha256,
    ).hexdigest()
    try:
        attempts, remaining = signup_rate_limiter.eval(
            _INCREMENT_WITH_EXPIRY,
            1,
            f"signup-rate:{client_hash}",
            settings.SIGNUP_RATE_LIMIT_WINDOW_SECONDS,
        )
    except RedisError:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Signup protection is temporarily unavailable",
        )

    if int(attempts) > settings.SIGNUP_RATE_LIMIT:
        raise HTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            detail="Too many signup attempts; try again later",
            headers={"Retry-After": str(max(int(remaining), 1))},
        )
