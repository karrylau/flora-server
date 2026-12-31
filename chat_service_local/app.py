import json
import os
import re
import time
import uuid
from collections import defaultdict
from flask import Flask, jsonify, request
import requests
from dotenv import load_dotenv

load_dotenv()

# Guard against broken host CA bundle environment variables (e.g., stale PostgreSQL path)
for _ca_var in ("CURL_CA_BUNDLE", "REQUESTS_CA_BUNDLE", "SSL_CERT_FILE"):
    _val = os.environ.get(_ca_var)
    if _val and not os.path.exists(_val):
        os.environ.pop(_ca_var, None)
try:
    import certifi
    CA_VERIFY = certifi.where()
except Exception:
    CA_VERIFY = True

app = Flask(__name__)

# Simple in-memory conversation history per (userId, courseId, assistantName)
CONVERSATION_STORE = defaultdict(list)
MAX_HISTORY_TURNS = 10

# Built-in glossary for local demo dictionary lookups
DEMO_GLOSSARY = {
    "renewable": "可再生的（renewable）：指能夠自然補充且不會耗盡的資源，例如太陽能、風能。",
    "renewable energy": "再生能源（renewable energy）：來自太陽、風、水、地熱或生質等可持續自然來源的能源。",
    "fossil fuel": "化石燃料（fossil fuel）：煤、石油與天然氣等不可再生能源，燃燒時會產生大量溫室氣體。",
    "fossil fuels": "化石燃料（fossil fuels）：煤、石油與天然氣等不可再生能源，是全球溫室氣體排放的主要來源。",
    "sustainability": "永續性 / 可持續性（sustainability）：在滿足當代需求的同時，不損害後代滿足其自身需求的能力。",
    "sustainable": "可持續的 / 永續的（sustainable）：兼顧環境保護、社會公平與經濟發展。",
    "carbon": "碳（carbon）：能源與氣候議題中常指二氧化碳（CO2）排放。",
    "emissions": "排放量（emissions）：釋放到大氣中的氣體（如溫室氣體或二氧化碳）。",
    "greenhouse gas": "溫室氣體（greenhouse gas）：會吸收並釋放紅外輻射、造成地球暖化的氣體。",
    "net zero": "淨零排放（net zero）：溫室氣體排放量與清除量相互抵銷，達成淨排放為零。",
    "solar": "太陽能（solar）：利用太陽輻射轉換為熱能或電力的再生能源。",
    "wind": "風能 / 風力（wind）：透過風力渦輪機將風的動能轉換為電能。",
    "scaffolding": "鷹架 / 支架（scaffolding）：在學習過程中提供適時且可逐步撤除的支持，協助學習者達成更高層次的表現。",
    "feedback": "回饋 / 反饋（feedback）：針對學習表現提供的診斷資訊與改進建議。",
    "evaluation": "評量 / 評估（evaluation）：依據標準對作品、論點或證據進行價值判斷。",
    "evaluative judgment": "評價判斷（evaluative judgment）：評估自身與他人作品品質的能力。",
    "self-regulated learning": "自我調節學習（SRL）：學習者主動設定目標、監控進度、運用策略並反思調整的過程。",
    "再生能源": "Renewable energy：來自太陽能、風能、水力、地熱或生質能等可持續自然來源的能源。",
    "化石燃料": "Fossil fuel：煤、石油與天然氣等不可再生能源，燃燒會釋放大量溫室氣體。",
    "永續": "Sustainability / Sustainable：在環境、經濟與社會層面維持長期均衡發展。",
    "溫室氣體": "Greenhouse gas (GHG)：如二氧化碳、甲烷等會導致地球溫室效應的氣體。",
    "淨零排放": "Net-zero emissions：人為排放量與碳匯／清除量達成平衡。",
    "自我調節": "Self-regulation：個體規劃、監控與評估自身學習行為的歷程。",
}

