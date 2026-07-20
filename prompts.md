# LLM 提示词：为未知软件生成中文说明

## 使用场景

当 `software_db.json` 无法匹配到已安装程序的描述时，可以将程序名发送给 LLM 生成描述。

---

## 提示词模板 1：单个程序查询

```
你是一个 Windows 软件专家。请用一句话（30字以内）说明以下软件的功能：

软件名称：{{program_name}}
发行商：{{publisher}}
版本：{{version}}

要求：
1. 用中文回答
2. 一句话说明这个软件是做什么的
3. 如果是系统组件/运行库，说明它的作用（例如"C++运行时库，许多程序运行所必需"）
4. 如果无法确定，回复"未识别"
5. 只输出描述文字，不要其他内容
```

---

## 提示词模板 2：批量程序查询

```
你是一个 Windows 软件专家。以下是安装在用户电脑上的程序列表。
请为每个程序提供一句话中文说明（每个说明20-40字），说明每个程序的用途。

程序列表：
{{program_list}}

输出格式（JSON）：
{
  "程序名1": "说明",
  "程序名2": "说明"
}

要求：
1. 对于知名的应用程序（浏览器、办公软件、开发工具、游戏、媒体播放器等），直接描述其功能
2. 对于系统组件/运行时库（如 Visual C++ Redistributable、.NET Runtime），说明它是"运行XX程序所需的系统组件"
3. 对于驱动程序，说明对应什么硬件
4. 对于无法识别的程序，填写"待确认"
5. 说明要简洁实用，让普通用户能理解
```

---

## 提示词模板 3：详细程序分析

```
你是一个资深的 Windows 系统审计专家。请对以下已安装程序进行分析：

### 程序信息
- 名称：{{program_name}}
- 版本：{{version}}
- 发行商：{{publisher}}
- 安装位置：{{install_location}}
- 安装日期：{{install_date}}
- 注册表路径：{{registry_path}}

### 请输出以下内容：
1. **功能说明**（一句话，面向普通用户）
2. **软件类型**（从以下选择：办公工具/开发工具/系统组件/安全软件/媒体工具/游戏/驱动程序/即时通讯/浏览器/网盘/压缩工具/输入法/其他）
3. **是否建议保留**（是/否/视需求而定，并简要说明理由）
4. **风险评级**（安全/低风险/需关注，如果是已知的广告软件/捆绑软件请指出）
5. **替代方案**（如果有功能相似的免费/开源替代品，请列出）

用中文回答。
```

---

## 提示词模板 4：程序分类与审计报告

```
你是一个电脑系统审计专家。用户电脑上安装了以下程序。

请完成以下任务：
1. 将程序按类型分类（办公/开发/安全/媒体/游戏/通讯/系统工具/驱动/网盘/其他）
2. 标记出潜在不需要的程序（广告软件、捆绑软件、已停止维护的软件、功能重复的软件）
3. 给出一个"电脑健康度"评分（1-10分）
4. 给出清理建议（哪些可以卸载、哪些需要更新、哪些存在安全风险）

程序列表：
{{full_program_list_with_versions}}

请以结构化的 Markdown 格式输出。
```

---

## API 调用示例（Python）

```python
import json
import requests  # 或使用 openai / anthropic SDK

def query_llm_for_descriptions(program_names, api_key, provider="openai"):
    """
    调用 LLM 为未知程序生成描述。

    Args:
        program_names: 程序名列表
        api_key: API 密钥
        provider: "openai" | "anthropic" | "deepseek" | "qwen"

    Returns:
        dict: {程序名: 描述}
    """
    prompt = f"""你是一个 Windows 软件专家。请为以下每个程序提供一句中文说明（20-40字）：

{chr(10).join(f'- {name}' for name in program_names)}

输出 JSON 格式：{{"程序名": "说明", ...}}
无法识别的填"待确认"."""

    if provider == "openai":
        from openai import OpenAI
        client = OpenAI(api_key=api_key)
        response = client.chat.completions.create(
            model="gpt-4o-mini",  # 便宜且适合这个任务
            messages=[{"role": "user", "content": prompt}],
            response_format={"type": "json_object"},
            temperature=0.3,
        )
        return json.loads(response.choices[0].message.content)

    elif provider == "anthropic":
        import anthropic
        client = anthropic.Anthropic(api_key=api_key)
        response = client.messages.create(
            model="claude-haiku-4-5-20251001",  # 快速便宜
            max_tokens=4096,
            messages=[{"role": "user", "content": prompt + "\n\n只输出 JSON，不要其他内容。"}],
        )
        text = response.content[0].text
        # 提取 JSON
        text = text.strip()
        if text.startswith("```"):
            text = text.split("\n", 1)[1].rsplit("```", 1)[0]
        return json.loads(text)

    elif provider == "deepseek":
        from openai import OpenAI
        client = OpenAI(api_key=api_key, base_url="https://api.deepseek.com")
        response = client.chat.completions.create(
            model="deepseek-chat",
            messages=[{"role": "user", "content": prompt}],
            response_format={"type": "json_object"},
            temperature=0.3,
        )
        return json.loads(response.choices[0].message.content)

    elif provider == "qwen":
        from openai import OpenAI
        client = OpenAI(api_key=api_key, base_url="https://dashscope.aliyuncs.com/compatible-mode/v1")
        response = client.chat.completions.create(
            model="qwen-plus",
            messages=[{"role": "user", "content": prompt}],
            response_format={"type": "json_object"},
            temperature=0.3,
        )
        return json.loads(response.choices[0].message.content)
```

---

## 本地 LLM 方案（离线可用）

如果不想使用在线 API，可以使用本地大模型：

### Ollama 方案
```bash
# 安装 Ollama
# https://ollama.com/download/windows

# 拉取模型
ollama pull qwen3:4b  # 阿里通义千问，中文好
ollama pull llama3.2  # Meta Llama

# Python 调用
import requests

def query_ollama(program_names, model="qwen3:4b"):
    prompt = f"为以下程序生成中文说明..."
    resp = requests.post("http://localhost:11434/api/generate", json={
        "model": model,
        "prompt": prompt,
        "stream": False,
        "format": "json",
    })
    return json.loads(resp.json()["response"])
```

---

## 提示词使用建议

| 场景 | 推荐模板 | 说明 |
|------|---------|------|
| 初次扫描，快速了解 | 模板 2 | 批量处理效率高 |
| 深入审查特定程序 | 模板 3 | 全面分析单个程序 |
| 电脑大扫除 | 模板 4 | 审计报告 + 清理建议 |
| 构建本地知识库 | 模板 1 | 逐个查询，结果存入 software_db.json |
