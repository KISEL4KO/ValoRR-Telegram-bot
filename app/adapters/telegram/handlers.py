import asyncio
import html
import logging
from pathlib import Path
from typing import Any

from aiogram import Bot, F, Router
from aiogram.exceptions import TelegramAPIError, TelegramBadRequest
from aiogram.filters import CommandStart
from aiogram.types import (
    BufferedInputFile,
    CallbackQuery,
    FSInputFile,
    InlineKeyboardMarkup,
    InputMediaPhoto,
    InputRichMessage,
    Message,
)

from app.adapters.telegram.callbacks import AbilityCb, AgentCb, MenuCb, RoleCb
from app.adapters.telegram.keyboards import (
    ability_kb,
    agent_kb,
    agents_kb,
    main_menu_kb,
    roles_kb,
)
from app.adapters.telegram.presenters import (
    present_ability_detail,
    present_card,
    present_lore_html,
    present_lore_markdown,
)
from app.domain.models import Agent
from app.use_cases.agent_queries import AgentUseCases


def _is_active_ability_button(call: CallbackQuery) -> bool:
    markup = call.message.reply_markup if call.message else None
    if not markup or not call.data:
        return False
    for row in markup.inline_keyboard:
        for btn in row:
            if btn.callback_data == call.data:
                return btn.text.startswith("•") and btn.text.endswith("•")
    return False


