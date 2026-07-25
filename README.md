# privasort

**用本地视觉模型给敏感文件自动分类——内容从不离开你的电脑。**

把一堆证件、证书、成绩单、录取信……自动归类到对应文件夹。和普通"AI 整理"不同的是：**privasort 只输出"这是什么类型"，连一个字的敏感内容都不会输出**——身份证号、姓名、银行账号在解码层就被锁死，无法泄露。

适合整理申请材料、个人证件、报税单据等隐私文件，完全不依赖云端。

---

## 它怎么保证不泄露？

三层防护，任意一层失效另外两层仍能兜住：

| 层 | 机制 | 作用 |
|---|---|---|
| ① **结构化输出** | 给本地模型一个 JSON Schema，`category` 字段限定为固定枚举 | 解码器每一步只允许产出能让结果仍合法的 token——**证件号那些数字在数学上无法被生成**，不是靠模型"自觉" |
| ② **token 截断** | `num_predict` 限制最多产出 ~12 个 token | 即便 schema 被绕过也立刻截断 |
| ③ **白名单过滤** | 拿到结果先过类别白名单，不在表内一律标 `其他` | 非法输出绝不回传给调用方 |

> 敏感图像的像素只在本机内流动：文件 → 本地转图（`pdftoppm`/`sips`/`soffice`）→ 本地 Ollama → 只回一个类别标签。可以放心配合 Claude Code / 任何云端 agent 使用：云端只看到"身份证""成绩单"这种零信息量的标签。

---

## 安装

```bash
# 1) 装本地模型服务 + 拉一个视觉模型
brew install ollama
brew services start ollama
ollama pull qwen2.5vl:7b

# 2) 装格式转换工具（PDF / HEIC / Office 文档支持）
brew install poppler            # 提供 pdftoppm
brew install --cask libreoffice # 提供 soffice（要分类 docx/xlsx/pptx 才需要）

# 3) 拿到本仓库（暂时）
git clone https://github.com/<your-account>/privasort.git
```

> 纯 Python 标准库实现，**无需 `pip install` 任何包**。Python ≥ 3.9。

---

## 使用

```bash
# 预览（默认 dry-run，只打印分类结果，不动文件）
python -m privasort ~/Documents/我的材料

# 满意后，加 --apply 真正归类（按类别建子文件夹、移动）
python -m privasort ~/Documents/我的材料 --apply

# 递归子目录 / 换更强的模型
python -m privasort ~/Documents/我的材料 -r --apply -m gemma3:12b
```

输出示例：
```
🔍 DRY-RUN（只打印，不移动文件）。确认无误后加 --apply 真正执行。

   身份证.png                        -> 身份证
   毕业证.jpg                        -> 毕业证
   Bachelor Transcript_page-0001.jpg -> 成绩单
   scholarship_award.pdf             -> 奖学金证书
   referee_report_Lin.docx           -> 推荐信

共 5 个待归类。以上为预览，未改动任何文件。
```

同名文件冲突时自动加 `_1`/`_2` 后缀，**绝不覆盖**。

---

## 支持的文件类型

| 类型 | 扩展名 | 转换方式 |
|---|---|---|
| 图片 | jpg / png / webp / bmp / heic … | 直接喂模型（HEIC 由 `sips` 转 PNG） |
| PDF | pdf | `pdftoppm` 取首页转图 |
| Office | docx / xlsx / pptx | `soffice` 转 PDF 再转首页图 |
| 跳过 | md / txt / zip / 7z / 视频等 | 标记跳过，不分类 |

默认类别见 [`privasort/categories.py`](privasort/categories.py)，涵盖身份证、护照、毕业证、学位证、成绩单、录取通知、奖学金、推荐信、个人陈述、研究计划、简历、论文、财务证明、签证等 20+ 类，可在文件里直接改。

---

## 常见问题

**准确率怎么样？** 默认 `qwen2.5vl:7b` 在真实材料上约 90%+。换 `gemma3:12b` 或 `minicpm-v` 通常更准（更慢、更吃内存）。类别描述写得越准，准确率越高。

**会改我的原文件吗？** dry-run 绝不改；`--apply` 只**移动**文件到分类子文件夹，不修改内容，不覆盖同名。

**能配合 Claude Code 用吗？** 这正是它的设计目的。让 Claude Code 调 `privasort` 做分类，云端只收到类别标签，敏感图像不经 Claude。

---

## License

MIT