# Curated excerpts from the Cella3 Energy reading texts for originality overlap checks
ENERGY_SOURCE_EXCERPTS = [
    "目前，全球約有八成人口（相當於約六十億人）居住在需要進口化石燃料的國家。",
    "他們依賴從他國輸入化石燃料，一旦遇上國際衝突或危機，風險將大幅增加。",
    "相反地，再生能源在各國皆能取得，但我們仍未充分開發並善用其潛在優勢。",
    "根據國際再生能源總署（IRENA）的估計，到2050年，全球最多可有九成電力來自再生能源。",
    "發展再生能源能協助各國減少對其他國家化石燃料的依賴，避開化石燃料價格大幅波動帶來的衝擊。",
    "此舉也可創造更多就業機會、促進經濟成長，以及紓緩貧困問題。",
    "能源正處於氣候挑戰的核心，同時也是解決問題的關鍵。",
    "發電廠透過燃燒化石燃料來產生熱能和電力。",
    "這個過程會排放大量溫室氣體，形成籠罩地球並困住太陽熱量的如同保溫層。",
    "它們佔全球超過 75% 的溫室氣體排放量，更產生將近 90% 的二氧化碳排放量。",
    "為免氣候變化帶來最嚴峻的影響，必須在 2030 年前將排放量減少將近一半，並在 2050 年前達到淨零排放。",
    "要達到這個目標，我們需要擺脫對化石燃料的依賴，改而投資於潔淨、易於獲取、價格合理、可持續及可靠的替代能源。",
    "全球約有八成人口",
    "需要進口化石燃料的國家",
    "再生能源在各國皆能取得",
    "國際再生能源總署",
    "佔全球超過 75% 的溫室氣體排放量",
    "將近 90% 的二氧化碳排放量",
    "潔淨、易於獲取、價格合理、可持續及可靠",
    "renewable energy is cheaper",
    "fossil fuels account for over 75 percent of global greenhouse gas emissions",
    "nearly 90 percent of all carbon dioxide emissions",
    # Simplified Chinese excerpts matching standalone FLoRA_Full_Demo_CN course
    "目前，全球约有八成人口（相当于约六十亿人）居住在需要进口化石燃料的国家。",
    "目前，全球约有八成人口居住在需要进口化石燃料的国家。",
    "他们依赖从他国输入化石燃料，一旦遇上国际冲突或危机，风险将大幅增加。",
    "相反地，再生能源在各国皆能取得，但我们仍未充分开发并善用其潜在优势。",
    "根据国际再生能源总署（IRENA）的估计，到 2050 年，全球最多可有九成电力来自再生能源。",
    "发展再生能源能协助各国减少对其他国家化石燃料的依赖，避开化石燃料价格大幅波动带来的冲击。",
    "能源正处于气候挑战的核心，同时也是解决问题的关键。",
    "发电厂通过燃烧化石燃料来产生热能和电力。",
    "它们占全球超过 75% 的温室气体排放量，更产生将近 90% 的二氧化碳排放量。",
    "要达到这个目标，我们需要摆脱对化石燃料的依赖，改而投资于洁净、易于获取、价格合理、可持续及可靠的替代能源。",
    "全球约有八成人口",
    "需要进口化石燃料的国家",
    "再生能源在各国皆能取得",
    "国际再生能源总署",
    "占全球超过 75% 的温室气体排放量",
    "将近 90% 的二氧化碳排放量",
    "洁净、易于获取、价格合理、可持续及可靠",
    "2010年至2020年间，电价成本已经下降了85%",
    "每投入1美元于再生能源",
]


API_SWITCH_FILE = os.path.join(os.path.dirname(os.path.abspath(__file__)), "api_switch.txt")


def is_api_switch_enabled() -> bool:
    env_switch = os.getenv("API_SWITCH", "").strip().upper()
    if env_switch:
        return env_switch in ("ON", "1", "TRUE", "YES", "ENABLE", "ENABLED")
    try:
        if not os.path.exists(API_SWITCH_FILE):
            return False
        with open(API_SWITCH_FILE, "r", encoding="utf-8") as f:
            val = f.read().strip().upper()
        return val in ("ON", "1", "TRUE", "YES", "ENABLE", "ENABLED")
    except Exception:
        return False


