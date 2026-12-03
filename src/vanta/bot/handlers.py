"""Telegram handlers connected to persistent, user-scoped conversations."""

import logging
import re

from aiogram import Router
from aiogram.filters import Command, CommandStart
from aiogram.types import Message

from vanta.bot.access import is_private_chat, is_user_allowed
from vanta.character.context import CharacterContext, ConversationTurn
from vanta.character.core import CharacterCore
from vanta.character.development import DevelopmentEngine
from vanta.character.growth import format_growth_report, format_learning_status
from vanta.character.privacy_screen import safe_for_shared_reflection
from vanta.config import Settings
from vanta.infrastructure.database import Database
from vanta.infrastructure.repositories import (
    append_character_development_event,
    append_message,
    character_contribution_enabled,
    delete_user_data,
    ensure_user,
    get_or_create_conversation,
    has_assistant_reply_after_message,
    load_character_development_history,
    load_character_state,
    load_message_by_telegram_id,
    load_recent_messages,
    load_relationship_profile,
    save_character_state,
    save_relationship_profile,
    search_user_messages,
    set_character_contribution,
)
from vanta.memory.extraction import extract_memories
from vanta.memory.models import EpisodicMemory, MemoryActor
from vanta.memory.repository import (
    delete_user_memory,
    list_user_memories,
    load_open_commitments,
    save_memory,
    save_memory_embedding,
    save_message_embedding,
    search_memories,
    search_memories_semantic,
    search_messages_semantic,
)
from vanta.models.base import LLMProvider, ModelProviderError
from vanta.relationships.engine import RelationshipEngine
from vanta.relationships.extraction import (
    extract_relationship_candidate,
    may_contain_relationship_event,
)
from vanta.relationships.presentation import format_relationship_report

logger = logging.getLogger(__name__)
HISTORY_LIMIT = 12
TELEGRAM_TEXT_LIMIT = 3_900


def split_telegram_text(text: str, limit: int = TELEGRAM_TEXT_LIMIT) -> list[str]:
    """Split text below Telegram's UTF-16 message limit without losing characters."""
    if limit < 1:
        raise ValueError("Telegram text limit must be positive.")
    if not text:
        return []

    remaining = text
    chunks: list[str] = []
    while remaining:
        units = 0
        end = 0
        preferred_end = 0
        for index, character in enumerate(remaining):
            units += 2 if ord(character) > 0xFFFF else 1
            if units > limit:
                break
            end = index + 1
            if character.isspace():
                preferred_end = end

        if end == len(remaining):
            chunks.append(remaining)
            break

        if end == 0:
            end = 1
        cut = (
            preferred_end
            if preferred_end and preferred_end >= end // 2
            else end
        )
        chunks.append(remaining[:cut])
        remaining = remaining[cut:]

    return chunks


