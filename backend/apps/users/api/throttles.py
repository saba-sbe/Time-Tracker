from rest_framework.throttling import AnonRateThrottle, UserRateThrottle


class AuthRateThrottle(AnonRateThrottle):
    scope = "auth"


class UserSearchRateThrottle(UserRateThrottle):
    """Limits mobile-number lookups so the endpoint cannot be used to enumerate users."""

    scope = "user_search"