def get_config():
    load_dotenv(override=True)
    env_mock = os.getenv("MOCK_MODE", "true").strip().lower() in ("1", "true", "yes", "on")
    mock_mode = env_mock or (not is_api_switch_enabled())
    base_url = os.getenv("LLM_BASE_URL", "https://api.openai.com/v1").rstrip("/")
    model = os.getenv("LLM_MODEL", "gpt-4o-mini").strip()
    api_key = os.getenv("LLM_API_KEY", "").strip()
    timeout = int(os.getenv("REQUEST_TIMEOUT", "90"))
    return mock_mode, base_url, model, api_key, timeout


def build_openai_completion(content: str, model: str) -> dict:
    return {
        "id": f"chatcmpl-{uuid.uuid4().hex[:16]}",
        "object": "chat.completion",
        "created": int(time.time()),
        "model": model,
        "choices": [
            {
                "index": 0,
                "message": {
                    "role": "assistant",
                    "content": content,
                },
                "finish_reason": "stop",
            }
        ],
        "usage": {"prompt_tokens": 0, "completion_tokens": 0, "total_tokens": 0},
    }


def call_llm(messages: list, mock_reply: str, temperature: float = 0.7) -> dict:
    mock_mode, base_url, model, api_key, timeout = get_config()
    if mock_mode or not api_key:
        return build_openai_completion(mock_reply, f"demo-{model}")

    url = f"{base_url}/chat/completions"
    headers = {
        "Authorization": f"Bearer {api_key}",
        "Content-Type": "application/json",
    }
    payload = {
        "model": model,
        "messages": messages,
        "temperature": temperature,
    }
    resp = requests.post(url, headers=headers, json=payload, timeout=timeout, verify=CA_VERIFY)
    resp.raise_for_status()
    return resp.json()


def strip_code_fences(text: str) -> str:
    text = text.strip()
    text = re.sub(r"^```(?:json)?\s*", "", text, flags=re.IGNORECASE)
    text = re.sub(r"\s*```$", "", text)
    return text.strip()


def split_sentences(essay: str) -> list:
    essay = (essay or "").strip()
    if not essay:
        return []
    parts = re.split(r"(?<=[。！？.!?\n])\s*", essay)
    cleaned = [p.strip() for p in parts if p and p.strip()]
    return cleaned if cleaned else [essay]


def build_demo_chat_reply(assistant_name: str, user_q: str, essay: str) -> str:
    q = (user_q or "").strip()
    name = (assistant_name or "").lower()
    if "mayor" in name or "beranda" in name or "貝可可" in q or "贝可可" in q:
        return (
            "你好，我是貝可可。從你的提問出發，建議你在規劃城市再生能源政策時，先從「能源穩定性」與「轉型成本」兩個面向切入：\n"
            "1. 說明太陽能、風能如何逐步降低對進口化石燃料的依賴。\n"
            "2. 提出具體的配套措施（如電網儲能與就業轉型支持），讓論述更具說服力。"
        )
    if "sisi" in name or "思思" in q:
        return (
            "我是思思，幫你檢視一個值得補充的角度：\n"
            "你可以把「短期建置成本」和「長期環境與健康效益」做對比，並引用閱讀材料中的數據（例如溫室氣體佔比與 2050 淨零目標）來支撐你的觀點。"
        )
    if "結構" in q or "结构" in q or "structure" in q.lower() or "大綱" in q:
        return (
            "建議這篇能源議題短文採用以下四段結構：\n"
            "1. 引言：點出氣候變遷與化石燃料依賴的核心問題，並表明你的立場。\n"
            "2. 優勢論證：結合閱讀材料，舉例說明再生能源在經濟、健康與就業上的效益。\n"
            "3. 挑戰與權衡：簡要提及能源穩定性、儲能或轉型成本等限制與回應策略。\n"
            "4. 結論與建議：歸納核心觀點，提出具體可行的能源轉型方向。"
        )
    if "寫" in q or "改" in q or essay:
        return (
            "建議你可以從三個層面進一步完善內容：\n"
            "1. 對照任務要求與評分準則，確認每個核心論點都有對應的數據或案例支撐。\n"
            "2. 在段落之間加入轉折與因果連接詞（例如「因此」、「然而」、「相較之下」），讓邏輯更連貫。\n"
            "3. 完成草稿後，可打開「寫作分析工具」分別檢查語法、學術表達、原創性與整合層次。"
        )
    topic = q[:40] if q else "本項學習任務"
    return (
        f"關於「{topic}」，建議你先釐清核心問題與評分標準，再從閱讀材料中標記關鍵證據並整理成條列式要點。\n"
        "如果需要，我也可以協助你檢視文章結構、論點證據是否充分，或提供改寫方向。"
    )


