"""三个短剧站点的公开目录。分集始终由目录的顺序与分集 ID 共同确定。"""
from dataclasses import dataclass
from functools import lru_cache
import json
import math
import re
from urllib.parse import quote, unquote, urlsplit, parse_qs

from DramaMedia import MediaError, read

DB = 'DramaBox'
GS = 'GoodShort'
SM = 'ShortMax'
SITES = {
    DB: ('dramabox.com', 'dramaboxdb.com', 'dramaboxapp.com'),
    GS: ('goodshort.com',),
    SM: ('shorttv.live', 'shortmax.com'),
}
PLATFORMS = {f'{site} 短剧' for site in SITES}
DOMAINS = {alias: site for site, hosts in SITES.items() for name in hosts
           for alias in (name, 'www.' + name, 'm.' + name)}
LOCALE = r'[a-zA-Z]{2}(?:-[a-zA-Z]{2,4})?'
BOOK = r'[1-9][0-9]{7,13}'
NUMBER = r'[1-9][0-9]{0,3}'


@dataclass(frozen=True)
class Page:
    site: str
    book: str
    locale: str = ''
    slug: str = ''
    chapter: str = ''
    number: int | None = None

    @property
    def platform(self):
        return self.site + ' 短剧'

    @property
    def series(self):
        return self.site, self.book, self.locale, self.slug

    def clean_link(self, raw):
        # 分享参数不进队列。仅从剧集字段恢复 App 分享地址。
        p = urlsplit(raw)
        plain = 'https://' + p.netloc.lower() + p.path
        if parse_page(plain) == self:
            return plain
        link = 'https://www.dramabox.com/?bookId=' + self.book
        if self.chapter:
            link += '&chapterId=' + self.chapter
        if self.number:
            link += '&ep=' + str(self.number)
        return link

    def select(self, expected_key=None, expected_number=None):
        catalog = load(*self.series)
        episode = self.episode_in(catalog)
        if ((expected_key and catalog.key != expected_key)
                or (expected_number is not None and str(episode.number) != str(expected_number))):
            raise MediaError('目录中的版本或集号已变更，请重新识别整剧。')
        return catalog, episode

    def episode_in(self, catalog):
        if self.chapter:
            for ep in catalog.episodes:
                if ep.chapter == self.chapter and self.number in (None, ep.number):
                    return ep
            raise MediaError(f'{self.site} 分集编号与目录不符，请重新复制分集链接。')
        number = self.number or 1
        if number > len(catalog.episodes):
            raise MediaError(f'该集超出 {self.site} 的剧集范围。')
        return catalog.episodes[number - 1]


@dataclass(frozen=True)
class Episode:
    number: int
    chapter: str
    link: str
    duration: float | None
    official: str = ''
    media_id: str = ''


@dataclass(frozen=True)
class Catalog:
    site: str
    source_id: str
    title: str
    episodes: list[Episode]
    official_count: int | None
    language: str = 'en'

    @property
    def key(self):
        return self.site + '-' + self.source_id

    def preview(self):
        return dict(title=self.title, total=len(self.episodes), source=self.site,
                    official_count=self.official_count, links=[ep.link for ep in self.episodes])


