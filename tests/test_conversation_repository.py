"""Tests for user-isolated Telegram message history."""

import pytest
from sqlalchemy import select

from vanta.infrastructure.database import MessageRecord, UserRecord, create_database
from vanta.infrastructure.repositories import (
    append_message,
    ensure_user,
    get_or_create_conversation,
    load_recent_messages,
)
from vanta.security.encryption import FieldCipher


@pytest.fixture
async def database(tmp_path):
    db = create_database(f"sqlite+aiosqlite:///{tmp_path / 'history.db'}")
    await db.initialize()
    yield db
    await db.close()


@pytest.mark.asyncio
async def test_messages_round_trip_in_chronological_order(database):
    async with database.sessions() as session:
        conversation = await get_or_create_conversation(
            session,
            authenticated_telegram_user_id=101,
            telegram_chat_id=9001,
            chat_type="private",
        )
        await append_message(
            session,
            authenticated_telegram_user_id=101,
            conversation_id=conversation.id,
            role="user",
            content="Привет",
            telegram_message_id=1,
        )
        await append_message(
            session,
            authenticated_telegram_user_id=101,
            conversation_id=conversation.id,
            role="assistant",
            content="Привет. Кто ты?",
            telegram_message_id=2,
        )
        await session.commit()

    # A new session simulates loading history after an application restart.
    async with database.sessions() as session:
        restored = await load_recent_messages(
            session,
            authenticated_telegram_user_id=101,
            telegram_chat_id=9001,
            limit=12,
        )

    assert [(item.role, item.content) for item in restored] == [
        ("user", "Привет"),
        ("assistant", "Привет. Кто ты?"),
    ]


@pytest.mark.asyncio
async def test_history_is_isolated_between_users_in_same_group(database):
    async with database.sessions() as session:
        first = await get_or_create_conversation(
            session,
            authenticated_telegram_user_id=101,
            telegram_chat_id=-500,
            chat_type="group",
        )
        second = await get_or_create_conversation(
            session,
            authenticated_telegram_user_id=202,
            telegram_chat_id=-500,
            chat_type="group",
        )
        await append_message(
            session,
            authenticated_telegram_user_id=101,
            conversation_id=first.id,
            role="user",
            content="private to 101",
        )
        await append_message(
            session,
            authenticated_telegram_user_id=202,
            conversation_id=second.id,
            role="user",
            content="private to 202",
        )
        await session.commit()

    async with database.sessions() as session:
        first_history = await load_recent_messages(
            session,
            authenticated_telegram_user_id=101,
            telegram_chat_id=-500,
        )
        second_history = await load_recent_messages(
            session,
            authenticated_telegram_user_id=202,
            telegram_chat_id=-500,
        )

    assert [item.content for item in first_history] == ["private to 101"]
    assert [item.content for item in second_history] == ["private to 202"]


@pytest.mark.asyncio
async def test_repository_rejects_writing_to_another_users_conversation(database):
    async with database.sessions() as session:
        await ensure_user(session, 101)
        conversation = await get_or_create_conversation(
            session,
            authenticated_telegram_user_id=101,
            telegram_chat_id=9001,
            chat_type="private",
        )
        await session.commit()

    async with database.sessions() as session:
        with pytest.raises(PermissionError):
            await append_message(
                session,
                authenticated_telegram_user_id=202,
                conversation_id=conversation.id,
                role="assistant",
                content="must not be stored",
            )


@pytest.mark.asyncio
async def test_recent_history_limit_returns_latest_messages(database):
    async with database.sessions() as session:
        conversation = await get_or_create_conversation(
            session,
            authenticated_telegram_user_id=101,
            telegram_chat_id=9001,
            chat_type="private",
        )
        for number in range(5):
            await append_message(
                session,
                authenticated_telegram_user_id=101,
                conversation_id=conversation.id,
                role="user",
                content=f"message-{number}",
            )
        await session.commit()

    async with database.sessions() as session:
        history = await load_recent_messages(
            session,
            authenticated_telegram_user_id=101,
            telegram_chat_id=9001,
            limit=3,
        )

    assert [item.content for item in history] == [
        "message-2",
        "message-3",
        "message-4",
    ]


