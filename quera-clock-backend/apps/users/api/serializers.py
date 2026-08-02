from django.contrib.auth import authenticate, get_user_model
from rest_framework import serializers

User = get_user_model()


def absolute_media_url(request, field):
    if not field:
        return None
    url = field.url
    return request.build_absolute_uri(url) if request else url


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

    def validate_old_password(self, value):
        user = self.context["request"].user

        if not user.check_password(value):
            raise serializers.ValidationError(
                "Old password is not correct."
            )

        return value