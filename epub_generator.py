#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
WPS兼容的EPUB电子书生成模块
使用EPUB 2.0标准以确保最大兼容性
"""

import os
import zipfile
import uuid
import shutil
from datetime import datetime

class EPUBGenerator:
    def __init__(self):
        self.book_id = str(uuid.uuid4())
        self.language = "zh-CN"
        self.creator = "笔趣阁小说工具"
        self.publisher = "笔趣阁小说工具"
        
    def create_epub(self, novel_title, chapters, output_path):
        """创建EPUB文件 - WPS兼容版本"""
        try:
            # 创建临时目录
            temp_dir = f"temp_epub_{self.book_id[:8]}"
            if os.path.exists(temp_dir):
                shutil.rmtree(temp_dir)
            os.makedirs(temp_dir, exist_ok=True)
            
            # 创建目录结构
            meta_inf_dir = os.path.join(temp_dir, "META-INF")
            oebps_dir = os.path.join(temp_dir, "OEBPS")
            os.makedirs(meta_inf_dir, exist_ok=True)
            os.makedirs(oebps_dir, exist_ok=True)
            
            # 创建mimetype文件
            self._create_mimetype(temp_dir)
            
            # 创建XML文件 - EPUB 2.0兼容版本
            self._create_container_xml(meta_inf_dir)
            self._create_content_opf_v2(oebps_dir, novel_title, chapters)
            self._create_toc_ncx(oebps_dir, novel_title, chapters)
            
            # 创建样式和章节文件
            self._create_style_css(oebps_dir)
            self._create_chapter_files_v2(oebps_dir, chapters)
            
            # 创建EPUB压缩文件
            self._create_epub_archive(temp_dir, output_path)
            
            # 清理临时文件
            shutil.rmtree(temp_dir)
            
            print(f"EPUB文件已生成: {output_path}")
            return True
            
        except Exception as e:
            print(f"生成EPUB文件失败: {e}")
            import traceback
            traceback.print_exc()
            return False
    
    def _create_mimetype(self, temp_dir):
        """创建mimetype文件"""
        mimetype_path = os.path.join(temp_dir, "mimetype")
        with open(mimetype_path, 'w', encoding='utf-8', newline='') as f:
            f.write("application/epub+zip")
    
    def _create_container_xml(self, meta_inf_dir):
        """创建container.xml文件"""
        container_content = """<?xml version="1.0" encoding="UTF-8"?>
<container version="1.0" xmlns="urn:oasis:names:tc:opendocument:xmlns:container">
    <rootfiles>
        <rootfile full-path="OEBPS/content.opf" media-type="application/oebps-package+xml"/>
    </rootfiles>
</container>"""
        
        container_path = os.path.join(meta_inf_dir, "container.xml")
        with open(container_path, 'w', encoding='utf-8', newline='') as f:
            f.write(container_content)
    
    def _create_content_opf_v2(self, oebps_dir, novel_title, chapters):
        """创建content.opf文件 - EPUB 2.0版本"""
        # 转义XML特殊字符
        def escape_xml(text):
            return (text.replace('&', '&amp;')
                       .replace('<', '&lt;')
                       .replace('>', '&gt;')
                       .replace('"', '&quot;')
                       .replace("'", '&apos;'))
        
        escaped_title = escape_xml(novel_title)
        escaped_creator = escape_xml(self.creator)
        escaped_publisher = escape_xml(self.publisher)
        
        # 构建manifest项
        manifest_items = []
        manifest_items.append('        <item id="ncx" href="toc.ncx" media-type="application/x-dtbncx+xml"/>')
        manifest_items.append('        <item id="css" href="style.css" media-type="text/css"/>')
        
        for i in range(len(chapters)):
            manifest_items.append(f'        <item id="chapter_{i+1}" href="chapter_{i+1}.xhtml" media-type="application/xhtml+xml"/>')
        
        # 构建spine项
        spine_items = []
        for i in range(len(chapters)):
            spine_items.append(f'        <itemref idref="chapter_{i+1}"/>')
        
        # 构建完整的OPF内容 - EPUB 2.0格式
        opf_content = f"""<?xml version="1.0" encoding="UTF-8"?>
