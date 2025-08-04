#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
万卷书虫 3.0 - 智能规则管理器
支持规则测试、保存、重命名和管理
"""

import json
import os
import time
from typing import Dict, List, Optional, Tuple
from url_analyzer import URLAnalyzer
from chapter_crawler import ChapterCrawler
import hashlib
from urllib.parse import urlparse


class SmartRuleManager:
    """智能规则管理器"""
    
    def __init__(self, storage_file: str = "smart_rules.json"):
        self.storage_file = storage_file
        self.rules = self._load_rules()
        self.analyzer = URLAnalyzer()
    
    def _load_rules(self) -> Dict:
        """加载规则"""
        if os.path.exists(self.storage_file):
            try:
                with open(self.storage_file, 'r', encoding='utf-8') as f:
                    return json.load(f)
            except Exception as e:
                print(f"加载规则失败: {e}")
        return {}
    
    def _save_rules(self) -> bool:
        """保存规则"""
        try:
            with open(self.storage_file, 'w', encoding='utf-8') as f:
                json.dump(self.rules, f, ensure_ascii=False, indent=2)
            return True
        except Exception as e:
            print(f"保存规则失败: {e}")
            return False
    
    def analyze_and_test_url(self, url: str, custom_name: str = None) -> Dict:
        """
        分析URL并测试规则
        
        Args:
            url: 要分析的URL
            custom_name: 自定义规则名称
            
        Returns:
            分析和测试结果
        """
        try:
            print(f"开始分析和测试URL: {url}")
            
            # 第一步：分析URL
            analysis_result = self.analyzer.analyze_url(url)
            
            if analysis_result['type'] in ['error', 'unknown']:
                return {
                    'success': False,
                    'stage': 'analysis',
                    'message': f"URL分析失败: {analysis_result.get('message', '未知错误')}"
                }
            
            # 第二步：生成规则
            rule = self._generate_comprehensive_rule(analysis_result, url)
            
            # 第三步：测试规则
            test_result = self._test_rule(rule, url)
            
            if not test_result['success']:
                return {
                    'success': False,
                    'stage': 'test',
                    'message': f"规则测试失败: {test_result['message']}",
                    'rule': rule,
                    'analysis': analysis_result
                }
            
            # 第四步：准备保存
            rule_name = custom_name or self._generate_rule_name(url, analysis_result)
            
            return {
                'success': True,
                'rule_name': rule_name,
                'rule': rule,
                'analysis': analysis_result,
                'test_result': test_result,
                'url': url
            }
            
        except Exception as e:
            return {
                'success': False,
                'stage': 'exception',
                'message': str(e)
            }
    
    def save_rule(self, rule_name: str, rule: Dict, test_result: Dict = None) -> bool:
        """保存规则"""
        try:
            # 添加元数据
            rule['metadata'] = {
                'created_time': time.time(),
                'last_used': time.time(),
                'success_count': 1 if test_result and test_result['success'] else 0,
                'fail_count': 0 if test_result and test_result['success'] else 1,
                'total_tests': 1,
                'version': '3.0'
            }
            
            # 如果有测试结果，添加测试信息
            if test_result:
                rule['test_info'] = {
                    'last_test_time': time.time(),
                    'last_test_success': test_result['success'],
                    'test_details': test_result
                }
            
            self.rules[rule_name] = rule
            
            if self._save_rules():
                print(f"✅ 规则保存成功: {rule_name}")
                return True
            else:
                print(f"❌ 规则保存失败: {rule_name}")
                return False
                
        except Exception as e:
            print(f"保存规则异常: {e}")
            return False
    
    def test_existing_rule(self, rule_name: str, test_url: str = None) -> Dict:
        """测试现有规则"""
        if rule_name not in self.rules:
            return {
                'success': False,
                'message': f"规则 '{rule_name}' 不存在"
            }
        
        rule = self.rules[rule_name]
        
        # 如果没有提供测试URL，使用规则中的示例URL
        if not test_url:
            test_url = rule.get('example_url') or rule.get('base_url')
            if not test_url:
                return {
                    'success': False,
                    'message': "没有可用的测试URL"
                }
        
        # 执行测试
        test_result = self._test_rule(rule, test_url)
        
        # 更新规则统计
        self._update_rule_stats(rule_name, test_result['success'])
        
        return test_result
    
    def get_rule_by_url(self, url: str) -> Optional[Dict]:
        """根据URL匹配规则"""
        try:
            domain = urlparse(url).netloc
            for rule_name, rule in self.rules.items():
                base_url = rule.get('base_url') or rule.get('site_name') or ''
                if not base_url:
                    continue
                base_domain = urlparse(base_url).netloc if base_url.startswith('http') else base_url
                if base_domain and base_domain in domain:
                    # 更新使用时间
                    if 'metadata' in rule:
                        rule['metadata']['last_used'] = time.time()
                    return rule
        except Exception:
            pass
        return None

    def rename_rule(self, old_name: str, new_name: str) -> bool:
        """重命名规则"""
        if old_name not in self.rules:
            print(f"规则 '{old_name}' 不存在")
            return False
        
        if new_name in self.rules:
            print(f"规则名称 '{new_name}' 已存在")
            return False
        
        # 复制规则到新名称
        self.rules[new_name] = self.rules[old_name].copy()
        
        # 更新元数据
        if 'metadata' in self.rules[new_name]:
            self.rules[new_name]['metadata']['renamed_from'] = old_name
            self.rules[new_name]['metadata']['rename_time'] = time.time()
        
        # 删除旧规则
        del self.rules[old_name]
        
        if self._save_rules():
            print(f"✅ 规则重命名成功: {old_name} -> {new_name}")
            return True
        else:
            print(f"❌ 规则重命名失败")
            return False
    
    def delete_rule(self, rule_name: str) -> bool:
        """删除规则"""
        if rule_name not in self.rules:
            print(f"规则 '{rule_name}' 不存在")
            return False
        
        del self.rules[rule_name]
        
        if self._save_rules():
            print(f"✅ 规则删除成功: {rule_name}")
            return True
        else:
            print(f"❌ 规则删除失败")
            return False
    
    def list_rules(self) -> List[Dict]:
        """列出所有规则"""
        rule_list = []
        
        for name, rule in self.rules.items():
            metadata = rule.get('metadata', {})
            test_info = rule.get('test_info', {})
            
            rule_info = {
                'name': name,
                'site_name': rule.get('site_name', 'Unknown'),
                'base_url': rule.get('base_url', ''),
                'type': rule.get('type', 'unknown'),
                'created_time': metadata.get('created_time', 0),
                'last_used': metadata.get('last_used', 0),
                'success_count': metadata.get('success_count', 0),
                'fail_count': metadata.get('fail_count', 0),
                'total_tests': metadata.get('total_tests', 0),
                'last_test_success': test_info.get('last_test_success', None),
                'last_test_time': test_info.get('last_test_time', 0)
            }
            
            rule_list.append(rule_info)
        
        # 按最后使用时间排序
        rule_list.sort(key=lambda x: x['last_used'], reverse=True)
        
        return rule_list
    
    def get_rule(self, rule_name: str) -> Optional[Dict]:
        """获取规则"""
        return self.rules.get(rule_name)
    
    def export_rules(self, export_file: str) -> bool:
        """导出规则"""
        try:
            with open(export_file, 'w', encoding='utf-8') as f:
                json.dump(self.rules, f, ensure_ascii=False, indent=2)
            print(f"✅ 规则导出成功: {export_file}")
            return True
        except Exception as e:
            print(f"❌ 规则导出失败: {e}")
            return False
    
    def import_rules(self, import_file: str, merge: bool = True) -> bool:
        """导入规则"""
        try:
            with open(import_file, 'r', encoding='utf-8') as f:
                imported_rules = json.load(f)
            
            if merge:
                # 合并规则
                for name, rule in imported_rules.items():
                    if name in self.rules:
                        print(f"⚠️ 规则 '{name}' 已存在，跳过导入")
                    else:
                        self.rules[name] = rule
            else:
                # 替换所有规则
                self.rules = imported_rules
            
            if self._save_rules():
                print(f"✅ 规则导入成功: {import_file}")
                return True
            else:
                print(f"❌ 规则导入失败")
                return False
                
        except Exception as e:
            print(f"❌ 规则导入失败: {e}")
            return False
    
    def _generate_comprehensive_rule(self, analysis_result: Dict, url: str) -> Dict:
        """生成综合规则"""
        rule = analysis_result['rule'].copy()
        
        # 添加更多信息
        rule['example_url'] = url
        rule['original_analysis'] = analysis_result['type']
        
        # 根据分析结果添加特定信息
        if analysis_result['type'] == 'catalog':
            rule['catalog_info'] = {
                'total_chapters': len(analysis_result.get('chapters', [])),
                'sample_chapters': analysis_result.get('chapters', [])[:5]  # 保存前5个作为样本
            }
        elif analysis_result['type'] == 'chapter':
            rule['chapter_info'] = {
                'has_next_link': analysis_result.get('next_url') is not None,
                'content_length': len(analysis_result.get('content', ''))
            }
        
        return rule
    
    def _test_rule(self, rule: Dict, test_url: str) -> Dict:
        """测试规则"""
        try:
            print(f"测试规则: {test_url}")
            
            # 使用URL分析器测试
            test_result = self.analyzer.analyze_url(test_url)
            
            if test_result['type'] in ['error', 'unknown']:
                return {
                    'success': False,
                    'message': f"测试失败: {test_result.get('message', '无法解析页面')}",
                    'details': test_result
                }
            
            # 验证基本信息
            success_checks = []
            
            # 检查标题
            if test_result.get('title'):
                success_checks.append(('title', True, f"成功提取标题: {test_result['title']}"))
            else:
                success_checks.append(('title', False, "未能提取标题"))
            
            # 根据类型检查不同内容
            if test_result['type'] == 'catalog':
                chapters = test_result.get('chapters', [])
                if len(chapters) >= 5:
                    success_checks.append(('chapters', True, f"找到 {len(chapters)} 个章节"))
                else:
                    success_checks.append(('chapters', False, f"章节数量太少: {len(chapters)}"))
            
            elif test_result['type'] == 'chapter':
                content = test_result.get('content', '')
                if len(content) > 100:
                    success_checks.append(('content', True, f"成功提取内容: {len(content)} 字符"))
                else:
                    success_checks.append(('content', False, f"内容太少: {len(content)} 字符"))
                
                next_url = test_result.get('next_url')
                if next_url:
                    success_checks.append(('next_link', True, f"找到下一章链接"))
                else:
                    success_checks.append(('next_link', False, "未找到下一章链接"))
            
            # 计算成功率
            total_checks = len(success_checks)
            passed_checks = sum(1 for _, success, _ in success_checks if success)
            success_rate = passed_checks / total_checks if total_checks > 0 else 0
            
            overall_success = success_rate >= 0.7  # 70%通过率认为成功
            
            return {
                'success': overall_success,
                'success_rate': success_rate,
                'checks': success_checks,
                'details': test_result,
                'message': f"测试完成，成功率: {success_rate:.1%}"
            }
            
        except Exception as e:
            return {
                'success': False,
                'message': f"测试异常: {str(e)}"
            }
    
    def _generate_rule_name(self, url: str, analysis_result: Dict) -> str:
        """生成规则名称"""
        # 从URL提取域名
        domain = urlparse(url).netloc
        domain = domain.replace('www.', '')
        
        # 添加类型标识
        type_suffix = analysis_result['type']
        
        # 检查是否已存在相同域名的规则
        base_name = f"{domain}_{type_suffix}"
        counter = 1
        
        while base_name in self.rules:
            base_name = f"{domain}_{type_suffix}_{counter}"
            counter += 1
        
        return base_name
    
    def _update_rule_stats(self, rule_name: str, success: bool):
        """更新规则统计"""
        if rule_name not in self.rules:
            return
        
        rule = self.rules[rule_name]
        metadata = rule.setdefault('metadata', {})
        
        metadata['last_used'] = time.time()
        metadata['total_tests'] = metadata.get('total_tests', 0) + 1
        
        if success:
            metadata['success_count'] = metadata.get('success_count', 0) + 1
        else:
            metadata['fail_count'] = metadata.get('fail_count', 0) + 1
        
        # 更新测试信息
        test_info = rule.setdefault('test_info', {})
        test_info['last_test_time'] = time.time()
        test_info['last_test_success'] = success
        
        self._save_rules()
    
    def get_rule_statistics(self) -> Dict:
        """获取规则统计信息"""
        total_rules = len(self.rules)
        active_rules = 0
        successful_rules = 0
        
        for rule in self.rules.values():
            metadata = rule.get('metadata', {})
            if metadata.get('last_used', 0) > time.time() - 30 * 24 * 3600:  # 30天内使用过
                active_rules += 1
            
            success_rate = 0
            total_tests = metadata.get('total_tests', 0)
            if total_tests > 0:
                success_count = metadata.get('success_count', 0)
                success_rate = success_count / total_tests
                if success_rate >= 0.7:
                    successful_rules += 1
        
        return {
            'total_rules': total_rules,
            'active_rules': active_rules,
            'successful_rules': successful_rules,
            'success_rate': successful_rules / total_rules if total_rules > 0 else 0
        }
    
    def close(self):
        """关闭资源"""
        self.analyzer.close()


def main():
    """测试智能规则管理器"""
    manager = SmartRuleManager()
    
    # 测试URL
    test_url = "https://www.577ff.cfd/book/131682/"
    
    print("万卷书虫 3.0 - 智能规则管理器测试")
    print("=" * 60)
    
    # 分析和测试
    result = manager.analyze_and_test_url(test_url, "测试规则")
    
    if result['success']:
        print("✅ 分析和测试成功!")
        print(f"规则名称: {result['rule_name']}")
        print(f"页面类型: {result['analysis']['type']}")
        print(f"测试成功率: {result['test_result']['success_rate']:.1%}")
        
        # 保存规则
        if manager.save_rule(result['rule_name'], result['rule'], result['test_result']):
            print("✅ 规则保存成功")
    else:
        print(f"❌ 分析或测试失败: {result['message']}")
    
    # 列出所有规则
    print("\n📋 当前规则列表:")
    rules = manager.list_rules()
    for rule_info in rules:
        print(f"  - {rule_info['name']}: {rule_info['site_name']} ({rule_info['type']})")
    
    # 统计信息
    stats = manager.get_rule_statistics()
    print(f"\n📊 规则统计:")
    print(f"  总规则数: {stats['total_rules']}")
    print(f"  活跃规则: {stats['active_rules']}")
    print(f"  成功规则: {stats['successful_rules']}")
    print(f"  整体成功率: {stats['success_rate']:.1%}")
    
    manager.close()


if __name__ == "__main__":
    main()