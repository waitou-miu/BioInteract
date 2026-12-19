"""Single non-streaming connectivity check. No papers, retries, or secret logging."""

from pathlib import Path
import json, ssl, urllib.request, urllib.error, sys

import os


def api_key():
    value = os.environ.get("DASHSCOPE_API_KEY", "").strip()
    if not value or not value.isascii() or any(c.isspace() for c in value):
        raise SystemExit("Set DASHSCOPE_API_KEY in the current shell before making an API request.")
    return value


HOSTS = {"beijing": "dashscope.aliyuncs.com", "singapore": "dashscope-intl.aliyuncs.com"}
MODEL = "qwen3.5-27b"


class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *args, **kwargs):
        return None


def test(config, send):
    cfg = {}
    for line in config.splitlines():
        if line.strip() and not line.lstrip().startswith("#"):
            name, sep, value = line.partition("=")
            if not sep or name.strip() in cfg:
                return "配置格式有误，请检查等号及重复字段。"
            cfg[name.strip()] = value.strip().strip("'\"")
    key = cfg.get("DASHSCOPE_API_KEY", "")
    region = cfg.get("REGION", "").lower()
    if not key or not key.isascii() or not key.isprintable() or " " in key or "*" in key:
        return "请在 环境变量 中填写完整 API Key，不能使用打码值。"
    if region not in HOSTS:
        return "请先确认密钥地域，在 REGION= 后填 beijing 或 singapore。未发起请求。"
    url = "https://" + HOSTS[region] + "/compatible-mode/v1/chat/completions"
    body = dict(
        model=MODEL,
        messages=[dict(role="user", content="Reply only with OK.")],
        enable_thinking=False,
        max_tokens=12,
        stream=False,
    )
    req = urllib.request.Request(
        url,
        data=json.dumps(body).encode(),
        headers={"Authorization": "Bearer " + key, "Content-Type": "application/json"},
    )
    try:
        with send(req, timeout=40) as resp:
            result = json.load(resp)
        reply = result["choices"][0]["message"]["content"]
        if not isinstance(reply, str) or not reply.strip():
            return "收到响应但没有有效文本。"
        return "成功：" + MODEL + "，地域 " + region + "，已收到有效文本。"
    except urllib.error.HTTPError as e:
        hint = {
            400: "请检查模型参数。",
            401: "请核对密钥和地域。",
            403: "请检查业务空间、模型权限及 IP 白名单。",
            404: "请检查模型在该地域的可用性。",
            429: "请检查限流和额度。",
        }.get(e.code, "请求未通过。")
        return "HTTP " + str(e.code) + " " + hint
    except (OSError, ssl.SSLError):
        return "网络或 TLS 连接失败，请检查网络与证书。"
    except (ValueError, KeyError, IndexError, TypeError):
        return "返回格式异常，请检查接口。"


if __name__ == "__main__":
    try:
        config = "REGION=beijing\nDASHSCOPE_API_KEY=" + api_key()
        msg = test(config, urllib.request.build_opener(NoRedirect()).open)
    except (OSError, UnicodeError):
        msg = "无法读取 环境变量，请检查文件及编码。"
    print(msg)
    sys.exit(0 if msg.startswith("成功") else 1)