def handle_standard_chat(endpoint_name: str):
    form = request.form
    user_id = form.get("userId", "0")
    course_id = form.get("courseId", "0")
    assistant_name = form.get("assistantName", form.get("chatgptRole", "assistant"))
    role_desc = form.get("chatgptRoleDescription", "").strip()
    extra_prompt = form.get("extraPrompt", "").strip()
    special_req = form.get("specialRequirementPrompt", "").strip()
    user_q = (form.get("userQuestions") or form.get("prompt") or "").strip()
    essay = form.get("essay", "").strip()
    chatlog = form.get("chatlog", "").strip()

    system_parts = [
        role_desc or f"You are a helpful FLoRA educational AI assistant ({assistant_name})."
    ]
    if extra_prompt:
        system_parts.append(extra_prompt)
    if special_req:
        system_parts.append(special_req)
    system_prompt = "\n\n".join(system_parts)

    user_parts = []
    if essay:
        user_parts.append(f"[Current Student Essay]\n{essay}")
    if chatlog:
        user_parts.append(f"[Conversation Context]\n{chatlog}")
    if user_q:
        user_parts.append(user_q)
    user_content = "\n\n".join(user_parts) or "Please provide helpful self-regulated learning guidance."

    conv_key = (user_id, course_id, assistant_name)
    history = CONVERSATION_STORE[conv_key][-MAX_HISTORY_TURNS * 2 :]
    messages = [{"role": "system", "content": system_prompt}] + history + [
        {"role": "user", "content": user_content}
    ]

    mock_reply = build_demo_chat_reply(assistant_name, user_q, essay)
    response_obj = call_llm(messages, mock_reply)

    try:
        answer_text = response_obj["choices"][0]["message"]["content"]
        CONVERSATION_STORE[conv_key].append({"role": "user", "content": user_content})
        CONVERSATION_STORE[conv_key].append({"role": "assistant", "content": answer_text})
    except Exception:
        pass

    return jsonify({"wholeprompt": messages, "response": response_obj})