<package xmlns="http://www.idpf.org/2007/opf" unique-identifier="BookId" version="2.0">
    <metadata xmlns:dc="http://purl.org/dc/elements/1.1/" xmlns:opf="http://www.idpf.org/2007/opf">
        <dc:identifier id="BookId" opf:scheme="UUID">urn:uuid:{self.book_id}</dc:identifier>
        <dc:title>{escaped_title}</dc:title>
        <dc:language>{self.language}</dc:language>
        <dc:creator opf:role="aut">{escaped_creator}</dc:creator>
        <dc:publisher>{escaped_publisher}</dc:publisher>
        <dc:date opf:event="publication">{datetime.now().strftime("%Y-%m-%d")}</dc:date>
        <dc:description>由笔趣阁小说工具生成的电子书：{escaped_title}</dc:description>
        <meta name="cover" content="cover-image"/>
    </metadata>
    <manifest>
{chr(10).join(manifest_items)}
    </manifest>
    <spine toc="ncx">
{chr(10).join(spine_items)}
    </spine>
</package>"""
        
        opf_path = os.path.join(oebps_dir, "content.opf")
        with open(opf_path, 'w', encoding='utf-8', newline='') as f:
            f.write(opf_content)
    
    def _create_toc_ncx(self, oebps_dir, novel_title, chapters):
        """创建toc.ncx文件"""
        # 转义XML特殊字符
        def escape_xml(text):
            return (text.replace('&', '&amp;')
                       .replace('<', '&lt;')
                       .replace('>', '&gt;')
                       .replace('"', '&quot;')
                       .replace("'", '&apos;'))
        
        escaped_title = escape_xml(novel_title)
        
        # 构建导航点
        nav_points = []
        for i, chapter in enumerate(chapters):
            escaped_chapter_title = escape_xml(chapter['title'])
            nav_point = f"""        <navPoint id="navpoint_{i+1}" playOrder="{i+1}">
            <navLabel>
                <text>{escaped_chapter_title}</text>
            </navLabel>
            <content src="chapter_{i+1}.xhtml"/>
        </navPoint>"""
            nav_points.append(nav_point)
        
        # 构建完整的NCX内容
        ncx_content = f"""<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE ncx PUBLIC "-//NISO//DTD ncx 2005-1//EN" "http://www.daisy.org/z3986/2005/ncx-2005-1.dtd">
<ncx xmlns="http://www.daisy.org/z3986/2005/ncx/" version="2005-1">
    <head>
        <meta name="dtb:uid" content="urn:uuid:{self.book_id}"/>
        <meta name="dtb:depth" content="1"/>
        <meta name="dtb:totalPageCount" content="0"/>
        <meta name="dtb:maxPageNumber" content="0"/>
    </head>
    <docTitle>
        <text>{escaped_title}</text>
    </docTitle>
    <navMap>
{chr(10).join(nav_points)}
    </navMap>
</ncx>"""
        
        ncx_path = os.path.join(oebps_dir, "toc.ncx")
        with open(ncx_path, 'w', encoding='utf-8', newline='') as f:
            f.write(ncx_content)
    
    def _create_style_css(self, oebps_dir):
        """创建样式文件"""
        css_content = """/* EPUB 2.0兼容样式 */
body {
    font-family: "Microsoft YaHei", "SimSun", serif;
    font-size: 16px;
    line-height: 1.6;
    margin: 1.5em;
    color: #333;
    background-color: #fff;
    text-align: justify;
}

h1 {
    font-size: 1.4em;
    text-align: center;
    margin: 1.5em 0 1em 0;
    color: #2c3e50;
    font-weight: bold;
}

p {
    text-indent: 2em;
    margin: 0.8em 0;
    line-height: 1.8;
}

.chapter-title {
    font-size: 1.3em;
    font-weight: bold;
    text-align: center;
    margin: 2em 0 1em 0;
    color: #34495e;
    page-break-before: always;
}

