"""仅在 ORM 完成模式检查后导入已审核的旧权限。"""

from asyncio import to_thread

from nonebot import get_driver, logger

from .config import data_manager, plugin_data_dir
from .legacy import scan
from .storage import initialize


@get_driver().on_startup
async def load_config() -> None:
    data_manager.init()
    batch = await to_thread(scan, plugin_data_dir)
    if batch.groups or batch.members:
        logger.info(
            "LitePerm JSON 预检：{} 个主体、{} 个权限组、{} 条关系，摘要 {}",
            len(batch.members),
            len(batch.groups),
            len(batch.memberships),
            batch.digest,
        )
        for warning in batch.warnings:
            logger.warning("LitePerm: {}", warning)
        await initialize(batch, data_manager.config.import_digest)
    else:
        await initialize(None, "")
    logger.info("LitePerm 权限库已就绪")
