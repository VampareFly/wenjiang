#!/usr/bin/env python3
import json
import re
import subprocess
from pathlib import Path

PROJECT_ROOT = Path('/Users/parkerpan/Desktop/wenjiang')

def parse_cover_prompt(path):
    text = Path(path).read_text(encoding='utf-8')
    sections = {}
    
    m_cover = re.search(r'# 封面图提示词\s+## 英文提示词[^\n]*\n(.*?)(?=\n## 中文说明|\n---)', text, re.DOTALL)
    if m_cover:
        sections['cover'] = m_cover.group(1).strip()
        
    for m in re.finditer(r'## 【(配图\d+)：[^】]+】\s+### 英文提示词[^\n]*\n(.*?)(?=\n### 中文说明|\n---)', text, re.DOTALL):
        sections[m.group(1)] = m.group(2).strip()
        
    for m in re.finditer(r'## 【头条封面(\d)：[^】]+】\s+### 英文提示词[^\n]*\n(.*?)(?=\n### 中文说明|\n---|\Z)', text, re.DOTALL):
        sections[f'toutiao{m.group(1)}'] = m.group(2).strip()
        
    return sections

articles = [
    PROJECT_ROOT / 'articles/20261123-102658',
    PROJECT_ROOT / 'articles/20261123-102721',
]

tasks = []
for art_dir in articles:
    prompts = parse_cover_prompt(art_dir / 'cover_prompt.md')
    
    # 1. cover_raw
    tasks.append({
        'id': f'{art_dir.name}_cover_raw',
        'provider': 'codex-cli',
        'ar': '16:9',
        'image': str(art_dir / 'cover_raw.png'),
        'prompt': prompts['cover']
    })
    
    # 2. 配图1..3
    for i in (1, 2, 3):
        k = f'配图{i}'
        tasks.append({
            'id': f'{art_dir.name}_{k}',
            'provider': 'codex-cli',
            'ar': '16:9',
            'image': str(art_dir / f'{k}.png'),
            'prompt': prompts[k]
        })
        
    # 3. 头条封面1..3
    for i in (1, 2, 3):
        k = f'toutiao{i}'
        tasks.append({
            'id': f'{art_dir.name}_toutiao_{i}',
            'provider': 'codex-cli',
            'ar': '16:9',
            'image': str(art_dir / f'toutiao-cover-{i}.png'),
            'prompt': prompts[k]
        })

batch_file = PROJECT_ROOT / 'scratch/batch_20261123.json'
with open(batch_file, 'w', encoding='utf-8') as f:
    json.dump({'jobs': 1, 'tasks': tasks}, f, ensure_ascii=False, indent=2)

print(f'Batch file generated with {len(tasks)} tasks: {batch_file}')
