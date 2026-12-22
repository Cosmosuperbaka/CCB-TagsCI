import os
import re
import time
import random
from pathlib import Path
from tqdm import tqdm
import requests
import urllib.parse
from bs4 import BeautifulSoup
from urllib3 import Retry
from requests.adapters import HTTPAdapter


def create_retry_session(total: int, backoff_factor: float) -> requests.Session:
    session = requests.Session()
    retry = Retry(
        total=total,
        backoff_factor=backoff_factor,
        backoff_max=10,
        status_forcelist=[429, 500, 502, 503, 504],
        # 限流响应可能要求等待几个小时，会拖到整个任务超时，只按自己的退避节奏重试
        respect_retry_after_header=False,
        # 重试耗尽后交还最后一次响应，由调用方按状态码处理
        raise_on_status=False,
    )
    # requests 按前缀长度匹配适配器，必须写全 https://，否则会输给内置的零重试适配器
    session.mount('https://', HTTPAdapter(max_retries=retry))
    session.mount('http://', HTTPAdapter(max_retries=retry))
    return session


global_session = create_retry_session(total=5, backoff_factor=3)


def safe_get(
    url: str,
    bar: tqdm | None = None,
    headers={},
    cookies={},
    timeout: float = 30,
    cooldown: float = 3,
    jitter: float = 0.5,
    verbose: bool = True,
    session: requests.Session | None = None,
) -> requests.Response:
    if jitter > 0:
        cooldown *= random.uniform(1 - jitter, 1 + jitter)

    if not session:
        global global_session
        session = global_session
    url_readable = urllib.parse.unquote(url)
    if verbose:
        if bar:
            bar.write('GET: {} '.format(url_readable), end='')
        else:
            print('GET: {} '.format(url_readable), end='')
    r = session.get(url, headers=headers, cookies=cookies, timeout=timeout)
    r.encoding = 'utf-8'
    elapsed = r.elapsed.total_seconds()
    if verbose:
        if bar:
            bar.write('{} in {:.3f}s'.format(r.status_code, elapsed))
        else:
            print('{} in {:.3f}s'.format(r.status_code, elapsed))
    if r.status_code != 200:
        if elapsed < cooldown:
            time.sleep(cooldown - elapsed)
        raise requests.HTTPError(request=r.request, response=r)
    if elapsed < cooldown:
        time.sleep(cooldown - elapsed)
    return r


def is_image(content: bytes) -> bool:
    """站点的拦截页也会以 200 返回，只能靠文件头判断拿到的是不是图片。"""
    if content.startswith((b'\x89PNG\r\n\x1a\n', b'\xff\xd8\xff', b'GIF87a', b'GIF89a')):
        return True
    if content[4:12] in (b'ftypavif', b'ftypavis') or (content[:4] == b'RIFF' and content[8:12] == b'WEBP'):
        return True
    head = content[:1024].lstrip(b'\xef\xbb\xbf \t\r\n').lower()
    return head.startswith((b'<svg', b'<?xml')) and b'<svg' in head


def safe_download(
    url: str,
    path: str,
    bar: tqdm | None = None,
    headers={},
    cookies={},
    timeout: float = 30,
    cooldown: float = 3,
    jitter: float = 0.5,
    verbose: bool = True,
    session: requests.Session | None = None,
):
    if jitter > 0:
        cooldown *= random.uniform(1 - jitter, 1 + jitter)

    if not session:
        global global_session
        session = global_session
    url_readable = urllib.parse.unquote(url)
    r = session.get(url, headers=headers, cookies=cookies, timeout=timeout)
    elapsed = r.elapsed.total_seconds()
    if verbose:
        message = 'Download {} {} in {:.3f}s'.format(url_readable, r.status_code, elapsed)
        if bar:
            bar.write(message)
        else:
            print(message)
    if elapsed < cooldown:
        time.sleep(cooldown - elapsed)
    if r.status_code != 200:
        raise requests.HTTPError(f'{r.status_code}: {url_readable}', request=r.request, response=r)
    if not is_image(r.content):
        raise ValueError(f'下载到的内容不是图片: {url_readable}')
    temp_path = f'{path}.part'
    with open(temp_path, 'wb') as f:
        f.write(r.content)
    os.replace(temp_path, path)
    return r


def safe_soup(
    url: str,
    bar: tqdm | None = None,
    headers={},
    cookies={},
    timeout: float = 30,
    cooldown: float = 3,
    verbose: bool = True,
    session: requests.Session | None = None,
) -> BeautifulSoup:
    return BeautifulSoup(
        safe_get(
            url,
            bar=bar,
            headers=headers,
            cookies=cookies,
            timeout=timeout,
            cooldown=cooldown,
            verbose=verbose,
            session=session,
        ).text,
        'html.parser',
    )


def quote_all(url):
    return urllib.parse.quote(url.lstrip('/'), safe="")


def title_to_url(title):
    return quote_all(title.replace(' ', '_'))


def clean_title(title):
    cleaned = re.sub(r'^(File|文件|Image|图像):', '', title, flags=re.IGNORECASE).strip()
    return cleaned.replace('_', ' ')


def resolve_wiki_image_urls(api_url: str, titles: list[str], headers: dict) -> dict[str, str]:
    """批量查询 MediaWiki 图片地址，返回 {去掉命名空间的标题: 图片地址}。"""
    resolved = {}
    for i in range(0, len(titles), 50):
        params = {
            'action': 'query',
            'titles': '|'.join(titles[i:i + 50]),
            'prop': 'imageinfo',
            'iiprop': 'url',
            'format': 'json',
        }
        r = global_session.get(api_url, params=params, headers=headers, timeout=30)
        if r.status_code != 200:
            raise requests.HTTPError(f'{api_url} 返回 {r.status_code}', request=r.request, response=r)
        for page in r.json().get('query', {}).get('pages', {}).values():
            if page.get('imageinfo'):
                resolved[clean_title(page['title'])] = page['imageinfo'][0]['url']
    return resolved


def download_wiki_icons(api_url: str, icons: dict[str, list[str]], dest_dir: Path, headers: dict) -> None:
    """下载本地还没有的图标。

    icons: {本地文件名: [Wiki 上可能的文件标题, ...]}
    图标只影响展示，缺图时标签退回纯文字，所以这里的失败只提示、不中断。
    """
    missing = {name: titles for name, titles in icons.items() if not (dest_dir / name).exists()}
    if not missing:
        return

    dest_dir.mkdir(parents=True, exist_ok=True)
    all_titles = sorted({title for titles in missing.values() for title in titles})
    try:
        resolved = resolve_wiki_image_urls(api_url, all_titles, headers)
    except (requests.RequestException, ValueError) as e:
        print(f'警告: 查询图标地址失败，本次不下载新图标: {e}')
        return

    unavailable = []
    for name, titles in missing.items():
        url = next((resolved[clean_title(t)] for t in titles if clean_title(t) in resolved), None)
        if url is None:
            unavailable.append(name)
            continue
        try:
            safe_download(url, str(dest_dir / name), headers=headers, cooldown=0.5)
        except (requests.RequestException, ValueError) as e:
            print(f'警告: 下载图标 {name} 失败: {e}')
            unavailable.append(name)
    if unavailable:
        print(f'{len(unavailable)} 个标签没有图标，使用纯文字: {"、".join(sorted(unavailable))}')
