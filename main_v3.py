#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
万卷书虫 3.0 - 主程序界面
简化用户操作，智能识别URL类型，一键下载转换
"""

import sys
import os
import threading
import time
from PyQt5.QtWidgets import *
from PyQt5.QtCore import *
from PyQt5.QtGui import *

# 导入核心模块
from url_analyzer import URLAnalyzer
from chapter_crawler import ChapterCrawler
from smart_rule_manager import SmartRuleManager
from epub_generator import EPUBGenerator
from pdf_generator import PDFGenerator


class DownloadWorker(QThread):
    """下载工作线程"""
    progress_updated = pyqtSignal(str)
    download_finished = pyqtSignal(dict)
    
    def __init__(self, url, output_dir, formats, rule=None, max_workers=8, delay=0.5, download_mode="auto"):
        super().__init__()
        self.url = url
        self.output_dir = output_dir
        self.formats = formats  # ['txt', 'epub', 'pdf']
        self.download_mode = download_mode  # "smart", "auto", "catalog", "chain"
        self.crawler = ChapterCrawler(max_workers=max_workers, delay=delay, rule=rule)
        self.stopped = False
    
    def run(self):
        try:
            # 设置回调函数
            self.crawler.set_callbacks(
                progress_callback=self.emit_progress,
                error_callback=self.emit_error
            )
            
            self.emit_progress(f"开始处理URL: {self.url}")
            self.emit_progress(f"下载模式: {self.download_mode}")
            
            # 根据下载模式选择不同的下载方法
            if self.download_mode == "smart":
                self.emit_progress("🚀 使用智能模式下载（基于历史记录推荐）...")
                result = self.crawler.download_from_smart_mode(self.url, self.output_dir)
            elif self.download_mode == "catalog":
                self.emit_progress("📋 使用目录下载模式（多线程）...")
                self.emit_progress("💡 提示：确保输入的是标准目录页面URL")
                result = self.crawler.download_from_catalog_url(self.url, self.output_dir)
            elif self.download_mode == "chain":
                self.emit_progress("🔗 使用章节下载模式（兼容性最佳）...")
                result = self.crawler.download_from_first_chapter_url(self.url, self.output_dir)
            else:
                self.emit_progress("🔄 自动识别页面类型...")
                result = self.crawler.download_from_url(self.url, self.output_dir)
            
            if not result['success']:
                self.download_finished.emit(result)
                return
            
            # 转换格式
            if 'epub' in self.formats or 'pdf' in self.formats:
                self.emit_progress("开始格式转换...")
                result = self._convert_formats(result)
            
            self.download_finished.emit(result)
            
        except Exception as e:
            self.download_finished.emit({
                'success': False,
                'message': f"下载异常: {str(e)}"
            })
    
    def _convert_formats(self, download_result):
        """转换格式"""
        try:
            complete_file = download_result['complete_file']
            
            # 生成EPUB
            if 'epub' in self.formats:
                self.emit_progress("正在生成EPUB文件...")
                epub_file = complete_file.replace('.txt', '.epub')
                
                epub_generator = EPUBGenerator()
                
                # 读取TXT文件内容
                with open(complete_file, 'r', encoding='utf-8') as f:
                    content = f.read()
                
                # 解析章节
                chapters = self._parse_chapters_from_txt(content)
                
                if epub_generator.create_epub(
                    download_result['title'], chapters, epub_file
                ):
                    download_result['epub_file'] = epub_file
                    self.emit_progress(f"✅ EPUB文件生成成功: {epub_file}")
                else:
                    self.emit_error("EPUB文件生成失败")
            
            # 生成PDF
            if 'pdf' in self.formats:
                self.emit_progress("正在生成PDF文件...")
                pdf_file = complete_file.replace('.txt', '.pdf')
                
                pdf_generator = PDFGenerator()
                
                if pdf_generator.create_pdf_from_txt(complete_file, pdf_file):
                    download_result['pdf_file'] = pdf_file
                    self.emit_progress(f"✅ PDF文件生成成功: {pdf_file}")
                else:
                    self.emit_error("PDF文件生成失败")
            
            return download_result
            
        except Exception as e:
            self.emit_error(f"格式转换失败: {str(e)}")
            return download_result
    
    def _parse_chapters_from_txt(self, content):
        """从TXT内容解析章节"""
        chapters = []
        
        # 按分隔线分割章节
        parts = content.split('-' * 30)
        
        for i, part in enumerate(parts):
            part = part.strip()
            if not part:
                continue
            
            # 处理第一部分：可能包含书名和第一章
            if i == 0:
                # 如果第一部分包含书名分隔线，需要分离书名和第一章
                if '=' * 10 in part:  # 检测书名分隔线
                    # 找到最后一个=分隔线的位置
                    lines = part.split('\n')
                    title_end_idx = -1
                    for idx, line in enumerate(lines):
                        if '=' in line and len(line.strip()) > 10:
                            title_end_idx = idx
                    
                    if title_end_idx >= 0 and title_end_idx < len(lines) - 1:
                        # 提取第一章内容（分隔线之后的部分）
                        chapter_lines = lines[title_end_idx + 1:]
                        part = '\n'.join(chapter_lines).strip()
                    
                # 如果第一部分仍然为空或只包含书名，跳过
                if not part or len(part.split('\n')) < 2:
                    continue
            
            # 分离标题和内容
            lines = part.split('\n')
            if len(lines) < 2:
                continue
            
            # 查找章节标题（第一个非空行）
            title = None
            content_start_idx = 0
            for idx, line in enumerate(lines):
                line = line.strip()
                if line and not line.startswith('-'):  # 跳过分隔线
                    title = line
                    content_start_idx = idx + 1
                    break
            
            if not title:
                continue
            
            # 提取章节内容（跳过标题下的分隔线）
            content_lines = []
            skip_next_dash_line = True  # 标记是否需要跳过下一个分隔线
            
            for idx in range(content_start_idx, len(lines)):
                line = lines[idx].strip()
                if not line:  # 跳过空行
                    continue
                    
                # 跳过标题下的第一个分隔线
                if skip_next_dash_line and line.startswith('-') and len(line) > 5:
                    skip_next_dash_line = False
                    continue
                
                # 收集内容行
                if line:
                    content_lines.append(line)
            
            chapter_content = '\n\n'.join(content_lines)
            
            if title and chapter_content:
                chapters.append({
                    'title': title,
                    'content': chapter_content
                })
        
        return chapters
    
    def emit_progress(self, message):
        """发送进度信息"""
        self.progress_updated.emit(message)
    
    def emit_error(self, message):
        """发送错误信息"""
        self.progress_updated.emit(f"❌ {message}")
    
    def stop(self):
        """停止下载"""
        self.stopped = True
        self.crawler.stop()


class RuleTestWorker(QThread):
    """规则测试工作线程"""
    test_finished = pyqtSignal(dict)
    
    def __init__(self, url, custom_name=None):
        super().__init__()
        self.url = url
        self.custom_name = custom_name
        self.manager = SmartRuleManager()
    
    def run(self):
        try:
            result = self.manager.analyze_and_test_url(self.url, self.custom_name)
            self.test_finished.emit(result)
        except Exception as e:
            self.test_finished.emit({
                'success': False,
                'message': f"测试异常: {str(e)}"
            })
        finally:
            self.manager.close()


class MainWindow(QMainWindow):
    """主窗口"""
    
    def __init__(self):
        super().__init__()
        self.download_worker = None
        self.rule_test_worker = None
        
        # 初始化管理器
        try:
            from site_preference_manager import SitePreferenceManager
            self.preference_manager = SitePreferenceManager()
        except Exception:
            self.preference_manager = None
            
        # 保持兼容性，但优先使用新的偏好管理器
        from smart_rule_manager import SmartRuleManager
        self.rule_manager = SmartRuleManager()
        
        self.init_ui()
    
    def init_ui(self):
        """初始化界面"""
        self.setWindowTitle("万卷书虫 (BookWorm Universal) v3.01")
        self.setWindowIcon(QIcon())
        self.resize(1100, 800)
        self.center()
        
        # 设置全局统一样式
        self.set_styles()
        
        # 创建中央部件
        central_widget = QWidget()
        self.setCentralWidget(central_widget)
        
        # 主布局
        main_layout = QVBoxLayout(central_widget)
        
        # 创建选项卡
        self.tab_widget = QTabWidget()
        self.tab_widget.setTabsClosable(False)
        self.tab_widget.setMovable(False)
        self.tab_widget.setElideMode(Qt.ElideNone)  # 禁用省略号，确保完整显示
        main_layout.addWidget(self.tab_widget)
        
        # 创建各个选项卡
        self.create_download_tab()
        self.create_rule_management_tab()
        self.create_settings_tab()
        
        # 状态栏
        self.status_bar = self.statusBar()
        self.status_bar.showMessage("就绪")
        
        # 设置样式
        self.set_styles()
    

    
    def create_download_tab(self):
        """创建下载选项卡"""
        download_widget = QWidget()
        layout = QVBoxLayout(download_widget)
        
        # 说明文字
        info_label = QLabel("""
        <div style='text-align: center;'>
        <p style='font-size: 14px; color: #34495e; margin: 8px;'><b>📚 只需输入URL，一键下载整本小说！</b></p>
        </div>
        """)
        info_label.setWordWrap(True)
        info_label.setStyleSheet("""
            QLabel { 
                padding: 12px; 
                background: qlineargradient(x1:0, y1:0, x2:0, y2:1, stop:0 #f8f9fa, stop:1 #e9ecef); 
                border-radius: 6px; 
                border: 1px solid #dee2e6;
            }
        """)
        layout.addWidget(info_label)
        
        # 主要设置区域
        main_group = QGroupBox("🎯 基本设置")
        main_layout = QVBoxLayout(main_group)
        main_form = QFormLayout()
        
        # URL输入（放在最前面）
        url_container = QWidget()
        url_layout = QVBoxLayout(url_container)
        url_layout.setContentsMargins(0, 0, 0, 0)
        
        self.url_input = QLineEdit()
        self.url_input.setPlaceholderText("🔗 请输入小说网址（目录页或第一章页面）...")
        self.url_input.setMinimumHeight(40)

        url_layout.addWidget(self.url_input)
        main_form.addRow("📝 小说网址:", url_container)
        
        # 下载模式选择（美化版）
        mode_container = QWidget()
        mode_layout = QVBoxLayout(mode_container)
        mode_layout.setContentsMargins(0, 0, 0, 0)
        
        # 模式说明
        mode_hint = QLabel("💡 <b>推荐使用智能模式</b>，系统会根据网站历史记录自动选择最佳下载方式")
        mode_hint.setStyleSheet("color: #28a745; font-size: 12px; margin-bottom: 8px;")
        mode_layout.addWidget(mode_hint)
        
        # 模式选择按钮
        mode_buttons = QHBoxLayout()
        self.mode_smart = QRadioButton("🚀 智能模式（推荐）")
        self.mode_chain = QRadioButton("🔗 章节下载")
        self.mode_catalog = QRadioButton("📋 目录下载")
        self.mode_smart.setChecked(True)  # 默认选择智能模式
        
        # 添加详细提示
        self.mode_smart.setToolTip("🤖 基于历史成功记录智能选择最佳下载方式\n✅ 新网站会根据URL特征推荐模式\n✅ 学习能力，越用越聪明")
        self.mode_chain.setToolTip("🔗 从第一章开始，逐章下载到结尾\n✅ 兼容性最佳，成功率最高\n✅ 适用于任何章节页面URL")
        self.mode_catalog.setToolTip("📋 多线程下载目录页面的所有章节\n🚀 速度快，效率高\n⚠️ 需要标准的目录页面URL")
        
        mode_buttons.addWidget(self.mode_smart)
        mode_buttons.addWidget(self.mode_chain)
        mode_buttons.addWidget(self.mode_catalog)
        mode_buttons.addStretch()
        
        mode_layout.addLayout(mode_buttons)
        main_form.addRow("🎮 下载模式:", mode_container)
        
        # 网站智能推荐显示
        self.recommendation_label = QLabel("🔍 输入URL后显示智能推荐")
        self.recommendation_label.setStyleSheet("color: #666; font-size: 12px; padding: 8px; background: #f8f9fa; border-radius: 4px;")
        self.recommendation_label.setWordWrap(True)
        main_form.addRow("🧠 智能推荐:", self.recommendation_label)
        
        # 当URL输入改变时更新推荐
        self.url_input.textChanged.connect(self.update_recommendation)
        
        main_layout.addLayout(main_form)
        layout.addWidget(main_group)
        
        # 高级设置区域
        advanced_group = QGroupBox("⚙️ 高级设置")
        advanced_layout = QFormLayout(advanced_group)
        
        # 输出目录
        output_container = QWidget()
        output_layout = QHBoxLayout(output_container)
        output_layout.setContentsMargins(0, 0, 0, 0)
        
        self.output_dir_input = QLineEdit()
        self.output_dir_input.setText("novels")
        self.output_dir_input.setPlaceholderText("📁 下载保存目录")
        self.output_dir_input.setMinimumHeight(35)

        
        browse_btn = QPushButton("📂 浏览")
        browse_btn.clicked.connect(self.browse_output_dir)
        browse_btn.setMinimumHeight(35)

        
        output_layout.addWidget(self.output_dir_input, 3)
        output_layout.addWidget(browse_btn, 1)
        advanced_layout.addRow("📁 保存目录:", output_container)
        
        # 格式选择
        format_container = QWidget()
        format_layout = QHBoxLayout(format_container)
        format_layout.setContentsMargins(0, 0, 0, 0)
        
        self.txt_checkbox = QCheckBox("📄 TXT格式")
        self.txt_checkbox.setChecked(True)
        self.txt_checkbox.setEnabled(False)  # TXT格式必选
        
        self.epub_checkbox = QCheckBox("📚 EPUB格式")
        self.epub_checkbox.setChecked(True)
        
        self.pdf_checkbox = QCheckBox("📑 PDF格式")
        self.pdf_checkbox.setChecked(False)
        

        
        format_layout.addWidget(self.txt_checkbox)
        format_layout.addWidget(self.epub_checkbox)
        format_layout.addWidget(self.pdf_checkbox)
        format_layout.addStretch()
        
        advanced_layout.addRow("📦 输出格式:", format_container)
        layout.addWidget(advanced_group)
        
        # 按钮区域
        button_container = QWidget()
        button_layout = QHBoxLayout(button_container)
        button_layout.setContentsMargins(0, 20, 0, 0)
        
        self.download_btn = QPushButton("🚀 开始下载")
        self.download_btn.clicked.connect(self.start_download)
        self.download_btn.setMinimumHeight(45)
        self.download_btn.setMinimumWidth(120)

        
        self.stop_btn = QPushButton("⏹️ 停止下载")
        self.stop_btn.clicked.connect(self.stop_download)
        self.stop_btn.setEnabled(False)
        self.stop_btn.setMinimumHeight(45)
        self.stop_btn.setMinimumWidth(120)

        
        button_layout.addStretch()
        button_layout.addWidget(self.download_btn)
        button_layout.addWidget(self.stop_btn)
        button_layout.addStretch()
        
        layout.addWidget(button_container)
        
        # 进度显示
        progress_group = QGroupBox("📊 下载进度")
        progress_layout = QVBoxLayout(progress_group)
        
        self.progress_text = QTextEdit()
        self.progress_text.setMaximumHeight(200)
        self.progress_text.setReadOnly(True)
        progress_layout.addWidget(self.progress_text)
        
        layout.addWidget(progress_group)
        
        self.tab_widget.addTab(download_widget, "📚 下载")
    
    def create_rule_management_tab(self):
        """创建网站偏好管理选项卡"""
        rule_widget = QWidget()
        layout = QVBoxLayout(rule_widget)
        
        # 说明文字
        info_label = QLabel("""
        <h3>📊 网站偏好管理</h3>
        <p>万卷书虫3.01会自动学习每个网站的最佳下载方式，提供智能推荐！</p>
        <p>• 记录每个网站的下载成功率和偏好模式</p>
        <p>• 智能推荐最适合的下载方式</p>
        <p>• 支持查看历史记录和清理数据</p>
        """)
        info_label.setWordWrap(True)
        info_label.setStyleSheet("QLabel { padding: 15px; background: #f8f9fa; border-radius: 5px; }")
        layout.addWidget(info_label)
        
        # 网站偏好统计区域
        stats_group = QGroupBox("📈 使用统计")
        stats_layout = QVBoxLayout(stats_group)
        
        # 统计信息显示
        self.stats_label = QLabel("加载统计信息中...")
        self.stats_label.setStyleSheet("padding: 10px; background: #f8f9fa; border-radius: 4px;")
        stats_layout.addWidget(self.stats_label)
        
        # 刷新按钮
        refresh_layout = QHBoxLayout()
        self.refresh_stats_btn = QPushButton("🔄 刷新统计")
        self.refresh_stats_btn.clicked.connect(self.refresh_site_stats)
        refresh_layout.addWidget(self.refresh_stats_btn)
        refresh_layout.addStretch()
        stats_layout.addLayout(refresh_layout)
        
        layout.addWidget(stats_group)
        
        # 网站偏好列表区域
        list_group = QGroupBox("🌐 网站偏好记录")
        list_layout = QVBoxLayout(list_group)
        
        # 网站偏好列表
        self.site_list = QTableWidget()
        self.site_list.setColumnCount(6)
        self.site_list.setHorizontalHeaderLabels([
            "网站域名", "推荐模式", "成功率", "总尝试", "总章节", "操作"
        ])
        self.site_list.horizontalHeader().setStretchLastSection(True)
        self.site_list.setSelectionBehavior(QAbstractItemView.SelectRows)
        list_layout.addWidget(self.site_list)
        
        # 按钮区域
        list_button_layout = QHBoxLayout()
        
        refresh_btn = QPushButton("🔄 刷新列表")
        refresh_btn.clicked.connect(self.refresh_site_list)
        list_button_layout.addWidget(refresh_btn)
        
        delete_btn = QPushButton("🗑️ 删除选中")
        delete_btn.clicked.connect(self.delete_site_preference)
        list_button_layout.addWidget(delete_btn)
        
        clear_btn = QPushButton("🧹 清空全部")
        clear_btn.clicked.connect(self.clear_all_preferences)
        list_button_layout.addWidget(clear_btn)
        
        list_button_layout.addStretch()
        list_layout.addLayout(list_button_layout)
        
        layout.addWidget(list_group)
        
        self.tab_widget.addTab(rule_widget, "📊 偏好")
        
        # 初始化数据
        self.refresh_site_stats()
        self.refresh_site_list()
    
    def create_settings_tab(self):
        """创建设置选项卡"""
        settings_widget = QWidget()
        layout = QVBoxLayout(settings_widget)
        
        # 下载设置
        download_group = QGroupBox("⚙️ 下载设置")
        download_layout = QFormLayout(download_group)
        
        # 线程数设置
        self.thread_spin = QSpinBox()
        self.thread_spin.setRange(1, 20)
        self.thread_spin.setValue(8)  # 默认8个线程
        self.thread_spin.setToolTip("增加线程数可提高下载速度，但可能被网站限制")
        download_layout.addRow("并发线程数:", self.thread_spin)
        
        # 延迟设置
        self.delay_spin = QDoubleSpinBox()
        self.delay_spin.setRange(0.1, 5.0)
        self.delay_spin.setValue(0.5)  # 默认0.5秒延迟
        self.delay_spin.setSuffix(" 秒")
        self.delay_spin.setToolTip("减少延迟可提高速度，但过快可能被反爬虫")
        download_layout.addRow("请求延迟:", self.delay_spin)
        
        layout.addWidget(download_group)
        
        # 格式设置
        format_group = QGroupBox("📄 格式设置")
        format_layout = QFormLayout(format_group)
        
        # PDF字体设置
        self.pdf_font_combo = QComboBox()
        self.pdf_font_combo.addItems(["SimSun", "Microsoft YaHei", "Helvetica"])
        format_layout.addRow("PDF字体:", self.pdf_font_combo)
        
        layout.addWidget(format_group)
        
        # 统计信息
        stats_group = QGroupBox("📊 统计信息")
        stats_layout = QVBoxLayout(stats_group)
        
        self.stats_label = QLabel()
        self.update_statistics()
        stats_layout.addWidget(self.stats_label)
        
        layout.addWidget(stats_group)
        
        layout.addStretch()
        
        self.tab_widget.addTab(settings_widget, "⚙️ 设置")
    
    def center(self):
        """窗口居中"""
        qr = self.frameGeometry()
        cp = QDesktopWidget().availableGeometry().center()
        qr.moveCenter(cp)
        self.move(qr.topLeft())
    
    def set_styles(self):
        """设置全局统一样式"""
        # 使用简化的系统字体获取方式
        try:
            from PyQt5.QtGui import QFont
            system_font = QFont()  # 获取系统默认字体
            base_font_size = system_font.pointSize()
            font_family = system_font.family()
            
            # 如果系统字体大小无效，使用默认值
            if base_font_size <= 0:
                base_font_size = 9  # Windows标准9pt
            
            # 处理空字体名称
            if not font_family:
                font_family = "Microsoft YaHei"
            
            # 清理字体名称中的特殊字符
            font_family = font_family.replace('"', '').replace("'", "").strip()
            
        except Exception as e:
            print(f"获取系统字体失败，使用默认设置: {e}")
            base_font_size = 9
            font_family = "Microsoft YaHei"
        
        title_font_size = base_font_size + 1
        small_font_size = max(base_font_size - 1, 8)
        
        self.setStyleSheet(f"""
            /* 全局字体设置 - 使用系统默认 */
            * {{
                font-family: "{font_family}", "Microsoft YaHei", "Segoe UI", Arial, sans-serif;
                font-size: {base_font_size}pt;
            }}
            
            QMainWindow {{
                background-color: #f5f5f5;
                font-size: {base_font_size}pt;
            }}
            
            /* 选项卡样式 */
            QTabWidget::pane {{
                border: 1px solid #c0c0c0;
                background-color: white;
                border-radius: 5px;
            }}
            QTabBar::tab {{
                background-color: #e9ecef;
                padding: 8px 16px;
                margin-right: 2px;
                border-top-left-radius: 5px;
                border-top-right-radius: 5px;
                font-size: {base_font_size}pt;
                font-weight: 500;
                min-width: 80px;
            }}
            QTabBar::tab:selected {{
                background-color: white;
                border-bottom: 2px solid #007bff;
                color: #007bff;
            }}
            QTabBar::tab:hover {{
                background-color: #e9ecef;
            }}
            
            /* 分组框样式 */
            QGroupBox {{
                font-weight: bold;
                font-size: {title_font_size}pt;
                border: 2px solid #cccccc;
                border-radius: 8px;
                margin-top: 1ex;
                padding-top: 15px;
                color: #34495e;
            }}
            QGroupBox::title {{
                subcontrol-origin: margin;
                left: 10px;
                padding: 0 8px 0 8px;
                background-color: white;
                font-size: {title_font_size}pt;
            }}
            
            /* 标签样式 */
            QLabel {{
                font-size: {base_font_size}pt;
                color: #2c3e50;
            }}
            
            /* 按钮样式 */
            QPushButton {{
                background-color: #007bff;
                color: white;
                border: none;
                padding: 8px 16px;
                border-radius: 4px;
                font-weight: bold;
                font-size: {base_font_size}pt;
                min-height: 20px;
            }}
            QPushButton:hover {{
                background-color: #0056b3;
            }}
            QPushButton:pressed {{
                background-color: #004085;
            }}
            QPushButton:disabled {{
                background-color: #6c757d;
            }}
            
            /* 输入框样式 */
            QLineEdit, QComboBox, QSpinBox, QDoubleSpinBox {{
                padding: 8px 12px;
                border: 2px solid #ced4da;
                border-radius: 4px;
                font-size: {base_font_size}pt;
                background: white;
                min-height: 20px;
            }}
            QLineEdit:focus, QComboBox:focus, QSpinBox:focus, QDoubleSpinBox:focus {{
                border-color: #007bff;
                outline: none;
            }}
            
            /* 单选按钮和复选框 */
            QRadioButton, QCheckBox {{
                font-size: {base_font_size}pt;
                font-weight: 500;
                padding: 5px;
            }}
            QRadioButton::indicator, QCheckBox::indicator {{
                width: 16px;
                height: 16px;
            }}
            
            /* 文本框 */
            QTextEdit, QPlainTextEdit {{
                font-size: {small_font_size}pt;
                font-family: "Consolas", "Microsoft YaHei", monospace;
                border: 2px solid #ced4da;
                border-radius: 4px;
                background: white;
                padding: 8px;
            }}
            
            /* 状态栏 */
            QStatusBar {{
                font-size: {small_font_size}pt;
                color: #6c757d;
                border-top: 1px solid #dee2e6;
            }}
            
            /* 工具提示 */
            QToolTip {{
                font-size: {small_font_size}pt;
                padding: 8px;
                border: 1px solid #dee2e6;
                border-radius: 4px;
                background: #f8f9fa;
                color: #495057;
            }}
        """)
    
    def browse_output_dir(self):
        """浏览输出目录"""
        dir_path = QFileDialog.getExistingDirectory(self, "选择保存目录")
        if dir_path:
            self.output_dir_input.setText(dir_path)
    
    def start_download(self):
        """开始下载"""
        url = self.url_input.text().strip()
        if not url:
            QMessageBox.warning(self, "警告", "请输入小说URL")
            return
        
        if not url.startswith(('http://', 'https://')):
            QMessageBox.warning(self, "警告", "请输入完整的URL（包含http://或https://）")
            return
        
        output_dir = self.output_dir_input.text().strip() or "novels"
        
        # 获取选择的格式
        formats = ['txt']  # TXT格式必选
        if self.epub_checkbox.isChecked():
            formats.append('epub')
        if self.pdf_checkbox.isChecked():
            formats.append('pdf')
        
        # 清空进度显示
        self.progress_text.clear()
        
        # 3.01版本：不再使用手动规则选择，改为智能偏好管理
        rule_for_download = None
        
        # 获取用户设置的线程数和延迟
        max_workers = self.thread_spin.value()
        delay = self.delay_spin.value()
        
        # 获取用户选择的下载模式
        download_mode = "smart"  # 默认使用智能模式
        if self.mode_smart.isChecked():
            download_mode = "smart"
        elif self.mode_chain.isChecked():
            download_mode = "chain"
        elif self.mode_catalog.isChecked():
            download_mode = "catalog"
        
        # 创建下载线程
        self.download_worker = DownloadWorker(url, output_dir, formats, rule_for_download, max_workers, delay, download_mode)
        self.download_worker.progress_updated.connect(self.update_progress)
        self.download_worker.download_finished.connect(self.download_completed)
        
        # 更新按钮状态
        self.download_btn.setEnabled(False)
        self.stop_btn.setEnabled(True)
        
        # 开始下载
        self.download_worker.start()
        self.status_bar.showMessage("正在下载...")
    
    def stop_download(self):
        """停止下载"""
        if self.download_worker and self.download_worker.isRunning():
            self.download_worker.stop()
            self.download_worker.wait(3000)  # 等待3秒
            
            self.progress_text.append("下载已停止")
            self.download_btn.setEnabled(True)
            self.stop_btn.setEnabled(False)
            self.status_bar.showMessage("下载已停止")
    
    def update_progress(self, message):
        """更新进度"""
        self.progress_text.append(message)
        # 自动滚动到底部
        scrollbar = self.progress_text.verticalScrollBar()
        scrollbar.setValue(scrollbar.maximum())
    
    def update_recommendation(self):
        """更新智能推荐"""
        url = self.url_input.text().strip()
        if not url or not url.startswith(('http://', 'https://')):
            self.recommendation_label.setText("🔍 输入URL后显示智能推荐")
            return
        
        if self.preference_manager:
            try:
                recommendation = self.preference_manager.get_recommendation_text(url)
                self.recommendation_label.setText(recommendation)
            except Exception:
                self.recommendation_label.setText("🔍 分析URL中...")
        else:
            self.recommendation_label.setText("🔍 智能推荐功能暂不可用")
    
    def _populate_rule_combo(self):
        """填充规则下拉框（保持兼容性）"""
        # 这个方法保留是为了兼容性，但不再使用
        pass
    
    def download_completed(self, result):
        """下载完成"""
        self.download_btn.setEnabled(True)
        self.stop_btn.setEnabled(False)
        
        if result['success']:
            self.status_bar.showMessage("下载完成")
            
            # 显示结果信息
            message = f"✅ 下载完成！\n\n"
            message += f"📖 小说: {result['title']}\n"
            message += f"📚 总章节: {result['total_chapters']}\n"
            message += f"✅ 成功: {result['downloaded_chapters']}\n"
            message += f"❌ 失败: {result['failed_chapters']}\n"
            message += f"📁 保存位置: {result['novel_dir']}\n\n"
            
            message += "📄 生成的文件:\n"
            message += f"• TXT: {result['complete_file']}\n"
            
            if 'epub_file' in result:
                message += f"• EPUB: {result['epub_file']}\n"
            
            if 'pdf_file' in result:
                message += f"• PDF: {result['pdf_file']}\n"
            
            QMessageBox.information(self, "下载完成", message)
            
        else:
            self.status_bar.showMessage("下载失败")
            QMessageBox.critical(self, "下载失败", result['message'])
    
    def test_rule(self):
        """测试规则"""
        url = self.test_url_input.text().strip()
        if not url:
            QMessageBox.warning(self, "警告", "请输入测试URL")
            return
        
        if not url.startswith(('http://', 'https://')):
            QMessageBox.warning(self, "警告", "请输入完整的URL（包含http://或https://）")
            return
        
        custom_name = self.rule_name_input.text().strip() or None
        
        # 清空结果显示
        self.test_result_text.clear()
        self.test_result_text.append("正在测试规则...")
        
        # 禁用测试按钮
        self.test_btn.setEnabled(False)
        
        # 创建测试线程
        self.rule_test_worker = RuleTestWorker(url, custom_name)
        self.rule_test_worker.test_finished.connect(self.rule_test_completed)
        self.rule_test_worker.start()
    
    def rule_test_completed(self, result):
        """规则测试完成"""
        self.test_btn.setEnabled(True)
        self.test_result_text.clear()
        
        if result['success']:
            self.test_result_text.append("✅ 规则测试成功！")
            self.test_result_text.append(f"规则名称: {result['rule_name']}")
            self.test_result_text.append(f"页面类型: {result['analysis']['type']}")
            self.test_result_text.append(f"测试成功率: {result['test_result']['success_rate']:.1%}")
            
            # 显示检查详情
            for check_name, success, message in result['test_result']['checks']:
                status = "✅" if success else "❌"
                self.test_result_text.append(f"{status} {message}")
            
            # 询问是否保存
            reply = QMessageBox.question(
                self, "保存规则", 
                f"规则测试成功！是否保存规则 '{result['rule_name']}'？",
                QMessageBox.Yes | QMessageBox.No
            )
            
            if reply == QMessageBox.Yes:
                if self.rule_manager.save_rule(
                    result['rule_name'], 
                    result['rule'], 
                    result['test_result']
                ):
                    self.test_result_text.append("✅ 规则保存成功！")
                    self.refresh_rule_list()
                else:
                    self.test_result_text.append("❌ 规则保存失败！")
        
        else:
            self.test_result_text.append(f"❌ 规则测试失败: {result['message']}")
            if 'rule' in result:
                self.test_result_text.append("规则已生成但测试不通过，建议检查URL或网站结构")
    
    def refresh_rule_list(self):
        """刷新规则列表"""
        rules = self.rule_manager.list_rules()
        
        self.rule_list.setRowCount(len(rules))
        
        for i, rule_info in enumerate(rules):
            # 规则名称
            self.rule_list.setItem(i, 0, QTableWidgetItem(rule_info['name']))
            
            # 网站
            self.rule_list.setItem(i, 1, QTableWidgetItem(rule_info['site_name']))
            
            # 类型
            type_text = "目录页面" if rule_info['type'] == 'catalog' else "章节页面"
            self.rule_list.setItem(i, 2, QTableWidgetItem(type_text))
            
            # 成功率
            total_tests = rule_info['total_tests']
            if total_tests > 0:
                success_rate = rule_info['success_count'] / total_tests
                rate_text = f"{success_rate:.1%} ({rule_info['success_count']}/{total_tests})"
            else:
                rate_text = "未测试"
            self.rule_list.setItem(i, 3, QTableWidgetItem(rate_text))
            
            # 最后使用时间
            last_used = rule_info['last_used']
            if last_used > 0:
                import datetime
                last_used_text = datetime.datetime.fromtimestamp(last_used).strftime('%Y-%m-%d %H:%M')
            else:
                last_used_text = "从未使用"
            self.rule_list.setItem(i, 4, QTableWidgetItem(last_used_text))
            
            # 操作按钮
            button_widget = QWidget()
            button_layout = QHBoxLayout(button_widget)
            button_layout.setContentsMargins(5, 2, 5, 2)
            
            test_btn = QPushButton("测试")
            test_btn.setMaximumWidth(50)
            test_btn.clicked.connect(lambda checked, name=rule_info['name']: self.test_existing_rule(name))
            
            rename_btn = QPushButton("重命名")
            rename_btn.setMaximumWidth(60)
            rename_btn.clicked.connect(lambda checked, name=rule_info['name']: self.rename_rule(name))
            
            delete_btn = QPushButton("删除")
            delete_btn.setMaximumWidth(50)
            delete_btn.setStyleSheet("QPushButton { background-color: #dc3545; }")
            delete_btn.clicked.connect(lambda checked, name=rule_info['name']: self.delete_rule(name))
            
            button_layout.addWidget(test_btn)
            button_layout.addWidget(rename_btn)
            button_layout.addWidget(delete_btn)
            
            self.rule_list.setCellWidget(i, 5, button_widget)
        
        # 调整列宽
        self.rule_list.resizeColumnsToContents()
        
        # 更新统计信息
        self.update_statistics()
    
    def test_existing_rule(self, rule_name):
        """测试现有规则"""
        test_url, ok = QInputDialog.getText(
            self, "测试规则", 
            f"请输入测试URL来验证规则 '{rule_name}':",
            text="https://"
        )
        
        if ok and test_url.strip():
            result = self.rule_manager.test_existing_rule(rule_name, test_url.strip())
            
            if result['success']:
                QMessageBox.information(
                    self, "测试成功", 
                    f"规则 '{rule_name}' 测试成功！\n成功率: {result['success_rate']:.1%}"
                )
            else:
                QMessageBox.warning(
                    self, "测试失败", 
                    f"规则 '{rule_name}' 测试失败:\n{result['message']}"
                )
            
            self.refresh_rule_list()
    
    def rename_rule(self, rule_name):
        """重命名规则"""
        new_name, ok = QInputDialog.getText(
            self, "重命名规则", 
            f"请输入新的规则名称:",
            text=rule_name
        )
        
        if ok and new_name.strip() and new_name.strip() != rule_name:
            if self.rule_manager.rename_rule(rule_name, new_name.strip()):
                QMessageBox.information(self, "成功", f"规则重命名成功: {rule_name} -> {new_name.strip()}")
                self.refresh_rule_list()
            else:
                QMessageBox.warning(self, "失败", "规则重命名失败")
    
    def delete_rule(self, rule_name):
        """删除规则"""
        reply = QMessageBox.question(
            self, "确认删除", 
            f"确定要删除规则 '{rule_name}' 吗？\n此操作不可撤销。",
            QMessageBox.Yes | QMessageBox.No
        )
        
        if reply == QMessageBox.Yes:
            if self.rule_manager.delete_rule(rule_name):
                QMessageBox.information(self, "成功", "规则删除成功")
                self.refresh_rule_list()
            else:
                QMessageBox.warning(self, "失败", "规则删除失败")
    
    def export_rules(self):
        """导出规则"""
        file_path, _ = QFileDialog.getSaveFileName(
            self, "导出规则", "rules_backup.json", "JSON文件 (*.json)"
        )
        
        if file_path:
            if self.rule_manager.export_rules(file_path):
                QMessageBox.information(self, "成功", f"规则导出成功: {file_path}")
            else:
                QMessageBox.warning(self, "失败", "规则导出失败")
    
    def import_rules(self):
        """导入规则"""
        file_path, _ = QFileDialog.getOpenFileName(
            self, "导入规则", "", "JSON文件 (*.json)"
        )
        
        if file_path:
            reply = QMessageBox.question(
                self, "导入模式", 
                "选择导入模式:\n是 - 合并规则（保留现有规则）\n否 - 替换规则（清空现有规则）",
                QMessageBox.Yes | QMessageBox.No
            )
            
            merge = (reply == QMessageBox.Yes)
            
            if self.rule_manager.import_rules(file_path, merge):
                QMessageBox.information(self, "成功", f"规则导入成功: {file_path}")
                self.refresh_rule_list()
            else:
                QMessageBox.warning(self, "失败", "规则导入失败")
    
    def update_statistics(self):
        """更新统计信息"""
        # 检查stats_label是否已经创建
        if not hasattr(self, 'stats_label'):
            return
            
        stats = self.rule_manager.get_rule_statistics()
        
        stats_text = f"""
        📊 规则统计信息:
        
        • 总规则数: {stats['total_rules']}
        • 活跃规则: {stats['active_rules']} (30天内使用过)
        • 成功规则: {stats['successful_rules']} (成功率≥70%)
        • 整体成功率: {stats['success_rate']:.1%}
        """
        
        self.stats_label.setText(stats_text)
    
    def closeEvent(self, event):
        """关闭事件"""
        # 停止下载线程
        if self.download_worker and self.download_worker.isRunning():
            self.download_worker.stop()
            self.download_worker.wait(3000)
        
        # 停止测试线程
        if self.rule_test_worker and self.rule_test_worker.isRunning():
            self.rule_test_worker.wait(3000)
        
        # 关闭规则管理器
        self.rule_manager.close()
        
        event.accept()


    def refresh_site_stats(self):
        """刷新网站统计信息"""
        if not self.preference_manager:
            self.stats_label.setText("❌ 网站偏好管理器不可用")
            return
        
        try:
            sites = self.preference_manager.get_all_sites()
            total_sites = len(sites)
            total_attempts = sum(site.get('total_attempts', 0) for site in sites.values())
            total_chapters = sum(site.get('total_chapters', 0) for site in sites.values())
            
            # 计算平均成功率
            if total_sites > 0:
                avg_success_rate = sum(site.get('success_rate', 0) for site in sites.values()) / total_sites
            else:
                avg_success_rate = 0
            
            stats_text = f"""
📊 <b>网站偏好统计</b><br>
• 记录网站数: {total_sites} 个<br>
• 总下载尝试: {total_attempts} 次<br>
• 总下载章节: {total_chapters} 章<br>
• 平均成功率: {avg_success_rate:.1%}
"""
            self.stats_label.setText(stats_text)
        except Exception as e:
            self.stats_label.setText(f"❌ 加载统计信息失败: {str(e)}")
    
    def refresh_site_list(self):
        """刷新网站偏好列表"""
        if not self.preference_manager:
            return
        
        try:
            sites = self.preference_manager.get_all_sites()
            self.site_list.setRowCount(len(sites))
            
            for i, (domain, site_data) in enumerate(sites.items()):
                # 域名
                self.site_list.setItem(i, 0, QTableWidgetItem(domain))
                
                # 推荐模式
                preferred_mode = site_data.get('preferred_mode', 'unknown')
                mode_text = self.preference_manager._mode_name(preferred_mode)
                self.site_list.setItem(i, 1, QTableWidgetItem(mode_text))
                
                # 成功率
                success_rate = site_data.get('success_rate', 0)
                rate_item = QTableWidgetItem(f"{success_rate:.1%}")
                if success_rate > 0.8:
                    rate_item.setBackground(QColor(200, 255, 200))  # 绿色
                elif success_rate > 0.5:
                    rate_item.setBackground(QColor(255, 255, 200))  # 黄色
                else:
                    rate_item.setBackground(QColor(255, 200, 200))  # 红色
                self.site_list.setItem(i, 2, rate_item)
                
                # 总尝试
                total_attempts = site_data.get('total_attempts', 0)
                self.site_list.setItem(i, 3, QTableWidgetItem(str(total_attempts)))
                
                # 总章节
                total_chapters = site_data.get('total_chapters', 0)
                self.site_list.setItem(i, 4, QTableWidgetItem(str(total_chapters)))
                
                # 操作按钮
                button_widget = QWidget()
                button_layout = QHBoxLayout(button_widget)
                button_layout.setContentsMargins(5, 2, 5, 2)
                
                delete_btn = QPushButton("删除")
                delete_btn.setMaximumHeight(25)
                delete_btn.clicked.connect(lambda checked, d=domain: self.delete_single_site(d))
                button_layout.addWidget(delete_btn)
                
                self.site_list.setCellWidget(i, 5, button_widget)
            
            # 调整列宽
            self.site_list.resizeColumnsToContents()
            
        except Exception as e:
            QMessageBox.warning(self, "错误", f"刷新网站列表失败: {str(e)}")
    
    def delete_site_preference(self):
        """删除选中的网站偏好"""
        selected_rows = set()
        for item in self.site_list.selectedItems():
            selected_rows.add(item.row())
        
        if not selected_rows:
            QMessageBox.warning(self, "警告", "请先选择要删除的网站")
            return
        
        reply = QMessageBox.question(
            self, "确认删除", 
            f"确定要删除选中的 {len(selected_rows)} 个网站偏好记录吗？",
            QMessageBox.Yes | QMessageBox.No
        )
        
        if reply == QMessageBox.Yes:
            domains_to_delete = []
            for row in selected_rows:
                domain_item = self.site_list.item(row, 0)
                if domain_item:
                    domains_to_delete.append(domain_item.text())
            
            for domain in domains_to_delete:
                self.preference_manager.remove_site(domain)
            
            self.refresh_site_list()
            self.refresh_site_stats()
            QMessageBox.information(self, "成功", f"已删除 {len(domains_to_delete)} 个网站偏好记录")
    
    def delete_single_site(self, domain):
        """删除单个网站偏好"""
        reply = QMessageBox.question(
            self, "确认删除", 
            f"确定要删除网站 '{domain}' 的偏好记录吗？",
            QMessageBox.Yes | QMessageBox.No
        )
        
        if reply == QMessageBox.Yes:
            if self.preference_manager.remove_site(domain):
                self.refresh_site_list()
                self.refresh_site_stats()
                QMessageBox.information(self, "成功", f"已删除网站 '{domain}' 的偏好记录")
            else:
                QMessageBox.warning(self, "失败", f"删除网站 '{domain}' 的偏好记录失败")
    
    def clear_all_preferences(self):
        """清空所有偏好记录"""
        reply = QMessageBox.question(
            self, "确认清空", 
            "确定要清空所有网站偏好记录吗？\n此操作不可恢复！",
            QMessageBox.Yes | QMessageBox.No
        )
        
        if reply == QMessageBox.Yes:
            if self.preference_manager.clear_all():
                self.refresh_site_list()
                self.refresh_site_stats()
                QMessageBox.information(self, "成功", "已清空所有网站偏好记录")
            else:
                QMessageBox.warning(self, "失败", "清空偏好记录失败")


def main():
    """主函数"""
    app = QApplication(sys.argv)
    app.setApplicationName("万卷书虫 (BookWorm Universal)")
    app.setApplicationVersion("3.01")
    
    # 设置应用图标
    app.setWindowIcon(QIcon())
    
    # 创建主窗口
    window = MainWindow()
    window.show()
    
    sys.exit(app.exec_())


if __name__ == "__main__":
    main()