import pytest
import asyncio
from unittest.mock import AsyncMock, MagicMock
from pathlib import Path
from aiogram.types import PollAnswer, User as TgUser

from bot.database.db import Database
from bot.database import queries
from bot.services.quiz_engine import QuizEngine

@pytest.mark.asyncio
async def test_quiz_engine_session_and_answers(tmp_path: Path):
    db_file = tmp_path / "engine_test.db"
    db = Database(db_file)
    await db.init()

    # Create mock Bot
    mock_bot = AsyncMock()
    mock_poll = MagicMock()
    mock_poll.id = "poll_test_123"
    mock_poll_msg = MagicMock(message_id=101, poll=mock_poll)
    mock_bot.send_poll.return_value = mock_poll_msg

    engine = QuizEngine(bot=mock_bot, db=db)

    async with db.get_connection() as conn:
        quiz_id = await queries.create_quiz(conn, title="Engine Quiz", pass_percentage=50, default_timer=20, shuffle_options=False)
        # Question 1 (correct: A)
        q1_id = await queries.add_question(conn, quiz_id, "Question 1?")
        await queries.add_question_options(conn, q1_id, [
            {"option_label": "A", "option_text": "Apple", "is_correct": True},
            {"option_label": "B", "option_text": "Banana", "is_correct": False},
            {"option_label": "C", "option_text": "Cherry", "is_correct": False},
            {"option_label": "D", "option_text": "Date", "is_correct": False},
        ])
        # Question 2 (correct: B)
        q2_id = await queries.add_question(conn, quiz_id, "Question 2?")
        await queries.add_question_options(conn, q2_id, [
            {"option_label": "A", "option_text": "Dog", "is_correct": False},
            {"option_label": "B", "option_text": "Cat", "is_correct": True},
            {"option_label": "C", "option_text": "Elephant", "is_correct": False},
            {"option_label": "D", "option_text": "Fox", "is_correct": False},
        ])

    # 1. Start quiz session (sends question 1 as native quiz poll)
    session = await engine.start_quiz_session(user_id=555, chat_id=555, quiz_id=quiz_id, lang="uz")
    assert session is not None
    assert session.status == "in_progress"
    assert session.total_questions == 2
    assert mock_bot.send_poll.called

    # 2. Simulate User answering Question 1 correctly (option index 0 = A)
    poll_answer1 = PollAnswer(
        poll_id="poll_test_123",
        user=TgUser(id=555, is_bot=False, first_name="Ali"),
        option_ids=[0]
    )

    # Next question poll mock
    mock_poll2 = MagicMock()
    mock_poll2.id = "poll_test_456"
    mock_poll_msg2 = MagicMock(message_id=102, poll=mock_poll2)
    mock_bot.send_poll.return_value = mock_poll_msg2

    await engine.process_poll_answer(poll_answer1, lang="uz")

    # Verify session progressed to question 2
    async with db.get_connection() as conn:
        s_mid = await queries.get_session_by_code(conn, session.session_code)
        assert s_mid.current_question_index == 1
        assert s_mid.correct_count == 1
        assert s_mid.incorrect_count == 0

    # 3. Simulate User answering Question 2 incorrectly (option index 2 = C)
    poll_answer2 = PollAnswer(
        poll_id="poll_test_456",
        user=TgUser(id=555, is_bot=False, first_name="Ali"),
        option_ids=[2]
    )
    await engine.process_poll_answer(poll_answer2, lang="uz")

    # Session should now be completed
    async with db.get_connection() as conn:
        s_final = await queries.get_session_by_code(conn, session.session_code)
        assert s_final.status == "completed"
        assert s_final.correct_count == 1
        assert s_final.incorrect_count == 1
        assert s_final.score_percentage == 50.0
        assert s_final.passed is True

