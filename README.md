<div align="center">

<img src="./docs/favicon.svg" alt="sogou-dict-kit logo" width="68" height="68" />

# sogou-dict-kit

**零依赖的搜狗输入法词库 (`.scel` / `Phrases.ini`) 跨平台转换工具箱 & 全平台数据规范手册**

![License](https://img.shields.io/badge/License-MIT-ea4c1d?style=flat-square)
![Python](https://img.shields.io/badge/Python-3.8%2B%20Zero%20Deps-2563eb?style=flat-square)
![Offline Web](https://img.shields.io/badge/Web%20Tool-100%25%20Local%20Offline-15803d?style=flat-square)
![Formats](https://img.shields.io/badge/Formats-.scel%20%7C%20.dat%20%7C%20.ini%20%7C%20Rime%20%7C%20Fcitx5%20%7C%20.plist-475569?style=flat-square)

[在线交互技术手册](https://yuchenzhul9205-lab.github.io/sogou-dict-kit/) · [浏览器离线工具箱](https://yuchenzhul9205-lab.github.io/sogou-dict-kit/tool.html) · [10 页技术幻灯片](https://yuchenzhul9205-lab.github.io/sogou-dict-kit/slides.html) · [Markdown 完整手册](./guide/sogou-ime-complete-guide.md) · [配套中文知识库](https://hz-sogou.com/)

</div>

---

> [!TIP]
> **隐私与安全承诺**：本项目提供的浏览器工具页（`docs/tool.html`）与 Python CLI（`src/sogou_dict_kit.py`）均 **100% 在本地运行**，不依赖云端 API，不会上传你的个人词库、邮箱地址或自定义短语。

## 界面预览

| 交互式技术手册（GitHub Pages `docs/index.html`） | 浏览器离线转换工具箱（`docs/tool.html`） |
| :---: | :---: |
| ![交互式技术手册预览](./docs/assets/preview-guide.png) | ![离线工具箱预览](./docs/assets/preview-tool.png) |

---

## 格式互转架构

```mermaid
flowchart LR
    A["搜狗细胞词库 (.scel)<br/>Little-Endian · UTF-16LE"] --> C["sogou-dict-kit 核心引擎<br/>统一词条模型 · 词频保留 · 冲突体检"]
    B["搜狗自定义短语 (Phrases.ini)<br/>单行 / 多行 + 19 个动态时间宏"] <--> C
    C <--> D["Windows 10/11 微软拼音 (.dat)<br/>mschxudp 二进制双向读写"]
    C --> E["Rime 小狼毫/鼠须管 (.dict.yaml)<br/>UTF-8 无 BOM · 带词频权重"]
    C --> F["macOS 文本替换 (.plist)<br/>拖入系统设置 · iCloud 同步"]
    C --> G["通用数据导出<br/>TXT / CSV / JSON"]

    style C fill:#ea4c1d,stroke:#be330d,color:#ffffff
```

---

## 核心功能矩阵

| 功能 | 浏览器离线版 (`docs/tool.html`) | Python CLI (`src/sogou_dict_kit.py`) |
| :--- | :---: | :---: |
| 搜狗细胞词库 `.scel` 二进制解析（UTF-16LE） | ✅ 拖拽即解 | ✅ `inspect` / `convert` |
| 生成标准 `.scel` 二进制示例 / 打包词库 | ✅ 一键生成下载 | ✅ `make-sample-scel` |
| Windows 10/11 微软拼音 `.dat` (`mschxudp`) 双向读写 | ✅ 导出 + 反向解析 | ✅ `--to mspinyin` / 自动识别读取 |
| 搜狗 `Phrases.ini` 单行/多行解析与冲突体检 | ✅ 实时高亮告警 | ✅ `check-phrases` |
| 搜狗 `#` 动态时间宏实时预览（`$year` / `$weekday_cn` 等） | ✅ 按本机时钟实时展开 | ✅ 宏拼写静态校验 |
| 导出 Rime `.dict.yaml`（UTF-8 无 BOM） | ✅ | ✅ `--to rime` |
| 导出 Linux Fcitx5 `libime_pinyindict` 词典源（`.txt` → `.dict`） | ✅ | ✅ `--to fcitx5` |
| 导出 macOS 文本替换 `.plist` | ✅ | ✅ `--to macos-plist` |
| 导出纯文本 `.txt`（3 种模板）/ `.csv` / `.json` | ✅ | ✅ `--to txt/csv/json` |
| 多文件合并与词长/词频过滤去重 | ✅ 实时筛选 | ✅ `merge` / `--min-len` / `--min-freq` |

---

## 快速开始（Python 3 零依赖 CLI）

要求：Python 3.8+（纯标准库，无需 `pip install`）。

```bash
# 1. 运行自动化单元测试（验证 .scel / .dat / Phrases.ini / Rime / .plist 闭环互转）
python -m unittest discover -s tests -v

# 2. 解析示例 .scel 细胞词库并预览前 10 条
python src/sogou_dict_kit.py inspect samples/sample_tech.scel --limit 10

# 3. 搜狗 .scel -> Windows 10/11 微软拼音 .dat (mschxudp)
python src/sogou_dict_kit.py convert samples/sample_tech.scel -o out/UserDefinedPhrase.dat --to mspinyin

# 4. 微软拼音 .dat -> 搜狗 Phrases.ini（双向无损）
python src/sogou_dict_kit.py convert out/UserDefinedPhrase.dat -o out/Phrases.ini --to phrases

# 5. 搜狗 .scel -> Rime .dict.yaml / Linux Fcitx5 libime 词典源
python src/sogou_dict_kit.py convert samples/sample_tech.scel -o out/tech.dict.yaml --to rime --min-len 2
python src/sogou_dict_kit.py convert samples/sample_tech.scel -o out/tech_fcitx5.txt --to fcitx5
libime_pinyindict out/tech_fcitx5.txt ~/.local/share/fcitx5/pinyin/dictionaries/tech.dict

# 6. 体检 Phrases.ini（检查候选位冲突与动态时间宏拼写）
python src/sogou_dict_kit.py check-phrases samples/sample_phrases.ini
```

---

## 仓库目录结构

```text
sogou-dict-kit/
├── docs/                                # GitHub Pages 静态发布目录
│   ├── index.html                       # 交互式深度技术手册（含 .scel 内存图谱 & 宏试验台）
│   ├── tool.html                        # 浏览器 100% 本地离线转换工具箱
│   ├── style.css                        # 轻量化工程风样式表
│   ├── favicon.svg                      # 原创 SVG 徽标
│   ├── assets/                          # 文档界面预览图
│   ├── robots.txt
│   └── sitemap.xml
├── guide/
│   └── sogou-ime-complete-guide.md      # 技术手册 Markdown 完整版（含 Mermaid 图表）
├── src/
│   └── sogou_dict_kit.py                # 零依赖 Python 3 CLI 引擎
├── tests/
│   └── test_kit.py                      # 端到端单元测试
├── samples/
│   ├── sample_phrases.ini               # 实战自定义短语模板
│   └── sample_tech.scel                 # 真实二进制 .scel 示例词库
└── LICENSE                              # MIT
```

---

## 配套中文图文知识库与跨平台实测笔记

- [搜狗输入法全平台官方下载核对 (hz-sogou.com/download)](https://hz-sogou.com/download) — Windows / macOS / Linux / iOS 原版来源与数字签名说明
- [25 大行业细胞词库挂载指南 (hz-sogou.com/ciku/)](https://hz-sogou.com/ciku/) — 编程、运维、医学、法律、金融等行业词库目录
- [中文双拼方案键位与记忆口诀 (hz-sogou.com/gu/shuangpin)](https://hz-sogou.com/gu/shuangpin) — 小鹤 / 自然码 / 搜狗 / 微软双拼跨端开启指南
- [Windows / macOS 常见故障排查专栏 (hz-sogou.com/fix/zhongwen)](https://hz-sogou.com/fix/zhongwen) · [macOS 兼容修复](https://hz-sogou.com/fix/macban)
- 延伸社区笔记：[跨平台输入法路径与编码资源库](https://sites.google.com/view/zh-ime-resources-hub) · [Win11/macOS 排障实操手册](https://hk-ime-fix-guide.weebly.com/) · [2026 四大中文输入法实测横评](https://imeworkflow2026.pixnet.net/blog/posts/976304412773465473)

## License

[MIT](./LICENSE) · 本项目为第三方开源工具与技术文档，与软件厂商无隶属关系，相关商标归原权利人所有。
