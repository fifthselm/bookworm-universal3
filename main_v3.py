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
    
    def __init__(self, url, output_dir, formats, rule=None, max_workers=8, delay=0.5):
        super().__init__()
        self.url = url
        self.output_dir = output_dir
        self.formats = formats  # ['txt', 'epub', 'pdf']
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
            
            # 下载小说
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
            
            # 跳过第一部分（通常是书名和分隔符）
            if i == 0 and '=' in part:
                continue
            
            # 分离标题和内容
            lines = part.split('\n')
            if len(lines) < 2:
                continue
            
            title = lines[0].strip()
            content_lines = [line.strip() for line in lines[1:] if line.strip()]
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
        self.rule_manager = SmartRuleManager()
        self.init_ui()
    
    def init_ui(self):
        """初始化界面"""
        self.setWindowTitle("万卷书虫 (BookWorm Universal) v3.0")
        self.setWindowIcon(QIcon())
        self.resize(1000, 750)
        self.center()
        
        # 创建中央部件
        central_widget = QWidget()
        self.setCentralWidget(central_widget)
        
        # 主布局
        main_layout = QVBoxLayout(central_widget)
        
        # 标题区域
        self.create_title_section(main_layout)
        
        # 创建选项卡
        self.tab_widget = QTabWidget()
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
    
    def create_title_section(self, layout):
        """创建标题区域"""
        title_widget = QWidget()
        title_layout = QVBoxLayout(title_widget)
        
        # 主标题
        title_label = QLabel("万卷书虫 3.0")
        title_label.setAlignment(Qt.AlignCenter)
        title_label.setStyleSheet("""
            QLabel {
                font-size: 28px;
                font-weight: bold;
                color: #2c3e50;
                margin: 15px;
            }
        """)
        title_layout.addWidget(title_label)
        
        # 副标题
        subtitle_label = QLabel("智能小说下载器 - 一个URL，多种格式，简单高效")
        subtitle_label.setAlignment(Qt.AlignCenter)
        subtitle_label.setStyleSheet("""
            QLabel {
                font-size: 14px;
                color: #7f8c8d;
                margin-bottom: 10px;
            }
        """)
        title_layout.addWidget(subtitle_label)
        
        layout.addWidget(title_widget)
    
    def create_download_tab(self):
        """创建下载选项卡"""
        download_widget = QWidget()
        layout = QVBoxLayout(download_widget)
        
        # 说明文字
        info_label = QLabel("""
        <h3>📚 智能下载</h3>
        <p><b>只需输入一个URL，万卷书虫会自动识别并下载整本小说！</b></p>
        <p>• 支持目录页面URL（自动多线程下载所有章节）</p>
        <p>• 支持第一章URL（自动链式下载到最后一章）</p>
        <p>• 自动生成TXT、EPUB、PDF多种格式</p>
        """)
        info_label.setWordWrap(True)
        info_label.setStyleSheet("QLabel { padding: 15px; background: #f8f9fa; border-radius: 5px; }")
        layout.addWidget(info_label)
        
        # 输入区域
        input_group = QGroupBox("📝 下载设置")
        input_layout = QFormLayout(input_group)
        
        # 规则选择
        self.rule_combo = QComboBox()
        self.rule_combo.addItem("自动匹配")
        self._populate_rule_combo()
        input_layout.addRow("使用规则:", self.rule_combo)
        
        # URL输入
        self.url_input = QLineEdit()
        self.url_input.setPlaceholderText("请输入小说目录页面或第一章页面的URL...")
        self.url_input.setMinimumHeight(35)
        input_layout.addRow("小说URL:", self.url_input)
        
        # 输出目录
        output_layout = QHBoxLayout()
        self.output_dir_input = QLineEdit()
        self.output_dir_input.setText("novels")
        self.output_dir_input.setPlaceholderText("下载保存目录")
        
        browse_btn = QPushButton("浏览")
        browse_btn.clicked.connect(self.browse_output_dir)
        
        output_layout.addWidget(self.output_dir_input)
        output_layout.addWidget(browse_btn)
        input_layout.addRow("保存目录:", output_layout)
        
        # 格式选择
        format_layout = QHBoxLayout()
        self.txt_checkbox = QCheckBox("TXT格式")
        self.txt_checkbox.setChecked(True)
        self.txt_checkbox.setEnabled(False)  # TXT格式必选
        
        self.epub_checkbox = QCheckBox("EPUB格式")
        self.epub_checkbox.setChecked(True)
        
        self.pdf_checkbox = QCheckBox("PDF格式")
        self.pdf_checkbox.setChecked(False)
        
        format_layout.addWidget(self.txt_checkbox)
        format_layout.addWidget(self.epub_checkbox)
        format_layout.addWidget(self.pdf_checkbox)
        format_layout.addStretch()
        
        input_layout.addRow("输出格式:", format_layout)
        
        layout.addWidget(input_group)
        
        # 按钮区域
        button_layout = QHBoxLayout()
        
        self.download_btn = QPushButton("🚀 开始下载")
        self.download_btn.setMinimumHeight(40)
        self.download_btn.clicked.connect(self.start_download)
        
        self.stop_btn = QPushButton("⏹ 停止下载")
        self.stop_btn.setMinimumHeight(40)
        self.stop_btn.setEnabled(False)
        self.stop_btn.clicked.connect(self.stop_download)
        
        button_layout.addWidget(self.download_btn)
        button_layout.addWidget(self.stop_btn)
        button_layout.addStretch()
        
        layout.addLayout(button_layout)
        
        # 进度显示
        progress_group = QGroupBox("📊 下载进度")
        progress_layout = QVBoxLayout(progress_group)
        
        self.progress_text = QTextEdit()
        self.progress_text.setMaximumHeight(200)
        self.progress_text.setReadOnly(True)
        progress_layout.addWidget(self.progress_text)
        
        layout.addWidget(progress_group)
        
        self.tab_widget.addTab(download_widget, "📚 智能下载")
    
    def create_rule_management_tab(self):
        """创建规则管理选项卡"""
        rule_widget = QWidget()
        layout = QVBoxLayout(rule_widget)
        
        # 说明文字
        info_label = QLabel("""
        <h3>🧠 智能规则管理</h3>
        <p>万卷书虫3.0会自动为每个网站生成专用的解析规则，无需手动配置！</p>
        <p>• 输入任意小说页面URL，自动分析网站结构</p>
        <p>• 智能测试规则有效性，确保下载成功</p>
        <p>• 支持规则重命名、删除和导入导出</p>
        """)
        info_label.setWordWrap(True)
        info_label.setStyleSheet("QLabel { padding: 15px; background: #f8f9fa; border-radius: 5px; }")
        layout.addWidget(info_label)
        
        # 规则测试区域
        test_group = QGroupBox("🔬 测试新网站")
        test_layout = QVBoxLayout(test_group)
        
        # URL输入
        url_layout = QHBoxLayout()
        url_layout.addWidget(QLabel("测试URL:"))
        
        self.test_url_input = QLineEdit()
        self.test_url_input.setPlaceholderText("请输入要测试的小说页面URL...")
        url_layout.addWidget(self.test_url_input)
        
        self.test_btn = QPushButton("🧪 测试规则")
        self.test_btn.clicked.connect(self.test_rule)
        url_layout.addWidget(self.test_btn)
        
        test_layout.addLayout(url_layout)
        
        # 自定义名称
        name_layout = QHBoxLayout()
        name_layout.addWidget(QLabel("规则名称:"))
        
        self.rule_name_input = QLineEdit()
        self.rule_name_input.setPlaceholderText("可选：自定义规则名称")
        name_layout.addWidget(self.rule_name_input)
        
        name_layout.addStretch()
        test_layout.addLayout(name_layout)
        
        # 测试结果
        self.test_result_text = QTextEdit()
        self.test_result_text.setMaximumHeight(150)
        self.test_result_text.setReadOnly(True)
        test_layout.addWidget(QLabel("测试结果:"))
        test_layout.addWidget(self.test_result_text)
        
        layout.addWidget(test_group)
        
        # 规则列表区域
        list_group = QGroupBox("📋 已保存的规则")
        list_layout = QVBoxLayout(list_group)
        
        # 规则列表
        self.rule_list = QTableWidget()
        self.rule_list.setColumnCount(6)
        self.rule_list.setHorizontalHeaderLabels([
            "规则名称", "网站", "类型", "成功率", "最后使用", "操作"
        ])
        self.rule_list.horizontalHeader().setStretchLastSection(True)
        self.rule_list.setSelectionBehavior(QAbstractItemView.SelectRows)
        list_layout.addWidget(self.rule_list)
        
        # 按钮区域
        list_button_layout = QHBoxLayout()
        
        refresh_btn = QPushButton("🔄 刷新列表")
        refresh_btn.clicked.connect(self.refresh_rule_list)
        list_button_layout.addWidget(refresh_btn)
        
        export_btn = QPushButton("📤 导出规则")
        export_btn.clicked.connect(self.export_rules)
        list_button_layout.addWidget(export_btn)
        
        import_btn = QPushButton("📥 导入规则")
        import_btn.clicked.connect(self.import_rules)
        list_button_layout.addWidget(import_btn)
        
        list_button_layout.addStretch()
        list_layout.addLayout(list_button_layout)
        
        layout.addWidget(list_group)
        
        self.tab_widget.addTab(rule_widget, "🧠 规则管理")
        
        # 初始化规则列表
        self.refresh_rule_list()
    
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
        """设置样式"""
        self.setStyleSheet("""
            QMainWindow {
                background-color: #f5f5f5;
            }
            QTabWidget::pane {
                border: 1px solid #c0c0c0;
                background-color: white;
                border-radius: 5px;
            }
            QTabBar::tab {
                background-color: #e9ecef;
                padding: 10px 20px;
                margin-right: 2px;
                border-top-left-radius: 5px;
                border-top-right-radius: 5px;
            }
            QTabBar::tab:selected {
                background-color: white;
                border-bottom: 2px solid #007bff;
            }
            QGroupBox {
                font-weight: bold;
                border: 2px solid #cccccc;
                border-radius: 8px;
                margin-top: 1ex;
                padding-top: 15px;
            }
            QGroupBox::title {
                subcontrol-origin: margin;
                left: 10px;
                padding: 0 8px 0 8px;
                background-color: white;
            }
            QPushButton {
                background-color: #007bff;
                color: white;
                border: none;
                padding: 8px 16px;
                border-radius: 4px;
                font-weight: bold;
            }
            QPushButton:hover {
                background-color: #0056b3;
            }
            QPushButton:pressed {
                background-color: #004085;
            }
            QPushButton:disabled {
                background-color: #6c757d;
            }
            QLineEdit {
                padding: 8px;
                border: 2px solid #ced4da;
                border-radius: 4px;
            }
            QLineEdit:focus {
                border-color: #007bff;
            }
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
        
        # 根据下拉框选择的规则
        selected_rule_name = self.rule_combo.currentText()
        rule_for_download = None
        if selected_rule_name and selected_rule_name != "自动匹配":
            rule_for_download = self.rule_manager.get_rule(selected_rule_name)
        
        # 获取用户设置的线程数和延迟
        max_workers = self.thread_spin.value()
        delay = self.delay_spin.value()
        
        # 创建下载线程
        self.download_worker = DownloadWorker(url, output_dir, formats, rule_for_download, max_workers, delay)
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
    
    def _populate_rule_combo(self):
        """填充规则下拉框"""
        if not hasattr(self, 'rule_combo'):
            return
        current = self.rule_combo.currentText() if self.rule_combo.count() > 0 else "自动匹配"
        self.rule_combo.blockSignals(True)
        self.rule_combo.clear()
        self.rule_combo.addItem("自动匹配")
        for rule_name in sorted(self.rule_manager.rules.keys()):
            self.rule_combo.addItem(rule_name)
        # 恢复之前选项
        index = self.rule_combo.findText(current)
        if index != -1:
            self.rule_combo.setCurrentIndex(index)
        self.rule_combo.blockSignals(False)
    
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
        # 同步规则下拉框
        self._populate_rule_combo()
    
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


def main():
    """主函数"""
    app = QApplication(sys.argv)
    app.setApplicationName("万卷书虫 (BookWorm Universal)")
    app.setApplicationVersion("3.0")
    
    # 设置应用图标
    app.setWindowIcon(QIcon())
    
    # 创建主窗口
    window = MainWindow()
    window.show()
    
    sys.exit(app.exec_())


if __name__ == "__main__":
    main()