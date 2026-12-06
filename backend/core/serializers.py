from rest_framework import serializers


class AbsoluteImageField(serializers.ImageField):
    """Image field that returns an absolute URL (or None) when serialized."""

    def to_representation(self, value):
        if not value:
            return None
        request = self.context.get("request")
        return request.build_absolute_uri(value.url) if request else value.url
