"""文档分类类别表。

每个类别带一句中文描述，会拼进给视觉模型的提示词里，用来提升分类准确率。
键名即 constrained-output 的 enum 取值——模型只能输出这些字符串之一，
任何超出此列表的内容（姓名、证件号、日期等）在解码层就被拦截。
"""

CATEGORIES = {
    "身份证": "中国大陆居民身份证（正面/反面）",
    "护照": "护照信息页 / passport",
    "户口本": "居民户口簿",
    "驾驶证": "机动车驾驶证",
    "港澳台通行证": "往来港澳/台湾通行证",
    "签证": "签证、入境许可、visa、landing slip、过关小票",
    "毕业证": "毕业证书 / graduation certificate / diploma，包括毕业公证件(notary/notarized)、学历电子注册备案表、学信网验证报告",
    "学位证": "学位证书 / degree certificate",
    "成绩单": "在校成绩单 / transcript",
    "语言成绩单": "雅思/托福/四六级/GRE 等语言或标准化考试成绩单",
    "录取通知书": "正式录取信，标题明确含 admission offer/录取/录用，且列出被录取的专业或项目。注意：单列奖学金、申请表、缴费凭证都不算",
    "奖学金证书": "专门通知获得奖学金/fellowship 的信件，含奖学金名称或金额（如 scholarship award/HKPFS/全额奖学金），不是普通录取信",
    "奖状荣誉证书": "荣誉证书、奖状、获奖证书、称号授予",
    "竞赛证书": "学科/科技/体育等竞赛获奖证书",
    "志愿服务证书": "志愿者服务证书、星级志愿者",
    "推荐信": "recommendation letter / referee report / 推荐信、评价表",
    "个人陈述": "personal statement / PS / 求学动机信",
    "研究计划": "research proposal / RP / 研究计划",
    "简历": "CV / resume / 简历",
    "论文": "学术论文 / paper / publication / 会议海报",
    "财务证明": "缴费凭证/收据(payment accepted/receipt)、银行存款证明、收入证明等财务材料——出现 payment/缴费/收据/金额/银行 即归此类，不要归录取通知书",
    "证件照": "标准证件照 / 头照 /登记照",
    "账号密码": "网页/App/系统截图，主要内容是登录账号、密码、验证码、网申系统账号等凭据信息",
    "申请表": "申请人填写的表格或信息登记表，含大量填写栏、勾选项、表格行（区别于正式录取信）",
    "培训结业证": "培训/课程/夏令营结业证书",
    "其他": "无法归入以上任何类别",
}

# 受支持的取值集合（白名单兜底用）
ALLOWED = tuple(CATEGORIES.keys())


def schema():
    """返回 Ollama format 字段使用的 JSON Schema。

    关键点：category 字段是 enum，解码器在每一步只允许产出能让最终结果
    仍符合 schema 的 token——所以模型物理上无法输出证件号等任意字符串。
    """
    return {
        "type": "object",
        "properties": {
            "category": {"type": "string", "enum": list(ALLOWED)},
        },
        "required": ["category"],
        "additionalProperties": False,
    }


def system_prompt():
    desc = "\n".join(f"- {k}：{v}" for k, v in CATEGORIES.items())
    return (
        "你是一个【文件类型分类器】。你的唯一任务是判断这张图片属于下列哪个类别。\n"
        "类别清单：\n" + desc + "\n\n"
        "【隐私铁律】绝对禁止输出、复述、摘抄图片里的任何具体内容——"
        "包括但不限于：姓名、身份证号、护照号、证件号、学号、生日、地址、"
        "电话、银行账号、金额、密码、日期数字。你只能、必须只输出类别名。\n"
        "只能从上面的清单里选一个最贴近的类别；拿不准就输出「其他」。\n"
        "【判别优先级】看到奖学金/金额/fellowship → 奖学金证书；看到填写表格/勾选项 → 申请表；"
        "看到缴费/金额/银行 → 财务证明；看到登录账号密码/二维码 → 账号密码；"
        "只有明确写「录取/admission offer/录取专业」时才归 录取通知书。"
    )