@pytest.mark.asyncio
async def test_group_quiz_engine_progression_and_timeout(tmp_path: Path):
    from bot.services.group_engine import GroupQuizEngine, cancel_group_timer

    db_file = tmp_path / "group_engine_test.db"
    db = Database(db_file)
    await db.init()

    mock_bot = AsyncMock()
    mock_msg = MagicMock(message_id=100)
    mock_bot.send_message.return_value = mock_msg
    mock_poll = MagicMock()
    mock_poll.id = "gpoll_1"
    mock_poll_msg = MagicMock(message_id=201, poll=mock_poll)
    mock_bot.send_poll.return_value = mock_poll_msg

    engine = GroupQuizEngine(bot=mock_bot, db=db)

    async with db.get_connection() as conn:
        quiz_id = await queries.create_quiz(conn, title="Group Quiz", pass_percentage=50, default_timer=5, shuffle_options=False)
        q1_id = await queries.add_question(conn, quiz_id, "GQuestion 1?")
        await queries.add_question_options(conn, q1_id, [
            {"option_label": "A", "option_text": "Alpha", "is_correct": True},
            {"option_label": "B", "option_text": "Beta", "is_correct": False},
        ])
        q2_id = await queries.add_question(conn, quiz_id, "GQuestion 2?")
        await queries.add_question_options(conn, q2_id, [
            {"option_label": "A", "option_text": "Gamma", "is_correct": False},
            {"option_label": "B", "option_text": "Delta", "is_correct": True},
        ])

    comp_id = await engine.open_lobby(chat_id=-100123, quiz_id=quiz_id, creator_id=999)
    assert comp_id is not None

    # Join participant
    mock_cb_join = MagicMock()
    mock_cb_join.from_user = TgUser(id=888, is_bot=False, first_name="Student1")
    mock_cb_join.answer = AsyncMock()
    await engine.handle_join(mock_cb_join, comp_id)

    # Start competition
    mock_cb_start = MagicMock()
    mock_cb_start.from_user = TgUser(id=999, is_bot=False, first_name="Host")
    mock_cb_start.answer = AsyncMock()
    await engine.start_competition(mock_cb_start, comp_id)
    assert mock_bot.send_poll.called

    # Student answers Question 1
    poll_ans = PollAnswer(
        poll_id="gpoll_1",
        user=TgUser(id=888, is_bot=False, first_name="Student1"),
        option_ids=[0]
    )
    await engine.process_group_poll_answer(poll_ans)

    # Prepare mock for Question 2 poll
    mock_poll2 = MagicMock()
    mock_poll2.id = "gpoll_2"
    mock_bot.send_poll.return_value = MagicMock(message_id=202, poll=mock_poll2)

    # Trigger round timeout handler (simulates timer expiry without sleeping full duration)
    await engine._handle_group_round_timeout(comp_id, q1_id, "gpoll_1", duration=0, lang="uz")

    # Verify Question 2 was sent!
    assert mock_bot.send_poll.call_count == 2
    async with db.get_connection() as conn:
        comp_mid = await queries.get_group_competition(conn, comp_id)
        assert comp_mid.current_question_index == 1

    # Trigger Question 2 timeout (end of quiz)
    await engine._handle_group_round_timeout(comp_id, q2_id, "gpoll_2", duration=0, lang="uz")

    async with db.get_connection() as conn:
        comp_final = await queries.get_group_competition(conn, comp_id)
        assert comp_final.status == "finished"
        participants = await queries.get_group_participants(conn, comp_id)
        assert len(participants) == 1
        assert participants[0].score == 10

@pytest.mark.asyncio
async def test_quiz_engine_manual_pause(tmp_path: Path):
    db_file = tmp_path / "engine_pause_test.db"
    db = Database(db_file)
    await db.init()

    mock_bot = AsyncMock()
    mock_poll = MagicMock()
    mock_poll.id = "poll_pause_123"
    mock_poll_msg = MagicMock(message_id=505, poll=mock_poll)
    mock_bot.send_poll.return_value = mock_poll_msg

    engine = QuizEngine(bot=mock_bot, db=db)

    async with db.get_connection() as conn:
        quiz_id = await queries.create_quiz(conn, title="Pause Quiz", pass_percentage=60)
        q_id = await queries.add_question(conn, quiz_id, "Pause Q?")
        await queries.add_question_options(conn, q_id, [
            {"option_label": "A", "option_text": "Option A", "is_correct": True},
            {"option_label": "B", "option_text": "Option B", "is_correct": False},
        ])

    session = await engine.start_quiz_session(user_id=777, chat_id=777, quiz_id=quiz_id, lang="uz")
    assert session is not None
    assert mock_bot.send_poll.called
    # Check reply_markup was passed to send_poll
    call_kwargs = mock_bot.send_poll.call_args.kwargs
    assert "reply_markup" in call_kwargs

    # Unauthorized user cannot pause
    paused_unauth = await engine.pause_quiz_session(session.id, user_id=999, lang="uz")
    assert paused_unauth is False

    # Authorized user pauses session
    paused = await engine.pause_quiz_session(session.id, user_id=777, lang="uz")
    assert paused is True
    # Poll was deleted or stopped
    assert mock_bot.delete_message.called or mock_bot.stop_poll.called
    # Pause status message was sent
    assert mock_bot.send_message.called
    send_msg_kwargs = mock_bot.send_message.call_args.kwargs
    assert "Pauza" in send_msg_kwargs.get("text", "") or "to'xtatildi" in send_msg_kwargs.get("text", "")

