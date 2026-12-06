from rest_framework.exceptions import ValidationError


def int_param(query_params, name):
    """Return an integer query parameter, or None when it is absent.

    Raises a 400 error instead of letting a malformed value crash the ORM
    filter with a 500.
    """
    return int_list_param(query_params, name)[0] if query_params.get(name) else None


def int_list_param(query_params, *names):
    """Return all integer values of the given query parameters.

    Values may be repeated (``?tags=1&tags=2``) or comma separated (``?tags=1,2``).
    """
    values = []
    for name in names:
        for raw in query_params.getlist(name):
            for part in str(raw).split(","):
                part = part.strip()
                if not part:
                    continue
                try:
                    values.append(int(part))
                except ValueError:
                    raise ValidationError({name: f"'{part}' is not a valid integer."})
    return values