@pytest.mark.asyncio
async def test_replayed_telegram_update_does_not_duplicate_a_message(database):
    async with database.sessions() as session:
        conversation = await get_or_create_conversation(
            session,
            authenticated_telegram_user_id=101,
            telegram_chat_id=9001,
            chat_type="private",
        )
        first = await append_message(
            session,
            authenticated_telegram_user_id=101,
            conversation_id=conversation.id,
            role="user",
            content="same Telegram update",
            telegram_message_id=77,
        )
        replay = await append_message(
            session,
            authenticated_telegram_user_id=101,
            conversation_id=conversation.id,
            role="user",
            content="same Telegram update",
            telegram_message_id=77,
        )
        await session.commit()

    assert first.id == replay.id
    async with database.sessions() as session:
        history = await load_recent_messages(
            session,
            authenticated_telegram_user_id=101,
            telegram_chat_id=9001,
        )
    assert len(history) == 1


@pytest.mark.asyncio
async def test_archive_search_spans_users_own_chats_but_never_another_user(database):
    from vanta.infrastructure.repositories import search_user_messages

    async with database.sessions() as session:
        first_chat = await get_or_create_conversation(
            session,
            authenticated_telegram_user_id=101,
            telegram_chat_id=9001,
            chat_type="private",
        )
        second_chat = await get_or_create_conversation(
            session,
            authenticated_telegram_user_id=101,
            telegram_chat_id=-500,
            chat_type="group",
        )
        other_user_chat = await get_or_create_conversation(
            session,
            authenticated_telegram_user_id=202,
            telegram_chat_id=9001,
            chat_type="private",
        )
        await append_message(
            session,
            authenticated_telegram_user_id=101,
            conversation_id=first_chat.id,
            role="user",
            content="Мы обсуждали старое расследование.",
        )
        await append_message(
            session,
            authenticated_telegram_user_id=101,
            conversation_id=second_chat.id,
            role="assistant",
            content="Я помню наше расследование.",
        )
        await append_message(
            session,
            authenticated_telegram_user_id=202,
            conversation_id=other_user_chat.id,
            role="user",
            content="Чужое расследование и личная история.",
        )
        await session.commit()

    async with database.sessions() as session:
        own_archive = await search_user_messages(
            session,
            authenticated_telegram_user_id=101,
            terms=["расследование"],
        )
        other_archive = await search_user_messages(
            session,
            authenticated_telegram_user_id=202,
            terms=["расследование"],
        )

    assert len(own_archive) == 2
    assert all("Чужое" not in item.content for item in own_archive)
    assert len(other_archive) == 1
    assert "Чужое" in other_archive[0].content


@pytest.mark.asyncio
async def test_telegram_replay_detection_checks_persisted_reply(database):
    from vanta.infrastructure.repositories import (
        has_assistant_reply_after_message,
        load_message_by_telegram_id,
    )

    async with database.sessions() as session:
        conversation = await get_or_create_conversation(
            session,
            authenticated_telegram_user_id=101,
            telegram_chat_id=9001,
            chat_type="private",
        )
        incoming = await append_message(
            session,
            authenticated_telegram_user_id=101,
            conversation_id=conversation.id,
            role="user",
            content="Повторное обновление.",
            telegram_message_id=88,
        )
        second_incoming = await append_message(
            session,
            authenticated_telegram_user_id=101,
            conversation_id=conversation.id,
            role="user",
            content="Следующее обновление.",
            telegram_message_id=89,
        )
        await session.commit()
        incoming_id = incoming.id
        second_incoming_id = second_incoming.id

    async with database.sessions() as session:
        found = await load_message_by_telegram_id(
            session,
            authenticated_telegram_user_id=101,
            telegram_chat_id=9001,
            telegram_message_id=88,
        )
        assert found is not None
        assert found.id == incoming_id
        assert await has_assistant_reply_after_message(
            session,
            authenticated_telegram_user_id=101,
            message_id=incoming_id,
        ) is False

    async with database.sessions() as session:
        await append_message(
            session,
            authenticated_telegram_user_id=101,
            conversation_id=conversation.id,
            role="assistant",
            content="Ответ уже сохранён.",
            reply_to_message_id=second_incoming_id,
        )
        await session.commit()

    async with database.sessions() as session:
        assert await has_assistant_reply_after_message(
            session,
            authenticated_telegram_user_id=101,
            message_id=incoming_id,
        ) is False
        assert await has_assistant_reply_after_message(
            session,
            authenticated_telegram_user_id=101,
            message_id=second_incoming_id,
        ) is True
        assert await load_message_by_telegram_id(
            session,
            authenticated_telegram_user_id=202,
            telegram_chat_id=9001,
            telegram_message_id=88,
        ) is None