def create_router(
    settings: Settings,
    database: Database,
    provider: LLMProvider | None,
    character_core: CharacterCore,
) -> Router:
    """Build Telegram routes with explicit persistence and model dependencies."""
    router = Router(name="vanta")

    def allowed(message: Message) -> bool:
        user = message.from_user
        return user is not None and is_user_allowed(
            user.id, settings.allowed_telegram_user_ids
        )


    async def require_private_chat(message: Message) -> bool:
        if is_private_chat(message.chat.type):
            return True
        await message.answer(
            "Эта команда содержит личные данные и доступна только в личном чате со мной."
        )
        return False

    @router.message(Command("my_id"))
    async def handle_my_id(message: Message) -> None:
        if message.from_user is None or not await require_private_chat(message):
            return
        await message.answer(
            f"Твой Telegram ID: {message.from_user.id}\n"
            "Добавь это число в ALLOWED_TELEGRAM_USER_IDS в .env, "
            "если хочешь закрыть тестового бота только для себя."
        )

    @router.message(CommandStart())
    async def handle_start(message: Message) -> None:
        if not allowed(message):
            await message.answer("Доступ к этому экземпляру VANTA не открыт для вашего аккаунта.")
            return
        await message.answer(
            "Привет. Я VANTA. Пока я только начинаю знакомиться с этим миром.\n\n"
            "Я сохраняю историю наших сообщений и отдельные значимые воспоминания, "
            "чтобы не терять контекст. Личный архив доступен только в рамках твоего "
            "Telegram-аккаунта и доступен через личный чат. Посмотреть его можно в личном чате через /memories и /relationship; "
            "запросить полное удаление — через /forget_me.\n\n"
            "Наши личные разговоры не участвуют в развитии моей общей личности, "
            "пока ты сам не включишь это командой /learn_on в личном чате. В группах я не использую личный архив и не переношу туда историю отношений. Состояние согласия "
            "проверяется через /learn_status.\n\n"
            "Напиши /help, чтобы посмотреть список команд."
        )

    @router.message(Command("learn_on"))
    async def handle_learn_on(message: Message) -> None:
        if not allowed(message) or message.from_user is None:
            await message.answer("Доступ к этому экземпляру VANTA не открыт для вашего аккаунта.")
            return
        if not await require_private_chat(message):
            return
        async with database.sessions() as session:
            await set_character_contribution(
                session, telegram_user_id=message.from_user.id, enabled=True
            )
            await session.commit()
        await message.answer(
            "Ты разрешил использовать содержание будущих бесед как материал для "
            "обобщённого развития моей общей личности. Я могу извлекать из личных "
            "эмоциональных историй только общие закономерности человеческих чувств, "
            "не сохраняя саму историю, имена, контакты, места или цитаты. Личный архив "
            "остаётся отдельным. Автоматическая фильтрация не безошибочна, поэтому "
            "включай это только если согласен на такой обобщённый вклад. Отозвать "
            "разрешение можно командой /learn_off."
        )

    @router.message(Command("learn_off"))
    async def handle_learn_off(message: Message) -> None:
        if not allowed(message) or message.from_user is None:
            await message.answer("Доступ к этому экземпляру VANTA не открыт для вашего аккаунта.")
            return
        if not await require_private_chat(message):
            return
        async with database.sessions() as session:
            await set_character_contribution(
                session, telegram_user_id=message.from_user.id, enabled=False
            )
            await session.commit()
        await message.answer(
            "Хорошо. Новые беседы больше не будут использоваться для развития моей "
            "общей личности. Уже сделанные обобщённые изменения остаются частью моей "
            "истории; команда не удаляет их задним числом."
        )

    @router.message(Command("learn_status"))
    async def handle_learn_status(message: Message) -> None:
        if not allowed(message) or message.from_user is None:
            await message.answer("Доступ к этому экземпляру VANTA не открыт для вашего аккаунта.")
            return
        if not await require_private_chat(message):
            return
        async with database.sessions() as session:
            enabled = await character_contribution_enabled(
                session, telegram_user_id=message.from_user.id
            )
        await message.answer(format_learning_status(enabled))

    @router.message(Command("growth"))
    async def handle_growth(message: Message) -> None:
        if not allowed(message):
            await message.answer("Доступ к этому экземпляру VANTA не открыт для вашего аккаунта.")
            return
        async with database.sessions() as session:
            state = await load_character_state(session)
            events = await load_character_development_history(session, limit=8)
        await message.answer(format_growth_report(state, events))

    @router.message(Command("relationship"))
    async def handle_relationship(message: Message) -> None:
        if not allowed(message) or message.from_user is None:
            await message.answer("Доступ к этому экземпляру VANTA не открыт для вашего аккаунта.")
            return
        if not await require_private_chat(message):
            return
        async with database.sessions() as session:
            profile = await load_relationship_profile(session, message.from_user.id)
        await message.answer(format_relationship_report(profile))

    @router.message(Command("memories"))
    async def handle_memories(message: Message) -> None:
        if not allowed(message) or message.from_user is None:
            await message.answer("Доступ к этому экземпляру VANTA не открыт для вашего аккаунта.")
            return
        if not await require_private_chat(message):
            return
        async with database.sessions() as session:
            memories = await list_user_memories(
                session,
                authenticated_telegram_user_id=message.from_user.id,
                limit=10,
            )
        if not memories:
            await message.answer("Пока у меня нет сохранённых долговременных воспоминаний о тебе.")
            return
        lines = ["Твои последние сохранённые воспоминания:"]
        for item in memories:
            lines.append(
                f"\n• [{item.memory_kind} · {item.status}] {item.event_summary[:220]}"
                f"\nID: {item.memory_id}"
            )
        lines.append("\nУдалить одно: /memory_forget и полный ID.")
        await message.answer("\n".join(lines)[:3900])

    @router.message(Command("memory_forget"))
    async def handle_memory_forget(message: Message) -> None:
        if not allowed(message) or message.from_user is None:
            await message.answer("Доступ к этому экземпляру VANTA не открыт для вашего аккаунта.")
            return
        if not await require_private_chat(message):
            return
        parts = (message.text or "").split(maxsplit=1)
        if len(parts) != 2 or len(parts[1].strip()) != 36:
            await message.answer(
                "Укажи полный ID воспоминания из команды /memories: "
                "/memory_forget UUID"
            )
            return
        async with database.sessions() as session:
            deleted = await delete_user_memory(
                session,
                authenticated_telegram_user_id=message.from_user.id,
                memory_id=parts[1].strip(),
            )
            await session.commit()
        await message.answer(
            "Запись воспоминания и её поисковый индекс удалены. Исходное сообщение осталось в архиве переписки; для удаления всего архива используй /forget_me confirm."
            if deleted
            else "Не нашла такое воспоминание в твоём личном архиве."
        )

    @router.message(Command("forget_me"))
    async def handle_forget_me(message: Message) -> None:
        if not allowed(message) or message.from_user is None:
            await message.answer("Доступ к этому экземпляру VANTA не открыт для вашего аккаунта.")
            return
        if not await require_private_chat(message):
            return
        parts = (message.text or "").split(maxsplit=1)
        if len(parts) != 2 or parts[1].strip().lower() != "confirm":
            await message.answer(
                "Это удалит весь твой личный архив VANTA: переписки, воспоминания, "
                "отношения, поисковые индексы и настройки согласия. Уже обобщённые "
                "изменения общей личности VANTA останутся. Для подтверждения отправь "
                "/forget_me confirm."
            )
            return
        async with database.sessions() as session:
            deleted = await delete_user_data(
                session,
                authenticated_telegram_user_id=message.from_user.id,
            )
            await session.commit()
        await message.answer(
            "Твой личный архив и связанные с ним данные удалены. Общая история развития "
            "VANTA не затронута."
            if deleted
            else "Для твоего аккаунта не нашлось сохранённых данных."
        )

    @router.message(Command("help"))
    async def handle_help(message: Message) -> None:
        if not allowed(message):
            await message.answer("Доступ к этому экземпляру VANTA не открыт для вашего аккаунта.")
            return
        await message.answer(
            "Доступные команды:\n"
            "/start — начать знакомство\n"
            "/my_id — показать свой Telegram ID для настройки доступа\n"
            "/help — список команд\n"
            "/growth — мой общий дневник развития\n"
            "/relationship — история наших отношений (личный чат)\n"
            "/memories — твои сохранённые воспоминания (личный чат)\n"
            "/memory_forget UUID — удалить одно воспоминание (личный чат)\n"
            "/forget_me — запросить удаление личного архива (личный чат)\n"
            "/learn_status — состояние участия в общем развитии (личный чат)\n"
            "/learn_on — разрешить обобщённое обучение на будущих беседах (личный чат)\n"
            "/learn_off — отключить такое обучение (личный чат)"
        )

    @router.message()
    async def handle_message(message: Message) -> None:
        user = message.from_user
        if user is None or not allowed(message):
            await message.answer("Доступ к этому экземпляру VANTA не открыт для вашего аккаунта.")
            return

        user_text = (message.text or "").strip()
        if user_text.startswith("/"):
            return

        is_text_message = bool(user_text)
        if not is_text_message:
            attachment_label = f"[Вложение Telegram: {message.content_type}]"
            if message.caption:
                attachment_label += f"\nПодпись: {message.caption.strip()}"
            user_text = attachment_label

        private_chat = is_private_chat(message.chat.type)
        embed_method = (
            getattr(provider, "embed", None)
            if provider is not None and private_chat
            else None
        )

        # Persist every supported incoming Telegram message before model generation.
        # History is read before the current turn is appended, so it cannot appear twice.
        async with database.sessions() as session:
            await ensure_user(
                session,
                user.id,
                username=user.username,
                first_name=user.first_name,
            )
            conversation = await get_or_create_conversation(
                session,
                authenticated_telegram_user_id=user.id,
                telegram_chat_id=message.chat.id,
                chat_type=message.chat.type,
            )
            previous_messages = await load_recent_messages(
                session,
                authenticated_telegram_user_id=user.id,
                telegram_chat_id=message.chat.id,
                limit=HISTORY_LIMIT,
            )
            existing_message = await load_message_by_telegram_id(
                session,
                authenticated_telegram_user_id=user.id,
                telegram_chat_id=message.chat.id,
                telegram_message_id=message.message_id,
            )
            if existing_message is not None:
                if await has_assistant_reply_after_message(
                    session,
                    authenticated_telegram_user_id=user.id,
                    message_id=existing_message.id,
                ):
                    return
                previous_messages = [
                    item for item in previous_messages if item.id != existing_message.id
                ]
            search_terms = [
                term for term in re.findall(r"[\w-]{4,}", user_text.lower())
                if not term.isdigit()
            ][:6]
            relevant_memories = []
            semantic_memories = []
            semantic_archive_messages = []
            archived_messages = []
            open_commitments = []
            if private_chat:
                relevant_memories = await search_memories(
                    session,
                    authenticated_telegram_user_id=user.id,
                    terms=search_terms,
                    limit=6,
                )
                archived_messages = await search_user_messages(
                    session,
                    authenticated_telegram_user_id=user.id,
                    terms=search_terms,
                    limit=6,
                )
                open_commitments = await load_open_commitments(
                    session,
                    authenticated_telegram_user_id=user.id,
                    limit=12,
                )
            global_character_state = await load_character_state(session)
            development_events = await load_character_development_history(session, limit=8)
            profile = (
                await load_relationship_profile(session, user.id)
                if private_chat
                else None
            )
            if profile is None:
                profile = RelationshipEngine().create_profile(str(user.id))
                if private_chat:
                    await save_relationship_profile(
                        session,
                        profile,
                        authenticated_telegram_user_id=user.id,
                    )

            user_message_record = await append_message(
                session,
                authenticated_telegram_user_id=user.id,
                conversation_id=conversation.id,
                role="user",
                content=user_text,
                telegram_message_id=message.message_id,
            )
            await session.commit()

        # Persist the incoming turn before making any model or embedding request.
        if (is_text_message or bool(message.caption)) and embed_method is not None:
            try:
                query_embedding = await embed_method(
                    user_text[:2000],
                    task_type="RETRIEVAL_QUERY",
                )
                async with database.sessions() as session:
                    semantic_memories = await search_memories_semantic(
                        session,
                        authenticated_telegram_user_id=user.id,
                        query_vector=query_embedding,
                        model=settings.gemini_embedding_model,
                        limit=8,
                    )
                    semantic_archive_messages = await search_messages_semantic(
                        session,
                        authenticated_telegram_user_id=user.id,
                        query_vector=query_embedding,
                        model=settings.gemini_embedding_model,
                        limit=8,
                    )
                # Index the newly received message after retrieval, so it cannot
                # immediately retrieve itself as an archived match.
                document_embedding = await embed_method(
                    f"Роль: user. Сообщение: {user_text[:4000]}",
                    task_type="RETRIEVAL_DOCUMENT",
                )
                async with database.sessions() as session:
                    await save_message_embedding(
                        session,
                        authenticated_telegram_user_id=user.id,
                        message_id=user_message_record.id,
                        vector=document_embedding,
                        provider=getattr(provider, "name", "unknown"),
                        model=settings.gemini_embedding_model,
                    )
                    await session.commit()
            except Exception:
                logger.exception("Semantic memory recall failed for user_id=%s", user.id)

        history = tuple(
            ConversationTurn(role=item.role, content=item.content)
            for item in previous_messages
        )
        relationship_summary = RelationshipEngine().build_context_summary(
            profile,
            telegram_user_id=str(user.id),
        )

        memory_context = []
        seen_memory_ids = set()
        semantic_scores = {memory.memory_id: score for memory, score in semantic_memories}
        ordered_memories = [*open_commitments, *relevant_memories]
        ordered_memories.extend(memory for memory, _score in semantic_memories)
        for memory in ordered_memories:
            if memory.memory_id in seen_memory_ids:
                continue
            seen_memory_ids.add(memory.memory_id)
            score = semantic_scores.get(memory.memory_id)
            score_note = f"; semantic_similarity={score:.3f}" if score is not None else ""
            memory_context.append(
                f"[{memory.memory_kind}; actor={memory.actor}; status={memory.status}; "
                f"confidence={memory.confidence}{score_note}] {memory.event_summary} "
                f"Доказательство: «{memory.evidence_text}»"
            )

        recent_ids = {item.id for item in previous_messages}
        archived_ids = set()
        for archived in archived_messages:
            if archived.id not in recent_ids:
                archived_ids.add(archived.id)
                memory_context.append(
                    f"[Фрагмент более раннего чата; роль={archived.role}] "
                    f"{archived.content[:1200]}"
                )
        for archived, similarity in semantic_archive_messages:
            if archived.id not in recent_ids and archived.id not in archived_ids:
                memory_context.append(
                    f"[Семантически найденный фрагмент архива; роль={archived.role}; "
                    f"similarity={similarity:.3f}] {archived.content[:1200]}"
                )

        model_generated = False
        if not is_text_message:
            reply_text = (
                "Я получила вложение и сохранила факт его отправки и подпись. "
                "Но пока ещё не умею разбирать содержимое таких файлов."
            )
        elif provider is None:
            reply_text = (
                "Я пока не могу ответить содержательно: модель не подключена. "
                "Моё сообщение и твой текст сохранены, так что история не потеряется."
            )
        else:
            request = character_core.build_request(
                CharacterContext(
                    user_message=user_text,
                    recent_history=history,
                    relationship_summary=relationship_summary,
                    user_facts=tuple(memory_context),
                    max_history_turns=HISTORY_LIMIT,
                ),
                state=global_character_state,
                development_history=tuple(
                    f"{event.decision}: {event.summary}" for event in development_events
                ),
            )
            try:
                result = await provider.generate(request)
                reply_text = result.text
                model_generated = True
            except ModelProviderError:
                logger.exception("VANTA model provider failed for user_id=%s", user.id)
                reply_text = (
                    "Сейчас у меня не получилось сформировать ответ. "
                    "Твоё сообщение сохранено — попробуй написать ещё раз чуть позже."
                )
            except Exception:
                logger.exception("Unexpected VANTA generation error for user_id=%s", user.id)
                reply_text = (
                    "У меня возникла внутренняя ошибка при подготовке ответа. "
                    "Твоё сообщение сохранено."
                )

        sent_message = None
        for reply_chunk in split_telegram_text(reply_text):
            sent_message = await message.answer(reply_chunk)
        if sent_message is None:
            logger.error("VANTA generated an empty reply for user_id=%s", user.id)
            return

        # Store only the text Telegram actually accepted for delivery.
        try:
            async with database.sessions() as session:
                conversation = await get_or_create_conversation(
                    session,
                    authenticated_telegram_user_id=user.id,
                    telegram_chat_id=message.chat.id,
                    chat_type=message.chat.type,
                )
                assistant_message_record = await append_message(
                    session,
                    authenticated_telegram_user_id=user.id,
                    conversation_id=conversation.id,
                    role="assistant",
                    content=reply_text,
                    telegram_message_id=sent_message.message_id,
                    reply_to_message_id=user_message_record.id,
                )
                await session.commit()
        except Exception:
            logger.exception("Could not persist VANTA reply for user_id=%s", user.id)
            return

        if embed_method is not None:
            try:
                reply_embedding = await embed_method(
                    f"Роль: assistant. Сообщение: {reply_text[:4000]}",
                    task_type="RETRIEVAL_DOCUMENT",
                )
                async with database.sessions() as session:
                    await save_message_embedding(
                        session,
                        authenticated_telegram_user_id=user.id,
                        message_id=assistant_message_record.id,
                        vector=reply_embedding,
                        provider=getattr(provider, "name", "unknown"),
                        model=settings.gemini_embedding_model,
                    )
                    await session.commit()
            except Exception:
                logger.exception("Could not index VANTA reply for user_id=%s", user.id)

        if private_chat and provider is not None and is_text_message and model_generated:
            try:
                candidates = await extract_memories(
                    provider,
                    user_message=user_text,
                    assistant_message=reply_text,
                    recent_context=[
                        {"role": item.role, "content": item.content}
                        for item in previous_messages[-6:]
                    ],
                )
                prepared_embeddings = []
                if embed_method is not None:
                    for candidate in candidates:
                        embedding_text = (
                            f"Тип: {candidate.memory_kind.value}. "
                            f"Событие: {candidate.event_summary}. "
                            f"Дословное свидетельство: {candidate.evidence_text}"
                        )
                        try:
                            vector = await embed_method(
                                embedding_text,
                                task_type="RETRIEVAL_DOCUMENT",
                            )
                            prepared_embeddings.append(vector)
                        except Exception:
                            logger.exception(
                                "Could not embed extracted memory for user_id=%s", user.id
                            )
                            prepared_embeddings.append(None)

                async with database.sessions() as session:
                    for candidate_index, candidate in enumerate(candidates):
                        if (
                            candidate.actor is MemoryActor.USER
                            and candidate.evidence_text in user_text
                        ):
                            source_message_id = user_message_record.id
                        elif (
                            candidate.actor is MemoryActor.VANTA
                            and candidate.evidence_text in reply_text
                        ):
                            source_message_id = assistant_message_record.id
                        elif candidate.evidence_text in user_text:
                            source_message_id = user_message_record.id
                        elif candidate.evidence_text in reply_text:
                            source_message_id = assistant_message_record.id
                        else:
                            continue

                        saved_memory = await save_memory(
                            session,
                            EpisodicMemory(
                                telegram_user_id=user.id,
                                source_message_id=source_message_id,
                                memory_kind=candidate.memory_kind,
                                actor=candidate.actor,
                                event_summary=candidate.event_summary,
                                evidence_text=candidate.evidence_text,
                                interpretation=candidate.interpretation,
                                confidence=candidate.confidence,
                                due_at=candidate.due_at,
                            ),
                            authenticated_telegram_user_id=user.id,
                        )
                        vector = (
                            prepared_embeddings[candidate_index]
                            if candidate_index < len(prepared_embeddings)
                            else None
                        )
                        if vector is not None:
                            await save_memory_embedding(
                                session,
                                authenticated_telegram_user_id=user.id,
                                memory_id=saved_memory.memory_id,
                                vector=vector,
                                provider=getattr(provider, "name", "unknown"),
                                model=settings.gemini_embedding_model,
                            )
                    await session.commit()
            except Exception:
                logger.exception("Could not extract or persist episodic memories for user_id=%s", user.id)

        # Relationship episodes are private to this user and require exact source evidence.
        if (
            provider is not None
            and is_text_message
            and model_generated
            and private_chat
            and may_contain_relationship_event(user_text, reply_text)
        ):
            try:
                candidate = await extract_relationship_candidate(
                    provider,
                    user_message=user_text,
                    assistant_message=reply_text,
                )
                if candidate is not None:
                    source_message_id = (
                        user_message_record.id
                        if candidate.evidence_actor.value == "user"
                        else assistant_message_record.id
                    )
                    async with database.sessions() as session:
                        current_profile = await load_relationship_profile(session, user.id)
                        if current_profile is None:
                            current_profile = RelationshipEngine().create_profile(str(user.id))
                        updated_profile = RelationshipEngine().record_episode(
                            current_profile,
                            telegram_user_id=str(user.id),
                            signal=candidate.signal,
                            event_description=candidate.event_description,
                            observed_user_response=candidate.observed_user_response,
                            evidence_text=candidate.evidence_text,
                            evidence_actor=candidate.evidence_actor.value,
                            source_message_id=source_message_id,
                            vanta_interpretation=candidate.vanta_interpretation,
                            interpretation_confidence=candidate.interpretation_confidence,
                            unresolved=candidate.unresolved,
                        )
                        await save_relationship_profile(
                            session,
                            updated_profile,
                            authenticated_telegram_user_id=user.id,
                        )
                        await session.commit()
            except Exception:
                logger.exception("Relationship event extraction failed for user_id=%s", user.id)

        # Reflect only after a successful model-generated exchange.
        try:
            async with database.sessions() as session:
                may_contribute = await character_contribution_enabled(
                    session, telegram_user_id=user.id
                )
            if (
                may_contribute
                and private_chat
                and provider is not None
                and model_generated
                and is_text_message
                and safe_for_shared_reflection(user_text, reply_text)
            ):
                result = await DevelopmentEngine().reflect(
                    provider,
                    user_message=user_text,
                    assistant_message=reply_text,
                    state=global_character_state,
                    consent=may_contribute,
                    development_history=tuple(
                        f"{event.decision}: {event.summary}" for event in development_events
                    ),
                )
                if result.changed or result.proposal.decision.value == "reject":
                    async with database.sessions() as session:
                        if result.changed:
                            saved_state = await save_character_state(
                                session,
                                result.state,
                                expected_version=global_character_state.version,
                            )
                            state_version = saved_state.version
                        else:
                            state_version = global_character_state.version
                        if result.proposal.interest:
                            summary = result.proposal.interest
                        elif result.proposal.reflection:
                            summary = result.proposal.reflection
                        elif result.proposal.decision.value == "update_state":
                            summary = (
                                "Внутреннее состояние обновлено: "
                                f"настроение — {result.state.current_mood}; "
                                f"энергия — {result.state.energy}; "
                                f"общительность — {result.state.social_openness}."
                            )
                        else:
                            summary = "VANTA решила не принимать предложенную идею."
                        await append_character_development_event(
                            session,
                            decision=result.proposal.decision.value,
                            summary=summary,
                            state_version=state_version,
                        )
                        await session.commit()
        except Exception:
            logger.exception("VANTA shared development cycle failed for user_id=%s", user.id)

    return router