.content {
    margin-top: 1em;
}"""
        
        css_path = os.path.join(oebps_dir, "style.css")
        with open(css_path, 'w', encoding='utf-8', newline='') as f:
            f.write(css_content)
    
    def _create_chapter_files_v2(self, oebps_dir, chapters):
        """创建章节HTML文件 - EPUB 2.0兼容版本"""
        for i, chapter in enumerate(chapters):
            # 转义HTML特殊字符
            def escape_html(text):
                return (text.replace('&', '&amp;')
                           .replace('<', '&lt;')
                           .replace('>', '&gt;')
                           .replace('"', '&quot;')
                           .replace("'", '&#39;'))
            
            escaped_title = escape_html(chapter['title'])
            
            # 构建HTML内容 - EPUB 2.0兼容格式
            html_content = f"""<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE html PUBLIC "-//W3C//DTD XHTML 1.1//EN" "http://www.w3.org/TR/xhtml11/DTD/xhtml11.dtd">
<html xmlns="http://www.w3.org/1999/xhtml">
<head>
    <meta http-equiv="Content-Type" content="text/html; charset=UTF-8"/>
    <title>{escaped_title}</title>
    <link rel="stylesheet" type="text/css" href="style.css"/>
</head>
<body>
    <div class="chapter">
        <h1 class="chapter-title">{escaped_title}</h1>
        <div class="content">
"""
            
            # 添加章节内容
            if 'content' in chapter and chapter['content']:
                paragraphs = chapter['content'].split('\n\n')
                for para in paragraphs:
                    para = para.strip()
                    if para:
                        escaped_para = escape_html(para)
                        html_content += f"            <p>{escaped_para}</p>\n"
            
            html_content += """        </div>
    </div>
</body>
</html>"""
            
            chapter_path = os.path.join(oebps_dir, f"chapter_{i+1}.xhtml")
            with open(chapter_path, 'w', encoding='utf-8', newline='') as f:
                f.write(html_content)
    
    def _create_epub_archive(self, temp_dir, output_path):
        """创建EPUB压缩文件"""
        # 确保输出目录存在
        output_dir = os.path.dirname(output_path)
        if output_dir and not os.path.exists(output_dir):
            os.makedirs(output_dir)
        
        with zipfile.ZipFile(output_path, 'w', zipfile.ZIP_DEFLATED, compresslevel=6) as epub_zip:
            # 首先添加mimetype文件（必须是第一个，不压缩）
            mimetype_path = os.path.join(temp_dir, "mimetype")
            epub_zip.write(mimetype_path, "mimetype", compress_type=zipfile.ZIP_STORED)
            
            # 按顺序添加其他文件
            file_order = [
                "META-INF/container.xml",
                "OEBPS/content.opf",
                "OEBPS/toc.ncx",
                "OEBPS/style.css"
            ]
            
            for file_rel_path in file_order:
                file_path = os.path.join(temp_dir, file_rel_path)
                if os.path.exists(file_path):
                    epub_zip.write(file_path, file_rel_path)
            
            # 添加章节文件
            oebps_dir = os.path.join(temp_dir, "OEBPS")
            for filename in os.listdir(oebps_dir):
                if filename.endswith('.xhtml'):
                    file_path = os.path.join(oebps_dir, filename)
                    epub_zip.write(file_path, f"OEBPS/{filename}")
    
    def append_chapter_to_epub(self, epub_path, chapter_title, chapter_content):
        """向现有EPUB文件追加新章节"""
        try:
            # 创建临时目录
            temp_dir = f"temp_epub_append_{self.book_id[:8]}"
            if os.path.exists(temp_dir):
                shutil.rmtree(temp_dir)
            os.makedirs(temp_dir, exist_ok=True)
            
            # 解压现有EPUB文件
            with zipfile.ZipFile(epub_path, 'r') as epub_zip:
                epub_zip.extractall(temp_dir)
            
            # 这里需要实现追加逻辑，暂时不实现
            print("追加功能待实现")
            
            # 清理临时文件
            shutil.rmtree(temp_dir)
            
            return True
            
        except Exception as e:
            print(f"追加章节失败: {e}")
            return False