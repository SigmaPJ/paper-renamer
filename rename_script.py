import os
import traceback
import xml.parsers.expat
import time
import requests
import pdf2doi
import configparser
import urllib.parse
import re  # 引入正则库，用来识别年份
from requests.adapters import HTTPAdapter
from urllib3.util.retry import Retry

# 关闭 pdf2doi 的调试日志
pdf2doi.config.set('verbose', False)

DEFAULT_CONFIG = {
    "separator": "_",
    "use_proxy": "yes",
    "proxy_url": "http://127.0.0.1:7890",
    "timeout": "20"
}


def load_config():
    config = configparser.ConfigParser()
    config_path = os.path.join(os.getcwd(), 'config.ini')
    settings = DEFAULT_CONFIG.copy()
    if os.path.exists(config_path):
        try:
            config.read(config_path, encoding='utf-8')
            if 'Settings' in config:
                user_settings = config['Settings']
                settings.update({k: user_settings[k] for k in settings if k in user_settings})
            print(f"已加载配置文件: {config_path}")
        except:
            pass
    return settings


def create_session(use_proxy, proxy_url):
    session = requests.Session()
    if use_proxy:
        session.proxies = {"http": proxy_url, "https": proxy_url}
    retries = Retry(total=3, backoff_factor=1, status_forcelist=[500, 502, 503, 504])
    session.mount('http://', HTTPAdapter(max_retries=retries))
    session.mount('https://', HTTPAdapter(max_retries=retries))
    session.headers.update({'User-Agent': 'PaperRenamer/8.0', 'Accept': 'application/json'})
    return session


def sanitize_filename(name):
    if not name: return "Unknown"
    name = str(name).replace("<i>", "").replace("</i>", "")
    for char in ['<', '>', ':', '"', '/', '\\', '|', '?', '*']:
        name = name.replace(char, '')
    name = name.replace('\n', '_').replace(' ', '_')
    while '__' in name: name = name.replace('__', '_')
    return name.strip('_')


# === 核心改进：智能判断文件名是否合规 ===
def is_valid_format(filename, separator):
    """
    判断文件名是否真的符合 '作者_年份_标题' 的格式。
    防止误判 'download_file_v1.pdf' 这种文件。
    """
    # 1. 去掉后缀
    name_body = os.path.splitext(filename)[0]

    # 2. 按分隔符拆分
    parts = name_body.split(separator)

    # 如果分割出来不足 3 部分，肯定是不对的
    if len(parts) < 3:
        return False

    # 3. 关键检查：检查第二部分（parts[1]）是否为年份
    # 我们假设格式是：Author_Year_Title...
    possible_year = parts[1]

    # 正则检查：必须是 4 位数字，且在 1900-2099 之间
    if re.match(r'^(19|20)\d{2}[a-z]?$', possible_year):
        return True  # 看起来像个正经的命名

    return False  # 第二部分不是年份，说明是乱码文件，需要重命名


def parse_metadata(data):
    if not data: return None
    title = data.get('title', ['Unknown'])[0] if isinstance(data.get('title'), list) else data.get('title', 'Unknown')

    year = "0000"
    if 'issued' in data and 'date-parts' in data['issued']:
        parts = data['issued']['date-parts']
        if parts: year = str(parts[0][0])
    elif 'published-print' in data:
        parts = data['published-print']['date-parts']
        if parts: year = str(parts[0][0])

    authors = data.get('author', [])
    author = authors[0].get('family', 'Unknown') if authors else "Unknown"

    journal = data.get('container-title', ['Journal'])
    if isinstance(journal, list): journal = journal[0] if journal else "Journal"

    return {'title': title, 'year': year, 'author': author, 'journal': journal}


# === 引擎组 ===
def fetch_doi_org(session, doi, timeout):
    try:
        r = session.get(f"https://doi.org/{doi}", headers={'Accept': 'application/vnd.citationstyles.csl+json'},
                        timeout=timeout)
        if r.status_code == 200: return parse_metadata(r.json())
    except:
        pass
    return None


def fetch_crossref(session, doi, timeout):
    try:
        r = session.get(f"https://api.crossref.org/works/{doi}", timeout=timeout)
        if r.status_code == 200: return parse_metadata(r.json().get('message', {}))
    except:
        pass
    return None