def parse_page(raw):
    try:
        p = urlsplit(raw)
        site = DOMAINS.get(p.netloc.lower())
        if p.scheme != 'https' or not site or len(raw) > 8192:
            return None
        path = unquote(p.path, errors='strict').strip('/')
    except ValueError:
        return None
    if re.search(r'[\x00-\x1f\\]', path) or any(x in ('.', '..') for x in path.split('/')):
        return None
    locale = ''
    first, sep, rest = path.partition('/')
    if sep and first != 'ep' and re.fullmatch(LOCALE, first):
        locale, path = first, rest
    if site == DB:
        locale = '' if locale.lower() == 'en' else locale
        match = re.fullmatch(rf'ep/({BOOK})_[^/]+/([0-9]{{1,20}})(?:_[^/]*)?', path)
        if match:
            num = re.search(rf'_Episode-({NUMBER})$', path, re.I)
            return Page(DB, match[1], locale, chapter=match[2], number=int(num[1]) if num else None)
        match = re.fullmatch(rf'(?:drama|movie|book|video)/({BOOK})(?:[/_][^/]+)?', path)
        if match:
            return Page(DB, match[1], locale)
        # App 分享页只认明确的剧集字段，绝不从任意数字推断分集。
        params = parse_qs(p.query)
        book = (params.get('bookId') or params.get('book_id') or [''])[0]
        chapter = (params.get('chapterId') or [''])[0]
        number = (params.get('ep') or params.get('episode') or [''])[0]
        if (re.fullmatch(BOOK, book) and (not chapter or re.fullmatch(r'[0-9]{1,20}', chapter))
                and (not number or re.fullmatch(NUMBER, number))):
            return Page(DB, book, locale, chapter=chapter, number=int(number) if number else None)
    if site == GS:
        match = re.fullmatch(rf'(?:episodes|drama)/[^/]+-({BOOK})', path)
        if match:
            return Page(GS, match[1])
        match = re.fullmatch(rf'episode/[^/]+-({BOOK})/[^/]+-([0-9]{{1,20}})', path)
        if match:
            return Page(GS, match[1], chapter=match[2])
    if site == SM:
        match = re.fullmatch(r'drama/([^/]+)-([1-9][0-9]{0,9})', path)
        if match:
            return Page(SM, match[2], locale, match[1])
        match = re.fullmatch(rf'episode/([^/]+)-([1-9][0-9]{{0,9}})-({NUMBER})', path)
        if match:
            return Page(SM, match[2], locale, match[1], number=int(match[3]))
    return None


def _part(raw):
    if not isinstance(raw, str) or not raw or raw in ('.', '..') or re.search(r'[/\\\x00-\x1f]', raw):
        raise ValueError
    return quote(raw, safe='-._~')


def resolve_links(links):
    """目录请求失败只报一次，单条链接失效不影响同剧的其他分集。"""
    items, seen, unavailable = [], set(), set()
    warning = ''
    for platform, url in links:
        item = {'platform': platform, 'url': url}
        if platform in PLATFORMS:
            page = parse_page(url)
            if not page:
                warning = warning or '分集链接无效，请重新识别。'
                continue
            if page.series in unavailable:
                continue
            try:
                catalog = load(*page.series)
            except MediaError as error:
                unavailable.add(page.series)
                warning = warning or str(error)
                continue
            try:
                episode = page.episode_in(catalog)
            except MediaError as error:
                warning = warning or str(error)
                continue
            item.update(url=episode.link, dramaKey=catalog.key, dramaNumber=str(episode.number))
        if item['url'] not in seen:
            seen.add(item['url'])
            items.append(item)
    return items, warning


def _number(value):
    if type(value) is not int or not 0 <= value <= 1000:
        raise ValueError
    return value


def _id(value):
    if not re.fullmatch('[0-9]{1,20}', str(value)):
        raise ValueError
    return str(value)


def _script(text, name):
    marker = re.search(r'<script\b[^>]*\bid=["\']' + name + r'["\'][^>]*>(.*?)</script>', text, re.S)
    if not marker:
        raise ValueError
    return json.loads(marker[1])


# 每次解析/下载在独立子进程中运行。一次提交上百个分集也只读一遍目录。
@lru_cache(maxsize=8)
def load(site, book, locale, slug):
    try:
        prefix = '/' + locale if locale else ''
        if site == DB:
            catalog = _dramabox(book, prefix)
        elif site == GS:
            catalog = _goodshort(book)
        else:
            catalog = _shortmax(book, prefix, slug)
        rows = catalog.episodes
        if (not isinstance(catalog.title, str) or not catalog.title.strip() or not 1 <= len(rows) <= 1000
                or len({ep.chapter for ep in rows}) != len(rows)
                or any(ep.number != i for i, ep in enumerate(rows, 1))
                or any(ep.duration is not None and (not math.isfinite(ep.duration) or ep.duration <= 0)
                       for ep in rows)):
            raise ValueError
        return catalog
    except MediaError:
        raise
    except (KeyError, TypeError, ValueError, AttributeError, IndexError, OverflowError, RecursionError):
        raise MediaError(f'{site} 剧集目录不完整或与链接不符，请检查网址后重试。') from None


