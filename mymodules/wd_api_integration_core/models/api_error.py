from collections import defaultdict

from odoo import api, models, _
from odoo.exceptions import ValidationError

from ..errors import ApiCoreError, safe_text


class ApiCoreErrorService(models.AbstractModel):
    """从静态错误目录构造统一错误对象，不在业务 Handler 中定义消息。"""

    _name = "wd.api.core.error"
    _description = "API Core Error Service"

    @api.model
    def make_error(self, code, details="", **context):
        """按 JSON 错误目录返回带公开消息和内部诊断的 ApiCoreError。"""
        catalog = self.env["wd.api.core.configuration"].sudo().get_component_config("errors")
        definition = catalog["errors"].get(code)
        if not definition:
            raise ValidationError(_("错误码 %(code)s 未在 Core Error JSON 中定义。") % {"code": code})

        safe_context = defaultdict(str)
        for key, value in context.items():
            if key == "fields" and isinstance(value, (list, tuple)):
                safe_context[key] = ", ".join(safe_text(item) for item in value)
            else:
                safe_context[key] = safe_text(value)
        try:
            message = definition["message"].format_map(safe_context)
        except (KeyError, ValueError) as exc:
            raise ValidationError(_("错误码 %(code)s 消息模板无效。") % {"code": code}) from exc
        return ApiCoreError(
            code=code,
            category=definition["category"],
            message=message,
            http_status=definition["http_status"],
            details=details,
        )

    @api.model
    def from_validation_error(self, error):
        """将 Validator 的完整错误路径映射到 Required/Type 统一错误码。"""
        error_code = "REQ01" if error.phase == "required" else "TYP01"
        fields = [item["path"] for item in error.issues]
        details = "; ".join("%s %s" % (item["path"], item["reason"]) for item in error.issues)
        return self.make_error(error_code, details=details, fields=fields)

    @api.model
    def safe_system_error(self, exception):
        """把未预期异常映射为安全 SYS01，原始异常不返回调用方。"""
        return self.make_error(
            "SYS01",
            details="%s: %s" % (type(exception).__name__, exception),
        )


class ApiCoreValidationService(models.AbstractModel):
    """从统一 Configuration Loader 读取字段规则并执行两个独立校验器。"""

    _name = "wd.api.core.validator"
    _description = "API Core Required and Type Validators"

    @api.model
    def _schema(self, endpoint_code, direction):
        """读取 Endpoint 的 request/response schema；缺少配置时失败关闭。"""
        if direction not in {"request", "response"}:
            raise ValidationError(_("Validator direction 必须为 request 或 response。"))
        try:
            rules = self.env["wd.api.core.configuration"].sudo().get_component_config("field_rules")
        except ValidationError as exception:
            raise self.env["wd.api.core.error"].sudo().make_error(
                "CFG01", details="Invalid field rules configuration: %s" % exception,
            )
        endpoint_rules = rules["endpoints"].get(endpoint_code)
        if not endpoint_rules:
            raise self.env["wd.api.core.error"].make_error(
                "CFG01", details="No validation schema registered for endpoint %s" % endpoint_code,
            )
        return endpoint_rules[direction]

    @api.model
    def validate_required(self, endpoint_code, payload, direction="request"):
        """独立执行 Required 校验；失败时一次返回所有路径。"""
        from ..validators import FieldValidationError, validate_required

        schema = self._schema(endpoint_code, direction)
        try:
            validate_required(payload, schema)
        except FieldValidationError as error:
            raise self.env["wd.api.core.error"].from_validation_error(error)
        return True

    @api.model
    def validate_types(self, endpoint_code, payload, direction="request"):
        """独立执行 Type 校验；不转换、不修复 Payload。"""
        from ..validators import FieldValidationError, validate_types

        schema = self._schema(endpoint_code, direction)
        try:
            validate_types(payload, schema)
        except FieldValidationError as error:
            raise self.env["wd.api.core.error"].from_validation_error(error)
        return True

    @api.model
    def validate_payload(self, endpoint_code, payload, direction="request"):
        """按公共顺序先 Required 再 Type；Required 失败时不进入下一阶段。"""
        self.validate_required(endpoint_code, payload, direction=direction)
        self.validate_types(endpoint_code, payload, direction=direction)
        return True
