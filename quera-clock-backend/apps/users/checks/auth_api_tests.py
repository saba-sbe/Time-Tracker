import io



from django.core.cache import cache

from django.contrib.auth import get_user_model

from django.core.files.uploadedfile import SimpleUploadedFile

from django.urls import reverse



from rest_framework import status

from rest_framework.test import APITestCase



from rest_framework_simplejwt.tokens import RefreshToken

User = get_user_model()

def make_test_image():
    return SimpleUploadedFile(
        "test.png",
        b"\x89PNG\r\n\x1a\n" + b"\x00" * 100,
        content_type="image/png",
    )

class AuthAPITestCase(APITestCase):
    def setUp(self):
        cache.clear()
        self.user = User.objects.create_user(
            mobile="09120000000",
            password="test12345",
            first_name="Ali",
        )

    def authenticate(self):
        refresh = RefreshToken.for_user(self.user)
        self.client.credentials(
            HTTP_AUTHORIZATION=f"Bearer {refresh.access_token}"
        )

class RegisterTests(AuthAPITestCase):
    def test_register_success(self):
        url = reverse("users:register")
        response = self.client.post(
            url,
            {
                "mobile": "09121111111",
                "password": "password123",
                "first_name": "Sara",
            },
            format="json",
        )
        self.assertEqual(
            response.status_code,
            status.HTTP_201_CREATED,
        )
        self.assertIn("access", response.data)
        self.assertIn("refresh", response.data)
        self.assertTrue(
            User.objects.filter(
                mobile="09121111111"
            ).exists()
        )

    def test_register_duplicate_mobile(self):
        url = reverse("users:register")
        response = self.client.post(
            url,
            {
                "mobile": self.user.mobile,
                "password": "password123",
            },
            format="json",
        )
        self.assertEqual(
            response.status_code,
            status.HTTP_400_BAD_REQUEST,
        )
        self.assertIn("mobile", response.data)



    def test_register_duplicate_email(self):

        User.objects.create_user(

            mobile="09122222222",

            password="password123",

            email="dup@example.com",

        )



        url = reverse("users:register")



        response = self.client.post(

            url,

            {

                "mobile": "09123333333",

                "password": "password123",

                "email": "dup@example.com",

            },

            format="json",

        )



        self.assertEqual(

            response.status_code,

            status.HTTP_400_BAD_REQUEST,

        )



        self.assertIn("email", response.data)



    def test_register_short_password(self):

        url = reverse("users:register")



        response = self.client.post(

            url,

            {

                "mobile": "09125555555",

                "password": "short",

            },

            format="json",

        )



        self.assertEqual(

            response.status_code,

            status.HTTP_400_BAD_REQUEST,

        )



        self.assertIn("password", response.data)



    def test_register_with_email(self):

        url = reverse("users:register")



        response = self.client.post(

            url,

            {

                "mobile": "09124444444",

                "password": "password123",

                "email": "newuser@example.com",

            },

            format="json",

        )



        self.assertEqual(

            response.status_code,

            status.HTTP_201_CREATED,

        )



        self.assertIn("access", response.data)

        self.assertIn("refresh", response.data)





class LoginTests(AuthAPITestCase):



    def test_login_success(self):

        url = reverse("users:login")



        response = self.client.post(

            url,

            {

                "mobile": "09120000000",

                "password": "test12345",

            },

            format="json",

        )



        self.assertEqual(

            response.status_code,

            status.HTTP_200_OK,

        )



        self.assertIn("access", response.data)

        self.assertIn("refresh", response.data)



    def test_login_invalid_credentials(self):

        url = reverse("users:login")



        response = self.client.post(

            url,

            {

                "mobile": "09120000000",

                "password": "wrongpassword",

            },

            format="json",

        )



        self.assertEqual(

            response.status_code,

            status.HTTP_400_BAD_REQUEST,

        )



        self.assertIn("non_field_errors", response.data)





class RefreshTests(AuthAPITestCase):



    def test_refresh_token(self):

        url = reverse("users:refresh")



        refresh = RefreshToken.for_user(self.user)



        response = self.client.post(

            url,

            {"refresh": str(refresh)},

            format="json",

        )



        self.assertEqual(

            response.status_code,

            status.HTTP_200_OK,

        )



        self.assertIn("access", response.data)





