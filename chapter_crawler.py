#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
万卷书虫 3.0 - 章节链式爬取器
从第一章开始逐章下载，支持多线程目录下载
"""

import os
import time
import threading
from concurrent.futures import ThreadPoolExecutor, as_completed
from typing import Dict, List, Optional, Callable
from url_analyzer import URLAnalyzer
import requests
from urllib.parse import urljoin


class ChapterCrawler:
    """章节链式爬取器"""
    
    def __init__(self, max_workers: int = 3, delay: float = 1.0, rule: dict = None):
        self.max_workers = max_workers
        self.delay = delay
        self.analyzer = URLAnalyzer()
        self.manual_rule = rule
        if self.manual_rule:
            self.analyzer.current_rule = self.manual_rule
        self.stopped = False
        self.progress_callback = None
        self.error_callback = None
        
        # 延迟导入网站偏好管理器，避免循环导入
        self.preference_manager = None
        self._init_preference_manager()
        
    def _init_preference_manager(self):
        """延迟初始化偏好管理器"""
        try:
            from site_preference_manager import SitePreferenceManager
            self.preference_manager = SitePreferenceManager()
        except Exception:
            self.preference_manager = None
    
    def set_callbacks(self, progress_callback: Callable = None, error_callback: Callable = None):
        """设置回调函数"""
        self.progress_callback = progress_callback
        self.error_callback = error_callback
    
    def download_from_smart_mode(self, url: str, output_dir: str = "novels") -> Dict:
        """
        智能模式下载 - 自动容错，智能尝试多种下载方式
        
        Args:
            url: 小说页面URL
            output_dir: 输出目录
            
        Returns:
            下载结果信息
        """
        try:
            if not self.preference_manager:
                # 没有偏好管理器，使用自动识别
                self._log_progress("🤖 智能模式：使用自动识别")
                return self.download_from_url(url, output_dir)
            
            # 获取智能推荐
            smart_mode = self.preference_manager.get_smart_mode(url)
            recommendation = self.preference_manager.get_recommendation_text(url)
            self._log_progress(f"🤖 智能推荐: {recommendation}")
            
            # 定义尝试顺序
            if smart_mode == 'catalog':
                attempt_order = ['catalog', 'chain']
                mode_names = ['目录下载', '章节下载']
            else:  # smart_mode == 'chain' 或其他
                attempt_order = ['chain', 'catalog']
                mode_names = ['章节下载', '目录下载']
            
            # 第一次尝试：推荐模式
            first_mode = attempt_order[0]
            first_name = mode_names[0]
            self._log_progress(f"🚀 第一次尝试：{first_name}模式")
            
            first_result = self._try_download_mode(first_mode, url, output_dir)
            
            # 检查第一次尝试是否成功
            if first_result['success'] and first_result.get('downloaded_chapters', 0) > 0:
                self._log_progress(f"✅ {first_name}模式成功！")
                # 记录成功
                if self.preference_manager:
                    self.preference_manager.record_download_result(
                        url, first_mode, True, first_result.get('downloaded_chapters', 0)
                    )
                return first_result
            
            # 第一次尝试失败或章节数为0，尝试第二种模式
            second_mode = attempt_order[1]
            second_name = mode_names[1]
            self._log_progress(f"⚠️ {first_name}模式效果不佳，自动切换到{second_name}模式")
            
            second_result = self._try_download_mode(second_mode, url, output_dir)
            
            # 比较两种模式的结果，选择更好的
            if second_result['success'] and second_result.get('downloaded_chapters', 0) > 0:
                # 如果第二种模式更成功
                if (second_result.get('downloaded_chapters', 0) > 
                    first_result.get('downloaded_chapters', 0)):
                    self._log_progress(f"✅ {second_name}模式效果更好，采用此结果")
                    # 记录成功
                    if self.preference_manager:
                        self.preference_manager.record_download_result(
                            url, second_mode, True, second_result.get('downloaded_chapters', 0)
                        )
                    return second_result
            
            # 如果两种模式都不理想，返回效果更好的那个
            if first_result.get('downloaded_chapters', 0) >= second_result.get('downloaded_chapters', 0):
                self._log_progress(f"📊 两种模式都尝试完毕，{first_name}模式效果相对较好")
                return first_result
            else:
                self._log_progress(f"📊 两种模式都尝试完毕，{second_name}模式效果相对较好")
                return second_result
                
        except Exception as e:
            error_msg = f"智能模式下载出错: {str(e)}"
            self._log_error(error_msg)
            return {'success': False, 'message': error_msg}
    
    def _try_download_mode(self, mode: str, url: str, output_dir: str) -> Dict:
        """尝试指定的下载模式"""
        try:
            if mode == 'catalog':
                return self.download_from_catalog_url(url, output_dir)
            elif mode == 'chain':
                return self.download_from_first_chapter_url(url, output_dir)
            else:
                return self.download_from_url(url, output_dir)
        except Exception as e:
            return {
                'success': False,
                'message': str(e),
                'downloaded_chapters': 0,
                'failed_chapters': 0
            }

    def download_from_url(self, url: str, output_dir: str = "novels") -> Dict:
        """
        从URL开始下载，自动识别类型
        
        Args:
            url: 目录页面或章节页面URL
            output_dir: 输出目录
            
        Returns:
            下载结果信息
        """
        try:
            self._log_progress("开始分析URL...")
            # 如果手动指定了规则，提前注入到分析器
            if self.manual_rule and hasattr(self.analyzer, 'current_rule'):
                self.analyzer.current_rule = self.manual_rule
            
            # 分析URL类型
            analysis_result = self.analyzer.analyze_url(url)
            
            if analysis_result['type'] == 'error':
                return {
                    'success': False,
                    'message': f"URL分析失败: {analysis_result['message']}"
                }
            
            elif analysis_result['type'] == 'catalog':
                return self._download_from_catalog(analysis_result, output_dir)
            
            elif analysis_result['type'] == 'chapter':
                return self._download_from_first_chapter(analysis_result, output_dir)
            
            else:
                return {
                    'success': False,
                    'message': f"无法识别的页面类型: {analysis_result['type']}"
                }
                
        except Exception as e:
            error_msg = f"下载过程出错: {str(e)}"
            self._log_error(error_msg)
            return {'success': False, 'message': error_msg}
    
    def download_from_catalog_url(self, url: str, output_dir: str = "novels") -> Dict:
        """
        强制作为目录页面处理并下载
        
        Args:
            url: 目录页面URL
            output_dir: 输出目录
            
        Returns:
            下载结果信息
        """
        try:
            self._log_progress("强制使用目录页面模式...")
            # 如果手动指定了规则，提前注入到分析器
            if self.manual_rule and hasattr(self.analyzer, 'current_rule'):
                self.analyzer.current_rule = self.manual_rule
            
            # 强制分析为目录页面
            analysis_result = self.analyzer.analyze_url(url)
            if analysis_result['type'] == 'error':
                return {
                    'success': False,
                    'message': f"URL分析失败: {analysis_result['message']}"
                }
            
            # 强制使用目录下载方式
            analysis_result['type'] = 'catalog'
            return self._download_from_catalog(analysis_result, output_dir)
                
        except Exception as e:
            error_msg = f"目录页面下载出错: {str(e)}"
            self._log_error(error_msg)
            return {'success': False, 'message': error_msg}
    
    def download_from_first_chapter_url(self, url: str, output_dir: str = "novels") -> Dict:
        """
        强制作为首章页面处理并链式下载
        
        Args:
            url: 第一章页面URL
            output_dir: 输出目录
            
        Returns:
            下载结果信息
        """
        try:
            self._log_progress("强制使用首章链式模式...")
            # 如果手动指定了规则，提前注入到分析器
            if self.manual_rule and hasattr(self.analyzer, 'current_rule'):
                self.analyzer.current_rule = self.manual_rule
            
            # 强制分析为章节页面
            analysis_result = self.analyzer.analyze_url(url)
            if analysis_result['type'] == 'error':
                return {
                    'success': False,
                    'message': f"URL分析失败: {analysis_result['message']}"
                }
            
            # 强制使用链式下载方式
            analysis_result['type'] = 'chapter'
            return self._download_from_first_chapter(analysis_result, output_dir)
                
        except Exception as e:
            error_msg = f"首章链式下载出错: {str(e)}"
            self._log_error(error_msg)
            return {'success': False, 'message': error_msg}
    
    def _download_from_catalog(self, analysis_result: Dict, output_dir: str) -> Dict:
        """从目录页面下载"""
        self._log_progress("识别为目录页面，开始多线程下载...")
        
        title = analysis_result['title']
        chapters = analysis_result['chapters']
        
        if not chapters:
            return {'success': False, 'message': '未找到任何章节'}
        
        # 创建输出目录
        novel_dir = os.path.join(output_dir, self._safe_filename(title))
        os.makedirs(novel_dir, exist_ok=True)
        
        # 多线程下载章节
        downloaded_chapters = []
        failed_chapters = []
        
        self._log_progress(f"开始下载 {len(chapters)} 个章节...")
        
        with ThreadPoolExecutor(max_workers=self.max_workers) as executor:
            # 提交所有下载任务
            future_to_chapter = {
                executor.submit(self._download_single_chapter, chapter, novel_dir): chapter
                for chapter in chapters
            }
            
            # 处理完成的任务
            for future in as_completed(future_to_chapter):
                if self.stopped:
                    break
                    
                chapter = future_to_chapter[future]
                try:
                    result = future.result()
                    if result['success']:
                        downloaded_chapters.append(result)
                        self._log_progress(f"✅ {chapter['title']} - 下载完成")
                    else:
                        failed_chapters.append({
                            'chapter': chapter,
                            'error': result['message']
                        })
                        self._log_error(f"❌ {chapter['title']} - {result['message']}")
                        
                except Exception as e:
                    failed_chapters.append({
                        'chapter': chapter,
                        'error': str(e)
                    })
                    self._log_error(f"❌ {chapter['title']} - {str(e)}")
                
                # 添加延迟
                time.sleep(self.delay)
        
        # 生成完整版文件
        complete_file = self._generate_complete_file(downloaded_chapters, novel_dir, title)
        
        result = {
            'success': True,
            'title': title,
            'total_chapters': len(chapters),
            'downloaded_chapters': len(downloaded_chapters),
            'failed_chapters': len(failed_chapters),
            'novel_dir': novel_dir,
            'complete_file': complete_file,
            'rule': analysis_result['rule'],
            'failed_list': failed_chapters,
            'download_method': 'catalog'
        }
        
        # 记录下载结果到偏好管理器
        if self.preference_manager:
            try:
                success = len(downloaded_chapters) > len(failed_chapters)  # 成功章节多于失败章节
                self.preference_manager.record_download_result(
                    analysis_result['url'], 
                    'catalog', 
                    success, 
                    len(downloaded_chapters)
                )
            except Exception:
                pass  # 偏好记录失败不影响主要功能
        
        return result
    
    def _download_from_first_chapter(self, analysis_result: Dict, output_dir: str) -> Dict:
        """从第一章开始链式下载"""
        self._log_progress("识别为章节页面，开始链式下载...")
        
        # 从URL推测小说标题
        title = self._extract_novel_title_from_chapter(analysis_result)
        
        # 创建输出目录
        novel_dir = os.path.join(output_dir, self._safe_filename(title))
        os.makedirs(novel_dir, exist_ok=True)
        
        downloaded_chapters = []
        current_url = analysis_result['url']
        chapter_index = 1
        
        self._log_progress("开始链式下载章节...")
        
        while current_url and not self.stopped:
            try:
                self._log_progress(f"正在下载第 {chapter_index} 章...")
                
                # 分析当前章节页面
                chapter_result = self.analyzer.analyze_url(current_url)
                
                if chapter_result['type'] != 'chapter':
                    self._log_error(f"第 {chapter_index} 章分析失败")
                    break
                
                # 保存章节内容
                chapter_data = {
                    'index': chapter_index,
                    'title': chapter_result['title'],
                    'content': chapter_result['content'],
                    'url': current_url
                }
                
                # 保存单个章节文件
                chapter_file = os.path.join(novel_dir, f"{chapter_index:04d}_{self._safe_filename(chapter_result['title'])}.txt")
                with open(chapter_file, 'w', encoding='utf-8') as f:
                    f.write(f"{chapter_result['title']}\n")
                    f.write("-" * len(chapter_result['title']) + "\n\n")
                    
                    # 格式化章节内容
                    content = chapter_result['content'].strip()
                    if content:
                        paragraphs = content.split('\n\n')
                        formatted_paragraphs = []
                        
                        for para in paragraphs:
                            para = para.strip()
                            if para:
                                if not para.startswith('　　'):
                                    para = '　　' + para
                                formatted_paragraphs.append(para)
                        
                        f.write('\n\n'.join(formatted_paragraphs))
                
                downloaded_chapters.append(chapter_data)
                self._log_progress(f"✅ 第 {chapter_index} 章下载完成: {chapter_result['title']}")
                
                # 获取下一章URL
                current_url = chapter_result.get('next_url')
                if not current_url:
                    self._log_progress("已到达最后一章")
                    break
                
                chapter_index += 1
                
                # 添加延迟
                time.sleep(self.delay)
                
            except Exception as e:
                self._log_error(f"第 {chapter_index} 章下载失败: {str(e)}")
                break
        
        # 生成完整版文件
        complete_file = self._generate_complete_file(downloaded_chapters, novel_dir, title)
        
        result = {
            'success': True,
            'title': title,
            'total_chapters': len(downloaded_chapters),
            'downloaded_chapters': len(downloaded_chapters),
            'failed_chapters': 0,
            'novel_dir': novel_dir,
            'complete_file': complete_file,
            'rule': analysis_result['rule'],
            'download_method': 'chain'
        }
        
        # 记录下载结果到偏好管理器
        if self.preference_manager:
            try:
                self.preference_manager.record_download_result(
                    analysis_result['url'], 
                    'chain', 
                    True, 
                    len(downloaded_chapters)
                )
            except Exception:
                pass  # 偏好记录失败不影响主要功能
        
        return result
    
    def _download_single_chapter(self, chapter: Dict, novel_dir: str) -> Dict:
        """下载单个章节"""
        try:
            # 分析章节页面
            chapter_result = self.analyzer.analyze_url(chapter['url'])
            
            if chapter_result['type'] != 'chapter':
                return {
                    'success': False,
                    'message': '页面类型错误'
                }
            
            # 保存章节文件
            chapter_file = os.path.join(
                novel_dir, 
                f"{chapter['index']:04d}_{self._safe_filename(chapter['title'])}.txt"
            )
            
            with open(chapter_file, 'w', encoding='utf-8') as f:
                f.write(f"{chapter_result['title']}\n")
                f.write("-" * len(chapter_result['title']) + "\n\n")
                
                # 格式化章节内容
                content = chapter_result['content'].strip()
                if content:
                    paragraphs = content.split('\n\n')
                    formatted_paragraphs = []
                    
                    for para in paragraphs:
                        para = para.strip()
                        if para:
                            if not para.startswith('　　'):
                                para = '　　' + para
                            formatted_paragraphs.append(para)
                    
                    f.write('\n\n'.join(formatted_paragraphs))
            
            return {
                'success': True,
                'index': chapter['index'],
                'title': chapter_result['title'],
                'content': chapter_result['content'],
                'file': chapter_file
            }
            
        except Exception as e:
            return {
                'success': False,
                'message': str(e)
            }
    
    def _generate_complete_file(self, chapters: List[Dict], novel_dir: str, title: str) -> str:
        """生成完整版文件"""
        # 按索引排序
        chapters.sort(key=lambda x: x['index'])
        
        complete_file = os.path.join(novel_dir, f"{self._safe_filename(title)}_完整版.txt")
        
        with open(complete_file, 'w', encoding='utf-8') as f:
            # 写入书名和分隔线
            f.write(f"{title}\n")
            f.write("=" * 50 + "\n\n")
            
            for chapter in chapters:
                # 写入章节标题
                f.write(f"{chapter['title']}\n")
                f.write("-" * len(chapter['title']) + "\n\n")
                
                # 处理章节内容，确保段落格式正确
                content = chapter['content'].strip()
                if content:
                    # 将内容按段落分割并重新格式化
                    paragraphs = content.split('\n\n')
                    formatted_paragraphs = []
                    
                    for para in paragraphs:
                        para = para.strip()
                        if para:
                            # 确保段落有适当的缩进
                            if not para.startswith('　　'):
                                para = '　　' + para
                            formatted_paragraphs.append(para)
                    
                    # 写入格式化后的内容
                    f.write('\n\n'.join(formatted_paragraphs))
                    f.write('\n\n')
                
                # 章节分隔线
                f.write("-" * 30 + "\n\n")
        
        self._log_progress(f"✅ 完整版文件已生成: {complete_file}")
        return complete_file
    
    def _extract_novel_title_from_chapter(self, analysis_result: Dict) -> str:
        """从章节信息推测小说标题"""
        import re
        
        # 首先尝试从URL分析页面标题
        try:
            # 重新分析页面以获取完整标题
            page_result = self.analyzer.analyze_url(analysis_result['url'])
            if 'rule' in page_result:
                # 获取页面的完整HTML来提取标题
                soup = self.analyzer._get_page_soup(analysis_result['url'])
                if soup:
                    title_elem = soup.find('title')
                    if title_elem:
                        full_title = title_elem.get_text().strip()
                        
                        # 解析页面标题，支持多种格式
                        title_patterns = [
                            r'^([^_]+)_第.+章.*',           # "万相之王_第一章..." -> "万相之王"
                            r'^(.+?)_第.+章.*',             # 通用第X章模式
                            r'^(.+?)_.*?\s*-\s*笔趣阁',     # "小说名_章节名 - 笔趣阁" -> "小说名"
                            r'^(.+?)\s*-\s*第.+章.*',       # "小说名 - 第X章..."
                            r'^(.+?)\s+第.+章.*',           # "小说名 第X章..."
                            r'^(.+?)\s*-\s*笔趣阁',         # "小说名 - 笔趣阁" -> "小说名"
                        ]
                        
                        for pattern in title_patterns:
                            match = re.match(pattern, full_title)
                            if match:
                                novel_title = match.group(1).strip()
                                # 清理标题
                                novel_title = self._clean_extracted_title(novel_title)
                                if novel_title and novel_title != "未知小说":
                                    return novel_title
        except Exception as e:
            print(f"从页面标题提取小说名失败: {e}")
        
        # 备用方案：从章节标题中提取
        chapter_title = analysis_result['title']
        
        # 尝试从章节标题中提取小说名
        patterns = [
            r'^(.+?)\s+第\d+章',
            r'^(.+?)\s+第\d+话',
            r'^(.+?)\s+第\d+节',
            r'^(.+?)\s+chapter\s*\d+',
        ]
        
        for pattern in patterns:
            match = re.match(pattern, chapter_title, re.IGNORECASE)
            if match:
                novel_title = match.group(1).strip()
                novel_title = self._clean_extracted_title(novel_title)
                if novel_title:
                    return novel_title
        
        # 如果无法提取，使用默认名称
        return "未知小说"
    
    def _clean_extracted_title(self, title: str) -> str:
        """清理提取的小说标题"""
        if not title:
            return ""
        
        # 移除常见的网站后缀和前缀
        cleanup_patterns = [
            r'\s*-\s*笔趣阁.*$',
            r'\s*-\s*小说.*$',
            r'\s*-\s*全文阅读.*$',
            r'^笔趣阁\s*-?\s*',
            r'\s*最新章节.*$',
            r'\s*免费阅读.*$',
        ]
        
        import re
        for pattern in cleanup_patterns:
            title = re.sub(pattern, '', title, flags=re.IGNORECASE)
        
        # 移除多余空白
        title = re.sub(r'\s+', ' ', title).strip()
        
        # 如果标题太短或包含无意义内容，返回空
        if len(title) < 2 or any(skip in title.lower() for skip in ['chapter', '章节', '目录']):
            return ""
        
        return title
    
    def _safe_filename(self, filename: str) -> str:
        """生成安全的文件名"""
        # 移除或替换不安全的字符
        unsafe_chars = ['<', '>', ':', '"', '/', '\\', '|', '?', '*']
        for char in unsafe_chars:
            filename = filename.replace(char, '_')
        
        # 限制长度
        if len(filename) > 100:
            filename = filename[:100]
        
        return filename.strip()
    
    def _log_progress(self, message: str):
        """记录进度信息"""
        print(f"[INFO] {message}")
        if self.progress_callback:
            self.progress_callback(message)
    
    def _log_error(self, message: str):
        """记录错误信息"""
        print(f"[ERROR] {message}")
        if self.error_callback:
            self.error_callback(message)
    
    def stop(self):
        """停止下载"""
        self.stopped = True
        self._log_progress("正在停止下载...")
    
    def close(self):
        """关闭资源"""
        self.analyzer.close()


class DownloadProgress:
    """下载进度跟踪器"""
    
    def __init__(self):
        self.total_chapters = 0
        self.downloaded_chapters = 0
        self.failed_chapters = 0
        self.current_chapter = ""
        self.start_time = None
        self.lock = threading.Lock()
    
    def start(self, total_chapters: int):
        """开始下载"""
        with self.lock:
            self.total_chapters = total_chapters
            self.downloaded_chapters = 0
            self.failed_chapters = 0
            self.start_time = time.time()
    
    def update(self, chapter_title: str, success: bool = True):
        """更新进度"""
        with self.lock:
            self.current_chapter = chapter_title
            if success:
                self.downloaded_chapters += 1
            else:
                self.failed_chapters += 1
    
    def get_progress(self) -> Dict:
        """获取进度信息"""
        with self.lock:
            completed = self.downloaded_chapters + self.failed_chapters
            progress = (completed / self.total_chapters * 100) if self.total_chapters > 0 else 0
            
            elapsed_time = time.time() - self.start_time if self.start_time else 0
            
            return {
                'total': self.total_chapters,
                'downloaded': self.downloaded_chapters,
                'failed': self.failed_chapters,
                'completed': completed,
                'progress': progress,
                'current_chapter': self.current_chapter,
                'elapsed_time': elapsed_time
            }


def main():
    """测试章节爬取器"""
    crawler = ChapterCrawler(max_workers=2, delay=1.0)
    
    # 设置回调函数
    def progress_callback(message):
        print(f"📝 {message}")
    
    def error_callback(message):
        print(f"❌ {message}")
    
    crawler.set_callbacks(progress_callback, error_callback)
    
    # 测试URL
    test_urls = [
        "https://www.577ff.cfd/book/131682/",  # 目录页面
        # "https://www.577ff.cfd/book/131682/14652092.html"  # 章节页面
    ]
    
    for url in test_urls:
        print(f"\n{'='*60}")
        print(f"测试下载: {url}")
        print('='*60)
        
        result = crawler.download_from_url(url, "test_novels")
        
        if result['success']:
            print(f"✅ 下载成功!")
            print(f"📖 小说: {result['title']}")
            print(f"📚 总章节: {result['total_chapters']}")
            print(f"✅ 成功: {result['downloaded_chapters']}")
            print(f"❌ 失败: {result['failed_chapters']}")
            print(f"📁 保存位置: {result['novel_dir']}")
            print(f"📄 完整版: {result['complete_file']}")
        else:
            print(f"❌ 下载失败: {result['message']}")
    
    crawler.close()


if __name__ == "__main__":
    main()