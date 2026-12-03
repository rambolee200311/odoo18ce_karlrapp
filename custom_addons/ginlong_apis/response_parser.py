"""统一解析 Ginlong 出站回传响应，并按 returnStatus 判定业务结果。"""

import json


def parse_callback_response(response_text):
    """解析原始响应文本并返回业务结果分类。

    参数：
        response_text: HTTP 响应正文原文；解析过程不会改写该字符串。

    返回：
        含 state、error、response_data 和 response_text 的字典。只有字符串
        returnStatus 为大写 Y/N 时分别判为 succeeded/failed；其他情形均判为
        unknown。exceptionInfo、operationTime 不参与分类。
    """
    raw_text = response_text if isinstance(response_text, str) else ""
    try:
        body = json.loads(raw_text)
    except (TypeError, ValueError):
        return {
            "state": "unknown",
            "error": "Ginlong 响应不是可解析的 JSON。",
            "response_data": None,
            "response_text": raw_text,
            "summary": "结果未知：Ginlong 响应不是可解析的 JSON。",
        }

    if not isinstance(body, dict):
        return {
            "state": "unknown",
            "error": "Ginlong 响应不是 JSON 对象。",
            "response_data": body,
            "response_text": raw_text,
            "summary": "结果未知：Ginlong 响应不是 JSON 对象。",
        }

    status = body.get("returnStatus")
    normalized_status = status if isinstance(status, str) else ""
    if normalized_status == "Y":
        state = "succeeded"
        error = False
    elif normalized_status == "N":
        state = "failed"
        detail = body.get("exceptionInfo")
        error = detail.strip() if isinstance(detail, str) and detail.strip() else (
            "Ginlong 明确返回 returnStatus=N，未提供 exceptionInfo。"
        )
    else:
        state = "unknown"
        error = "Ginlong 响应缺少有效的 returnStatus（仅接受 Y/N）。"

    # 供 API Event、API Log 与业务页面使用同一套结果摘要；完整 HTTP 正文仍
    # 原样保存在 response_text，摘要不替代审计原文。
    summary_parts = []
    for key in ("returnStatus", "exceptionInfo", "operationTime"):
        if key not in body:
            value = "<缺失>"
        elif body[key] is None:
            value = "null"
        elif body[key] == "":
            value = "<空字符串>"
        else:
            value = str(body[key])
        summary_parts.append("%s=%s" % (key, value))
    state_label = {
        "succeeded": "成功",
        "failed": "失败",
        "unknown": "结果未知",
    }[state]

    return {
        "state": state,
        "error": error,
        "response_data": body,
        "response_text": raw_text,
        "summary": "%s；%s" % (state_label, "; ".join(summary_parts)),
    }