def analyze_grammar_local(essay: str) -> str:
    sentences = split_sentences(essay)[:9]
    if not sentences:
        return (
            "Sentence 1. (No essay content provided)\n"
            "error position: No error\n"
            "error correction: N/A\n"
            "error explanation: Please enter essay text before running analysis.\n"
            "error type: No error\n\n"
        )

    rules = [
        ("我覺得", "研究顯示 / 本文認為", "學術寫作建議避免過於主觀的口語表達。", "Word Choice"),
        ("我觉得", "研究显示 / 本文认为", "学术写作建议避免过于主观的口语表达。", "Word Choice"),
        ("我認為", "分析顯示 / 綜上所述", "建議改用較具客觀性與證據導向的說法。", "Academic Tone"),
        ("我认为", "分析显示 / 综上所述", "建议改用较具客观性与证据导向的说法。", "Academic Tone"),
        ("很好", "具有顯著效益", "「很好」較為籠統，建議具體說明正面影響。", "Word Choice"),
        ("很", "顯著 / 相當", "「很」偏口語，建議替換為較精確的程度副詞。", "Word Choice"),
        ("非常", "顯著 / 極為", "可適度精簡並改用較具學術感的修飾語。", "Clarity"),
        ("然後", "接著 / 此外", "「然後」偏向口語敘事，建議使用正式連接詞。", "Cohesion"),
        ("然后", "接着 / 此外", "“然后”偏向口语叙事，建议使用正式连接词。", "Cohesion"),
        ("但是", "然而 / 相較之下", "正式論說文中建議使用「然而」提升語氣。", "Cohesion"),
        ("a lot of", "numerous / substantial", "Informal quantifier in academic prose.", "Word Choice"),
        ("very ", "significantly / highly ", "Avoid weak intensifier 'very' in academic writing.", "Word Choice"),
        ("really ", "substantially / notably ", "Informal adverb; use a more precise term.", "Word Choice"),
        ("dont", "do not", "Missing apostrophe and contraction in formal text.", "Grammar"),
        ("is are", "is / are", "Duplicate auxiliary verb detected.", "Grammar"),
        ("good", "effective / beneficial", "Vague adjective; specify what makes it effective.", "Word Choice"),
        ("bad", "adverse / unfavorable", "Informal adjective; replace with precise wording.", "Word Choice"),
    ]

    blocks = []
    for idx, sent in enumerate(sentences, start=1):
        matched = None
        for pattern, correction, explanation, err_type in rules:
            if pattern in sent or pattern.lower() in sent.lower():
                pos_idx = sent.lower().find(pattern.lower())
                exact_word = sent[pos_idx : pos_idx + len(pattern)] if pos_idx >= 0 else pattern
                matched = (exact_word.strip(), correction, explanation, err_type)
                break

        if matched:
            pos, corr, expl, etype = matched
        elif idx == 1 and len(sent) >= 2:
            # Ensure first demo card shows a concrete highlight & polish hint
            phrase = sent[: min(4, len(sent))].strip()
            pos = phrase
            corr = "可進一步確認句子主謂搭配與標點層次"
            expl = "此句語法整體通順，可進一步檢查用語精確度與銜接方式。"
            etype = "Clarity"
        else:
            pos = "No error"
            corr = "N/A"
            expl = "未發現明顯語法錯誤。"
            etype = "No error"

        blocks.append(
            f"Sentence {idx}. {sent}\n"
            f"error position: {pos}\n"
            f"error correction: {corr}\n"
            f"error explanation: {expl}\n"
            f"error type: {etype}\n"
        )
    return "\n".join(blocks) + "\n"


def analyze_academic_local(essay: str) -> dict:
    sentences = split_sentences(essay)
    if not sentences:
        return {}

    rules = [
        ("我覺得", "研究證據指出 / 本文認為", "我覺得這個政策不錯。", "研究證據指出該項政策具有正向效益。"),
        ("我觉得", "研究证据指出 / 本文认为", "我觉得这个政策不错。", "研究证据指出该项政策具有正向效益。"),
        ("非常", "顯著 / 高度", "成本非常高。", "建置成本顯著高於預期。"),
        ("很多", "眾多 / 大量", "很多國家依賴石油。", "眾多國家仍高度依賴化石燃料進口。"),
        ("很好", "具正面效益 / 成效顯著", "再生能源很好。", "再生能源在減碳與能源自主方面具正面效益。"),
        ("應該", "建議 / 宜", "政府應該快點做。", "建議政府加速推動相關轉型策略。"),
        ("应该", "建议 / 宜", "政府应该快点做。", "建议政府加速推动相关转型策略。"),
        ("但是", "然而 / 不過", "它很便宜，但是不穩定。", "其單位成本較低，然而供應穩定性仍待強化。"),
        ("很", "較為 / 顯著", "這很關鍵。", "此一因素對長期減碳至關重要。"),
        ("a lot of", "a substantial number of / numerous", "A lot of countries import fuel.", "Numerous countries rely on imported fuels."),
        ("I think", "It can be argued that / Evidence suggests", "I think solar is good.", "Evidence suggests solar power is viable."),
        ("very", "considerably / highly", "Emissions are very high.", "Emissions remain considerably high."),
        ("really", "substantially / notably", "Costs are really lower.", "Costs have fallen substantially."),
        ("good", "effective / advantageous", "This is a good plan.", "This represents an effective strategy."),
        ("bad", "adverse / detrimental", "Pollution is bad.", "Pollution produces adverse health impacts."),
        ("big", "substantial / major", "There is a big change.", "There is a substantial shift in energy use."),
        ("get", "obtain / achieve", "Cities get clean energy.", "Cities achieve cleaner energy portfolios."),
    ]

    result = {}
    out_idx = 0
    for sent in sentences:
        items = []
        for pattern, rec, bad_ex, good_ex in rules:
            pos_idx = sent.lower().find(pattern.lower())
            if pos_idx >= 0:
                exact = sent[pos_idx : pos_idx + len(pattern)]
                items.append([sent, {"text": exact}, rec, bad_ex, good_ex])
                if len(items) >= 2:
                    break
        if items:
            result[str(out_idx)] = items
            out_idx += 1

    if not result:
        first = sentences[0]
        target = first[: min(6, len(first))].strip()
        result["0"] = [
            [
                first,
                {"text": target},
                "可搭配具體數據或來源引用，進一步強化學術說服力",
                "只陳述一般觀點而缺少證據來源。",
                "依據國際再生能源總署（IRENA）估計，具體數據能有效支撐論點。",
            ]
        ]
    return result


