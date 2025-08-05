#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
万卷书虫 3.01 - 网站偏好管理器
简化的网站下载偏好记录和智能推荐系统
"""

import json
import os
import time
from typing import Dict, Optional, Tuple
from urllib.parse import urlparse
import re


class SitePreferenceManager:
    """网站偏好管理器 - 简化版的智能规则系统"""
    
    def __init__(self, storage_file: str = "site_preferences.json"):
        self.storage_file = storage_file
        self.preferences = self._load_preferences()
    
    def _load_preferences(self) -> Dict:
        """加载网站偏好设置"""
        if os.path.exists(self.storage_file):
            try:
                with open(self.storage_file, 'r', encoding='utf-8') as f:
                    return json.load(f)
            except Exception as e:
                print(f"加载偏好设置失败: {e}")
        return {}
    
    def _save_preferences(self) -> bool:
        """保存偏好设置"""
        try:
            with open(self.storage_file, 'w', encoding='utf-8') as f:
                json.dump(self.preferences, f, ensure_ascii=False, indent=2)
            return True
        except Exception as e:
            print(f"保存偏好设置失败: {e}")
            return False
    
    def _extract_domain(self, url: str) -> str:
        """提取域名"""
        try:
            domain = urlparse(url).netloc
            # 移除www前缀
            domain = re.sub(r'^www\.', '', domain)
            return domain
        except Exception:
            return ""
    
    def get_smart_mode(self, url: str) -> str:
        """
        智能选择最佳下载模式
        
        Returns:
            'chain' | 'catalog' | 'auto'
        """
        domain = self._extract_domain(url)
        
        if domain and domain in self.preferences:
            pref = self.preferences[domain]
            
            # 检查偏好设置的有效性
            if pref.get('success_rate', 0) > 0.7 and pref.get('total_attempts', 0) >= 3:
                return pref.get('preferred_mode', 'chain')
        
        # 根据URL特征进行初步判断
        return self._analyze_url_pattern(url)
    
    def _analyze_url_pattern(self, url: str) -> str:
        """根据URL特征分析推荐模式"""
        url_lower = url.lower()
        
        # 章节页面特征（更精确的匹配）
        chapter_patterns = [
            r'/\d+\.html?$',          # 以数字.html结尾
            r'/chapter\d+',           # 包含chapter数字
            r'/\d+/\d+',              # 书籍ID/章节ID模式
            r'chapter',               # 包含chapter关键字
            r'/read/',                # 包含read路径
        ]
        
        for pattern in chapter_patterns:
            if re.search(pattern, url_lower):
                return 'chain'  # 章节页面推荐链式下载
        
        # 目录页面特征
        catalog_patterns = [
            r'/book/',                # 包含book路径
            r'/novel/',               # 包含novel路径
            r'list',                  # 包含list关键字
            r'catalog',               # 包含catalog关键字
            r'index',                 # 包含index关键字
        ]
        
        for pattern in catalog_patterns:
            if re.search(pattern, url_lower):
                return 'catalog'  # 目录页面推荐并发下载
        
        # 默认推荐链式下载（兼容性最佳）
        return 'chain'
    
    def record_download_result(self, url: str, mode: str, success: bool, chapters_count: int = 0):
        """记录下载结果"""
        domain = self._extract_domain(url)
        if not domain:
            return
        
        current_time = time.time()
        
        if domain not in self.preferences:
            self.preferences[domain] = {
                'domain': domain,
                'preferred_mode': mode,
                'success_count': 0,
                'fail_count': 0,
                'total_attempts': 0,
                'success_rate': 0.0,
                'last_success_time': 0,
                'last_attempt_time': current_time,
                'total_chapters': 0,
                'mode_stats': {
                    'chain': {'success': 0, 'total': 0},
                    'catalog': {'success': 0, 'total': 0},
                    'auto': {'success': 0, 'total': 0}
                }
            }
        
        pref = self.preferences[domain]
        
        # 更新总体统计
        pref['total_attempts'] += 1
        pref['last_attempt_time'] = current_time
        
        if success:
            pref['success_count'] += 1
            pref['last_success_time'] = current_time
            pref['total_chapters'] += chapters_count
        else:
            pref['fail_count'] += 1
        
        # 更新成功率
        pref['success_rate'] = pref['success_count'] / pref['total_attempts']
        
        # 更新模式统计
        if mode in pref['mode_stats']:
            pref['mode_stats'][mode]['total'] += 1
            if success:
                pref['mode_stats'][mode]['success'] += 1
        
        # 更新推荐模式（选择成功率最高的模式）
        best_mode = 'chain'
        best_rate = 0
        
        for m, stats in pref['mode_stats'].items():
            if stats['total'] >= 2:  # 至少尝试2次
                rate = stats['success'] / stats['total']
                if rate > best_rate:
                    best_rate = rate
                    best_mode = m
        
        pref['preferred_mode'] = best_mode
        
        # 保存设置
        self._save_preferences()
        
        print(f"📊 网站偏好更新: {domain} -> {best_mode} (成功率: {pref['success_rate']:.1%})")
    
    def get_site_info(self, url: str) -> Dict:
        """获取网站信息"""
        domain = self._extract_domain(url)
        
        if domain and domain in self.preferences:
            pref = self.preferences[domain]
            return {
                'domain': domain,
                'has_history': True,
                'preferred_mode': pref.get('preferred_mode', 'chain'),
                'success_rate': pref.get('success_rate', 0),
                'total_attempts': pref.get('total_attempts', 0),
                'total_chapters': pref.get('total_chapters', 0),
                'last_success': pref.get('last_success_time', 0)
            }
        else:
            return {
                'domain': domain,
                'has_history': False,
                'preferred_mode': self._analyze_url_pattern(url),
                'success_rate': 0,
                'total_attempts': 0,
                'total_chapters': 0,
                'last_success': 0
            }
    
    def get_all_sites(self) -> Dict:
        """获取所有网站偏好"""
        return self.preferences.copy()
    
    def remove_site(self, domain: str) -> bool:
        """删除网站偏好"""
        if domain in self.preferences:
            del self.preferences[domain]
            return self._save_preferences()
        return False
    
    def clear_all(self) -> bool:
        """清空所有偏好"""
        self.preferences.clear()
        return self._save_preferences()
    
    def get_recommendation_text(self, url: str) -> str:
        """获取推荐文本"""
        info = self.get_site_info(url)
        
        if info['has_history']:
            if info['success_rate'] > 0.8:
                return f"✅ 该网站推荐使用【{self._mode_name(info['preferred_mode'])}】(成功率 {info['success_rate']:.1%})"
            elif info['success_rate'] > 0.5:
                return f"⚠️ 该网站推荐使用【{self._mode_name(info['preferred_mode'])}】(成功率 {info['success_rate']:.1%})"
            else:
                return f"❌ 该网站历史成功率较低 ({info['success_rate']:.1%})，建议尝试不同模式"
        else:
            return f"🔍 新网站，根据URL特征推荐使用【{self._mode_name(info['preferred_mode'])}】"
    
    def _mode_name(self, mode: str) -> str:
        """模式名称映射"""
        mode_names = {
            'smart': '智能模式',
            'chain': '章节下载', 
            'catalog': '目录下载',
            'auto': '自动识别'
        }
        return mode_names.get(mode, mode)