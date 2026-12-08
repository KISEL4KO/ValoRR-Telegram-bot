import asyncio
import logging
import sys
from os import getenv
from pathlib import Path

from aiogram import Bot, Dispatcher
from aiogram.client.default import DefaultBotProperties
from aiogram.enums import ParseMode
from dotenv import load_dotenv

from app.adapters.api.valorant_api import ValorantApiClient
from app.adapters.charts.renderer import MatplotlibChartRenderer
from app.adapters.storage.file_repo import FileLoreRepository, JsonStatsRepository
from app.adapters.storage.sqlite_repo import SqliteAgentRepository
from app.adapters.telegram.handlers import create_router
from app.use_cases.agent_queries import AgentUseCases
from app.use_cases.sync_agents import sync_agents

BASE_DIR = Path(__file__).resolve().parent


async def main() -> None:
    load_dotenv()
    token = getenv("BOT_TOKEN")
    if not token:
        raise RuntimeError("BOT_TOKEN не найден — проверь файл .env")

    # 1. Инициализируем адаптеры внешнего мира
    api_client = ValorantApiClient()
    agent_repo = SqliteAgentRepository(BASE_DIR / "valo_bot.db")
    stats_repo = JsonStatsRepository(BASE_DIR / "statistics")
    lore_repo = FileLoreRepository(BASE_DIR / "lore")
    chart_renderer = MatplotlibChartRenderer()

    # 2. Обновляем справочник агентов и прогреваем кэш статистики
    try:
        await asyncio.to_thread(sync_agents, api_client, agent_repo)
    except Exception as e:
        logging.warning("Не удалось обновить данные: %s", e)
        if not agent_repo.get_version():
            raise RuntimeError("База пустая, а valorant-api недоступен — бот не сможет работать") from e

    stats_repo.reload()

    # 3. Собираем слой сценариев (Use Cases) и подключаем Telegram-роутер
    use_cases = AgentUseCases(
        agents=agent_repo,
        stats=stats_repo,
        lore=lore_repo,
        charts=chart_renderer,
    )

    missing_lore = use_cases.find_agents_without_lore()
    if missing_lore:
        logging.warning("Нет файла лора для: %s", ", ".join(missing_lore))

    dp = Dispatcher()
    dp.include_router(create_router(use_cases))

    bot = Bot(token=token, default=DefaultBotProperties(parse_mode=ParseMode.HTML))
    await dp.start_polling(bot)


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO, stream=sys.stdout)
    asyncio.run(main())