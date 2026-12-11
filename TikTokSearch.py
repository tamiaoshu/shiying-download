"""查询 PineDrama 公共目录，生成待核对的 TikTok 原生短剧链接。"""
import json
import re
import unicodedata
from urllib.parse import urlencode
from urllib.error import HTTPError
from urllib.request import Request, urlopen

from TikTokSeries import episode_url


CATALOG = 'https://apishort.com/v1/pinedrama/search'
BILINGUAL_CATALOG = 'https://hongguoapi.com/api/v1/global/search'
LANGUAGES = (
    ('ja', r'[\u3040-\u30ff]'),
    ('ko', r'[\uac00-\ud7af]'),
    ('zh', r'[\u3400-\u9fff]'),
    ('th', r'[\u0e00-\u0e7f]'),
    ('ar', r'[\u0600-\u06ff]'),
    ('ru', r'[\u0400-\u04ff]'),
)


def title_words(text):
    normalized = unicodedata.normalize('NFKD', text.casefold())
    plain = ''.join(char for char in normalized if not unicodedata.combining(char))
    return re.findall(r'[^\W_]+', plain)


def title_rank(query, title):
    desired = ''.join(query)
    available = ''.join(title_words(title))
    if desired == available:
        return 0
    if desired in available:
        return 1
    if len(query) > 1 and all(word in available for word in query):
        return 2
    return None


def fetch_catalog(endpoint, params, field):
    request = Request(f'{endpoint}?{urlencode(params)}',
                      headers={'Accept': 'application/json', 'User-Agent': 'ShiyingDownload'})
    with urlopen(request, timeout=7) as response:
        payload = json.loads(response.read(1_000_000))
    if not isinstance(payload, dict) or field not in payload:
        raise ValueError('目录未返回搜索结果')
    rows = payload[field]
    if rows is None and payload.get('count') == 0:
        return []
    if not isinstance(rows, list):
        raise ValueError('目录返回格式不正确')
    return rows


def catalog_results(keyword, language):
    return fetch_catalog(CATALOG, {'q': keyword, 'count': 20, 'page': 1, 'lang': language}, 'results')


def bilingual_results(keyword):
    rows = fetch_catalog(BILINGUAL_CATALOG, {'q': keyword, 'cursor': '', 'count': 18}, 'items')
    return [{'collection_id': row.get('collection_id'), 'title': row.get('title'),
             'total_episodes': row.get('ep_count')}
            for row in rows if isinstance(row, dict) and str(row.get('series_id', '')).startswith('pd:')]


def search_series(text, known):
    query = ' '.join(text.split())
    words = title_words(query)
    if not words or len(query) > 160:
        raise ValueError('请输入 160 字以内的短剧名称或关键词。')
    results = {}

    def collect(rows, *, local):
        for row in rows:
            if not isinstance(row, dict):
                continue
            title = row.get('title')
            series_id = row.get('id' if local else 'collection_id')
            total = row.get('total_episodes')
            if not isinstance(title, str) or not isinstance(series_id, str) or not re.fullmatch(r'[0-9]{1,25}', series_id):
                continue
            rank = title_rank(words, title)
            if rank is None or series_id in results:
                continue
            results[series_id] = (rank, {'id': series_id, 'title': title.strip()[:256],
                                        'url': episode_url(series_id, 1), 'local': local,
                                        'total': total if type(total) is int and 0 < total <= 1000 else None})

    if isinstance(known, list):
        collect(known[:1000], local=True)

    answered = False
    try:
        collect(bilingual_results(query), local=False)
        answered = True
    except (OSError, ValueError):
        pass
    if not any(not row['local'] for _, row in results.values()):
        answered = search_language_catalog(query, words, results, collect) or answered

    ordered = sorted(results.values(), key=lambda item: (item[0], not item[1]['local'], item[1]['title'].casefold()))
    return {'results': [row for _, row in ordered[:10]],
            'notice': None if answered else '在线目录暂时不可用。你仍可粘贴 TikTok 短剧分集链接。'}


def search_language_catalog(query, words, results, collect):
    language = next((code for code, pattern in LANGUAGES if re.search(pattern, query)), 'en')
    attempts = [(query.casefold(), language)]
    if len(words) > 1:
        fallback = max(words, key=len)
        if len(fallback) >= 3:
            attempts.append((fallback, language))
    if language == 'en':
        attempts.append((query.casefold(), 'id'))
    answered = False
    for keyword, locale in attempts:
        try:
            remote = catalog_results(keyword, locale)
            answered = True
            collect(remote, local=False)
            if any(rank == 0 or not row['local'] for rank, row in results.values()):
                break
        except (OSError, ValueError) as error:
            if (isinstance(error, HTTPError) and error.code in (401, 403, 429)) or results:
                break
    return answered