def analyze_originality_local(essay: str) -> dict:
    sentences = split_sentences(essay)
    if not sentences:
        return {}

    result = {}
    out_idx = 0
    for sent in sentences:
        sent_norm = re.sub(r"\s+", "", sent).lower()
        best_match = ""
        for src in ENERGY_SOURCE_EXCERPTS:
            src_norm = re.sub(r"\s+", "", src).lower()
            if len(src_norm) >= 8 and src_norm in sent_norm:
                if len(src) > len(best_match):
                    best_match = src
            else:
                # Check sliding 8-char substring overlap
                max_len = min(len(src_norm), len(sent_norm))
                for k in range(max_len, 7, -1):
                    found = None
                    for i in range(0, len(src_norm) - k + 1):
                        sub = src_norm[i : i + k]
                        if sub in sent_norm:
                            found = sub
                            break
                    if found:
                        if len(found) > len(best_match):
                            best_match = found
                        break
        if best_match:
            result[str(out_idx)] = [sent, best_match]
            out_idx += 1
    return result


def analyze_classification_local(essay: str) -> list:
    sentences = split_sentences(essay)
    high_kw = (
        "因此", "綜上", "综上", "综述", "建議", "建议", "應當", "应当", "應該", "应该", "推動", "推动", "權衡", "评估", "評估", "政策", "未來", "未来", "策略", "總結", "总结", "然而",
        "兼顧", "兼顾", "永續", "永续", "可持续", "therefore", "recommend", "evaluate", "should", "policy", "conclusion", "however", "propose",
    )
    med_kw = (
        "因為", "因为", "導致", "导致", "影響", "影响", "比較", "比较", "透過", "通过", "降低", "提升", "促進", "促进", "例如", "不僅", "不仅", "而且", "減少", "减少",
        "because", "cause", "impact", "compare", "reduce", "improve", "example", "through", "lead to",
    )
    pairs = []
    for sent in sentences:
        low = sent.lower()
        if any(k in sent or k in low for k in high_kw):
            level = "High"
        elif any(k in sent or k in low for k in med_kw):
            level = "Medium"
        else:
            level = "Low"
        pairs.append([sent, level])
    return pairs