@pytest.mark.asyncio
async def test_reply_target_must_belong_to_same_user_conversation(database):
    async with database.sessions() as session:
        first = await get_or_create_conversation(
            session,
            authenticated_telegram_user_id=101,
            telegram_chat_id=9001,
            chat_type="private",
        )
        second = await get_or_create_conversation(
            session,
            authenticated_telegram_user_id=202,
            telegram_chat_id=9001,
            chat_type="private",
        )
        source = await append_message(
            session,
            authenticated_telegram_user_id=101,
            conversation_id=first.id,
            role="user",
            content="Моё сообщение.",
        )
        await session.commit()
        source_id = source.id

    async with database.sessions() as session:
        with pytest.raises(PermissionError):
            await append_message(
                session,
                authenticated_telegram_user_id=202,
                conversation_id=second.id,
                role="assistant",
                content="Чужой ответ.",
                reply_to_message_id=source_id,
            )


@pytest.mark.asyncio
async def test_configured_field_cipher_encrypts_message_rows_and_preserves_owner_scoped_reads(tmp_path):
    from sqlalchemy import select

    from vanta.infrastructure.database import MessageRecord
    from vanta.security.encryption import FieldCipher

    cipher = FieldCipher(keys={"primary": b"\x17" * 32}, active_key_id="primary")
    db = create_database(
        f"sqlite+aiosqlite:///{tmp_path / 'encrypted-history.db'}",
        field_cipher=cipher,
    )
    await db.initialize()
    try:
        async with db.sessions() as session:
            conversation = await get_or_create_conversation(
                session,
                authenticated_telegram_user_id=707,
                telegram_chat_id=9007,
                chat_type="private",
            )
            message = await append_message(
                session,
                authenticated_telegram_user_id=707,
                conversation_id=conversation.id,
                role="user",
                content="личная эмоциональная история",
                telegram_message_id=12,
            )
            assert message.content == "личная эмоциональная история"
            await session.commit()

        async with db.sessions() as session:
            stored = await session.scalar(select(MessageRecord))
            assert stored.content.startswith("v1:primary:")
            assert "личная эмоциональная история" not in stored.content

        async with db.sessions() as session:
            history = await load_recent_messages(
                session,
                authenticated_telegram_user_id=707,
                telegram_chat_id=9007,
            )
            assert [item.content for item in history] == ["личная эмоциональная история"]
    finally:
        await db.close()


