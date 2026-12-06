from django.contrib.auth import authenticate, get_user_model
from django.contrib.auth.password_validation import validate_password
from django.core.exceptions import ValidationError as DjangoValidationError
from rest_framework import serializers

User = get_user_model()

MAX_PROFILE_PICTURE_BYTES = 5 * 1024 * 1024


def absolute_media_url(request, field):
    if not field:
        return None
    url = field.url
    return request.build_absolute_uri(url) if request else url


class ProfilePictureSerializer(serializers.Serializer):
    """ImageField checks that the upload really is an image, not just that it has an image extension."""

    profile_picture = serializers.ImageField()

    def validate_profile_picture(self, value):
        if value.size > MAX_PROFILE_PICTURE_BYTES:
            raise serializers.ValidationError("The image must be 5 MB or smaller.")
        return value


class UserSerializer(serializers.ModelSerializer):
    profile_picture = serializers.SerializerMethodField()

    class Meta:
        model = User
        fields = (
            "id",
            "mobile",
            "email",
            "first_name",
            "last_name",
            "birth_date",
            "description",
            "date_joined",
            "profile_picture",
        )
        read_only_fields = (
            "id",
            "date_joined",
        )

    def get_profile_picture(self, obj):
        return absolute_media_url(
            self.context.get("request"),
            obj.profile_picture,
        )


class UserSearchSerializer(serializers.ModelSerializer):
    """Minimal public profile returned when looking a user up by mobile number."""

    profile_picture = serializers.SerializerMethodField()

    class Meta:
        model = User
        fields = ("id", "mobile", "first_name", "last_name", "profile_picture")

    def get_profile_picture(self, obj):
        return absolute_media_url(self.context.get("request"), obj.profile_picture)


class RegisterSerializer(serializers.ModelSerializer):
    password = serializers.CharField(
        write_only=True,
        style={"input_type": "password"},
        min_length=8,
    )

    class Meta:
        model = User
        fields = (
            "mobile",
            "email",
            "password",
            "first_name",
            "last_name",
            "birth_date",
            "description",
        )
        extra_kwargs = {
            "mobile": {"validators": []},
            "email": {"validators": []},
        }

    def validate_mobile(self, value):
        mobile = value.strip()
        if User.objects.filter(mobile=mobile).exists():
            raise serializers.ValidationError(
                "An account with this mobile number already exists."
            )
        return mobile

    def validate_email(self, value):
        email = (value or "").strip()
        if not email:
            return email
        if User.objects.filter(email__iexact=email).exists():
            raise serializers.ValidationError("An account with this email already exists.")
        return email

    def validate(self, attrs):
        candidate = User(
            mobile=attrs.get("mobile", ""),
            email=attrs.get("email", ""),
            first_name=attrs.get("first_name", ""),
            last_name=attrs.get("last_name", ""),
        )
        try:
            validate_password(attrs["password"], candidate)
        except DjangoValidationError as error:
            raise serializers.ValidationError({"password": list(error.messages)})
        return attrs

    def create(self, validated_data):
        password = validated_data.pop("password")
        return User.objects.create_user(
            password=password,
            **validated_data,
        )


class LoginSerializer(serializers.Serializer):
    mobile = serializers.CharField()
    password = serializers.CharField(
        write_only=True,
        style={"input_type": "password"},
    )

    def validate(self, attrs):
        user = authenticate(
            mobile=attrs["mobile"],
            password=attrs["password"],
        )

        if user is None:
            raise serializers.ValidationError(
                "Invalid credentials."
            )

        attrs["user"] = user
        return attrs


class PasswordChangeSerializer(serializers.Serializer):
    old_password = serializers.CharField(
        write_only=True,
        style={"input_type": "password"},
    )
    new_password = serializers.CharField(
        write_only=True,
        style={"input_type": "password"},
    )

    def validate_new_password(self, value):
        try:
            validate_password(value, user=self.context["request"].user)
        except DjangoValidationError as error:
            raise serializers.ValidationError(list(error.messages))
        return value

    def validate_old_password(self, value):
        user = self.context["request"].user

        if not user.check_password(value):
            raise serializers.ValidationError(
                "Old password is not correct."
            )

        return value