def lookup_dictionary_local(keywords: str) -> str:
    raw = (keywords or "").strip()
    if not raw:
        return "請輸入要查詢的單字或片語。"
    # Java may pass JSON array string or plain comma/space separated text
    terms = []
    try:
        parsed = json.loads(raw)
        if isinstance(parsed, list):
            terms = [str(x).strip() for x in parsed if str(x).strip()]
    except Exception:
        pass
    if not terms:
        terms = [t.strip() for t in re.split(r"[,;\n]+", raw) if t.strip()]

    lines = []
    for term in terms:
        key = term.lower()
        if key in DEMO_GLOSSARY:
            lines.append(DEMO_GLOSSARY[key])
        elif term in DEMO_GLOSSARY:
            lines.append(DEMO_GLOSSARY[term])
        else:
            # Fuzzy partial match inside built-in glossary
            matched_val = None
            for g_key, g_val in DEMO_GLOSSARY.items():
                if g_key in key or key in g_key:
                    matched_val = g_val
                    break
            if matched_val:
                lines.append(f"「{term}」相關詞條：{matched_val}")
            else:
                lines.append(f"「{term}」：暫無內建釋義。在 .env 填入 LLM_API_KEY 並設 MOCK_MODE=false 後即可即時查詢完整中英解釋與例句。")
    return "\n".join(lines)


@app.route("/health", methods=["GET"])
def health():
    mock_mode, base_url, model, api_key, _ = get_config()
    api_switch = is_api_switch_enabled()
    return jsonify(
        {
            "status": "ok",
            "mock_mode": mock_mode,
            "api_switch": "ON" if api_switch else "OFF",
            "external_llm_active": (not mock_mode) and bool(api_key),
            "api_key_configured": bool(api_key),
            "base_url": base_url,
            "model": model,
        }
    )


@app.route("/chatgpt", methods=["POST"])
@app.route("/chatgpt-assistant", methods=["POST"])
@app.route("/chatgpt-conversation", methods=["POST"])
@app.route("/chatgpt-assistant-regenerate", methods=["POST"])
@app.route("/chatgpt-assistant-embed", methods=["POST"])
@app.route("/chatgpt-assistant-scaffold", methods=["POST"])
@app.route("/chatgpt-assistant-score", methods=["POST"])
@app.route("/chatgpt-consult", methods=["POST"])
@app.route("/chatgpt-mediator-scaffold", methods=["POST"])
@app.route("/gpt-scaffold", methods=["POST"])
@app.route("/deepseek", methods=["POST"])
@app.route("/essay-product-analysis", methods=["POST"])
def chat_endpoints():
    return handle_standard_chat(request.path)


@app.route("/check-grammar", methods=["POST"])
def check_grammar():
    instruction = request.form.get(
        "gptinstruction",
        "Check grammar and return ONLY strict 5-line blocks separated by one blank line: "
        "'Sentence 1. <exact sentence>\\nerror position: <substring or No error>\\n"
        "error correction: <fix>\\nerror explanation: <explanation>\\nerror type: <type>\\n\\n'.",
    )
    essay = request.form.get("essay", "")
    messages = [
        {"role": "system", "content": instruction},
        {"role": "user", "content": essay},
    ]
    mock_reply = analyze_grammar_local(essay)
    return jsonify(call_llm(messages, mock_reply))


@app.route("/check-writing-checklist", methods=["POST"])
def check_writing_checklist():
    essay = request.form.get("essay", "")
    fallback = analyze_academic_local(essay)
    mock_mode, _, _, api_key, _ = get_config()
    if mock_mode or not api_key:
        return app.response_class(
            json.dumps(fallback, ensure_ascii=False),
            mimetype="application/json; charset=utf-8",
        )

    messages = [
        {
            "role": "system",
            "content": (
                "You are an academic writing coach. Return ONLY a valid JSON object mapping string index keys "
                "('0', '1', ...) to arrays of 5-element arrays: "
                "[exact_sentence, {\"text\": exact_substring}, recommended_change, bad_example, good_example]. "
                "No markdown fences, no commentary."
            ),
        },
        {"role": "user", "content": essay},
    ]
    try:
        res = call_llm(messages, json.dumps(fallback, ensure_ascii=False))
        raw = strip_code_fences(res["choices"][0]["message"]["content"])
        parsed = json.loads(raw)
        if isinstance(parsed, dict):
            return app.response_class(
                json.dumps(parsed, ensure_ascii=False),
                mimetype="application/json; charset=utf-8",
            )
    except Exception:
        pass
    return app.response_class(
        json.dumps(fallback, ensure_ascii=False),
        mimetype="application/json; charset=utf-8",
    )


