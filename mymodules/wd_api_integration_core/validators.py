import math
from datetime import datetime
from decimal import Decimal, InvalidOperation


class FieldValidationError(ValueError):
    """保存字段校验阶段及全部错误路径，供 Core Error 层转换。"""

    def __init__(self, phase, issues):
        """参数 phase 为 required/type；issues 为 path/reason 列表。"""
        self.phase = phase
        self.issues = tuple(issues)
        super().__init__("; ".join("%s %s" % (item["path"], item["reason"]) for item in self.issues))


_TYPES = {"object", "array", "string", "integer", "number", "decimal", "boolean", "date", "datetime"}


def required_issues(payload, schema):
    """只执行必填检查，返回所有必填错误，不修改输入。"""
    issues = []
    if not isinstance(payload, dict):
        return [{"path": "$", "reason": "must be an object"}]
    _walk_required(payload, schema.get("properties", {}), "", issues)
    return issues


def _walk_required(value, properties, prefix, issues):
    """递归检查对象、数组和明细对象中的必填节点。"""
    if not isinstance(value, dict):
        return
    for name, rule in properties.items():
        path = "%s.%s" % (prefix, name) if prefix else name
        required = rule.get("required", False)
        if name not in value:
            if required:
                issues.append({"path": path, "reason": "is missing"})
            continue
        current = value[name]
        if current is None:
            if required:
                issues.append({"path": path, "reason": "must not be null"})
            continue
        if (
            required
            and rule.get("type") == "string"
            and isinstance(current, str)
            and not current.strip()
            and not rule.get("allow_empty", False)
        ):
            issues.append({"path": path, "reason": "is empty"})
        if rule.get("type") == "object" and isinstance(current, dict):
            _walk_required(current, rule.get("properties", {}), path, issues)
        elif rule.get("type") == "array" and isinstance(current, list):
            item_rule = rule.get("items", {})
            for index, item in enumerate(current):
                _walk_required_value(item, item_rule, "%s[%s]" % (path, index), issues)


def _walk_required_value(value, rule, path, issues):
    """沿数组项继续进入对象或嵌套数组，检查其内部必填字段。"""
    if rule.get("type") == "object" and isinstance(value, dict):
        _walk_required(value, rule.get("properties", {}), path, issues)
    elif rule.get("type") == "array" and isinstance(value, list):
        item_rule = rule.get("items", {})
        for index, item in enumerate(value):
            _walk_required_value(item, item_rule, "%s[%s]" % (path, index), issues)


def type_issues(payload, schema):
    """只执行类型/格式检查，返回所有错误路径且不转换或修复输入。"""
    issues = []
    if not isinstance(payload, dict):
        return [{"path": "$", "reason": "must be an object"}]
    _walk_types(payload, schema.get("properties", {}), "", issues)
    return issues


def _walk_types(value, properties, prefix, issues):
    """递归验证已提供字段的严格 JSON 类型和配置格式。"""
    if not isinstance(value, dict):
        return
    for name, rule in properties.items():
        if name not in value:
            continue
        path = "%s.%s" % (prefix, name) if prefix else name
        current = value[name]
        reason = _value_type_error(current, rule)
        if reason:
            issues.append({"path": path, "reason": reason})
            continue
        if current is None or current == "":
            continue
        if rule.get("type") == "object":
            _walk_types(current, rule.get("properties", {}), path, issues)
        elif rule.get("type") == "array":
            item_rule = rule.get("items", {})
            for index, item in enumerate(current):
                _walk_types_value(item, item_rule, "%s[%s]" % (path, index), issues)


def _walk_types_value(value, rule, path, issues):
    """递归校验数组项类型及其中的对象/数组子节点。"""
    reason = _value_type_error(value, rule)
    if reason:
        issues.append({"path": path, "reason": reason})
        return
    if value is None or value == "":
        return
    if rule.get("type") == "object":
        _walk_types(value, rule.get("properties", {}), path, issues)
    elif rule.get("type") == "array":
        item_rule = rule.get("items", {})
        for index, item in enumerate(value):
            _walk_types_value(item, item_rule, "%s[%s]" % (path, index), issues)


def _value_type_error(value, rule):
    """返回单个值的类型错误；None 与空字符串按 nullable/allow_empty 配置处理。"""
    field_type = rule.get("type")
    if value is None:
        return None if rule.get("nullable", False) else "must not be null"
    if value == "" and field_type == "string":
        return None if rule.get("allow_empty", False) else "must not be empty"

    valid = False
    if field_type == "object":
        valid = isinstance(value, dict)
    elif field_type == "array":
        valid = isinstance(value, list)
        if valid and len(value) < rule.get("min_items", 0):
            return "must contain at least %s item(s)" % rule["min_items"]
    elif field_type == "string":
        valid = isinstance(value, str)
        if valid:
            min_length = rule.get("min_length")
            max_length = rule.get("max_length")
            if min_length is not None and len(value) < min_length:
                return "is shorter than configured minimum length"
            if max_length is not None and len(value) > max_length:
                return "exceeds configured maximum length"
    elif field_type == "integer":
        valid = isinstance(value, int) and not isinstance(value, bool)
    elif field_type == "number":
        valid = isinstance(value, (int, float)) and not isinstance(value, bool)
        if valid and isinstance(value, float) and not math.isfinite(value):
            return "must be finite"
    elif field_type == "decimal":
        if isinstance(value, (int, float, Decimal)) and not isinstance(value, bool):
            try:
                decimal_value = Decimal(str(value))
                valid = decimal_value.is_finite()
            except (InvalidOperation, ValueError):
                valid = False
            if valid:
                precision = rule.get("precision")
                scale = rule.get("scale")
                fractional_digits = max(-decimal_value.as_tuple().exponent, 0)
                integer_digits = max(decimal_value.adjusted() + 1, 0) if decimal_value else 0
                if scale is not None and fractional_digits > scale:
                    return "exceeds configured decimal scale"
                if precision is not None and scale is not None and integer_digits > precision - scale:
                    return "exceeds configured decimal precision"
    elif field_type == "boolean":
        valid = isinstance(value, bool)
    elif field_type in {"date", "datetime"}:
        if isinstance(value, str):
            default_format = "%Y-%m-%d" if field_type == "date" else "%Y-%m-%dT%H:%M:%SZ"
            date_format = rule.get("format", default_format)
            try:
                parsed = datetime.strptime(value, date_format)
                valid = parsed.strftime(date_format) == value
            except ValueError:
                valid = False
    if not valid:
        return "must be %s" % field_type
    if "enum" in rule and value not in rule["enum"]:
        return "is not one of the configured values"
    return None


def validate_required(payload, schema):
    """抛出完整 Required 诊断；合法时返回 None。"""
    issues = required_issues(payload, schema)
    if issues:
        raise FieldValidationError("required", issues)


def validate_types(payload, schema):
    """抛出完整 Type 诊断；合法时返回 None。"""
    issues = type_issues(payload, schema)
    if issues:
        raise FieldValidationError("type", issues)


def validate_payload(payload, schema):
    """按公共 Pipeline 顺序先做 Required，再做 Type。"""
    validate_required(payload, schema)
    validate_types(payload, schema)