class LogoutTests(AuthAPITestCase):



    def test_logout_with_refresh_token(self):

        self.authenticate()



        url = reverse("users:logout")



        refresh = RefreshToken.for_user(self.user)



        response = self.client.post(

            url,

            {"refresh": str(refresh)},

            format="json",

        )



        self.assertEqual(

            response.status_code,

            status.HTTP_204_NO_CONTENT,

        )



    def test_logout_without_refresh_token(self):

        self.authenticate()



        url = reverse("users:logout")



        response = self.client.post(url, {}, format="json")



        self.assertEqual(

            response.status_code,

            status.HTTP_204_NO_CONTENT,

        )





class MeTests(AuthAPITestCase):



    def test_me_requires_authentication(self):

        url = reverse("users:me")



        response = self.client.get(url)



        self.assertEqual(

            response.status_code,

            status.HTTP_401_UNAUTHORIZED,

        )



    def test_me_retrieve(self):

        self.authenticate()



        url = reverse("users:me")



        response = self.client.get(url)



        self.assertEqual(

            response.status_code,

            status.HTTP_200_OK,

        )



        self.assertEqual(

            response.data["mobile"],

            self.user.mobile,

        )



    def test_profile_update(self):

        self.authenticate()



        url = reverse("users:me")



        response = self.client.patch(

            url,

            {

                "first_name": "Reza",

            },

            format="json",

        )



        self.assertEqual(

            response.status_code,

            status.HTTP_200_OK,

        )



        self.user.refresh_from_db()



        self.assertEqual(

            self.user.first_name,

            "Reza",

        )





class ProfilePictureTests(AuthAPITestCase):



    def test_upload_profile_picture(self):

        self.authenticate()



        url = reverse("users:profile-picture")



        response = self.client.post(

            url,

            {"profile_picture": make_test_image()},

            format="multipart",

        )



        self.assertEqual(

            response.status_code,

            status.HTTP_200_OK,

        )



        self.user.refresh_from_db()



        self.assertTrue(self.user.profile_picture)



    def test_upload_profile_picture_missing_file(self):

        self.authenticate()



        url = reverse("users:profile-picture")



        response = self.client.post(

            url,

            {},

            format="multipart",

        )



        self.assertEqual(

            response.status_code,

            status.HTTP_400_BAD_REQUEST,

        )



        self.assertIn("profile_picture", response.data)



    def test_delete_profile_picture(self):

        self.authenticate()



        self.user.profile_picture = make_test_image()

        self.user.save()



        url = reverse("users:profile-picture")



        response = self.client.delete(url)



        self.assertEqual(

            response.status_code,

            status.HTTP_200_OK,

        )



        self.user.refresh_from_db()



        self.assertFalse(self.user.profile_picture)





class PasswordChangeTests(AuthAPITestCase):



    def test_password_change_success(self):

        self.authenticate()



        url = reverse("users:password-change")



        response = self.client.patch(

            url,

            {

                "old_password": "test12345",

                "new_password": "newpassword123",

            },

            format="json",

        )



        self.assertEqual(

            response.status_code,

            status.HTTP_200_OK,

        )



    def test_password_change_wrong_old_password(self):

        self.authenticate()



        url = reverse("users:password-change")



        response = self.client.patch(

            url,

            {

                "old_password": "wrongpassword",

                "new_password": "newpassword123",

            },

            format="json",

        )



        self.assertEqual(

            response.status_code,

            status.HTTP_400_BAD_REQUEST,

        )



        self.assertIn("old_password", response.data)





class SearchTests(AuthAPITestCase):



    def test_search_by_mobile(self):

        self.authenticate()



        url = reverse("users:search")



        response = self.client.get(

            url,

            {

                "mobile": self.user.mobile,

            },

        )



        self.assertEqual(

            response.status_code,

            status.HTTP_200_OK,

        )



        self.assertEqual(

            response.data["mobile"],

            self.user.mobile,

        )



    def test_search_without_mobile_param(self):

        self.authenticate()



        url = reverse("users:search")



        response = self.client.get(url)



        self.assertEqual(

            response.status_code,

            status.HTTP_400_BAD_REQUEST,

        )



        self.assertIn("mobile", response.data)



    def test_search_user_not_found(self):

        self.authenticate()



        url = reverse("users:search")



        response = self.client.get(

            url,

            {"mobile": "09999999999"},

        )



        self.assertEqual(

            response.status_code,

            status.HTTP_404_NOT_FOUND,

        )