def fetch_semantic_scholar(session, doi, timeout):
    try:
        r = session.get(f"https://api.semanticscholar.org/graph/v1/paper/DOI:{doi}?fields=title,year,authors,venue",
                        timeout=timeout)
        if r.status_code == 200:
            d = r.json()
            if not d: return None
            return {
                'title': d.get('title', 'Unknown'),
                'year': str(d.get('year', '0000')),
                'author': d.get('authors', [{}])[0].get('name', 'Unknown').split()[-1] if d.get(
                    'authors') else "Unknown",
                'journal': d.get('venue', 'Journal') or "Journal"
            }
    except:
        pass
    return None


def search_by_filename(session, filename, timeout):
    clean_query = urllib.parse.unquote(filename).replace('.pdf', '').replace('.PDF', '').replace('_', ' ').replace('-',
                                                                                                                   ' ')
    print(f"    -> [?] 尝试文件名搜索: '{clean_query[:50]}...'")
    try:
        r = session.get(f"https://api.crossref.org/works?query={clean_query}&rows=1", timeout=timeout)
        if r.status_code == 200:
            items = r.json().get('message', {}).get('items', [])
            if items:
                print(f"    -> [!] 搜索命中 DOI: {items[0].get('DOI')}")
                return parse_metadata(items[0])
    except:
        pass
    return None


def main():
    settings = load_config()
    SEPARATOR = settings['separator']
    USE_PROXY = settings['use_proxy'].lower() not in ['no', 'false', '0', 'off']
    PROXY_URL = settings['proxy_url']
    TIMEOUT = int(settings['timeout'])
    session = create_session(USE_PROXY, PROXY_URL)

    folder_path = os.getcwd()
    print(f"\n状态 -> 代理: {USE_PROXY} | 强力校验模式: 开启\n")

    files = [f for f in os.listdir(folder_path) if f.lower().endswith('.pdf')]
    if not files: return

    count_success = 0
    for i, filename in enumerate(files):

        # === 改进后的跳过逻辑 ===
        # 只有当文件名看起来像 "Author_20xx_Title" 时才跳过
        if is_valid_format(filename, SEPARATOR):
            print(f"[{i + 1}/{len(files)}] 跳过 (格式完美): {filename}")
            continue
        # =======================

        print(f"[{i + 1}/{len(files)}] 分析: {filename}")
        file_path = os.path.join(folder_path, filename)
        metadata = None

        try:
            res = pdf2doi.pdf2doi(file_path)
            doi = res.get('identifier')
        except:
            doi = None

        if doi:
            print(f"    -> DOI: {doi}")
            metadata = fetch_doi_org(session, doi, TIMEOUT)
            if not metadata: metadata = fetch_crossref(session, doi, TIMEOUT)
            if not metadata: metadata = fetch_semantic_scholar(session, doi, TIMEOUT)

        if not metadata:
            if not doi:
                print("    -> [X] 无DOI，转入文件名搜索...")
            else:
                print("    -> [X] DOI失效，转入文件名搜索...")
            metadata = search_by_filename(session, filename, TIMEOUT)

        if not metadata:
            print("    -> [X] 彻底失败")
            print("-" * 40)
            continue

        try:
            raw = f"{metadata['author']}{SEPARATOR}{metadata['year']}{SEPARATOR}{metadata['title']}{SEPARATOR}{metadata['journal']}"
            clean = sanitize_filename(raw)[:200]
            new_name = f"{clean}.pdf"

            base, ext = os.path.splitext(new_name)
            count = 1
            while os.path.exists(os.path.join(folder_path, new_name)):
                new_name = f"{base}_{count}{ext}"
                count += 1

            if file_path != os.path.join(folder_path, new_name):
                os.rename(file_path, os.path.join(folder_path, new_name))
                print(f"    -> [√] 重命名: {new_name}")
                count_success += 1
            else:
                print("    -> [-] 内容一致，无需修改")
        except Exception as e:
            print(f"    -> [!] 出错: {e}")

        print("-" * 40)

    print(f"\n完成。修正了 {count_success} 个文件。")
    input("按回车退出...")


# ... (上面的代码保持不变)

if __name__ == "__main__":
    try:
        main()
    except Exception as e:
        # 这一段是“防闪退护盾”
        import traceback
        print("\n" + "!"*50)
        print("【程序发生严重错误】")
        print(f"错误信息: {e}")
        print("\n详细堆栈:")
        traceback.print_exc()
        print("!"*50 + "\n")
        input("程序已暂停，请截图报错信息给开发者，按回车键退出...")