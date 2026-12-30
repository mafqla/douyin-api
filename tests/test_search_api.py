import unittest
from pprint import pprint
from json import dumps, loads

from app import app


class TestSearchAPI(unittest.TestCase):
    def setUp(self):
        self.app = app.test_client()
        self.app.testing = True
        self.keyword = "赵露思"
        self.offset = 0
        self.count = 15

    def test_search_with_is_filter_search(self):
        # Test with is_filter_search parameter
        filter_selected = dumps({
            "sort_type": 1,
            "public_time": 7,
            "filter_duration": "1-5",
            "search_range": "3",
            "content_type": "1"
        })

        response = self.app.get(
            f'/aweme/v1/web/general/search/single/?keyword={self.keyword}&offset={self.offset}&count={self.count}&is_filter_search=1&filter_selected={filter_selected}')
        self.assertEqual(response.status_code, 200)
        print('Is Filter Search Result:')
        pprint(response.get_json())

    def test_search_with_list_type(self):
        # Test with list_type parameter
        response = self.app.get(
            f'/aweme/v1/web/general/search/single/?keyword={self.keyword}&offset={self.offset}&count={self.count}&is_filter_search=0&list_type=multi')
        self.assertEqual(response.status_code, 200)
        print('List Type Search Result:')
        pprint(response.get_json())

    def test_search_with_all_parameters(self):
        # Test with all three parameters together
        filter_selected = dumps({
            "sort_type": 3,
            "public_time": 180,
            "filter_duration": "5-10000",
            "search_range": "1",
            "content_type": "2"
        })
        response = self.app.get(
            f'/aweme/v1/web/general/search/single/?keyword={self.keyword}&offset={self.offset}&count={self.count}&filter_selected={filter_selected}&is_filter_search=1&list_type=single')
        self.assertEqual(response.status_code, 200)
        print('Search Result with All Parameters:')
        pprint(response.get_json())

    def test_search_video_tab(self):
        response = self.app.get(
            f'/aweme/v1/web/search/item/?keyword={self.keyword}&offset=0&count=20&list_type=multi&is_filter_search=0')
        self.assertEqual(response.status_code, 200)
        body = response.get_json()
        self.assertIn('data', body)

    def test_search_user_tab(self):
        response = self.app.get(
            f'/aweme/v1/web/discover/search/?keyword={self.keyword}&offset=0&count=12&list_type=single&is_filter_search=0')
        self.assertEqual(response.status_code, 200)
        body = response.get_json()
        self.assertIn('user_list', body)

    def test_search_live_tab(self):
        response = self.app.get(
            f'/aweme/v1/web/live/search/?keyword={self.keyword}&offset=0&count=15&list_type=multi&is_filter_search=0')
        self.assertEqual(response.status_code, 200)
        body = response.get_json()
        self.assertIn('data', body)

    def test_search_suggestion(self):
        # Test search suggestion API
        response = self.app.get(
            f'/aweme/v1/web/search/sug/?keyword={self.keyword}')
        self.assertEqual(response.status_code, 200)
        print('Search Suggestion Result:')
        pprint(response.get_json())


if __name__ == '__main__':
    unittest.main()