def create_router(use_cases: AgentUseCases) -> Router:
    """Создаёт роутер Telegram с внедрённым слоем сценариев (Use Cases)."""
    router = Router()
    anim_cache: dict[str, str] = {}
    lore_anims: dict[int, int] = {}

    async def safe_delete(bot: Bot, chat_id: int, message_id: int) -> None:
        try:
            await bot.delete_message(chat_id, message_id)
        except TelegramBadRequest:
            pass

    async def clear_lore_anim(bot: Bot, chat_id: int) -> None:
        msg_id = lore_anims.pop(chat_id, None)
        if msg_id:
            await safe_delete(bot, chat_id, msg_id)

    async def show_photo(
        call: CallbackQuery,
        png: bytes,
        filename: str,
        caption: str,
        kb: InlineKeyboardMarkup,
    ) -> None:
        await clear_lore_anim(call.bot, call.message.chat.id)
        photo = BufferedInputFile(png, filename=filename)
        caption = caption[:1024]

        if call.message.photo:
            try:
                await call.message.edit_media(
                    InputMediaPhoto(media=photo, caption=caption),
                    reply_markup=kb,
                )
                return
            except TelegramBadRequest as e:
                if "message is not modified" in str(e):
                    return

        await safe_delete(call.bot, call.message.chat.id, call.message.message_id)
        await call.message.answer_photo(photo, caption=caption, reply_markup=kb)

    async def show_text(call: CallbackQuery, text: str, kb: InlineKeyboardMarkup) -> None:
        await clear_lore_anim(call.bot, call.message.chat.id)
        if call.message.text is None:
            await safe_delete(call.bot, call.message.chat.id, call.message.message_id)
            await call.message.answer(text, reply_markup=kb)
        else:
            try:
                await call.message.edit_text(text, reply_markup=kb)
            except TelegramBadRequest as e:
                if "message is not modified" not in str(e):
                    raise

    async def show_card(
        call: CallbackQuery,
        agent: Agent,
        stat_abilities: list[dict[str, Any]] | None = None,
    ) -> None:
        await clear_lore_anim(call.bot, call.message.chat.id)
        kb = agent_kb(agent, "card", stat_abilities=stat_abilities)
        caption = present_card(agent)[:1024]

        if agent.portrait_url and call.message.photo:
            try:
                await call.message.edit_media(
                    InputMediaPhoto(media=agent.portrait_url, caption=caption),
                    reply_markup=kb,
                )
                return
            except TelegramBadRequest as e:
                if "message is not modified" in str(e):
                    return

        await safe_delete(call.bot, call.message.chat.id, call.message.message_id)
        if agent.portrait_url:
            await call.message.answer_photo(agent.portrait_url, caption=caption, reply_markup=kb)
        else:
            await call.message.answer(caption, reply_markup=kb)

    async def show_lore(
        call: CallbackQuery,
        agent: Agent,
        raw_md: str | None,
        video: Path | None,
    ) -> None:
        kb = agent_kb(agent, "lore")
        await clear_lore_anim(call.bot, call.message.chat.id)
        await safe_delete(call.bot, call.message.chat.id, call.message.message_id)

        if video is not None:
            media = anim_cache.get(video.name) or FSInputFile(video)
            anim_msg = await call.message.answer_animation(media)
            media_obj = anim_msg.animation or anim_msg.video
            if media_obj:
                anim_cache[video.name] = media_obj.file_id
            lore_anims[call.message.chat.id] = anim_msg.message_id

        md = present_lore_markdown(agent, raw_md)
        if md is not None:
            try:
                await call.message.answer_rich(InputRichMessage(markdown=md), reply_markup=kb)
                return
            except TelegramAPIError as e:
                logging.warning("Rich-лор %s не отправился, шлю обычный текст: %s", agent.name, e)
        await call.message.answer(present_lore_html(agent, raw_md), reply_markup=kb)

    @router.message(CommandStart())
    async def cmd_start(message: Message) -> None:
        await clear_lore_anim(message.bot, message.chat.id)
        await message.answer(
            "Привет! Здесь лор и способности агентов VALORANT.\nВыбери раздел:",
            reply_markup=main_menu_kb(),
        )

    @router.callback_query(MenuCb.filter(F.action == "main"))
    async def on_main(call: CallbackQuery) -> None:
        await show_text(call, "Выбери раздел:", main_menu_kb())
        await call.answer()

    @router.callback_query(MenuCb.filter(F.action == "roles"))
    async def on_roles(call: CallbackQuery) -> None:
        await show_text(call, "Выбери роль:", roles_kb(use_cases.get_roles()))
        await call.answer()

    @router.callback_query(MenuCb.filter(F.action == "version"))
    async def on_version(call: CallbackQuery) -> None:
        await call.answer(f"Данные для патча {use_cases.get_patch_label()}", show_alert=True)

    @router.callback_query(RoleCb.filter())
    async def on_role(call: CallbackQuery, callback_data: RoleCb) -> None:
        role_title = html.escape(callback_data.role)
        agents = use_cases.get_agents_by_role(callback_data.role)
        await show_text(call, f"<b>{role_title}</b> — выбери агента:", agents_kb(agents))
        await call.answer()

    @router.callback_query(AgentCb.filter())
    async def on_agent(call: CallbackQuery, callback_data: AgentCb) -> None:
        view = callback_data.view

        if view == "card":
            res = use_cases.get_abilities_view(callback_data.uuid)
            if res is None:
                await call.answer("Агент не найден", show_alert=True)
                return
            agent, _, stat_abilities = res
            await show_card(call, agent, stat_abilities)

        elif view == "stats":
            res = await asyncio.to_thread(use_cases.build_agent_radar, callback_data.uuid)
            if res is None:
                await call.answer("Нет данных для статистики", show_alert=True)
                return
            agent, png = res
            await show_photo(
                call,
                png,
                f"{agent.uuid}_stats.png",
                f"<b>📊 Статистика {html.escape(agent.name)}</b>",
                agent_kb(agent, "stats"),
            )

        elif view == "lore":
            res = use_cases.get_lore_view(callback_data.uuid)
            if res is None:
                await call.answer("Агент не найден", show_alert=True)
                return
            agent, raw_md, video = res
            await show_lore(call, agent, raw_md, video)

        else:
            await call.answer("Раздел обновлён — открой карточку агента", show_alert=True)
            return

        await call.answer()

    @router.callback_query(AbilityCb.filter())
    async def on_ability(call: CallbackQuery, callback_data: AbilityCb) -> None:
        if _is_active_ability_button(call):
            await call.answer()
            return

        res = await asyncio.to_thread(
            use_cases.get_ability_detail,
            callback_data.uuid,
            callback_data.idx,
        )
        if res is None:
            await call.answer("Данных о способности нет", show_alert=True)
            return

        agent, ability, all_abilities, png = res
        kb = ability_kb(agent, all_abilities, callback_data.idx)
        if png:
            await show_photo(call, png, f"{agent.uuid}_{callback_data.idx}.png", "", kb)
        else:
            await show_text(call, present_ability_detail(ability), kb)
        await call.answer()

    @router.message()
    async def fallback(message: Message) -> None:
        await message.answer("Пользуйся кнопками 👇", reply_markup=main_menu_kb())

    return router