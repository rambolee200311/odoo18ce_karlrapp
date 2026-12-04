import hashlib
import json
import logging
from pathlib import Path

from odoo import api, fields, models, _
from odoo.exceptions import AccessError, ValidationError
from odoo.modules.module import get_module_path


_logger = logging.getLogger(__name__)
_SYNC_CONTEXT_KEY = "_wd_api_core_registry_sync"


class ApiCoreConfiguration(models.AbstractModel):
    """集中加载协议 JSON，并将定义同步为只读 Registry 投影。"""

    _name = "wd.api.core.configuration"
    _description = "API Core Configuration Loader"

    @api.model
    def _get_configuration_path(self):
        """返回 Core 随模块发布的 JSON 配置路径。"""
        return Path(__file__).resolve().parents[1] / "config" / "registry.json"

    @api.model
    def _get_component_configuration_path(self, config_name):
        """返回本工作包允许读取的静态组件配置路径。"""
        filenames = {
            "field_rules": "field_rules.json",
            "errors": "errors.json",
            "idempotency_rules": "idempotency_rules.json",
            "rate_limit_rules": "rate_limit_rules.json",
        }
        filename = filenames.get(config_name)
        if not filename:
            raise ValidationError(_("未知的 API Core 静态配置类型：%(name)s。") % {"name": config_name})
        return Path(__file__).resolve().parents[1] / "config" / filename

    @api.model
    def _read_validated_configuration(self, provider_module_names=None):
        """读取并校验基础 Registry 配置，返回配置字典和稳定指纹。

        本阶段只校验 Endpoint/Event 注册所需的基础结构，不提前定义后续
        Required、Type、Idempotency 等组件的详细配置 Schema。
        """
        config_path = self._get_configuration_path()
        try:
            raw_config = config_path.read_text(encoding="utf-8")
            config = json.loads(raw_config)
        except (OSError, UnicodeError, json.JSONDecodeError) as exc:
            _logger.warning("API Core JSON configuration cannot be read: %s", config_path.name)
            raise ValidationError(
                _("API Registry JSON 配置无法读取或解析，请检查配置文件。")
            ) from exc

        config = self._merge_registry_providers(config, provider_module_names=provider_module_names)
        self._validate_registry_configuration(config)
        canonical = json.dumps(config, ensure_ascii=False, sort_keys=True, separators=(",", ":"))
        fingerprint = hashlib.sha256(canonical.encode("utf-8")).hexdigest()
        return config, fingerprint

    @api.model
    def _validate_registry_configuration(self, config):
        """验证 Registry JSON 的最小公共结构和唯一性。"""
        if not isinstance(config, dict):
            raise ValidationError(_("API Registry JSON 顶层必须是对象。"))
        if set(config) != {"schema_version", "endpoints", "event_types"}:
            raise ValidationError(_("API Registry JSON 必须仅包含 schema_version、endpoints、event_types。"))
        if config.get("schema_version") != "1":
            raise ValidationError(_("API Registry JSON schema_version 必须为 1。"))
        if not isinstance(config.get("endpoints"), list) or not isinstance(config.get("event_types"), list):
            raise ValidationError(_("endpoints 与 event_types 必须是数组。"))

        endpoint_codes = set()
        endpoint_routes = set()
        endpoint_keys = {
            "code", "name", "route_path", "http_method", "direction", "requires_scope", "scope_type",
        }
        allowed_methods = {"GET", "POST", "PUT", "PATCH", "DELETE"}
        for index, endpoint in enumerate(config["endpoints"]):
            label = _("endpoints[%(index)s]") % {"index": index}
            if not isinstance(endpoint, dict) or set(endpoint) != endpoint_keys:
                raise ValidationError(_("%(item)s 必须包含且仅包含已定义的 Endpoint 元数据字段。") % {"item": label})
            self._validate_nonempty_string(endpoint, "code", label)
            self._validate_nonempty_string(endpoint, "name", label)
            route_path = self._validate_nonempty_string(endpoint, "route_path", label)
            method = self._validate_nonempty_string(endpoint, "http_method", label)
            direction = self._validate_nonempty_string(endpoint, "direction", label)
            if not route_path.startswith("/") or route_path.strip() != route_path:
                raise ValidationError(_("%(item)s.route_path 必须是无首尾空格的绝对路径。") % {"item": label})
            if method not in allowed_methods:
                raise ValidationError(_("%(item)s.http_method 不受支持。") % {"item": label})
            if direction not in {"inbound", "outbound"}:
                raise ValidationError(_("%(item)s.direction 必须为 inbound 或 outbound。") % {"item": label})
            if not isinstance(endpoint.get("requires_scope"), bool):
                raise ValidationError(_("%(item)s.requires_scope 必须是布尔值。") % {"item": label})
            scope_type = endpoint.get("scope_type")
            if endpoint["requires_scope"]:
                if not isinstance(scope_type, str) or not scope_type.strip():
                    raise ValidationError(_("%(item)s.scope_type 必须是非空字符串。") % {"item": label})
            elif scope_type is not None and not isinstance(scope_type, str):
                raise ValidationError(_("%(item)s.scope_type 必须是字符串或 null。") % {"item": label})

            code = endpoint["code"]
            route_key = (route_path.rstrip("/") or "/", method)
            if code in endpoint_codes:
                raise ValidationError(_("Endpoint Code %(code)s 在 JSON 中重复。") % {"code": code})
            if route_key in endpoint_routes:
                raise ValidationError(_("Endpoint 路由与 HTTP Method 在 JSON 中重复：%(path)s。") % {"path": route_path})
            endpoint_codes.add(code)
            endpoint_routes.add(route_key)

        event_keys = {"event_code", "schema_version", "name", "description"}
        event_identities = set()
        for index, event in enumerate(config["event_types"]):
            label = _("event_types[%(index)s]") % {"index": index}
            if not isinstance(event, dict) or set(event) != event_keys:
                raise ValidationError(_("%(item)s 必须包含且仅包含已定义的 Event Type 元数据字段。") % {"item": label})
            self._validate_nonempty_string(event, "event_code", label)
            self._validate_nonempty_string(event, "schema_version", label)
            self._validate_nonempty_string(event, "name", label)
            description = event.get("description")
            if description is not None and not isinstance(description, str):
                raise ValidationError(_("%(item)s.description 必须是字符串或 null。") % {"item": label})
            identity = (event["event_code"], event["schema_version"])
            if identity in event_identities:
                raise ValidationError(
                    _("Event Code %(code)s 的 Schema Version %(version)s 在 JSON 中重复。")
                    % {"code": identity[0], "version": identity[1]}
                )
            event_identities.add(identity)
        return True

    @api.model
    def _validate_nonempty_string(self, values, field_name, item_label):
        """校验配置值为非空、无首尾空格的文本。"""
        value = values.get(field_name)
        if not isinstance(value, str) or not value or value.strip() != value:
            raise ValidationError(_("%(item)s.%(field)s 必须是非空且无首尾空格的字符串。") % {
                "item": item_label,
                "field": field_name,
            })
        return value

    @api.model
    def get_runtime_config(self):
        """提供统一运行时配置读取入口，返回已校验的 JSON 配置快照。"""
        config, _fingerprint = self._read_validated_configuration()
        return config

    @api.model
    def get_component_config(self, config_name):
        """通过统一 Loader 读取并校验组件静态规则。

        参数：config_name 为 field_rules、errors、idempotency_rules 或 rate_limit_rules。
        返回：已通过相应结构校验的配置字典；不向调用方暴露文件句柄。
        """
        path = self._get_component_configuration_path(config_name)
        try:
            config = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, UnicodeError, json.JSONDecodeError) as exc:
            _logger.error("API Core %s JSON cannot be loaded", config_name)
            raise ValidationError(
                _("API Core %(name)s JSON 配置无法读取或解析。") % {"name": config_name}
            ) from exc

        config = self._merge_component_providers(config_name, config)
        if config_name == "field_rules":
            self._validate_field_rules_configuration(config)
        elif config_name == "errors":
            self._validate_error_catalog_configuration(config)
        elif config_name == "idempotency_rules":
            self._validate_idempotency_configuration(config)
        elif config_name == "rate_limit_rules":
            self._validate_rate_limit_configuration(config)
        return config

    @api.model
    def _get_provider_configuration_paths(self, config_name, provider_module_names=None):
        """发现已安装业务模块通过约定目录提供的 Core 配置片段。

        Core 只读取通用 JSON 结构，不知道提供方的业务模型或接口语义；Core 单独安装时
        仅返回 Core 自身配置。将待安装/待升级模块也纳入发现范围，确保模块升级期间
        Core 先于业务模块加载时仍可同步本次发布的配置片段。
        """
        filenames = {
            "registry": "registry.json",
            "field_rules": "field_rules.json",
            "errors": "errors.json",
            "idempotency_rules": "idempotency_rules.json",
            "rate_limit_rules": "rate_limit_rules.json",
        }
        filename = filenames.get(config_name)
        if not filename:
            raise ValidationError(_("未知的 API Core 配置类型：%(name)s。") % {"name": config_name})
        installed_modules = self.env["ir.module.module"].sudo().search(
            [("state", "in", ("installed", "to install", "to upgrade"))], order="name",
        ).mapped("name")
        # 模块迁移钩子可能早于状态切换为 installed；调用方可显式声明当前发布方。
        module_names = list(dict.fromkeys(installed_modules + list(provider_module_names or [])))
        provider_paths = []
        for module_name in module_names:
            module_path = get_module_path(module_name)
            if not module_path:
                continue
            candidate = Path(module_path) / "config" / "api_core" / filename
            if candidate.is_file():
                provider_paths.append((module_name, candidate))
        return provider_paths

    @api.model
    def _read_provider_fragment(self, module_name, path):
        """解析一个业务模块提供的静态 JSON 片段并返回原始字典。"""
        try:
            fragment = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, UnicodeError, json.JSONDecodeError) as exc:
            _logger.error("API Core provider JSON cannot be loaded: module=%s file=%s", module_name, path.name)
            raise ValidationError(
                _("模块 %(module)s 的 API Core 配置无法读取或解析。") % {"module": module_name}
            ) from exc
        if not isinstance(fragment, dict):
            raise ValidationError(_("模块 %(module)s 的 API Core 配置顶层必须是对象。") % {
                "module": module_name,
            })
        return fragment

    @api.model
    def _merge_registry_providers(self, base_config, provider_module_names=None):
        """将已安装业务模块的 Endpoint/Event 声明合并后统一校验。"""
        config = {key: list(value) if isinstance(value, list) else value for key, value in base_config.items()}
        endpoint_codes = {item.get("code") for item in config.get("endpoints", []) if isinstance(item, dict)}
        event_identities = {
            (item.get("event_code"), item.get("schema_version"))
            for item in config.get("event_types", []) if isinstance(item, dict)
        }
        for module_name, path in self._get_provider_configuration_paths(
            "registry", provider_module_names=provider_module_names,
        ):
            fragment = self._read_provider_fragment(module_name, path)
            if set(fragment) != {"schema_version", "endpoints", "event_types"}:
                raise ValidationError(_("模块 %(module)s 的 Registry 片段结构无效。") % {"module": module_name})
            if fragment.get("schema_version") != config.get("schema_version"):
                raise ValidationError(_("模块 %(module)s 的 Registry schema_version 与 Core 不一致。") % {
                    "module": module_name,
                })
            for endpoint in fragment.get("endpoints", []):
                code = endpoint.get("code") if isinstance(endpoint, dict) else None
                if code in endpoint_codes:
                    raise ValidationError(_("Endpoint Code %(code)s 被多个配置来源重复声明。") % {"code": code})
                endpoint_codes.add(code)
                config["endpoints"].append(endpoint)
            for event in fragment.get("event_types", []):
                identity = (
                    event.get("event_code"), event.get("schema_version"),
                ) if isinstance(event, dict) else (None, None)
                if identity in event_identities:
                    raise ValidationError(_("Event Type %(code)s v%(version)s 被重复声明。") % {
                        "code": identity[0], "version": identity[1],
                    })
                event_identities.add(identity)
                config["event_types"].append(event)
        return config

    @api.model
    def _merge_component_providers(self, config_name, base_config):
        """合并业务模块独立维护的字段、幂等及其他 Core 组件规则。"""
        config = dict(base_config)
        merge_key = "errors" if config_name == "errors" else "endpoints"
        current_values = dict(config.get(merge_key) or {})
        for module_name, path in self._get_provider_configuration_paths(config_name):
            fragment = self._read_provider_fragment(module_name, path)
            if set(fragment) != {"schema_version", merge_key}:
                raise ValidationError(_("模块 %(module)s 的 %(kind)s 配置片段结构无效。") % {
                    "module": module_name, "kind": config_name,
                })
            if fragment.get("schema_version") != config.get("schema_version"):
                raise ValidationError(_("模块 %(module)s 的 %(kind)s schema_version 与 Core 不一致。") % {
                    "module": module_name, "kind": config_name,
                })
            additions = fragment.get(merge_key)
            if not isinstance(additions, dict):
                raise ValidationError(_("模块 %(module)s 的 %(kind)s 配置片段必须包含对象。") % {
                    "module": module_name, "kind": config_name,
                })
            duplicate_keys = set(current_values).intersection(additions)
            if duplicate_keys:
                raise ValidationError(_("%(kind)s 配置键由多个来源重复声明：%(keys)s。") % {
                    "kind": config_name, "keys": ", ".join(sorted(duplicate_keys)),
                })
            current_values.update(additions)
        config[merge_key] = current_values
        return config

    @api.model
    def _validate_idempotency_configuration(self, config):
        """校验 Inbound/Outbound 幂等策略，避免未识别行为被当作默认策略。"""
        if not isinstance(config, dict) or set(config) != {"schema_version", "defaults", "endpoints"}:
            raise ValidationError(_("Idempotency JSON 必须包含 schema_version、defaults 和 endpoints。"))
        if config["schema_version"] != "1" or not isinstance(config["defaults"], dict):
            raise ValidationError(_("Idempotency JSON schema_version 或 defaults 格式无效。"))
        if set(config["defaults"]) != {"inbound", "outbound"}:
            raise ValidationError(_("Idempotency defaults 必须同时定义 inbound 和 outbound。"))
        if not isinstance(config["endpoints"], dict):
            raise ValidationError(_("Idempotency endpoints 必须是对象。"))

        self._validate_idempotency_direction("inbound", config["defaults"]["inbound"])
        self._validate_idempotency_direction("outbound", config["defaults"]["outbound"])
        for endpoint_code, endpoint_rules in config["endpoints"].items():
            if not isinstance(endpoint_code, str) or not endpoint_code.strip() or not isinstance(endpoint_rules, dict):
                raise ValidationError(_("Idempotency Endpoint 规则必须使用非空代码和对象。"))
            if set(endpoint_rules) - {"inbound", "outbound"}:
                raise ValidationError(_("Idempotency Endpoint 规则只能包含 inbound/outbound。"))
            for direction, rule in endpoint_rules.items():
                merged_rule = dict(config["defaults"][direction], **rule)
                self._validate_idempotency_direction(direction, merged_rule)
        return True

    @api.model
    def _validate_idempotency_direction(self, direction, rule):
        """校验单个方向的幂等规则及可忽略顺序的 JSON 数组路径。"""
        allowed = (
            {"mode", "on_duplicate", "retry_failed", "unordered_array_paths"}
            if direction == "inbound"
            else {"mode", "retry_failed", "retry_unknown", "processing_timeout_seconds", "unordered_array_paths"}
        )
        if not isinstance(rule, dict) or set(rule) - allowed:
            raise ValidationError(_("Idempotency %(direction)s 规则包含未知字段。") % {"direction": direction})
        expected_mode = {"once", "repeatable"} if direction == "inbound" else {"stable_event"}
        if rule.get("mode") not in expected_mode:
            raise ValidationError(_("Idempotency %(direction)s mode 无效。") % {"direction": direction})
        if direction == "inbound":
            if rule.get("on_duplicate", "return_previous") not in {"return_previous", "reject"}:
                raise ValidationError(_("Inbound on_duplicate 必须为 return_previous 或 reject。"))
        else:
            if rule.get("retry_unknown", "manual") != "manual":
                raise ValidationError(_("Outbound UNKNOWN 只允许人工处理，不可配置自动重试。"))
            timeout = rule.get("processing_timeout_seconds", 120)
            if not isinstance(timeout, int) or isinstance(timeout, bool) or timeout <= 0:
                raise ValidationError(_("Outbound processing_timeout_seconds 必须为正整数。"))
        retry_failed = rule.get("retry_failed", True)
        if not isinstance(retry_failed, bool):
            raise ValidationError(_("Idempotency retry_failed 必须为布尔值。"))
        paths = rule.get("unordered_array_paths", [])
        if (
            not isinstance(paths, list)
            or any(not isinstance(path, str) or not path.strip() or path.strip() != path for path in paths)
            or len(paths) != len(set(paths))
        ):
            raise ValidationError(_("unordered_array_paths 必须是唯一的非空路径数组。"))
        return True

    @api.model
    def _validate_rate_limit_configuration(self, config):
        """校验按 API User/Endpoint 共享的固定窗口限流规则。"""
        if not isinstance(config, dict) or set(config) != {"schema_version", "defaults", "endpoints"}:
            raise ValidationError(_("Rate Limit JSON 必须包含 schema_version、defaults 和 endpoints。"))
        if config["schema_version"] != "1" or not isinstance(config["defaults"], dict):
            raise ValidationError(_("Rate Limit JSON schema_version 或 defaults 格式无效。"))
        if set(config["defaults"]) != {"max_requests", "window_seconds", "retention_days"}:
            raise ValidationError(_("Rate Limit defaults 字段不完整或包含未知字段。"))
        self._validate_rate_limit_rule(config["defaults"])
        if not isinstance(config["endpoints"], dict):
            raise ValidationError(_("Rate Limit endpoints 必须是对象。"))
        for endpoint_code, rule in config["endpoints"].items():
            if not isinstance(endpoint_code, str) or not endpoint_code.strip():
                raise ValidationError(_("Rate Limit Endpoint Code 必须是非空字符串。"))
            if not isinstance(rule, dict) or set(rule) - {"max_requests", "window_seconds"}:
                raise ValidationError(_("Rate Limit Endpoint 规则仅支持 max_requests/window_seconds。"))
            self._validate_rate_limit_rule(dict(config["defaults"], **rule))
        return True

    @api.model
    def _validate_rate_limit_rule(self, rule):
        """验证限流阈值、时间窗和可选保留天数均为有效正整数。"""
        for key in ("max_requests", "window_seconds", "retention_days"):
            value = rule.get(key)
            if value is None and key == "retention_days":
                continue
            if not isinstance(value, int) or isinstance(value, bool) or value <= 0:
                raise ValidationError(_("Rate Limit %(key)s 必须是正整数。") % {"key": key})
        return True

    @api.model
    def _validate_field_rules_configuration(self, config):
        """校验字段规则 JSON 的版本、Endpoint schema 及递归字段规则。"""
        if not isinstance(config, dict) or set(config) != {"schema_version", "endpoints"}:
            raise ValidationError(_("字段规则 JSON 必须包含 schema_version 和 endpoints。"))
        if config["schema_version"] != "1" or not isinstance(config["endpoints"], dict):
            raise ValidationError(_("字段规则 JSON schema_version 或 endpoints 格式无效。"))
        for endpoint_code, endpoint_rules in config["endpoints"].items():
            if not isinstance(endpoint_code, str) or not endpoint_code.strip():
                raise ValidationError(_("字段规则 Endpoint Code 必须为非空字符串。"))
            if not isinstance(endpoint_rules, dict) or set(endpoint_rules) != {"request", "response"}:
                raise ValidationError(_("Endpoint %(code)s 必须定义 request 和 response schema。") % {
                    "code": endpoint_code,
                })
            for direction, schema in endpoint_rules.items():
                self._validate_schema_node(schema, "%s.%s" % (endpoint_code, direction), root=True)
        return True

    @api.model
    def _validate_schema_node(self, node, path, root=False):
        """递归检查字段节点结构，防止未知规则或错误类型进入运行时。"""
        allowed_types = {"object", "array", "string", "integer", "number", "decimal", "boolean", "date", "datetime"}
        allowed_keys = {
            "type", "required", "nullable", "allow_empty", "format", "precision", "scale",
            "items", "properties", "enum", "min_items", "min_length", "max_length",
        }
        if not isinstance(node, dict) or "type" not in node or set(node) - allowed_keys:
            raise ValidationError(_("字段规则 %(path)s 结构无效。") % {"path": path})
        field_type = node.get("type")
        if field_type not in allowed_types:
            raise ValidationError(_("字段规则 %(path)s 使用了不支持的类型。") % {"path": path})
        for flag in ("required", "nullable", "allow_empty"):
            if flag in node and not isinstance(node[flag], bool):
                raise ValidationError(_("字段规则 %(path)s.%(flag)s 必须是布尔值。") % {
                    "path": path, "flag": flag,
                })
        if root and field_type != "object":
            raise ValidationError(_("Endpoint schema 根节点必须为 object：%(path)s。") % {"path": path})
        if field_type == "object":
            properties = node.get("properties", {})
            if not isinstance(properties, dict):
                raise ValidationError(_("字段规则 %(path)s.properties 必须是对象。") % {"path": path})
            if "items" in node:
                raise ValidationError(_("object 字段不允许配置 items：%(path)s。") % {"path": path})
            for name, child in properties.items():
                if not isinstance(name, str) or not name:
                    raise ValidationError(_("字段规则 %(path)s 存在空字段名。") % {"path": path})
                self._validate_schema_node(child, "%s.%s" % (path, name))
        elif field_type == "array":
            if not isinstance(node.get("items"), dict):
                raise ValidationError(_("array 字段必须定义 items：%(path)s。") % {"path": path})
            if "properties" in node:
                raise ValidationError(_("array 字段不允许配置 properties：%(path)s。") % {"path": path})
            min_items = node.get("min_items")
            if min_items is not None and (not isinstance(min_items, int) or isinstance(min_items, bool) or min_items < 0):
                raise ValidationError(_("字段规则 %(path)s.min_items 必须为非负整数。") % {"path": path})
            self._validate_schema_node(node["items"], "%s[]" % path)
        elif "properties" in node or "items" in node:
            raise ValidationError(_("标量字段不允许配置 properties/items：%(path)s。") % {"path": path})
        if field_type != "string" and ("min_length" in node or "max_length" in node):
            raise ValidationError(_("仅 string 字段允许配置长度约束：%(path)s。") % {"path": path})
        if field_type == "string":
            for key in ("min_length", "max_length"):
                value = node.get(key)
                if value is not None and (
                    not isinstance(value, int) or isinstance(value, bool) or value < 0
                ):
                    raise ValidationError(_("字段规则 %(path)s.%(key)s 必须为非负整数。") % {
                        "path": path, "key": key,
                    })
            if (
                node.get("min_length") is not None
                and node.get("max_length") is not None
                and node["min_length"] > node["max_length"]
            ):
                raise ValidationError(_("字段规则 %(path)s.min_length 不得大于 max_length。") % {"path": path})
        if field_type not in {"date", "datetime"} and "format" in node:
            raise ValidationError(_("仅 date/datetime 字段允许配置 format：%(path)s。") % {"path": path})
        if "enum" in node and not isinstance(node["enum"], list):
            raise ValidationError(_("字段规则 %(path)s.enum 必须是数组。") % {"path": path})
        if field_type in {"date", "datetime"} and "format" in node and not isinstance(node["format"], str):
            raise ValidationError(_("字段规则 %(path)s.format 必须是字符串。") % {"path": path})
        if field_type == "decimal":
            for key in ("precision", "scale"):
                value = node.get(key)
                if value is not None and (not isinstance(value, int) or isinstance(value, bool) or value < 0):
                    raise ValidationError(_("字段规则 %(path)s.%(key)s 必须是非负整数。") % {
                        "path": path, "key": key,
                    })
            if node.get("precision") is not None and node.get("scale") is not None and node["scale"] > node["precision"]:
                raise ValidationError(_("字段规则 %(path)s.scale 不得大于 precision。") % {"path": path})
        return True

    @api.model
    def _validate_error_catalog_configuration(self, config):
        """校验错误码目录，保证每个错误都能安全映射到类别、消息和状态码。"""
        if not isinstance(config, dict) or set(config) != {"schema_version", "errors"}:
            raise ValidationError(_("Error JSON 必须包含 schema_version 和 errors。"))
        if config["schema_version"] != "1" or not isinstance(config["errors"], dict):
            raise ValidationError(_("Error JSON schema_version 或 errors 格式无效。"))
        for code, definition in config["errors"].items():
            if not isinstance(code, str) or not code.strip() or not isinstance(definition, dict):
                raise ValidationError(_("Error JSON 存在无效的错误码定义。"))
            if set(definition) != {"category", "message", "http_status"}:
                raise ValidationError(_("错误码 %(code)s 必须只包含 category、message、http_status。") % {
                    "code": code,
                })
            if not isinstance(definition["category"], str) or not definition["category"].strip():
                raise ValidationError(_("错误码 %(code)s category 必须为非空字符串。") % {"code": code})
            if not isinstance(definition["message"], str) or not definition["message"].strip():
                raise ValidationError(_("错误码 %(code)s message 必须为非空字符串。") % {"code": code})
            status = definition["http_status"]
            if not isinstance(status, int) or isinstance(status, bool) or not 400 <= status <= 599:
                raise ValidationError(_("错误码 %(code)s http_status 必须为 400–599。") % {"code": code})
        return True

    @api.model
    def synchronize_registry(self, provider_module_names=None):
        """将 JSON 协议定义同步到 Registry，保留独立运行管理数据。

        协议元数据只由本方法的受控超级用户写入；Endpoint/Event 的 active、
        API User 授权关系等运行时数据不会被 JSON 同步覆盖。
        """
        if not self.env.su and not self.env.user.has_group("base.group_system"):
            raise AccessError(_("只有系统管理员可以同步 API Registry 配置。"))

        config, fingerprint = self._read_validated_configuration(provider_module_names=provider_module_names)
        params = self.env["ir.config_parameter"].sudo()
        if params.get_param("wd_api_integration_core.registry_fingerprint") == fingerprint:
            if params.get_param("wd_api_integration_core.registry_load_status") != "已加载":
                params.set_param("wd_api_integration_core.registry_load_status", "已加载")
                params.set_param("wd_api_integration_core.registry_load_error", False)
            return {
                "fingerprint": fingerprint,
                "endpoint_count": len(config["endpoints"]),
                "event_type_count": len(config["event_types"]),
                "changed": False,
            }

        sync_context = {_SYNC_CONTEXT_KEY: True}
        endpoints = self.env["wd.api.core.endpoint"].sudo().with_context(**sync_context)
        endpoint_definitions = {item["code"]: item for item in config["endpoints"]}
        for existing in endpoints.with_context(active_test=False).search([]):
            definition = endpoint_definitions.get(existing.code)
            if not definition:
                if existing.protocol_available:
                    existing.write({"protocol_available": False})
                continue
            values = dict(definition, protocol_available=True, config_fingerprint=fingerprint)
            endpoint_definitions.pop(existing.code)
            changed_values = {
                key: value for key, value in values.items()
                if existing[key] != value
            }
            if changed_values:
                existing.write(changed_values)
        for definition in endpoint_definitions.values():
            endpoints.create(dict(definition, protocol_available=True, config_fingerprint=fingerprint))

        event_types = self.env["wd.api.core.event.type"].sudo().with_context(**sync_context)
        event_definitions = {
            (item["event_code"], item["schema_version"]): item
            for item in config["event_types"]
        }
        for existing in event_types.with_context(active_test=False).search([]):
            identity = (existing.event_code, existing.schema_version)
            definition = event_definitions.pop(identity, None)
            if not definition:
                if existing.protocol_available:
                    existing.write({"protocol_available": False})
                continue
            values = dict(definition, protocol_available=True, config_fingerprint=fingerprint)
            changed_values = {
                key: value for key, value in values.items()
                if existing[key] != value
            }
            if changed_values:
                existing.write(changed_values)
        for definition in event_definitions.values():
            event_types.create(dict(definition, protocol_available=True, config_fingerprint=fingerprint))

        params.set_param("wd_api_integration_core.registry_fingerprint", fingerprint)
        params.set_param("wd_api_integration_core.registry_loaded_at", fields.Datetime.now())
        params.set_param("wd_api_integration_core.registry_load_status", "已加载")
        params.set_param("wd_api_integration_core.registry_load_error", False)
        _logger.info(
            "API Registry synchronized from JSON: %s endpoint(s), %s event type(s)",
            len(config["endpoints"]), len(config["event_types"]),
        )
        return {
            "fingerprint": fingerprint,
            "endpoint_count": len(config["endpoints"]),
            "event_type_count": len(config["event_types"]),
            "changed": True,
        }