@pytest.mark.asyncio
async def test_configured_cipher_encrypts_messages_at_rest_and_decrypts_history(tmp_path):
    cipher = FieldCipher(keys={"test": b"x" * 32}, active_key_id="test")
    db = create_database(
        f"sqlite+aiosqlite:///{tmp_path / 'encrypted-history.db'}",
        field_cipher=cipher,
    )
    await db.initialize()
    try:
        async with db.sessions() as session:
            conversation = await get_or_create_conversation(
                session,
                authenticated_telegram_user_id=303,
                telegram_chat_id=9903,
                chat_type="private",
            )
            await append_message(
                session,
                authenticated_telegram_user_id=303,
                conversation_id=conversation.id,
                role="user",
                content="Это личный текст, который не должен лежать открыто.",
                telegram_message_id=77,
            )
            await session.commit()

        async with db.sessions() as session:
            stored = await session.scalar(select(MessageRecord))
            assert stored is not None
            assert stored.content.startswith("v1:test:")
            assert "личный текст" not in stored.content

        async with db.sessions() as session:
            restored = await load_recent_messages(
                session,
                authenticated_telegram_user_id=303,
                telegram_chat_id=9903,
            )
            assert restored[0].content == "Это личный текст, который не должен лежать открыто."
    finally:
        await db.close()


@pytest.mark.asyncio
async def test_encrypted_archive_search_uses_decrypted_owner_scoped_content(tmp_path):
    from vanta.infrastructure.repositories import search_user_messages
    from vanta.security.encryption import FieldCipher

    cipher = FieldCipher(keys={"primary": b"\x29" * 32}, active_key_id="primary")
    db = create_database(
        f"sqlite+aiosqlite:///{tmp_path / 'encrypted-search.db'}",
        field_cipher=cipher,
    )
    await db.initialize()
    try:
        async with db.sessions() as session:
            conversation = await get_or_create_conversation(
                session,
                authenticated_telegram_user_id=808,
                telegram_chat_id=9008,
                chat_type="private",
            )
            await append_message(
                session,
                authenticated_telegram_user_id=808,
                conversation_id=conversation.id,
                role="user",
                content="воспоминание о море",
            )
            await session.commit()

        async with db.sessions() as session:
            found = await search_user_messages(
                session,
                authenticated_telegram_user_id=808,
                terms=["море"],
            )
        assert len(found) == 1
        assert found[0].content == "воспоминание о море"
    finally:
        await db.close()


@pytest.mark.asyncio
async def test_message_ciphertext_cannot_be_moved_between_records(tmp_path):
    from vanta.security.encryption import EncryptedValueError, FieldCipher

    cipher = FieldCipher(keys={"test": b"z" * 32}, active_key_id="test")
    db = create_database(
        f"sqlite+aiosqlite:///{tmp_path / 'cipher-context.db'}",
        field_cipher=cipher,
    )
    await db.initialize()
    try:
        async with db.sessions() as session:
            conversation = await get_or_create_conversation(
                session,
                authenticated_telegram_user_id=909,
                telegram_chat_id=9009,
                chat_type="private",
            )
            await append_message(
                session,
                authenticated_telegram_user_id=909,
                conversation_id=conversation.id,
                role="user",
                content="first secret",
            )
            await append_message(
                session,
                authenticated_telegram_user_id=909,
                conversation_id=conversation.id,
                role="user",
                content="second secret",
            )
            await session.commit()

        async with db.sessions() as session:
            records = list((await session.scalars(select(MessageRecord).order_by(MessageRecord.id))).all())
            records[1].content = records[0].content
            await session.commit()

        async with db.sessions() as session:
            with pytest.raises(EncryptedValueError):
                await load_recent_messages(
                    session,
                    authenticated_telegram_user_id=909,
                    telegram_chat_id=9009,
                )
    finally:
        await db.close()


