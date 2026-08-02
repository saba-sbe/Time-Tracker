from rest_framework.request import Request
from rest_framework.test import APIRequestFactory, APISimpleTestCase

from core.pagination import DefaultPagination


class PaginationAPIChecks(APISimpleTestCase):
    def test_default_pagination_returns_ten_items(self):
        request = Request(APIRequestFactory().get("/api/items/"))
        page = DefaultPagination().paginate_queryset(list(range(12)), request)
        self.assertEqual(len(page), 10)

    def test_limit_parameter_controls_page_size(self):
        request = Request(APIRequestFactory().get("/api/items/", {"limit": 3}))
        page = DefaultPagination().paginate_queryset(list(range(12)), request)
        self.assertEqual(page, [0, 1, 2])

    def test_offset_parameter_controls_start_position(self):
        request = Request(APIRequestFactory().get("/api/items/", {"limit": 4, "offset": 5}))
        page = DefaultPagination().paginate_queryset(list(range(12)), request)
        self.assertEqual(page, [5, 6, 7, 8])

    def test_large_limit_is_limited_to_max_limit(self):
        request = Request(APIRequestFactory().get("/api/items/", {"limit": 500}))
        page = DefaultPagination().paginate_queryset(list(range(150)), request)
        self.assertEqual(len(page), 100)

    def test_paginated_response_contains_standard_keys(self):
        paginator = DefaultPagination()
        request = Request(APIRequestFactory().get("/api/items/", {"limit": 2}))
        page = paginator.paginate_queryset(["first", "second", "third"], request)
        response = paginator.get_paginated_response(page)
        self.assertEqual(set(response.data), {"count", "next", "previous", "results"})
        self.assertEqual(response.data["results"], ["first", "second"])
