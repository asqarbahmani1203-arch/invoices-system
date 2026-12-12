import base64, hashlib, json
from urllib.parse import urlsplit
import requests

# Each endpoint is a complete request URL, not a user-controlled browser field.
SERVICES = {
    "OpenAI": ("https://api.openai.com/v1/chat/completions", "gpt-4.1-mini"),
    "Gemini": (
        "https://generativelanguage.googleapis.com/v1beta/models/",
        "gemini-2.5-flash",
    ),
    "Claude": ("https://api.anthropic.com/v1/messages", ""),
    "OpenRouter": ("https://openrouter.ai/api/v1/chat/completions", ""),
    "Groq": ("https://api.groq.com/openai/v1/chat/completions", ""),
    "Mistral": ("https://api.mistral.ai/v1/chat/completions", ""),
    "Together": ("https://api.together.xyz/v1/chat/completions", ""),
    "Ollama": ("http://127.0.0.1:11434/v1/chat/completions", ""),
    "LMStudio": ("http://127.0.0.1:1234/v1/chat/completions", ""),
    "Custom": ("", ""),
}
LOCAL = ("Ollama", "LMStudio")


def target(name, url):
    suffix = "-" + hashlib.sha256(url.encode()).hexdigest() if name == "Custom" else ""
    return "InvoiceDesk/" + name + suffix


def valid(url):
    try:
        u = urlsplit(url)
        return bool(
            u.hostname
            and not (u.username or u.password or u.query or u.fragment)
            and u.scheme == "https"
            and u.path.endswith("/chat/completions")
        )
    except ValueError:
        return False


class AIError(Exception):
    pass


def run(service, key, model, url, photo, msg, spec):
    if service == "Custom":
        if not valid(url):
            raise AIError("آدرس سفارشی معتبر نیست.")
    else:
        url = SERVICES[service][0]
    if not model or (not key and service not in LOCAL):
        raise AIError("مدل یا کلید تنظیم نشده است.")
    data = base64.b64encode(photo).decode("ascii")
    prompt = (
        msg
        + " Return only a JSON object matching this schema, no markdown: "
        + json.dumps(spec)
    )
    if service == "Gemini":
        import re

        if not re.fullmatch("[A-Za-z0-9._-]+", model):
            raise AIError("نام مدل را بدون models/ وارد کنید.")
        url += model + ":generateContent"
        headers = {"x-goog-api-key": key}
        body = {
            "contents": [
                {
                    "parts": [
                        {"text": msg},
                        {"inline_data": {"mime_type": "image/jpeg", "data": data}},
                    ]
                }
            ],
            "generationConfig": {
                "responseMimeType": "application/json",
                "responseJsonSchema": spec,
            },
        }
    elif service == "Claude":
        headers = {"x-api-key": key, "anthropic-version": "2023-06-01"}
        body = {
            "model": model,
            "max_tokens": 4096,
            "messages": [
                {
                    "role": "user",
                    "content": [
                        {
                            "type": "image",
                            "source": {
                                "type": "base64",
                                "media_type": "image/jpeg",
                                "data": data,
                            },
                        },
                        {"type": "text", "text": prompt},
                    ],
                }
            ],
        }
    else:
        headers = {"Authorization": "Bearer " + key} if key else {}
        body = {
            "model": model,
            "messages": [
                {
                    "role": "user",
                    "content": [
                        {
                            "type": "text",
                            "text": msg if service == "OpenAI" else prompt,
                        },
                        {
                            "type": "image_url",
                            "image_url": {"url": "data:image/jpeg;base64," + data},
                        },
                    ],
                }
            ],
        }
        if service == "OpenAI":
            body.update(
                store=False,
                response_format={
                    "type": "json_schema",
                    "json_schema": {"name": "invoice", "strict": True, "schema": spec},
                },
            )
    try:
        with requests.Session() as session:
            session.trust_env = False
            res = session.post(
                url,
                json=body,
                headers=headers,
                timeout=(10, 150),
                allow_redirects=False,
            )
            if not 200 <= res.status_code < 300:
                raise AIError(
                    {
                        401: "کلید معتبر نیست.",
                        403: "دسترسی مجاز نیست.",
                        429: "سهمیه یا نرخ درخواست را بررسی کنید.",
                        400: "مدل، تصویر یا قالب درخواست پشتیبانی نشد.",
                        404: "مدل یا مسیر سرویس پیدا نشد.",
                    }.get(res.status_code, "خطای سرویس")
                    + f" ({res.status_code})"
                )
            r = res.json()
        if service == "Gemini":
            candidate = r["candidates"][0]
            if candidate["finishReason"] != "STOP":
                raise ValueError
            text = "".join(
                p["text"] for p in candidate["content"]["parts"] if not p.get("thought")
            )
        elif service == "Claude":
            if r["stop_reason"] != "end_turn":
                raise ValueError
            text = "".join(p["text"] for p in r["content"] if p["type"] == "text")
        else:
            choice = r["choices"][0]
            if choice["finish_reason"] != "stop":
                raise ValueError
            text = choice["message"]["content"]
        d = json.loads(
            text.strip().removeprefix("```json").removeprefix("```").removesuffix("```")
        )

        def check(row, fields):
            if (
                not isinstance(row, dict)
                or set(row) != set(fields)
                or any(not isinstance(row[k], str) for k in fields)
            ):
                raise ValueError

        lines = d.pop("items")
        if not isinstance(lines, list) or len(lines) > 300:
            raise ValueError
        check(d, [k for k in spec["required"] if k != "items"])
        for line in lines:
            check(line, spec["properties"]["items"]["items"]["required"])
        return dict(d, items=lines)
    except requests.Timeout:
        raise AIError("مهلت پردازش تمام شد.") from None
    except requests.ConnectionError:
        raise AIError("اتصال به سرویس برقرار نشد.") from None
    except (
        requests.RequestException,
        ValueError,
        KeyError,
        IndexError,
        TypeError,
        AttributeError,
    ):
        raise AIError("پاسخ ناقص یا ناسازگار با قالب فاکتور است.") from None