@pytest.mark.asyncio
async def test_legacy_message_backfill_is_bounded_idempotent_and_readable(tmp_path):
    from vanta.security.backfill import encrypt_legacy_messages
    from vanta.security.encryption import FieldCipher

    url = f"sqlite+aiosqlite:///{tmp_path / 'legacy-backfill.db'}"
    plain_db = create_database(url)
    await plain_db.initialize()
    async with plain_db.sessions() as session:
        conversation = await get_or_create_conversation(
            session,
            authenticated_telegram_user_id=1009,
            telegram_chat_id=9010,
            chat_type="private",
        )
        for index in range(3):
            await append_message(
                session,
                authenticated_telegram_user_id=1009,
                conversation_id=conversation.id,
                role="user",
                content=f"legacy private message {index}",
            )
        await session.commit()
    await plain_db.close()

    cipher = FieldCipher(keys={"migration": b"m" * 32}, active_key_id="migration")
    encrypted_db = create_database(url, field_cipher=cipher)
    try:
        await encrypted_db.initialize()
        async with encrypted_db.sessions() as session:
            assert await encrypt_legacy_messages(session, batch_size=2) == 2
        async with encrypted_db.sessions() as session:
            assert await encrypt_legacy_messages(session, batch_size=2) == 1
        async with encrypted_db.sessions() as session:
            assert await encrypt_legacy_messages(session, batch_size=2) == 0
        async with encrypted_db.sessions() as session:
            restored = await load_recent_messages(
                session,
                authenticated_telegram_user_id=1009,
                telegram_chat_id=9010,
                limit=5,
            )
        assert [item.content for item in restored] == [
            "legacy private message 0",
            "legacy private message 1",
            "legacy private message 2",
        ]
    finally:
        await encrypted_db.close()



@pytest.mark.asyncio
async def test_configured_cipher_encrypts_account_profile_metadata_at_rest(tmp_path):
    from vanta.security.encryption import FieldCipher

    cipher = FieldCipher(keys={"profile": b"p" * 32}, active_key_id="profile")
    db = create_database(
        f"sqlite+aiosqlite:///{tmp_path / 'encrypted-user-profile.db'}",
        field_cipher=cipher,
    )
    await db.initialize()
    try:
        async with db.sessions() as session:
            user = await ensure_user(
                session, 5150, username="private_handle", first_name="Private Name"
            )
            assert user.username == "private_handle"
            assert user.first_name == "Private Name"
            await session.commit()

        async with db.sessions() as session:
            stored = await session.get(UserRecord, 5150)
            assert stored is not None
            assert stored.username.startswith("v1:profile:")
            assert stored.first_name.startswith("v1:profile:")
            assert "private_handle" not in stored.username
            assert "Private Name" not in stored.first_name

        async with db.sessions() as session:
            restored = await ensure_user(session, 5150)
            assert restored.username == "private_handle"
            assert restored.first_name == "Private Name"
            await session.commit()

        async with db.sessions() as session:
            stored_again = await session.get(UserRecord, 5150)
            assert stored_again.username.startswith("v1:profile:")
            assert stored_again.first_name.startswith("v1:profile:")
    finally:
        await db.close()


@pytest.mark.asyncio
async def test_legacy_user_profile_backfill_is_bounded_and_idempotent(tmp_path):
    from vanta.security.backfill import encrypt_legacy_user_profiles_page
    from vanta.security.encryption import FieldCipher

    url = f"sqlite+aiosqlite:///{tmp_path / 'legacy-user-profile.db'}"
    plain_db = create_database(url)
    await plain_db.initialize()
    async with plain_db.sessions() as session:
        await ensure_user(
            session, 6161, username="legacy_handle", first_name="Legacy Name"
        )
        await session.commit()
    await plain_db.close()

    cipher = FieldCipher(keys={"migration": b"m" * 32}, active_key_id="migration")
    encrypted_db = create_database(url, field_cipher=cipher)
    try:
        await encrypted_db.initialize()
        async with encrypted_db.sessions() as session:
            changed, cursor, has_more = await encrypt_legacy_user_profiles_page(
                session, batch_size=1
            )
            assert (changed, cursor, has_more) == (1, 6161, True)
        async with encrypted_db.sessions() as session:
            changed, cursor, has_more = await encrypt_legacy_user_profiles_page(
                session, after_owner_id=6161, batch_size=1
            )
            assert (changed, cursor, has_more) == (0, 6161, False)
        async with encrypted_db.sessions() as session:
            stored = await session.get(UserRecord, 6161)
            assert stored.username.startswith("v1:migration:")
            assert stored.first_name.startswith("v1:migration:")
    finally:
        await encrypted_db.close()