def _dramabox(book, prefix):
    base = 'https://www.dramaboxdb.com' + prefix
    page = read(f'{base}/movie/{book}/', ('www.dramabox.com', 'www.dramaboxdb.com'), 'DramaBox 目录')
    data = _script(page, '__NEXT_DATA__')['props']['pageProps']
    info = data['bookInfo']
    if str(info['bookId']) != book or len(data['chapterList']) != _number(info['chapterCount']):
        raise ValueError
    source = _id(data.get('sourceBookId') or book)
    slug = _part(info.get('bookNameLower') or info.get('bookNameEn') or 'drama')
    episodes = []
    for row in sorted(data['chapterList'], key=lambda item: item['index']):
        number = _number(row['index']) + 1
        chapter = _id(row['id'])
        link = f'{base}/ep/{book}_{slug}/{chapter}_Episode-{number}'
        official = row.get('mp4') if row.get('unlock') is True else ''
        # 配音版可共用页面和章节编号，封面中标注了实际视频版本。
        media = re.search(r'/([0-9]{1,20})\.mp4\.', str(row.get('cover') or ''))
        media_id = media[1] if media else chapter
        episodes.append(Episode(number, chapter, link, float(row['duration']) / 1000, official or '', media_id))
    return Catalog(DB, source, info['bookName'], episodes, sum(bool(ep.official) for ep in episodes))


def _goodshort(book):
    def query(action, **params):
        text = read('https://www.goodshort.com/hwycreels/' + action, ('www.goodshort.com',),
                    'GoodShort 目录', payload={'bookId': book, **params})
        reply = json.loads(text)
        if reply.get('status') != 0:
            raise MediaError('GoodShort 暂未提供这部剧的目录。')
        return reply['data']

    info = query('book/detail')['book']
    if str(info['bookId']) != book or not info['bookResourceUrl'].endswith('-' + book):
        raise ValueError
    base = 'https://www.goodshort.com/episode/' + _part(info['bookResourceUrl'])
    count = _number(info['chapterCount'])
    episodes = []
    for page in range(1, 21):
        data = query('chapter/page', pageNo=page, pageSize=200)
        if data.get('total') != count or data.get('current') != page or not data.get('records'):
            raise ValueError
        for row in data['records']:
            if str(row['bookId']) != book:
                raise ValueError
            # chapterName 可能从 002 起算。按真实目录 index 排序，按 ID 选集。
            number = _number(row['index']) + 1
            chapter = _id(row['id'])
            suffix = row.get('chapterResourceUrl') or f"{row['chapterName']}-{chapter}"
            if not suffix.endswith('-' + chapter):
                raise ValueError
            direct = row.get('m3u8Path') if row.get('price') == 0 else ''
            episodes.append(Episode(number, chapter, base + '/' + _part(suffix),
                                    float(row['playTime']), direct or ''))
        if len(episodes) >= count or page >= data['pages']:
            break
    if len(episodes) != count:
        raise ValueError
    episodes.sort(key=lambda item: item.number)
    language = {'FRENCH': 'fr', 'SPANISH': 'es', 'GERMAN': 'de', 'JAPANESE': 'ja', 'KOREAN': 'ko',
                'PORTUGUESE': 'pt', 'INDONESIAN': 'id', 'THAI': 'th', 'ITALIAN': 'it'}.get(info.get('language'), 'en')
    return Catalog(GS, book, info['bookName'], episodes, sum(bool(ep.official) for ep in episodes), language)


def _shortmax(book, prefix, slug):
    name = _part(slug) + '-' + book
    home = 'https://www.shorttv.live' + prefix
    # 剧集介绍页只有推荐，播放页才包含当前剧的完整目录。
    page = read(f'{home}/episode/{name}-1', ('www.shorttv.live', 'www.shortmax.com'), 'ShortMax 目录')
    nodes = _script(page, '__NUXT_DATA__')
    if not isinstance(nodes, list):
        raise ValueError

    # Nuxt 记录的是数组下标。只取当前剧的 episodeList，忽略推荐剧集。
    def value(index):
        if type(index) is not int or index < 0:
            raise ValueError
        return nodes[index]

    for item in nodes:
        if (not isinstance(item, dict) or 'episodeList' not in item or 'shortPlayId' not in item
                or str(value(item['shortPlayId'])) != book):
            continue
        episodes = []
        for pointer in value(item['episodeList']):
            number = _number(value(value(pointer)['episodeNum']))
            episodes.append(Episode(number, str(number), f'{home}/episode/{name}-{number}', None))
        episodes.sort(key=lambda item: item.number)
        # 官网的 lockBegin 是第一条锁定记录的零基下标。
        opened = value(item['lockBegin']) if 'lockBegin' in item else None
        if type(opened) is not int or not 0 <= opened <= len(episodes):
            opened = None
        return Catalog(SM, book, value(item['shortPlayName']), episodes, opened)
    raise ValueError
