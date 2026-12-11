import unittest
from unittest.mock import patch
from urllib.error import HTTPError

from TikTokSearch import CATALOG, search_series


class TikTokTitleSearchTests(unittest.TestCase):
    def setUp(self):
        self.bilingual = self.enterContext(patch('TikTokSearch.bilingual_results', return_value=[]))

    def test_matches_case_accents_and_punctuation_without_collapsing_same_title(self):
        rows = [
            {'collection_id': '101', 'title': 'Míghty Tyrant, Tender Love', 'total_episodes': 30},
            {'collection_id': '102', 'title': 'Mighty Tyrant Tender Love', 'total_episodes': 32},
            {'collection_id': '105', 'title': 'Another Love', 'total_episodes': 9},
            {'collection_id': 'https://example.com', 'title': 'Mighty Tyrant Tender Love'},
        ]
        known = [{'id': '101', 'title': 'Mighty Tyrant, Tender Love'}]
        with patch('TikTokSearch.catalog_results', return_value=rows):
            result = search_series('MIGHTY TYRANT TENDER LOVE', known)
        self.assertEqual([item['id'] for item in result['results']], ['101', '102'])
        self.assertTrue(result['results'][0]['local'])
        self.assertEqual(result['results'][1]['url'], 'https://www.tiktok.com/shortdrama/episode/102/1')
        self.assertEqual(result['results'][1]['total'], 32)

    def test_title_match_survives_catalog_failure_and_rate_limits_are_respected(self):
        known = [{'id': '101', 'title': '霸总宠妻'}]
        error = HTTPError(CATALOG, 429, 'rate limit', {}, None)
        self.bilingual.side_effect = error
        with patch('TikTokSearch.catalog_results', side_effect=error) as fetch:
            result = search_series('霸总', known)
        fetch.assert_called_once_with('霸总', 'zh')
        self.assertEqual(result['results'][0]['id'], '101')
        self.assertIn('目录', result['notice'])

    def test_fallback_recovers_a_locally_matching_title(self):
        matches = [{'collection_id': '101', 'title': 'Cinta Eksklusif Alpha', 'total_episodes': 69}]
        with patch('TikTokSearch.catalog_results', side_effect=[[], [], matches]) as fetch:
            result = search_series('Cinta Eksklusif Alpha', [])
        self.assertEqual(fetch.call_args.args, ('cinta eksklusif alpha', 'id'))
        self.assertEqual(result['results'][0]['title'], 'Cinta Eksklusif Alpha')
        self.assertIsNone(result['notice'])

    def test_uses_public_bilingual_catalog_before_fallback(self):
        title = '$100 Rental Boyfriend: Secret CEO'
        self.bilingual.return_value = [{'collection_id': '7705906570571994119', 'title': title, 'total_episodes': 104}]
        with patch('TikTokSearch.catalog_results') as fallback:
            result = search_series(title, [])
        fallback.assert_not_called()
        self.assertEqual(result['results'][0]['total'], 104)
        self.assertEqual(result['results'][0]['url'], 'https://www.tiktok.com/shortdrama/episode/7705906570571994119/1')


if __name__ == '__main__':
    unittest.main()
