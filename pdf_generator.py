#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
万卷书虫 3.0 - PDF生成器
将下载的小说转换为PDF格式
"""

import os
from typing import List, Dict, Optional
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle
from reportlab.lib.units import cm
from reportlab.platypus import SimpleDocTemplate, Paragraph, Spacer, PageBreak
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.lib.enums import TA_LEFT, TA_CENTER
import platform


class PDFGenerator:
    """PDF生成器"""
    
    def __init__(self):
        self.page_size = A4
        self.margin = 2 * cm
        self.font_name = "SimSun"  # 默认字体
        self._setup_fonts()
        self._setup_styles()
    
    def _setup_fonts(self):
        """设置中文字体"""
        try:
            # 尝试注册中文字体
            system = platform.system()
            
            if system == "Windows":
                # Windows系统字体路径
                font_paths = [
                    "C:/Windows/Fonts/simsun.ttc",
                    "C:/Windows/Fonts/simhei.ttf",
                    "C:/Windows/Fonts/msyh.ttc",
                ]
            elif system == "Darwin":  # macOS
                font_paths = [
                    "/System/Library/Fonts/PingFang.ttc",
                    "/System/Library/Fonts/STHeiti Light.ttc",
                ]
            else:  # Linux
                font_paths = [
                    "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",
                    "/usr/share/fonts/opentype/noto/NotoSansCJK-Regular.ttc",
                ]
            
            # 尝试注册第一个可用的字体
            for font_path in font_paths:
                if os.path.exists(font_path):
                    try:
                        pdfmetrics.registerFont(TTFont(self.font_name, font_path))
                        print(f"成功注册字体: {font_path}")
                        return
                    except Exception as e:
                        print(f"注册字体失败 {font_path}: {e}")
                        continue
            
            # 如果都失败了，使用默认字体
            print("警告: 无法找到中文字体，使用默认字体")
            self.font_name = "Helvetica"
            
        except Exception as e:
            print(f"字体设置失败: {e}")
            self.font_name = "Helvetica"
    
    def _setup_styles(self):
        """设置样式"""
        self.styles = getSampleStyleSheet()
        
        # 标题样式
        self.title_style = ParagraphStyle(
            'CustomTitle',
            parent=self.styles['Title'],
            fontName=self.font_name,
            fontSize=24,
            spaceAfter=30,
            alignment=TA_CENTER,
            textColor='black'
        )
        
        # 章节标题样式
        self.chapter_title_style = ParagraphStyle(
            'ChapterTitle',
            parent=self.styles['Heading1'],
            fontName=self.font_name,
            fontSize=16,
            spaceAfter=20,
            spaceBefore=20,
            alignment=TA_CENTER,
            textColor='black'
        )
        
        # 正文样式
        self.body_style = ParagraphStyle(
            'CustomBody',
            parent=self.styles['Normal'],
            fontName=self.font_name,
            fontSize=12,
            leading=18,  # 行间距
            spaceAfter=12,
            alignment=TA_LEFT,
            firstLineIndent=24,  # 首行缩进
            textColor='black'
        )
        
        # 目录样式
        self.toc_style = ParagraphStyle(
            'TOC',
            parent=self.styles['Normal'],
            fontName=self.font_name,
            fontSize=14,
            leading=20,
            spaceAfter=8,
            alignment=TA_LEFT,
            textColor='black'
        )
    
    def create_pdf_from_chapters(self, chapters: List[Dict], output_file: str, 
                                title: str = "未知小说", author: str = "未知作者") -> bool:
        """
        从章节数据创建PDF
        
        Args:
            chapters: 章节数据列表 [{'title': '章节标题', 'content': '章节内容'}, ...]
            output_file: 输出PDF文件路径
            title: 小说标题
            author: 作者
            
        Returns:
            是否成功
        """
        try:
            print(f"开始生成PDF: {output_file}")
            
            # 创建PDF文档
            doc = SimpleDocTemplate(
                output_file,
                pagesize=self.page_size,
                rightMargin=self.margin,
                leftMargin=self.margin,
                topMargin=self.margin,
                bottomMargin=self.margin
            )
            
            # 构建文档内容
            story = []
            
            # 添加标题页
            story.extend(self._create_title_page(title, author))
            
            # 添加目录
            story.extend(self._create_table_of_contents(chapters))
            
            # 添加章节内容
            for i, chapter in enumerate(chapters):
                print(f"处理章节 {i+1}/{len(chapters)}: {chapter['title']}")
                story.extend(self._create_chapter(chapter))
            
            # 生成PDF
            doc.build(story)
            
            print(f"✅ PDF生成成功: {output_file}")
            return True
            
        except Exception as e:
            print(f"❌ PDF生成失败: {e}")
            return False
    
    def create_pdf_from_txt(self, txt_file: str, output_file: str = None) -> bool:
        """
        从TXT文件创建PDF
        
        Args:
            txt_file: 输入的TXT文件路径
            output_file: 输出PDF文件路径（可选）
            
        Returns:
            是否成功
        """
        try:
            if not output_file:
                output_file = txt_file.replace('.txt', '.pdf')
            
            print(f"从TXT文件生成PDF: {txt_file}")
            
            # 读取TXT文件
            with open(txt_file, 'r', encoding='utf-8') as f:
                content = f.read()
            
            # 解析内容
            chapters = self._parse_txt_content(content)
            
            # 从文件名提取标题
            title = os.path.splitext(os.path.basename(txt_file))[0]
            title = title.replace('_完整版', '')
            
            return self.create_pdf_from_chapters(chapters, output_file, title)
            
        except Exception as e:
            print(f"❌ 从TXT生成PDF失败: {e}")
            return False
    
    def _parse_txt_content(self, content: str) -> List[Dict]:
        """解析TXT文件内容"""
        chapters = []
        
        # 按分隔线分割章节
        parts = content.split('-' * 30)
        
        for i, part in enumerate(parts):
            part = part.strip()
            if not part:
                continue
            
            # 分离标题和内容
            lines = part.split('\n')
            if len(lines) < 2:
                continue
            
            # 跳过第一部分（通常是书名和分隔符）
            if i == 0 and '=' in part:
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
    
    def _create_title_page(self, title: str, author: str) -> List:
        """创建标题页"""
        story = []
        
        # 添加空白
        story.append(Spacer(1, 5 * cm))
        
        # 标题
        story.append(Paragraph(title, self.title_style))
        story.append(Spacer(1, 2 * cm))
        
        # 作者
        if author and author != "未知作者":
            author_style = ParagraphStyle(
                'Author',
                parent=self.styles['Normal'],
                fontName=self.font_name,
                fontSize=16,
                alignment=TA_CENTER,
                textColor='black'
            )
            story.append(Paragraph(f"作者: {author}", author_style))
            story.append(Spacer(1, 1 * cm))
        
        # 生成信息
        info_style = ParagraphStyle(
            'Info',
            parent=self.styles['Normal'],
            fontName=self.font_name,
            fontSize=10,
            alignment=TA_CENTER,
            textColor='gray'
        )
        story.append(Spacer(1, 3 * cm))
        story.append(Paragraph("由万卷书虫 3.0 生成", info_style))
        
        # 换页
        story.append(PageBreak())
        
        return story
    
    def _create_table_of_contents(self, chapters: List[Dict]) -> List:
        """创建目录"""
        story = []
        
        # 目录标题
        toc_title_style = ParagraphStyle(
            'TOCTitle',
            parent=self.styles['Heading1'],
            fontName=self.font_name,
            fontSize=18,
            spaceAfter=30,
            alignment=TA_CENTER,
            textColor='black'
        )
        story.append(Paragraph("目录", toc_title_style))
        
        # 目录项
        for i, chapter in enumerate(chapters):
            toc_item = f"{i+1}. {chapter['title']}"
            story.append(Paragraph(toc_item, self.toc_style))
        
        # 换页
        story.append(PageBreak())
        
        return story
    
    def _create_chapter(self, chapter: Dict) -> List:
        """创建章节"""
        story = []
        
        # 章节标题
        story.append(Paragraph(chapter['title'], self.chapter_title_style))
        
        # 章节内容
        content = chapter['content']
        
        # 按段落分割
        paragraphs = content.split('\n\n')
        
        for paragraph in paragraphs:
            paragraph = paragraph.strip()
            if paragraph:
                # 处理特殊字符
                paragraph = self._escape_html(paragraph)
                story.append(Paragraph(paragraph, self.body_style))
        
        # 章节结束换页
        story.append(PageBreak())
        
        return story
    
    def _escape_html(self, text: str) -> str:
        """转义HTML特殊字符"""
        text = text.replace('&', '&amp;')
        text = text.replace('<', '&lt;')
        text = text.replace('>', '&gt;')
        text = text.replace('"', '&quot;')
        text = text.replace("'", '&#x27;')
        return text
    
    def get_available_fonts(self) -> List[str]:
        """获取可用字体列表"""
        try:
            from reportlab.pdfbase.pdfmetrics import getRegisteredFontNames
            return list(getRegisteredFontNames())
        except:
            return ["Helvetica", "Times-Roman", "Courier"]
    
    def set_font(self, font_name: str):
        """设置字体"""
        if font_name in self.get_available_fonts():
            self.font_name = font_name
            self._setup_styles()
            return True
        return False


def main():
    """测试PDF生成器"""
    generator = PDFGenerator()
    
    # 测试数据
    test_chapters = [
        {
            'title': '第一章 测试章节',
            'content': '　　这是第一章的内容。\n\n　　这是第二段内容，用来测试PDF生成效果。'
        },
        {
            'title': '第二章 另一个测试',
            'content': '　　这是第二章的内容。\n\n　　包含多个段落的测试内容。'
        }
    ]
    
    # 生成测试PDF
    output_file = "test_novel.pdf"
    success = generator.create_pdf_from_chapters(
        test_chapters, 
        output_file, 
        "测试小说", 
        "测试作者"
    )
    
    if success:
        print(f"✅ 测试PDF生成成功: {output_file}")
    else:
        print("❌ 测试PDF生成失败")


if __name__ == "__main__":
    main()