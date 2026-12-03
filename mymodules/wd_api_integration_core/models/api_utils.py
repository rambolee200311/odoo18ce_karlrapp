from odoo import SUPERUSER_ID, api


def environment_on_registry_cursor(cr, registry, uid=SUPERUSER_ID, context=None):
    """在当前已加载的 Registry 上，为独立数据库游标创建隔离 ORM Environment。

    参数：cr 为独立数据库游标，registry 为调用方当前 Registry，uid/context 为执行身份与上下文。
    返回：使用独立 ORM transaction/cache 的 Environment，不重新查找或加载 Registry。
    """
    # 子事务必须沿用调用方已加载的 Registry。测试加载期间其他线程若再次查找 Registry，
    # 会等待主加载线程持有的全局锁并形成死锁；显式绑定 Transaction 可避免该锁竞争。
    if cr.transaction is None:
        cr.transaction = api.Transaction(registry)
    return api.Environment(cr, uid, context or {}, su=uid == SUPERUSER_ID)
