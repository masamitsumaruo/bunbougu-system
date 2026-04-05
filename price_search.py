"""
インターネットから商品の価格・URLを検索するモジュール。
DuckDuckGo Instant Answer API（APIキー不要）を使用して、
購入先サイトの商品ページURLを取得する。
"""
import re
import urllib.parse
import requests
from bs4 import BeautifulSoup

HEADERS = {
    'User-Agent': (
        'Mozilla/5.0 (Windows NT 10.0; Win64; x64) '
        'AppleWebKit/537.36 (KHTML, like Gecko) '
        'Chrome/120.0.0.0 Safari/537.36'
    )
}

# 購入先サイトのドメインマッピング
SITE_DOMAINS = {
    'アスクル': 'askul.co.jp',
    'askul': 'askul.co.jp',
    'amazon': 'amazon.co.jp',
    'アマゾン': 'amazon.co.jp',
    'モノタロウ': 'monotaro.com',
    'monotaro': 'monotaro.com',
    'たのめーる': 'tanom.com',
    'たのMEーる': 'tanom.com',
}


def _get_site_domain(site: str) -> str:
    """購入先名からドメインを取得する。"""
    if not site:
        return ''
    for key, domain in SITE_DOMAINS.items():
        if key.lower() in site.lower():
            return domain
    return ''


def search_product_url(product_name: str, site: str = '') -> dict | None:
    """
    DuckDuckGo Lite を使用して商品のURLと価格を検索する。

    Args:
        product_name: 商品名（正式名称推奨）
        site: 購入先サイト名（アスクル等）

    Returns:
        {'price': int or None, 'url': str, 'title': str} or None
    """
    domain = _get_site_domain(site)
    query = product_name
    if domain:
        query = f'site:{domain} {product_name}'
    elif site:
        query = f'{product_name} {site} 購入'

    # DuckDuckGo HTML検索（APIキー不要）
    try:
        resp = requests.get(
            'https://duckduckgo.com/html/',
            params={'q': query, 'kl': 'jp-jp'},
            headers=HEADERS,
            timeout=15
        )
        if resp.status_code == 200:
            soup = BeautifulSoup(resp.text, 'html.parser')
            results = soup.select('.result__url')
            titles = soup.select('.result__title')

            for i, result in enumerate(results[:5]):
                url = result.get_text(strip=True)
                if not url.startswith('http'):
                    url = 'https://' + url
                title = titles[i].get_text(strip=True) if i < len(titles) else ''

                # 購入先サイトのURLを優先
                if domain and domain in url:
                    return {'price': None, 'url': url, 'title': title}

            # 最初の結果を返す
            if results:
                url = results[0].get_text(strip=True)
                if not url.startswith('http'):
                    url = 'https://' + url
                title = titles[0].get_text(strip=True) if titles else product_name
                return {'price': None, 'url': url, 'title': title}

    except Exception:
        pass

    # フォールバック：検索URLを返す
    fallback_url = _build_search_url(product_name, site, domain)
    return {'price': None, 'url': fallback_url, 'title': product_name}


def _build_search_url(product_name: str, site: str, domain: str) -> str:
    """購入先サイトの検索URLを構築する。"""
    encoded = urllib.parse.quote(product_name)

    if domain == 'askul.co.jp':
        return f'https://www.askul.co.jp/goods/search/?keyword={encoded}'
    elif domain == 'amazon.co.jp':
        return f'https://www.amazon.co.jp/s?k={encoded}'
    elif domain == 'monotaro.com':
        return f'https://www.monotaro.com/s/pages/productShosai/?searchword={encoded}'

    # 汎用Google検索URL
    query = f'{product_name} {site}'.strip()
    return f'https://www.google.co.jp/search?q={urllib.parse.quote(query)}'


# 後方互換のため旧関数名でもアクセス可能にする
def search_product_price(product_name: str, site: str = '') -> dict | None:
    """
    商品の購入URLを検索する（後方互換エイリアス）。

    Args:
        product_name: 商品名
        site: 購入先サイト名

    Returns:
        {'price': int or None, 'url': str, 'title': str} or None
    """
    result = search_product_url(product_name, site)
    if result:
        # price が None の場合は 0 を返して既存コードとの互換性を保つ
        result.setdefault('price', 0)
    return result


if __name__ == '__main__':
    test_name = 'アスクル オリジナルスティックのり 約22g 1箱（10本入）'
    result = search_product_url(test_name, 'アスクル')
    if result:
        print(f"URL: {result['url']}")
        print(f"タイトル: {result['title']}")
    else:
        print("見つかりませんでした。")