def test_private_whitelist_and_disabled_share_keyboards():
    import config
    from bot.keyboards.inline import (
        get_quiz_landing_kb, get_main_menu_kb, get_quiz_completed_kb, get_admin_menu_kb
    )

    # Admins always allowed
    assert config.is_admin(5606522749) is True
    assert config.is_admin(6250947707) is True
    assert config.is_admin(123456789) is False
    assert config.is_allowed_user(5606522749) is True
    assert config.is_allowed_user(6250947707) is True

    # Unauthorized IDs denied by static check
    assert config.is_allowed_user(123456789) is False
    assert config.is_allowed_user(999999999) is False
    assert config.is_allowed_user(None) is False

    # Quiz landing keyboard: no share button, no startgroup URL, back goes to quizzes list
    kb_landing = get_quiz_landing_kb(quiz_id=1, bot_username="testbot")
    landing_callbacks = [btn.callback_data for row in kb_landing.inline_keyboard for btn in row if btn.callback_data]
    landing_switches = [btn.switch_inline_query for row in kb_landing.inline_keyboard for btn in row if btn.switch_inline_query is not None]
    landing_urls = [btn.url for row in kb_landing.inline_keyboard for btn in row if btn.url]
    assert "quiz:start:1" in landing_callbacks
    assert "quizzes:list:0" in landing_callbacks
    assert len(landing_switches) == 0
    assert not any("startgroup" in url for url in landing_urls)

    # Main menu tests: quizzes list visible for all authorized users
    menu_user = get_main_menu_kb(is_admin=False)
    menu_user_cbs = [btn.callback_data for row in menu_user.inline_keyboard for btn in row if btn.callback_data]
    assert "quizzes:list:0" in menu_user_cbs
    assert "adm:menu" not in menu_user_cbs

    menu_admin = get_main_menu_kb(is_admin=True)
    menu_admin_cbs = [btn.callback_data for row in menu_admin.inline_keyboard for btn in row if btn.callback_data]
    assert "quizzes:list:0" in menu_admin_cbs
    assert "adm:menu" in menu_admin_cbs

    # Admin menu has unified Users management button (no separate whitelist button)
    adm_kb = get_admin_menu_kb()
    adm_cbs = [btn.callback_data for row in adm_kb.inline_keyboard for btn in row if btn.callback_data]
    assert "adm:users:0" in adm_cbs
    assert "adm:whitelist:0" not in adm_cbs

    # Completed quiz keyboard tests
    completed_kb = get_quiz_completed_kb(session_id=1, quiz_id=1)
    completed_cbs = [btn.callback_data for row in completed_kb.inline_keyboard for btn in row if btn.callback_data]
    assert "quizzes:list:0" in completed_cbs


