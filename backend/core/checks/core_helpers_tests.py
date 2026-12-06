from django.http import QueryDict
from django.test import SimpleTestCase
from rest_framework.exceptions import ValidationError

from core.cache import bump_user_cache_version, get_user_cache_version, request_cache_key
from core.query_params import int_list_param, int_param


class CacheHelperChecks(SimpleTestCase):
    def test_bump_increments_version_every_time(self):
        self.assertEqual(get_user_cache_version(1, "ns"), 1)
        self.assertEqual(bump_user_cache_version(1, "ns"), 2)
        self.assertEqual(bump_user_cache_version(1, "ns"), 3)
        self.assertEqual(get_user_cache_version(1, "ns"), 3)

    def test_bump_invalidates_existing_request_keys(self):
        params = QueryDict("search=a")
        before = request_cache_key(1, "ns", params)
        bump_user_cache_version(1, "ns")
        self.assertNotEqual(before, request_cache_key(1, "ns", params))

    def test_request_key_is_short_and_order_independent(self):
        long_value = "x" * 5000
        key = request_cache_key(1, "ns", QueryDict(f"search={long_value}"))
        self.assertLess(len(key), 200)
        self.assertEqual(
            request_cache_key(1, "ns", QueryDict("a=1&b=2")),
            request_cache_key(1, "ns", QueryDict("b=2&a=1")),
        )

    def test_different_queries_get_different_keys(self):
        self.assertNotEqual(
            request_cache_key(1, "ns", QueryDict("search=a")),
            request_cache_key(1, "ns", QueryDict("search=b")),
        )


class QueryParamChecks(SimpleTestCase):
    def test_int_param(self):
        self.assertEqual(int_param(QueryDict("workspace=7"), "workspace"), 7)
        self.assertIsNone(int_param(QueryDict(""), "workspace"))

    def test_int_param_rejects_garbage(self):
        with self.assertRaises(ValidationError):
            int_param(QueryDict("workspace=abc"), "workspace")

    def test_int_list_param_accepts_repeated_and_comma_separated(self):
        params = QueryDict("tags=1&tags=2,3&tag=4")
        self.assertEqual(int_list_param(params, "tags", "tag"), [1, 2, 3, 4])

    def test_int_list_param_rejects_garbage(self):
        with self.assertRaises(ValidationError):
            int_list_param(QueryDict("tags=1,x"), "tags")
