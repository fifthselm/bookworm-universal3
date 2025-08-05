#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
万卷书虫 3.0 - URL智能分析器
自动识别目录页面和章节页面，智能提取链接和内容
"""

import requests
from bs4 import BeautifulSoup
import re
from urllib.parse import urljoin, urlparse
import chardet
from typing import Dict, List, Optional, Tuple
import time
from selenium import webdriver
from selenium.webdriver.chrome.options import Options
from selenium.webdriver.common.by import By
from selenium.webdriver.support.ui import WebDriverWait
from selenium.webdriver.support import expected_conditions as EC


class URLAnalyzer:
    """URL智能分析器"""
    
    def __init__(self):
        self.session = requests.Session()
        # 延迟导入网站偏好管理器，避免循环导入
        self.preference_manager = None
        self.current_rule = None  # 兼容性：保留规则属性
        self.session.headers.update({
            'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/91.0.4472.124 Safari/537.36',
            'Accept': 'text/html,application/xhtml+xml,application/xml;q=0.9,image/webp,*/*;q=0.8',
            'Accept-Language': 'zh-CN,zh;q=0.9,en;q=0.8',
            'Accept-Encoding': 'gzip, deflate',
            'Connection': 'keep-alive',
            'Upgrade-Insecure-Requests': '1',
        })
        self.driver = None
    
    def analyze_url(self, url: str) -> Dict:
        """
        智能分析URL，判断是目录页面还是章节页面
        
        Returns:
            {
                'type': 'catalog' | 'chapter',
                'title': '小说标题',
                'chapters': [...],  # 如果是目录页面
                'content': '...',   # 如果是章节页面
                'next_url': '...',  # 如果是章节页面
                'rule': {...}       # 解析规则
            }
        """
        print(f"正在分析URL: {url}")
        
        try:
            # 获取页面内容
            content = self._get_page_content(url)
            if not content:
                return {'type': 'error', 'message': '无法获取页面内容'}
            
            soup = BeautifulSoup(content, 'html.parser')
            
            # 分析页面类型
            page_type = self._detect_page_type(soup, url)
            
            if page_type == 'catalog':
                return self._analyze_catalog_page(soup, url)
            elif page_type == 'chapter':
                return self._analyze_chapter_page(soup, url)
            else:
                return {'type': 'unknown', 'message': '无法识别页面类型'}
        
        except Exception as e:
            import traceback
            error_msg = f"分析URL失败: {str(e)}"
            print(error_msg)
            print(f"详细错误: {traceback.format_exc()}")
            return {'type': 'error', 'message': error_msg}
    
    def _get_page_content(self, url: str) -> Optional[str]:
        """获取页面内容，支持requests和selenium"""
        try:
            # 首先尝试requests
            response = self.session.get(url, timeout=15)
            if response.status_code == 200 and len(response.content) > 1000:
                # 检测编码
                detected = chardet.detect(response.content)
                encoding = detected.get('encoding', 'utf-8')
                if encoding and encoding.lower() in ['gb2312', 'gbk']:
                    response.encoding = 'gbk'
                else:
                    response.encoding = encoding or 'utf-8'
                
                # 检查是否被Cloudflare拦截
                if "Just a moment" not in response.text and "Checking your browser" not in response.text:
                    return response.text
            
            # 如果requests失败，尝试selenium
            print("requests失败，尝试使用selenium...")
            return self._get_content_with_selenium(url)
            
        except Exception as e:
            print(f"获取页面内容失败: {e}")
            return None
    
    def _get_content_with_selenium(self, url: str) -> Optional[str]:
        """使用selenium获取页面内容"""
        try:
            if not self.driver:
                chrome_options = Options()
                chrome_options.add_argument('--headless')
                chrome_options.add_argument('--no-sandbox')
                chrome_options.add_argument('--disable-dev-shm-usage')
                chrome_options.add_argument('--disable-blink-features=AutomationControlled')
                chrome_options.add_experimental_option("excludeSwitches", ["enable-automation"])
                chrome_options.add_experimental_option('useAutomationExtension', False)
                chrome_options.add_argument('--user-agent=Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/91.0.4472.124 Safari/537.36')
                
                self.driver = webdriver.Chrome(options=chrome_options)
                self.driver.execute_script("Object.defineProperty(navigator, 'webdriver', {get: () => undefined})")
            
            self.driver.get(url)
            time.sleep(5)  # 等待页面加载
            
            # 检查是否需要更长等待时间
            page_source = self.driver.page_source
            if "Just a moment" in page_source or "Checking your browser" in page_source:
                print("检测到Cloudflare保护，等待验证...")
                time.sleep(15)
                page_source = self.driver.page_source
            
            return page_source
            
        except Exception as e:
            print(f"Selenium获取内容失败: {e}")
            return None
    
    def _detect_page_type(self, soup: BeautifulSoup, url: str) -> str:
        """检测页面类型：目录页面或章节页面"""
        
        # 优先检查是否有明显的章节内容
        content_indicators = [
            '.content', '#content', '.chapter-content', '#chapter-content',
            '.txt', '.novel-text', '.read-content', '#text'
        ]
        
        has_long_content = False
        for selector in content_indicators:
            content_elem = soup.select_one(selector)
            if content_elem:
                content_text = content_elem.get_text().strip()
                if len(content_text) > 500:  # 内容长度大于500字符
                    has_long_content = True
                    break
        
        # 检查页面中是否有"下一章"、"下一页"等链接
        all_links = soup.find_all('a', href=True)
        has_next_link = False
        next_indicators = ['下一章', '下一页', 'next', '下页', '下一节']
        for link in all_links:
            text = link.get_text().strip().lower()
            if any(indicator in text for indicator in next_indicators):
                has_next_link = True
                break
        
        # 如果有长内容或下一章链接，优先判断为章节页面
        if has_long_content or has_next_link:
            return 'chapter'
        
        # 检查章节链接数量
        chapter_link_patterns = [
            r'\d+\.html?$',           # 数字.html
            r'/chapter/\d+',          # /chapter/数字
            r'/read/\d+',            # /read/数字
            r'chapter-\d+',          # chapter-数字
            r'ch\d+',                # ch数字
            r'/\d+/',                # /数字/
            r'_\d+\.html',           # _数字.html
        ]
        
        chapter_like_links = 0
        
        for link in all_links:
            href = link.get('href', '')
            text = link.get_text().strip()
            
            # 排除导航链接
            if any(skip in text for skip in ['上一章', '下一章', '返回', '目录', '首页']):
                continue
            
            # URL模式匹配
            url_match = any(re.search(pattern, href) for pattern in chapter_link_patterns)
            
            # 文本模式匹配
            text_patterns = [
                r'第.{1,10}章',           # 第X章
                r'第\d+话',              # 第X话
                r'第\d+节',              # 第X节
                r'第\d+回',              # 第X回
                r'chapter\s*\d+',        # chapter 数字
                r'第\d+卷',              # 第X卷
            ]
            text_match = any(re.search(pattern, text, re.IGNORECASE) for pattern in text_patterns)
            
            if (url_match or text_match) and len(text) < 100:
                chapter_like_links += 1
        
        # 如果找到很多章节链接，判断为目录页面
        if chapter_like_links >= 10:
            return 'catalog'
        
        # 默认判断为章节页面（因为单个章节页面也可能有少量章节链接）
        return 'chapter'
    
    def _analyze_catalog_page(self, soup: BeautifulSoup, url: str) -> Dict:
        """分析目录页面"""
        print("识别为目录页面，开始分析...")
        
        result = {
            'type': 'catalog',
            'url': url,
            'title': self._extract_title(soup),
            'chapters': [],
            'rule': self._generate_catalog_rule(soup, url)
        }
        
        # 提取章节列表
        chapters = self._extract_chapters(soup, url)
        result['chapters'] = chapters
        
        print(f"找到 {len(chapters)} 个章节")
        return result
    
    def _analyze_chapter_page(self, soup: BeautifulSoup, url: str) -> Dict:
        """分析章节页面"""
        print("识别为章节页面，开始分析...")
        
        result = {
            'type': 'chapter',
            'url': url,
            'title': self._extract_chapter_title(soup),
            'content': self._extract_content(soup),
            'next_url': self._extract_next_url(soup, url),
            'rule': self._generate_chapter_rule(soup, url)
        }
        
        print(f"提取章节内容: {len(result['content'])} 字符")
        return result
    
    def _extract_title(self, soup: BeautifulSoup) -> str:
        """提取小说标题"""
        title_selectors = [
            'h1', 'h2', '.title', '.book-title', '.novel-title', 
            '#title', '.name', '.bookname', '.book_name'
        ]
        
        for selector in title_selectors:
            elements = soup.select(selector)
            if elements:
                for elem in elements:
                    text = elem.get_text().strip()
                    if text and len(text) < 100 and not any(skip in text.lower() 
                        for skip in ['menu', 'nav', 'header', 'footer', '首页', '目录']):
                        return self._clean_title(text)
        
        # 从页面标题提取
        title_elem = soup.find('title')
        if title_elem:
            title = title_elem.get_text().strip()
            return self._clean_title(title)
        
        return "未知小说"
    
    def _extract_chapter_title(self, soup: BeautifulSoup) -> str:
        """提取章节标题"""
        title_selectors = [
            'h1', 'h2', '.chapter-title', '.title', '#title'
        ]
        
        # 首先尝试找包含"章"的标题
        for selector in title_selectors:
            elements = soup.select(selector)
            if elements:
                for elem in elements:
                    text = elem.get_text().strip()
                    if text and ('章' in text or 'chapter' in text.lower()):
                        return text
        
        # 如果没找到包含"章"的标题，尝试其他可能的章节标题
        for selector in title_selectors:
            elements = soup.select(selector)
            if elements:
                for elem in elements:
                    text = elem.get_text().strip()
                    if text and len(text) < 100:
                        # 排除明显的导航和无关内容
                        skip_keywords = ['menu', 'nav', 'header', 'footer', '首页', '目录', '返回', '笔趣阁', '小说', '阅读']
                        if not any(skip in text.lower() for skip in skip_keywords):
                            return text
        
        return "未知章节"
    
    def _extract_chapters(self, soup: BeautifulSoup, base_url: str) -> List[Dict]:
        """提取章节列表"""
        chapters = []
        
        # 如果有匹配的规则且包含chapter_selectors，则优先使用
        if hasattr(self, 'current_rule') and self.current_rule and self.current_rule.get('chapter_selectors'):
            selectors = self.current_rule['chapter_selectors']
            for selector in selectors:
                for link in soup.select(selector):
                    href = link.get('href', '').strip()
                    title = link.get_text().strip()
                    if not href or not title:
                        continue
                    full_url = urljoin(base_url, href)
                    chapters.append({
                        'index': len(chapters) + 1,
                        'title': title,
                        'url': full_url
                    })
            if chapters:
                # 根据规则成功提取章节则直接返回
                return chapters
        
        # 常见的章节容器选择器
        container_selectors = [
            '#list', '.list', '.listmain', '.chapter-list', 
            '.book-list', '#chapter-list', '.content-list', 
            '.dd_hide', '.chapter', '.chapters', '.catalog'
        ]
        
        chapter_links = []
        
        # 首先尝试在容器中查找
        for selector in container_selectors:
            container = soup.select_one(selector)
            if container:
                links = container.find_all('a', href=True)
                if len(links) >= 10:  # 至少10个链接才认为是有效容器
                    chapter_links = links
                    print(f"在 {selector} 中找到 {len(links)} 个链接")
                    break
        
        # 如果容器中没找到，全局搜索
        if not chapter_links:
            chapter_links = self._find_chapter_links_globally(soup)
        
        # 处理章节链接
        for i, link in enumerate(chapter_links):
            href = link.get('href')
            text = link.get_text().strip()
            
            if href and text and len(text) < 100:
                # 过滤导航链接
                if any(skip in text for skip in ['上一章', '下一章', '返回', '目录', '首页', '点此报错', '加入书签', '推荐票']):
                    continue
                
                # 过滤无效的href
                if href.startswith('#') or href.startswith('javascript:') or href == '/':
                    continue
                
                # 验证URL是否像章节链接
                if not self._is_valid_chapter_url(href, text):
                    continue
                
                chapter_url = urljoin(base_url, href)
                chapters.append({
                    'index': len(chapters) + 1,
                    'title': text,
                    'url': chapter_url
                })
        
        return chapters
    
    def _is_valid_chapter_url(self, href: str, text: str) -> bool:
        """验证URL是否像有效的章节链接"""
        # URL模式验证
        valid_url_patterns = [
            r'/\d+\.html?$',           # /123.html
            r'/\d+/$',                 # /123/
            r'chapter[_-]?\d+',        # chapter123, chapter_123
            r'read[_-]?\d+',           # read123
            r'/\d+/\d+\.html',         # /book/123/456.html
            r'_\d+\.html',             # book_123.html
        ]
        
        # 文本模式验证
        valid_text_patterns = [
            r'第.{1,10}章',
            r'第\d+话',
            r'第\d+节',
            r'第\d+回',
            r'chapter\s*\d+',
            r'第\d+卷'
        ]
        
        # 检查URL模式
        url_valid = any(re.search(pattern, href, re.IGNORECASE) for pattern in valid_url_patterns)
        # 检查文本模式
        text_valid = any(re.search(pattern, text, re.IGNORECASE) for pattern in valid_text_patterns)
        
        # 只要URL或文本其中一个匹配就认为有效
        return url_valid or text_valid
    
    def _find_chapter_links_globally(self, soup: BeautifulSoup) -> List:
        """全局搜索章节链接"""
        all_links = soup.find_all('a', href=True)
        chapter_links = []
        
        # URL模式
        url_patterns = [
            r'\d+\.html?$',
            r'/chapter/\d+',
            r'/read/\d+',
            r'chapter-\d+',
            r'ch\d+',
            r'/\d+/',
            r'_\d+\.html'
        ]
        
        # 文本模式
        text_patterns = [
            r'第.{1,10}章',
            r'第\d+话',
            r'第\d+节',
            r'第\d+回',
            r'chapter\s*\d+',
            r'第\d+卷'
        ]
        
        for link in all_links:
            href = link.get('href', '')
            text = link.get_text().strip()
            
            url_match = any(re.search(pattern, href) for pattern in url_patterns)
            text_match = any(re.search(pattern, text, re.IGNORECASE) for pattern in text_patterns)
            
            if (url_match or text_match) and text and len(text) < 100:
                # 排除导航链接和无效链接
                if not any(skip in text for skip in ['上一章', '下一章', '返回', '目录', '首页', '点此报错', '加入书签', '推荐票']):
                    # 排除无效的href
                    if not (href.startswith('#') or href.startswith('javascript:') or href == '/'):
                        chapter_links.append(link)
        
        print(f"全局搜索找到 {len(chapter_links)} 个章节链接")
        return chapter_links
    
    def _extract_content(self, soup: BeautifulSoup) -> str:
        """提取章节内容"""
        content_selectors = [
            '#content', '.content', '#chapter-content', '.chapter-content',
            '#text', '.text', '.chapter', '#chapter', '.article-content',
            '#article-content', '.post-content', '.entry-content',
            '.story-content', '.novel-content', '.book-content',
            '.main-content', '#main-content', '.read-content',
            '#read-content', '.txt', '.novel-text'
        ]
        
        # 尝试常见选择器
        for selector in content_selectors:
            content_elem = soup.select_one(selector)
            if content_elem:
                content = self._format_content(content_elem)
                if len(content) > 100:
                    return content
        
        # 如果没找到，分析页面结构
        return self._extract_content_by_analysis(soup)
    
    def _extract_content_by_analysis(self, soup: BeautifulSoup) -> str:
        """通过分析页面结构提取内容"""
        # 查找包含大量文本的div元素
        divs = soup.find_all('div')
        candidates = []
        
        for div in divs:
            text = div.get_text().strip()
            if len(text) > 200:
                # 排除导航、广告等区域
                if not any(skip in text.lower() for skip in ['nav', 'menu', 'ad', '广告', '导航', 'footer', 'header']):
                    candidates.append((div, len(text)))
        
        # 按文本长度排序
        candidates.sort(key=lambda x: x[1], reverse=True)
        
        if candidates:
            best_div = candidates[0][0]
            return self._format_content(best_div)
        
        return ""
    
    def _extract_next_url(self, soup: BeautifulSoup, current_url: str) -> Optional[str]:
        """提取下一章链接"""
        next_indicators = [
            '下一章', '下一页', 'next', '下页', '下一节', 
            '下一回', 'next chapter', '下章'
        ]
        
        all_links = soup.find_all('a', href=True)
        
        for link in all_links:
            text = link.get_text().strip().lower()
            href = link.get('href')
            
            if any(indicator in text for indicator in next_indicators):
                if href and href != '#' and 'javascript:' not in href:
                    return urljoin(current_url, href)
        
        return None
    
    def _format_content(self, content_elem) -> str:
        """格式化内容"""
        # 复制内容元素以避免修改原始内容
        content_copy = BeautifulSoup(str(content_elem), 'html.parser')
        
        # 移除脚本和样式
        for script in content_copy(["script", "style"]):
            script.decompose()
        
        # 移除明显的导航和广告元素
        for elem in content_copy.find_all(['div', 'p', 'span', 'a']):
            text = elem.get_text().strip()
            # 只移除明确的导航元素
            if any(nav in text for nav in ['上一章', '下一章', '目录', '返回目录']) and len(text) < 20:
                elem.decompose()
            elif any(ad in text for ad in ['点此报错', '加入书签']) and len(text) < 50:
                elem.decompose()
        
        # 先处理HTML中的段落分隔符
        html_content = str(content_copy)
        # 将<br><br>或<br /><br />转换为段落分隔符
        html_content = re.sub(r'<br\s*/?>\s*<br\s*/?>', '\n\n__PARAGRAPH_BREAK__\n\n', html_content, flags=re.IGNORECASE)
        
        # 重新解析处理后的HTML
        content_copy = BeautifulSoup(html_content, 'html.parser')
        
        # 提取文本
        text = content_copy.get_text()
        
        # 按段落分割
        lines = text.split('\n')
        cleaned_lines = []
        
        skip_patterns = [
            '新书推荐：', '热门推荐：', '上一章', '下一章', '目录', '返回',
            '点此报错', '加入书签', '请收藏本站', 'Copyright', '本站所有小说',
            '字体：', '护眼', '关灯', '笔趣阁 >'
        ]
        
        # 标记是否开始正文内容
        content_started = False
        
        for line in lines:
            line = line.strip()
            
            # 跳过空行
            if not line:
                continue
            
            # 检查是否是章节标题，标记正文开始
            if ('章' in line and len(line) < 50 and not any(skip in line for skip in skip_patterns)) or \
               (not content_started and len(line) < 50 and not any(skip in line for skip in skip_patterns)):
                content_started = True
                cleaned_lines.append(line)
                continue
            
            # 如果还没开始正文，跳过
            if not content_started:
                continue
            
            # 跳过明显的导航和广告内容（但不能是长内容）
            if len(line) < 100 and any(skip in line for skip in skip_patterns):
                continue
            
            # 保留有意义的内容行
            if len(line) > 8:
                cleaned_lines.append(line)
        
        # 基于段落分隔符分割
        paragraphs = []
        current_para = ""
        
        for line in cleaned_lines:
            line = line.strip()
            
            # 跳过空行
            if not line:
                continue
            
            # 如果遇到段落分隔符，结束当前段落
            if line == '__PARAGRAPH_BREAK__':
                if current_para.strip():
                    paragraphs.append(current_para.strip())
                    current_para = ""
                continue
            
            # 如果是章节标题，单独成段
            if '章' in line and len(line) < 50:
                if current_para.strip():
                    paragraphs.append(current_para.strip())
                    current_para = ""
                paragraphs.append(line)
                continue
            
            # 累积内容
            if current_para:
                current_para += " " + line
            else:
                current_para = line
        
        # 处理剩余内容
        if current_para.strip():
            paragraphs.append(current_para.strip())
        
        # 格式化段落
        formatted_paragraphs = []
        for para in paragraphs:
            para = para.strip()
            if len(para) > 10:  # 保留有意义的段落
                # 为正文段落添加首行缩进
                if not ('章' in para and len(para) < 50):
                    # 如果段落不是以缩进开始，添加缩进
                    if not para.startswith('　　'):
                        para = "　　" + para
                formatted_paragraphs.append(para)
        
        return '\n\n'.join(formatted_paragraphs)
    
    def _clean_title(self, title: str) -> str:
        """清理标题"""
        # 移除常见的网站后缀
        suffixes = ['- 笔趣阁', '- 小说', '- 全文阅读', '最新章节', '免费阅读', '_小说阅读']
        for suffix in suffixes:
            if suffix in title:
                title = title.replace(suffix, '').strip()
        
        # 移除多余的空白字符
        title = re.sub(r'\s+', ' ', title).strip()
        
        return title
    
    def _generate_catalog_rule(self, soup: BeautifulSoup, url: str) -> Dict:
        """生成目录页面解析规则"""
        domain = urlparse(url).netloc
        domain = re.sub(r'^www\.', '', domain)
        
        return {
            'site_name': domain,
            'base_url': f"{urlparse(url).scheme}://{urlparse(url).netloc}",
            'type': 'catalog',
            'title_selectors': self._find_title_selectors(soup),
            'chapter_selectors': self._find_chapter_selectors(soup),
            'url_pattern': self._analyze_url_pattern(url)
        }
    
    def _generate_chapter_rule(self, soup: BeautifulSoup, url: str) -> Dict:
        """生成章节页面解析规则"""
        domain = urlparse(url).netloc
        domain = re.sub(r'^www\.', '', domain)
        
        return {
            'site_name': domain,
            'base_url': f"{urlparse(url).scheme}://{urlparse(url).netloc}",
            'type': 'chapter',
            'title_selectors': self._find_chapter_title_selectors(soup),
            'content_selectors': self._find_content_selectors(soup),
            'next_selectors': self._find_next_selectors(soup),
            'url_pattern': self._analyze_url_pattern(url)
        }
    
    def _find_title_selectors(self, soup: BeautifulSoup) -> List[str]:
        """查找标题选择器"""
        selectors = []
        title_patterns = [
            ('h1', 'h1标签'),
            ('h2', 'h2标签'),
            ('.title', 'title类'),
            ('.book-title', 'book-title类'),
            ('.novel-title', 'novel-title类'),
            ('#title', 'title ID'),
            ('.name', 'name类'),
            ('.bookname', 'bookname类')
        ]
        
        for selector, desc in title_patterns:
            elements = soup.select(selector)
            if elements:
                for elem in elements:
                    text = elem.get_text().strip()
                    if text and len(text) < 50:
                        selectors.append(selector)
                        break
        
        return selectors
    
    def _find_chapter_selectors(self, soup: BeautifulSoup) -> List[str]:
        """查找章节选择器"""
        selectors = []
        
        # 分析章节链接的父容器
        chapter_links = self._find_chapter_links_globally(soup)
        if not chapter_links:
            return selectors
        
        # 统计容器选择器
        from collections import Counter
        container_counts = Counter()
        
        for link in chapter_links[:20]:  # 只分析前20个链接
            current = link
            level = 0
            
            while current.parent and level < 5:
                parent = current.parent
                level += 1
                
                # 生成选择器
                selector = self._generate_selector_for_element(parent, 'a')
                if selector:
                    container_counts[selector] += 1
                
                current = parent
        
        # 返回计数最高的选择器
        for selector, count in container_counts.most_common(5):
            if count >= 3:
                selectors.append(selector)
        
        return selectors
    
    def _find_chapter_title_selectors(self, soup: BeautifulSoup) -> List[str]:
        """查找章节标题选择器"""
        selectors = []
        title_patterns = [
            ('h1', 'h1标签'),
            ('h2', 'h2标签'),
            ('.chapter-title', 'chapter-title类'),
            ('.title', 'title类'),
            ('#title', 'title ID')
        ]
        
        for selector, desc in title_patterns:
            elements = soup.select(selector)
            if elements:
                for elem in elements:
                    text = elem.get_text().strip()
                    if text and ('章' in text or 'chapter' in text.lower()):
                        selectors.append(selector)
                        break
        
        return selectors
    
    def _find_content_selectors(self, soup: BeautifulSoup) -> List[str]:
        """查找内容选择器"""
        selectors = []
        content_patterns = [
            '#content', '.content', '#chapter-content', '.chapter-content',
            '#text', '.text', '.chapter', '#chapter', '.article-content',
            '#article-content', '.post-content', '.entry-content',
            '.story-content', '.novel-content'
        ]
        
        for selector in content_patterns:
            elements = soup.select(selector)
            if elements:
                for elem in elements:
                    text = elem.get_text().strip()
                    if len(text) > 100:
                        selectors.append(selector)
                        break
        
        return selectors
    
    def _find_next_selectors(self, soup: BeautifulSoup) -> List[str]:
        """查找下一章选择器"""
        selectors = []
        next_indicators = ['下一章', '下一页', 'next', '下页', '下一节']
        
        all_links = soup.find_all('a', href=True)
        for link in all_links:
            text = link.get_text().strip().lower()
            if any(indicator in text for indicator in next_indicators):
                selector = self._generate_selector_for_element(link)
                if selector:
                    selectors.append(selector)
                    break
        
        return selectors
    
    def _generate_selector_for_element(self, element, child_tag: str = '') -> Optional[str]:
        """为元素生成CSS选择器"""
        if element.get('id'):
            return f"#{element['id']}" + (f" {child_tag}" if child_tag else "")
        
        if element.get('class'):
            classes = element['class']
            if isinstance(classes, list) and classes:
                return f".{classes[0]}" + (f" {child_tag}" if child_tag else "")
        
        return None
    
    def _analyze_url_pattern(self, url: str) -> Dict:
        """分析URL模式"""
        patterns = {
            'base_pattern': '',
            'id_pattern': '',
            'chapter_pattern': ''
        }
        
        # 分析基础模式
        parsed = urlparse(url)
        path = parsed.path
        
        # 查找ID模式
        id_match = re.search(r'/(\d+)/', path)
        if id_match:
            patterns['id_pattern'] = r'/(\d+)/'
        
        # 查找章节模式
        chapter_match = re.search(r'(\d+)\.html?$', path)
        if chapter_match:
            patterns['chapter_pattern'] = r'(\d+)\.html?$'
        
        return patterns
    
    def _get_page_soup(self, url: str):
        """获取页面的BeautifulSoup对象"""
        try:
            content = self._get_page_content(url)
            if content:
                from bs4 import BeautifulSoup
                return BeautifulSoup(content, 'html.parser')
        except Exception as e:
            print(f"获取页面soup失败: {e}")
        return None
    
    def close(self):
        """关闭资源"""
        if self.driver:
            self.driver.quit()
            self.driver = None


def main():
    """测试URL分析器"""
    analyzer = URLAnalyzer()
    
    # 测试URL
    test_urls = [
        "https://www.577ff.cfd/book/131682/",  # 目录页面
        "https://www.577ff.cfd/book/131682/14652092.html"  # 章节页面
    ]
    
    for url in test_urls:
        print(f"\n{'='*60}")
        print(f"测试URL: {url}")
        print('='*60)
        
        result = analyzer.analyze_url(url)
        
        if result['type'] == 'catalog':
            print(f"✅ 识别为目录页面")
            print(f"📖 小说标题: {result['title']}")
            print(f"📚 章节数量: {len(result['chapters'])}")
            if result['chapters']:
                print(f"📑 第一章: {result['chapters'][0]['title']}")
                print(f"📑 最后一章: {result['chapters'][-1]['title']}")
        
        elif result['type'] == 'chapter':
            print(f"✅ 识别为章节页面")
            print(f"📑 章节标题: {result['title']}")
            print(f"📄 内容长度: {len(result['content'])} 字符")
            print(f"🔗 下一章: {result.get('next_url', '无')}")
        
        else:
            print(f"❌ 分析失败: {result.get('message', '未知错误')}")
    
    analyzer.close()


if __name__ == "__main__":
    main()