@pytest.mark.asyncio
async def test_auth_middleware_blocks_unauthorized_and_allows_whitelisted(tmp_path: Path):
    from aiogram.types import Update, Message, Chat, User as TgUser
    from bot.middlewares.auth import UserMiddleware

    test_db = Database(tmp_path / "auth_test.db")
    await test_db.init()

    mw = UserMiddleware()
    called = []

    async def dummy_handler(event, data):
        called.append(data.get("is_admin"))
        return "OK"

    def make_update(uid: int):
        msg = MagicMock(spec=Message)
        msg.chat = MagicMock(spec=Chat)
        msg.chat.type = "private"
        msg.answer = AsyncMock()
        upd = MagicMock(spec=Update)
        upd.message = msg
        upd.callback_query = None
        upd.inline_query = None
        return upd, TgUser(id=uid, is_bot=False, first_name="Test")

    # 1. Unauthorized ID blocked with admin contact button & pre-filled ID link
    upd_unauth, tg_unauth = make_update(111222333)
    res1 = await mw(dummy_handler, upd_unauth, {"event_from_user": tg_unauth, "db": test_db})
    assert res1 is None
    assert len(called) == 0
    assert upd_unauth.message.answer.called
    denied_text = upd_unauth.message.answer.call_args.args[0]
    denied_kb = upd_unauth.message.answer.call_args.kwargs.get("reply_markup")
    assert "Sizda botdan foydalanish huquqi yo'q." in denied_text
    assert "quyidagi tugma orqali biz bilan bog'laning!" in denied_text
    assert "111222333" in denied_text
    assert denied_kb is not None
    btn = denied_kb.inline_keyboard[0][0]
    assert btn.url.startswith("https://t.me/nodira_usmonovna1506?text=")
    assert "111222333" in btn.url

    # 2. Add to DB whitelist -> allowed
    async with test_db.get_connection() as conn:
        await queries.add_allowed_user(conn, 111222333, added_by=5606522749, note="Student")
        assert await queries.is_user_whitelisted(conn, 111222333) is True
        listed = await queries.list_allowed_users(conn)
        assert any(r["telegram_id"] == 111222333 for r in listed)

    upd_ok, tg_ok = make_update(111222333)
    res2 = await mw(dummy_handler, upd_ok, {"event_from_user": tg_ok, "db": test_db})
    assert res2 == "OK"
    assert called == [False]

    # 3. Remove from DB whitelist -> blocked again
    async with test_db.get_connection() as conn:
        removed = await queries.remove_allowed_user(conn, 111222333)
        assert removed is True
        assert await queries.is_user_whitelisted(conn, 111222333) is False

    upd_revoked, tg_revoked = make_update(111222333)
    res3 = await mw(dummy_handler, upd_revoked, {"event_from_user": tg_revoked, "db": test_db})
    assert res3 is None
    assert len(called) == 1

    # 4. Initial allowed users seed populates all 21 configured IDs cleanly once
    from bot.services.seed import INITIAL_ALLOWED_USER_IDS, _seed_initial_allowed_users
    assert len(INITIAL_ALLOWED_USER_IDS) == 21
    assert len(set(INITIAL_ALLOWED_USER_IDS)) == 21
    async with test_db.get_connection() as conn:
        await conn.execute(
            "CREATE TABLE IF NOT EXISTS system_seeds (seed_name TEXT PRIMARY KEY, applied_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP)"
        )
        await _seed_initial_allowed_users(conn)
        for uid in INITIAL_ALLOWED_USER_IDS:
            assert await queries.is_user_whitelisted(conn, uid) is True


@pytest.mark.asyncio
async def test_subject_navigation_and_natural_sorting(tmp_path: Path):
    import config
    from bot.keyboards.inline import get_subject_list_kb, get_quiz_list_kb

    db = Database(tmp_path / "subjects_test.db")
    await db.init()

    async with db.get_connection() as conn:
        # Insert out of numerical order to verify natural sort inside category
        await queries.create_quiz(conn, title="Anatomiya: 10-mavzu", category="Anatomiya")
        await queries.create_quiz(conn, title="Anatomiya: 2-mavzu", category="Anatomiya")
        await queries.create_quiz(conn, title="Anatomiya: 1-semestr", category="Anatomiya")
        await queries.create_quiz(conn, title="1-rasm, 2-rasm", category="Anatomiya")
        await queries.create_quiz(conn, title="Biokimyo: Test 1", category="Biokimyo")

        counts = await queries.get_published_category_counts(conn)
        assert counts["Anatomiya"] == 4
        assert counts["Biokimyo"] == 1

        anat_list = await queries.list_quizzes_by_category(conn, "Anatomiya", published_only=True)
        assert [q.title for q in anat_list] == [
            "Anatomiya: 2-mavzu",
            "Anatomiya: 10-mavzu",
            "Anatomiya: 1-semestr",
            "1-rasm, 2-rasm",
        ]

    subj_kb = get_subject_list_kb(config.SUBJECTS, counts, lang="uz")
    btn_texts = [btn.text for row in subj_kb.inline_keyboard for btn in row]
    btn_cbs = [btn.callback_data for row in subj_kb.inline_keyboard for btn in row]
    assert "📖 Anatomiya (4 ta test)" in btn_texts
    assert "📖 Biokimyo (1 ta test)" in btn_texts
    assert "📖 Valeologiya (0 ta test)" in btn_texts
    assert "📖 Nutrisiologiya (0 ta test)" in btn_texts
    assert btn_cbs[:7] == [
        "subj:anat:0", "subj:mikro:0", "subj:fizio:0",
        "subj:bio:0", "subj:gisto:0", "subj:valeo:0", "subj:nutri:0"
    ]

    page_kb = get_quiz_list_kb(anat_list[:2], page=0, total_count=4, page_size=2, lang="uz", subject_prefix="subj:anat")
    page_cbs = [btn.callback_data for row in page_kb.inline_keyboard for btn in row]
    assert "subj:anat:1" in page_cbs
    assert "quizzes:list:0" in page_cbs
    assert "main:menu" in page_cbs