@app.route("/check-originality", methods=["POST"])
def check_originality():
    essay = request.form.get("essay", "")
    result = analyze_originality_local(essay)
    return app.response_class(
        json.dumps(result, ensure_ascii=False),
        mimetype="application/json; charset=utf-8",
    )


@app.route("/check-classification", methods=["POST"])
def check_classification():
    essay = request.form.get("essay", "")
    fallback = analyze_classification_local(essay)
    mock_mode, _, _, api_key, _ = get_config()
    if mock_mode or not api_key:
        return app.response_class(
            json.dumps(fallback, ensure_ascii=False),
            mimetype="text/plain; charset=utf-8",
        )

    messages = [
        {
            "role": "system",
            "content": (
                "Classify each sentence of the essay by Bloom's Taxonomy integration level into ONLY "
                "'Low' (Remember/Understanding), 'Medium' (Apply/Analyse), or 'High' (Evaluate/Create). "
                "Return ONLY a valid JSON array of [sentence, level] pairs, e.g. [[\"Sentence...\", \"High\"]]. "
                "No markdown fences."
            ),
        },
        {"role": "user", "content": essay},
    ]
    try:
        res = call_llm(messages, json.dumps(fallback, ensure_ascii=False))
        raw = strip_code_fences(res["choices"][0]["message"]["content"])
        parsed = json.loads(raw)
        if isinstance(parsed, list):
            return app.response_class(
                json.dumps(parsed, ensure_ascii=False),
                mimetype="text/plain; charset=utf-8",
            )
    except Exception:
        pass
    return app.response_class(
        json.dumps(fallback, ensure_ascii=False),
        mimetype="text/plain; charset=utf-8",
    )


@app.route("/dictionary", methods=["POST"])
def dictionary():
    keywords = request.form.get("keywords", "").strip()
    clean_terms = keywords
    try:
        parsed = json.loads(keywords)
        if isinstance(parsed, list):
            clean_terms = ", ".join(str(x).strip() for x in parsed if str(x).strip())
    except Exception:
        pass
    messages = [
        {
            "role": "system",
            "content": (
                "你是一个精准直译词典。规则："
                "1. 若输入为英文或其他外语，只输出最简洁准确的简体中文译词；"
                "2. 若输入为中文，只输出最简洁准确的英文译词；"
                "3. 严禁输出任何解释、例句、拼音、括号备注或 Markdown 符号（如 **、*、#、`）。"
            ),
        },
        {"role": "user", "content": clean_terms},
    ]
    mock_reply = lookup_dictionary_local(keywords)
    res = call_llm(messages, mock_reply, temperature=0.2)
    text = (res["choices"][0]["message"]["content"] or "").strip()
    text = re.sub(r"[*`#]+", "", text).strip().strip('"\'“”‘’')
    return app.response_class(
        text,
        mimetype="text/plain; charset=utf-8",
    )


@app.route("/copes-classify-sentence", methods=["POST"])
@app.route("/copes-classify-sentence-direct-result", methods=["POST"])
def copes_classify():
    sentence = request.form.get("sentence") or request.form.get("essay") or ""
    messages = [
        {
            "role": "system",
            "content": "Classify each sentence by Bloom's Taxonomy level (Remembering, Understanding, Applying, Analyzing, Evaluating, Creating).",
        },
        {"role": "user", "content": sentence},
    ]
    pairs = analyze_classification_local(sentence)
    mock_reply = pairs[0][1] if pairs else "Low"
    res = call_llm(messages, mock_reply)
    return jsonify({"wholeprompt": messages, "response": res})


if __name__ == "__main__":
    port = int(os.getenv("PORT", "5000"))
    mock_mode, base_url, model, api_key, _ = get_config()
    print(f"[FLoRA Local Chat Service] Starting on http://127.0.0.1:{port}")
    print(f"  MOCK_MODE={mock_mode} | API_SWITCH={'ON' if is_api_switch_enabled() else 'OFF'} | MODEL={model} | BASE_URL={base_url} | KEY_SET={bool(api_key)}")
    app.run(host="0.0.0.0", port=port, debug=False)
