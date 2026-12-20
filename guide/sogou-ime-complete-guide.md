# 搜狗输入法词库 (`.scel`)、自定义短语 (`Phrases.ini`) 与跨平台排障完全技术手册

![License](https://img.shields.io/badge/License-MIT-ea4c1d?style=flat-square)
![Scope](https://img.shields.io/badge/OS-Win11%20%7C%20macOS%20%7C%20Linux%20%7C%20iOS%20%7C%20Android-334155?style=flat-square)
![Tool](https://img.shields.io/badge/Toolkit-Offline%20Web%20%2B%20Python%203%20CLI-15803d?style=flat-square)

> [!TIP]
> **在线交互阅读版**：推荐打开本仓库 GitHub Pages 中的 [`docs/index.html`](../docs/index.html)（内置可点击的 `.scel` 十六进制内存图谱、动态时间宏实时试验台与症状排障筛选）及离线工具箱 [`docs/tool.html`](../docs/tool.html)。
>
> - **零依赖 Python CLI**：[`src/sogou_dict_kit.py`](../src/sogou_dict_kit.py)（纯标准库，免 `pip` 安装）
> - **配套中文图文知识库**：[搜狗输入法下载与使用知识库 (hz-sogou.com)](https://hz-sogou.com/)

---

## 1. 为什么需要一份跨平台输入法数据手册

对每天输入数千字的开发者、文字工作者与行业从业者而言，真正不可替代的不是输入法客户端，而是长期沉淀的三大数据资产：**行业细胞词库（`.scel`）**、**自定义短语表（`Phrases.ini`）**与**个人词频习惯**。

换机、重装系统或在 Windows / macOS / Linux / 手机之间切换时，最常踩的坑是：
1. 不清楚配置和词库的物理路径，重装后个人短语直接清空；
2. 想把搜狗词库迁移到 Windows 原生微软拼音、Rime（小狼毫/鼠须管）或 macOS 文本替换，却卡在专有二进制格式（`.scel`、`mschxudp .dat`）与字符编码（UTF-16LE / UTF-8 无 BOM / GBK）上；
3. 遇到打不出中文、Win11 卡顿或快捷键冲突时盲目卸载重装，反而破坏已有词库。

---

## 2. 全平台配置文件与词库物理路径速查表

| 操作系统 | 核心配置与词库目录 | 主要文件 | 备份与迁移要点 |
| :--- | :--- | :--- | :--- |
| **Windows 11 / 10** | `%APPDATA%\SogouPY\`<br>`%LOCALAPPDATA%\SogouPY\` | `Phrases.ini`（自定义短语）<br>`sgim_ext.bin`（细胞词库）<br>`env.ini`（外观与按键设置） | 支持账号云同步，也可在「属性设置 → 词库」手动导出；迁移微软拼音可用本工具封装 `.dat` |
| **macOS** | `~/Library/Application Support/Sogou/`<br>`~/Library/Preferences/com.sogou.inputmethod.*` | 用户词库、短语配置与皮肤缓存 | 需在「系统设置 → 键盘 → 输入法」手动启用；迁移原生系统可导出 `.plist` 拖入「文本替换」 |
| **Linux (Ubuntu / Deepin)** | `~/.config/sogoupinyin/`<br>`~/.config/fcitx/` | Fcitx 框架与个人词库配置 | 需确认 `fcitx` 与 `ibus` 无冲突及 `GTK_IM_MODULE` / `QT_IM_MODULE` 环境变量 |
| **iOS / iPadOS** | 系统沙盒隔离 | 账号云端同步 | 关闭「允许完全访问」即可物理断网隔离；同步词库时可临时打开，完成后再关闭 |
| **Android / HarmonyOS** | 应用私有存储区 | 账号云端词库、短语与皮肤 | 在系统权限管理中关闭位置、通讯录等无关权限，按需保留语音麦克风权限 |

---

## 3. 搜狗细胞词库（`.scel`）二进制格式规范

`.scel` 文件采用**小端序（Little-Endian）**存储整数、**UTF-16LE** 存储文本。需要按行业检索词库或在客户端内挂载管理，可参考 [25 大行业细胞词库分类指南](https://hz-sogou.com/ciku/) 与 [细胞词库导入导出图文教程](https://hz-sogou.com/gu/ciku-guanli)。

```mermaid
flowchart LR
    H0["0x0000–0x012F<br/>文件头魔数 (304 B)<br/>40 15 00 00"] --> H1["0x0130–0x053F<br/>词库名 + 分类 (1040 B)<br/>UTF-16LE"]
    H1 --> H2["0x0540–0x153F<br/>描述 + 示例词 (4096 B)<br/>UTF-16LE"]
    H2 --> PY["0x1540–0x2627<br/>全局拼音索引表 (4328 B)<br/>Magic 9D 01 00 00"]
    PY --> WD["0x2628–EOF<br/>同音词组数据区 (变长)<br/>same_count + py_ids + words"]

    style PY fill:#ede9fe,stroke:#7c3aed,color:#4c1d95
    style WD fill:#fff3ee,stroke:#ea4c1d,color:#9a3412
```

### 3.1 二进制偏移总表

| 十六进制偏移 | 长度 | 区块 | 说明 |
| :--- | :--- | :--- | :--- |
| `0x0000 – 0x012F` | 304 B | 文件头魔数 | 前 4 字节固定 `40 15 00 00`，紧接 `44 43 53 01` |
| `0x0130 – 0x0337` | 520 B | 词库名称 | `0x0000` 终止的 UTF-16LE 字符串 |
| `0x0338 – 0x053F` | 520 B | 词库分类 | UTF-16LE 字符串 |
| `0x0540 – 0x0D3F` | 2048 B | 词库描述 | UTF-16LE 说明文本 |
| `0x0D40 – 0x153F` | 2048 B | 示例词条 | UTF-16LE 示例文本 |
| `0x1540 – 0x2627` | 4328 B | **全局拼音索引表** | 前 4 字节魔数 `9D 01 00 00`，循环 `[uint16 索引][uint16 字节长][UTF-16LE 拼音]` |
| `0x2628 – EOF` | 变长 | **中文词组数据区** | 按同音词组块顺序存储 |

### 3.2 `0x2628` 词组块读取步骤

每个同音词组块结构为：
1. `same_count (uint16)`：同音词个数；
2. `py_bytes_len (uint16)`：拼音索引数组总字节数（每 2 字节为一个 `uint16`，查 `0x1540` 拼音表）；
3. 重复 `same_count` 次：`word_len (uint16)` + `UTF-16LE 词条` + `ext_len (uint16, 常为 10)` + `ext_data`（前 2 字节为 `uint16` 词频权重）。

<details>
<summary>展开查看 30 行零依赖 Python 3 极简解码代码</summary>

```python
import struct

def read_scel_words(path: str):
    data = open(path, "rb").read()
    assert data[:4] == b"\x40\x15\x00\x00", "Not a valid .scel file"
    pos, py_map = 0x1544, {}
    while pos + 4 <= 0x2628:
        idx, n = struct.unpack_from("<HH", data, pos)
        pos += 4
        if n == 0 or pos + n > 0x2628:
            break
        py_map[idx] = data[pos:pos+n].decode("utf-16le", errors="ignore")
        pos += n
    pos, out = 0x2628, []
    while pos + 4 <= len(data):
        same, py_len = struct.unpack_from("<HH", data, pos)
        pos += 4
        if same == 0 or pos + py_len > len(data):
            break
        syls = [py_map.get(struct.unpack_from("<H", data, pos + i)[0], "") for i in range(0, py_len, 2)]
        pos += py_len
        for _ in range(same):
            wlen = struct.unpack_from("<H", data, pos)[0]; pos += 2
            word = data[pos:pos+wlen].decode("utf-16le", errors="ignore"); pos += wlen
            elen = struct.unpack_from("<H", data, pos)[0]; pos += 2
            freq = struct.unpack_from("<H", data, pos)[0] if elen >= 2 else 1
            pos += elen
            out.append((word, "'".join(syls), freq))
    return out
```

</details>

完整可运行的无依赖解析与生成实现见本仓库 [`src/sogou_dict_kit.py`](../src/sogou_dict_kit.py)。

---

## 4. `Phrases.ini` 自定义短语语法与动态时间宏

客户端配置入口与同步说明可参考 [搜狗输入法自定义短语设置指南](https://hz-sogou.com/setup/duanyu)。

### 4.1 基础语法

```ini
; 分号开头为注释
; 单行短语：触发缩写,候选位置(1-9)=短语内容
gst,1=git status -sb
jt,1=→
jt,2=⇒

; 多行短语：等号右侧留空，下一行开始写多行正文
zb,1=
【本周进展】
1. 
【下周计划】
1. 
```

### 4.2 动态时间宏速查表（短语内容以 `#` 开头）

| 宏变量 | 示例 | 含义 | 宏变量 | 示例 | 含义 |
| :--- | :--- | :--- | :--- | :--- | :--- |
| `$year` | `2026` | 4 位年份 | `$year_cn` | `二〇二六` | 中文数字年份 |
| `$year_yy` | `26` | 2 位年份 | `$month_cn` | `十二` | 中文月份 |
| `$month` / `$month_mm` | `6` / `06` | 月份（不补零/补零） | `$day_cn` | `二十` | 中文日期 |
| `$day` / `$day_dd` | `5` / `05` | 日期（不补零/补零） | `$weekday_cn` | `日` | 中文星期 |
| `$fullhour` | `16` | 24 小时制小时 | `$halfhour` / `$ampm` | `04` / `PM` | 12 小时制与上下午 |
| `$minute` / `$second` | `45` / `08` | 分 / 秒 | `$lunaryear` 等 | 农历干支 | 含 `$lunarmonth` / `$lunarday` |

> [!WARNING]
> **避坑提示**：同一组 `缩写 + 候选位`（如两条均为 `rq,1=`）会产生静默覆盖，后一条会吞掉前一条；Windows 旧版记事本保存 UTF-8 带 BOM 时偶发首行失效。导入前建议运行 `python src/sogou_dict_kit.py check-phrases Phrases.ini` 提前体检。

---

## 5. 四大主流输入法无损互转指南

```mermaid
flowchart LR
    SG["搜狗 .scel / Phrases.ini"] <--> IR["sogou-dict-kit 统一词条模型"]
    IR <--> MS["微软拼音 .dat (mschxudp)"]
    IR --> RM["Rime .dict.yaml (UTF-8 无 BOM)"]
    IR --> MC["macOS .plist (文本替换)"]
    IR --> TX["TXT / CSV / JSON"]
```

| 输入法 | 格式 | 底层规范要点 |
| :--- | :--- | :--- |
| **搜狗输入法** | `.scel` / `Phrases.ini` | UTF-16LE 二进制词库 / 纯文本 INI，支持多行短语与动态时间宏 |
| **Windows 微软拼音** | `.dat` (`mschxudp`) | 64 字节头 (`mschxudp`) + `uint32` 偏移表 + UTF-16LE 记录（记录头 `+0x06` 存候选位、`+0x07` 为 `0x06`），仅支持单行纯字母缩写 |
| **Rime（小狼毫/鼠须管）** | `.dict.yaml` | YAML 头 + `词条<Tab>空格分词拼音<Tab>词频`，必须 **UTF-8 无 BOM**，改后须重新部署 |
| **macOS 原生系统** | `.plist` | Apple Property List XML，直接拖入「系统设置 → 键盘 → 文本替换」即可跨 iCloud 同步 |

### CLI 一键转换命令示例

```bash
# 查看词库信息与前 10 条预览
python src/sogou_dict_kit.py inspect samples/sample_tech.scel --limit 10

# 搜狗 .scel -> Windows 10/11 微软拼音 .dat
python src/sogou_dict_kit.py convert samples/sample_tech.scel -o out/ms.dat --to mspinyin

# 搜狗 .scel -> Rime .dict.yaml
python src/sogou_dict_kit.py convert samples/sample_tech.scel -o out/tech.dict.yaml --to rime --min-len 2

# 微软拼音 .dat -> 搜狗 Phrases.ini（双向无损）
python src/sogou_dict_kit.py convert out/ms.dat -o out/Phrases.ini --to phrases

# 体检 Phrases.ini 冲突与宏变量拼写
python src/sogou_dict_kit.py check-phrases samples/sample_phrases.ini
```

---

## 6. Win11 / macOS 高频故障工程化排障树

```mermaid
flowchart TD
    S["输入法异常"] --> Q1{"在系统自带记事本里<br/>能否打出中文？"}
    Q1 -- "记事本正常，仅单软件/游戏异常" --> A1["游戏切无边框窗口 / 关闭第三方帧率浮窗<br/>核对 IDE 快捷键是否抢占 Ctrl+Shift+F"]
    Q1 -- "全系统均打不出中文" --> A2["Win+R 运行 ctfmon.exe 拉起 TSF 文本服务<br/>macOS 前往「系统设置 → 键盘 → 输入法」核对输入源"]
    Q1 -- "能打字但明显卡顿/延迟" --> A3["切回静态默认皮肤 + 临时关云输入对比延迟<br/>停用超大冗余细胞词库并清理缓存"]
```

| 症状 | 高频根因 | 排查与恢复步骤 |
| :--- | :--- | :--- |
| **打不出中文 / 只能打英文** | 误切 `Shift`/`Caps Lock`、单游戏拦截 TSF、`ctfmon.exe` 未启动 | 先在系统记事本区分全局还是单软件；Win+R 执行 `ctfmon.exe`；游戏改无边框窗口。详见 [打不出中文全步骤排查](https://hz-sogou.com/fix/zhongwen) |
| **Win11 卡顿或候选框延迟** | 云输入网络阻塞、动态皮肤渲染开销或细胞词库挂载过多 | 切回默认静态皮肤、临时关闭云输入对比延迟、精简不常用细胞词库与缓存 |
| **属性设置打不开 / 状态栏消失** | 状态栏隐藏、高 DPI 坐标越界或进程假死 | 结束异常进程后重新切出中文状态，从开始菜单打开属性设置勾选「显示状态栏」 |
| **快捷键失效或与编辑器冲突** | 被系统热键、VS Code、微信或截图工具抢占 | 在「属性设置 → 按键」关闭不常用的简繁（`Ctrl+Shift+F`）及全半角热键 |
| **macOS 安装后切不出来** | 未在「系统设置 → 键盘 → 输入法」手动添加输入源 | 手动添加输入源并用 `Control + 空格` 切换；异常时重启输入法进程或注销重登 |

---

## 7. 安装包安全核验与清爽设置底线

> [!IMPORTANT]
> 切勿从第三方下载器获取二次打包安装包。下载原版程序后右键「属性 → 数字签名」核对签发主体；若系统 SmartScreen 或安全软件明确告警拦截，**应立即中止安装并删除文件**，绝不强行放行未知来源修改包。

1. **只走官方原版源**：各平台官方入口可参考 [全平台官方安装源汇总](https://hz-sogou.com/download)。
2. **安装过程留意附加勾选项**：展开自定义安装，按需取消勾选附带推广项。
3. **装完关闭推荐开关**：进入「属性设置 → 高级/外观」，按需关闭每日新词、皮肤推荐与热点弹窗即可长期保持清爽。

---

## 8. 延伸参考

- [搜狗输入法下载中心（hz-sogou.com）](https://hz-sogou.com/) — 全平台安装指引与多端使用知识库
- [细胞词库分类指南](https://hz-sogou.com/ciku/) — 25 大行业专业词库挂载说明
- [帮助中心（200+ 篇图文排障）](https://hz-sogou.com/help/) — 拼音/五笔/双拼、皮肤、隐私权限与多端兼容教程