@pytest.mark.asyncio
async def test_unified_users_fullname_and_detail_ui(tmp_path: Path):
    from aiogram.types import CallbackQuery, Message
    from bot.keyboards.inline import get_admin_users_kb, get_admin_user_detail_kb
    from bot.handlers.admin import _resolve_missing_tg_names, cb_admin_user_view

    db = Database(tmp_path / "unified_users_test.db")
    await db.init()

    uid = 7819546644
    async with db.get_connection() as conn:
        await queries.add_allowed_user(conn, uid, added_by=5606522749)
        assert await queries.count_users(conn) == 1
        items, total = await queries.list_users(conn, page=0, page_size=8)
        assert total == 1

        # Mock bot.get_chat returning Telegram full name + username
        mock_bot = MagicMock()
        mock_chat = MagicMock(first_name="Nodira", last_name="Usmonovna", username="nodira_u")
        mock_bot.get_chat = AsyncMock(return_value=mock_chat)

        await _resolve_missing_tg_names(mock_bot, conn, items)
        items, total = await queries.list_users(conn, page=0, page_size=8)
        details = await queries.get_user_details(conn, uid)
        assert details["tg_full_name"] == "Nodira Usmonovna"
        assert details["tg_username"] == "nodira_u"
        assert details["is_allowed"] == 1

    # Unified Users keyboard has Add ID button + full-name user button pointing to user_view
    users_kb = get_admin_users_kb(items, page=0, total=total, page_size=8, lang="uz")
    assert users_kb.inline_keyboard[0][0].callback_data == "adm:wl_add"
    user_btn = users_kb.inline_keyboard[1][0]
    assert user_btn.text == "👤 Nodira Usmonovna"
    assert user_btn.callback_data == f"adm:user_view:{uid}:0"

    # Detail keyboard shows delete button + back button
    det_kb = get_admin_user_detail_kb(uid, is_target_admin=False, page=0, lang="uz")
    det_cbs = [btn.callback_data for row in det_kb.inline_keyboard for btn in row]
    assert f"adm:del_user_conf:{uid}:0" in det_cbs
    assert "adm:users:0" in det_cbs

    # Clicking user opens detail view containing full name + ID + allowed status
    mock_msg = MagicMock(spec=Message)
    mock_msg.edit_text = AsyncMock()
    mock_cb = MagicMock(spec=CallbackQuery)
    mock_cb.data = f"adm:user_view:{uid}:0"
    mock_cb.bot = mock_bot
    mock_cb.message = mock_msg
    mock_cb.answer = AsyncMock()

    await cb_admin_user_view(mock_cb, db=db, is_admin=True, lang="uz")
    assert mock_msg.edit_text.called
    sent_text = mock_msg.edit_text.call_args.args[0]
    assert "Nodira Usmonovna" in sent_text
    assert str(uid) in sent_text

    # Deleting user removes both user record and whitelist access
    async with db.get_connection() as conn:
        assert await queries.delete_user(conn, uid) is True
        assert await queries.is_user_whitelisted(conn, uid) is False
        assert await queries.count_users(conn) == 0









