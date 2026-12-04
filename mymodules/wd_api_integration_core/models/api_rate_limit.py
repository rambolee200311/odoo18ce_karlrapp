import math
import time
from datetime import datetime, timezone

from odoo import SUPERUSER_ID, api, fields, models, _
from odoo.exceptions import AccessError, ValidationError
from psycopg2 import errors, sql


class ApiCoreRateCounter(models.Model):
    """持久化每个 API User、Endpoint 和固定时间窗的共享计数。"""

    _name = "wd.api.core.rate.counter"
    _description = "API Core Rate Limit Counter"
    _order = "window_start desc, id desc"

    api_user_id = fields.Many2one("wd.api.core.api.user", string="API User", required=True, ondelete="cascade", index=True)
    endpoint_code = fields.Char(string="Endpoint Code", required=True, index=True)
    window_start = fields.Datetime(string="窗口开始（UTC）", required=True, index=True)
    request_count = fields.Integer(string="请求数", required=True, default=0)

    _sql_constraints = [
        (
            "user_endpoint_window_unique",
            "unique(api_user_id, endpoint_code, window_start)",
            "相同 API User、Endpoint 和窗口只能有一条限流计数。",
        ),
    ]

    @api.model_create_multi
    def create(self, vals_list):
        """计数只能由限流服务的数据库原子操作写入。"""
        raise AccessError(_("Rate Limit 计数只能由 API Core 限流服务维护。"))

    def write(self, values):
        """阻止 UI/RPC 绕过共享计数器修改限流状态。"""
        raise AccessError(_("Rate Limit 计数只能由 API Core 限流服务维护。"))


class ApiCoreRateLimiter(models.AbstractModel):
    """使用 PostgreSQL 原子 Upsert 在所有 Odoo Worker 间共享限流状态。"""

    _name = "wd.api.core.rate.limiter"
    _description = "API Core Rate Limiter"

    @api.model
    def _rule(self, endpoint_code):
        """按 Endpoint 返回静态 JSON 中定义的阈值、窗口和保留期限。"""
        config = self.env["wd.api.core.configuration"].sudo().get_component_config("rate_limit_rules")
        return dict(config["defaults"], **config["endpoints"].get(endpoint_code, {}))

    @api.model
    def reserve(self, api_user_id, endpoint_code, now=None):
        """原子占用一个共享名额，返回允许状态、阈值和窗口重置时间。

        参数：api_user_id 是通过认证的 API User 记录 ID；endpoint_code 是静态 Endpoint Code。
        返回：固定窗口中的当前计数及是否在阈值以内。计数独立提交，不随业务回滚而退还。
        """
        if not isinstance(api_user_id, int) or isinstance(api_user_id, bool) or api_user_id <= 0:
            raise ValidationError(_("Rate Limiter 需要有效的 API User ID。"))
        if not isinstance(endpoint_code, str) or not endpoint_code.strip():
            raise ValidationError(_("Rate Limiter 需要有效的 Endpoint Code。"))
        try:
            rule = self._rule(endpoint_code)
        except ValidationError as exception:
            raise self.env["wd.api.core.error"].sudo().make_error(
                "RATE03", details="Invalid rate configuration: %s" % exception,
            ) from exception
        limit = rule["max_requests"]
        window_seconds = rule["window_seconds"]
        timestamp = fields.Datetime.to_datetime(now or fields.Datetime.now())
        timestamp = timestamp.replace(tzinfo=timezone.utc) if timestamp.tzinfo is None else timestamp.astimezone(timezone.utc)
        epoch = math.floor(timestamp.timestamp() / window_seconds) * window_seconds
        window_start = datetime.fromtimestamp(epoch, tz=timezone.utc).replace(tzinfo=None)
        window_end = epoch + window_seconds

        # 单条 INSERT ... ON CONFLICT 是跨进程原子递增；ORM 的 search+write 会在多 Worker
        # 并发下形成丢失更新，因此这里只用参数化 SQL 改写计数表，业务模型仍全部使用 ORM。
        request_count = False
        for attempt in range(1, 6):
            try:
                with self.env.registry.cursor() as cr:
                    counter_model = self.env.registry["wd.api.core.rate.counter"]
                    table = sql.Identifier(counter_model._table)
                    now_value = fields.Datetime.now()
                    cr.execute(sql.SQL("""
                        INSERT INTO {} (
                            api_user_id, endpoint_code, window_start, request_count,
                            create_uid, create_date, write_uid, write_date
                        ) VALUES (%s, %s, %s, 1, %s, %s, %s, %s)
                        ON CONFLICT (api_user_id, endpoint_code, window_start)
                        DO UPDATE SET
                            request_count = {}.request_count + 1,
                            write_uid = EXCLUDED.write_uid,
                            write_date = EXCLUDED.write_date
                        RETURNING request_count
                    """).format(table, table), (
                        api_user_id, endpoint_code, window_start, SUPERUSER_ID,
                        now_value, SUPERUSER_ID, now_value,
                    ))
                    request_count = cr.fetchone()[0]
                    cr.commit()
                break
            except (errors.SerializationFailure, errors.DeadlockDetected, errors.LockNotAvailable) as exception:
                # REPEATABLE READ 下并发 UPSERT 可能要求事务重试；全新游标获取新快照后可原子递增。
                if attempt == 5:
                    raise self.env["wd.api.core.error"].sudo().make_error(
                        "RATE02", details="Rate counter reservation failed after retries: %s: %s" % (
                            type(exception).__name__, exception,
                        ),
                    ) from exception
                time.sleep(min(attempt * 0.01, 0.08))
            except Exception as exception:
                raise self.env["wd.api.core.error"].sudo().make_error(
                    "RATE02", details="Rate counter reservation failed: %s: %s" % (
                        type(exception).__name__, exception,
                    ),
                ) from exception

        remaining = max(1, math.ceil(window_end - timestamp.timestamp()))
        return {
            "allowed": request_count <= limit,
            "request_count": request_count,
            "limit": limit,
            "window_start": window_start,
            "retry_after": remaining,
        }

    @api.model
    def cleanup_old_windows(self):
        """清理超过 JSON 保留期的非审计计数，避免限流表无限增长。"""
        config = self.env["wd.api.core.configuration"].sudo().get_component_config("rate_limit_rules")
        retention_days = config["defaults"]["retention_days"]
        cutoff = fields.Datetime.subtract(fields.Datetime.now(), days=retention_days)
        records = self.env["wd.api.core.rate.counter"].sudo().search([("window_start", "<", cutoff)])
        # 限流窗口只是运行状态而非审计记录，按配置保留期通过 ORM 清理。
        if records:
            records.unlink()
        return len(records)
