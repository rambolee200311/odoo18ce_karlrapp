import re
from collections import defaultdict


_SENSITIVE_KEY = re.compile(r"(?i)(secret|token|password|authorization|api[_-]?key|credential)")
_SECRET_ASSIGNMENT = re.compile(
    r"(?i)\b(api[_-]?secret|api[_-]?key|access[_-]?token|token|password|authorization)\b\s*[:=]\s*[^\s,;]+"
)
_BEARER_VALUE = re.compile(r"(?i)\bBearer\s+[A-Za-z0-9._~+/-]+=*")
_CONTROL_CHARACTERS = re.compile(r"[\x00-\x08\x0b\x0c\x0e-\x1f\x7f]")


def safe_text(value):
    """清理文本中的凭据赋值和控制字符，供响应及诊断日志使用。"""
    text = str(value if value is not None else "")
    text = _SECRET_ASSIGNMENT.sub(lambda match: "%s=[redacted]" % match.group(1), text)
    text = _BEARER_VALUE.sub("Bearer [redacted]", text)
    return _CONTROL_CHARACTERS.sub(" ", text).strip()


def redact_sensitive(value):
    """递归遮蔽敏感 JSON 键；原对象不被修改。"""
    if isinstance(value, dict):
        return {
            key: "[redacted]" if _SENSITIVE_KEY.search(str(key)) else redact_sensitive(item)
            for key, item in value.items()
        }
    if isinstance(value, (list, tuple)):
        return [redact_sensitive(item) for item in value]
    if isinstance(value, str):
        return safe_text(value)
    return value


class ApiCoreError(Exception):
    """统一 API 错误数据；公开消息与内部诊断分离。"""

    def __init__(self, code, category, message, http_status, details=""):
        """参数是 JSON 配置定义的错误语义及经过安全处理的上下文。"""
        self.code = code
        self.category = category
        self.public_message = safe_text(message)
        self.http_status = http_status
        self.details = safe_text(details)
        super().__init__(self.public_message)

    def to_public_dict(self):
        """输出可回传给调用方的错误结构，不包含内部诊断。"""
        return {
            "error": {
                "code": self.code,
                "category": self.category,
                "message": self.public_message,
            }
        }
