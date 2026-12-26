import asyncio
import json
import uuid
from typing import Any, AsyncGenerator, Dict, List, Optional
from sqlalchemy import select, delete
from sqlalchemy.ext.asyncio import AsyncSession
from backend.app.core.database import AsyncSessionLocal
from backend.app.core.logging import logger
from backend.app.graph.workflow import crag_graph, FallbackStateGraphRunner
from backend.app.models.entities import ChatMessage, ChatSession, MessageRole
from backend.app.models.schemas import ChatStreamChunk, ChatStreamEvent


_STATE_KEYS = {
    "question",
    "rewritten_question",
    "rewritten_query",
    "generation",
    "answer",
    "documents",
    "graded_documents",
    "node_steps",
    "citations",
    "intent",
}


def _normalize_stream_chunk(chunk: Any) -> Dict[str, Any]:
    if not isinstance(chunk, dict):
        return {"graph": {"generation": str(chunk)} if chunk else {}}
    if _STATE_KEYS.intersection(chunk.keys()):
        steps = chunk.get("node_steps") or []
        node_name = steps[-1]["node_name"] if steps else "graph"
        return {node_name: chunk}
    return chunk


async def _iter_graph_node_updates(graph, initial_state: Dict[str, Any]) -> AsyncGenerator[Dict[str, Any], None]:
    """
    Yield {node_name: update} chunks for SSE using the loop-safe runner.
    Compiled LangGraph 0.0.25 astream() can recurse past 25 steps on rewrite cycles.
    """
    runner = FallbackStateGraphRunner()
    astream = getattr(graph, "astream", None)
    # Prefer our runner whenever the graph exposes it (LoopSafeCRAGGraph) or always
    # use FallbackStateGraphRunner which merges rewrite_count correctly.
    if isinstance(graph, FallbackStateGraphRunner):
        async for chunk in graph.astream(initial_state):
            yield _normalize_stream_chunk(chunk)
        return

    try:
        from backend.app.graph.workflow import LoopSafeCRAGGraph

        if isinstance(graph, LoopSafeCRAGGraph):
            async for chunk in graph.astream(initial_state):
                yield _normalize_stream_chunk(chunk)
            return
    except Exception:
        pass

    async for chunk in runner.astream(initial_state):
        yield _normalize_stream_chunk(chunk)



class ChatService:
    """
    Manages chat session lifecycle, LangGraph execution, real-time SSE streaming,
    and PostgreSQL persistence for messages, citations, and execution traces.
    """

    async def get_or_create_session(
        self,
        session_id: Optional[str],
        db: AsyncSession,
        first_message: Optional[str] = None,
    ) -> ChatSession:
        if session_id:
            stmt = select(ChatSession).where(ChatSession.id == session_id)
            res = await db.execute(stmt)
            session = res.scalar_one_or_none()
            if session:
                return session

        new_id = session_id or str(uuid.uuid4())
        title = (first_message[:40] + "...") if first_message else "New Conversation"
        session = ChatSession(id=new_id, title=title)
        db.add(session)
        await db.commit()
        await db.refresh(session)
        logger.info(f"Created new ChatSession: id={session.id}, title='{title}'")
        return session

    async def get_session_history(self, session_id: str, db: AsyncSession) -> List[Dict[str, str]]:
        stmt = select(ChatMessage).where(ChatMessage.session_id == session_id).order_by(ChatMessage.created_at.asc())
        res = await db.execute(stmt)
        messages = res.scalars().all()
        return [{"role": m.role.value, "content": m.content} for m in messages]

    async def execute_chat(
        self,
        question: str,
        session_id: Optional[str],
        document_ids: Optional[List[str]],
        db: AsyncSession,
    ) -> Dict[str, Any]:
        """
        Executes the full CRAG workflow synchronously.
        """
        session = await self.get_or_create_session(session_id, db, first_message=question)
        history = await self.get_session_history(session.id, db)

        # Save user message
        user_msg = ChatMessage(
            id=str(uuid.uuid4()),
            session_id=session.id,
            role=MessageRole.USER,
            content=question,
            citations_json=[],
            node_steps_json=[],
        )
        db.add(user_msg)
        await db.commit()

        initial_state = {
            "question": question,
            "rewritten_question": None,
            "chat_history": history,
            "document_ids": document_ids,
            "intent": None,
            "intent_confidence": None,
            "intent_reasoning": None,
            "documents": [],
            "graded_documents": [],
            "retrieval_quality": None,
            "rewrite_count": 0,
            "suggested_rewrite_focus": None,
            "generation": None,
            "citations": [],
            "verification": None,
            "node_steps": [],
            "error": None,
        }

        # Run LangGraph StateGraph
        final_state = await crag_graph.ainvoke(initial_state)

        generation = final_state.get("generation", "No response generated.")
        citations = final_state.get("citations", [])
        node_steps = final_state.get("node_steps", [])
        verification = final_state.get("verification", {})

        # Save assistant message
        assistant_msg = ChatMessage(
            id=str(uuid.uuid4()),
            session_id=session.id,
            role=MessageRole.ASSISTANT,
            content=generation,
            citations_json=citations,
            node_steps_json=node_steps,
        )
        db.add(assistant_msg)
        await db.commit()
        await db.refresh(assistant_msg)

        return {
            "id": assistant_msg.id,
            "session_id": session.id,
            "role": "assistant",
            "content": generation,
            "citations": citations,
            "node_steps": node_steps,
            "verification": verification,
            "created_at": assistant_msg.created_at,
        }

    async def stream_chat(
        self,
        question: str,
        session_id: Optional[str],
        document_ids: Optional[List[str]],
    ) -> AsyncGenerator[str, None]:
        """
        Executes the CRAG workflow and yields SSE stream events for real-time UI updates:
        - node_update: As each graph node completes
        - token: Streamed text tokens
        - citation: Grounded source references
        - verification: Hallucination check metrics
        - done: Final payload
        """
        async with AsyncSessionLocal() as db:
            session = await self.get_or_create_session(session_id, db, first_message=question)
            history = await self.get_session_history(session.id, db)

            # Persist User Message
            user_msg = ChatMessage(
                id=str(uuid.uuid4()),
                session_id=session.id,
                role=MessageRole.USER,
                content=question,
                citations_json=[],
                node_steps_json=[],
            )
            db.add(user_msg)
            await db.commit()

        initial_state = {
            "question": question,
            "rewritten_question": None,
            "chat_history": history,
            "document_ids": document_ids,
            "intent": None,
            "intent_confidence": None,
            "intent_reasoning": None,
            "documents": [],
            "graded_documents": [],
            "retrieval_quality": None,
            "rewrite_count": 0,
            "suggested_rewrite_focus": None,
            "generation": None,
            "citations": [],
            "verification": None,
            "node_steps": [],
            "error": None,
        }

        final_generation = ""
        final_citations = []
        final_node_steps = []
        final_verification = {}

        try:
            # Stream node transitions. langgraph 0.0.x rejects stream_mode=;
            # newer versions accept it. Normalize both output shapes.
            async for output in _iter_graph_node_updates(crag_graph, initial_state):
                for node_name, node_state in output.items():
                    if not isinstance(node_state, dict):
                        continue
                    steps = node_state.get("node_steps") or []
                    latest_step = steps[-1] if steps else {"node_name": node_name, "status": "completed"}
                    if steps:
                        final_node_steps = steps

                    yield f"event: {ChatStreamEvent.NODE_UPDATE.value}\ndata: {json.dumps(latest_step, default=str)}\n\n"

                    if node_state.get("citations"):
                        final_citations = node_state["citations"]
                        for cit in final_citations:
                            yield f"event: {ChatStreamEvent.CITATION.value}\ndata: {json.dumps(cit, default=str)}\n\n"

                    if node_state.get("verification"):
                        final_verification = node_state["verification"]
                        yield f"event: {ChatStreamEvent.VERIFICATION.value}\ndata: {json.dumps(final_verification, default=str)}\n\n"

                    generation = node_state.get("generation") or node_state.get("answer")
                    if generation:
                        final_generation = generation

            # Stream generated answer tokens smoothly to frontend
            words = final_generation.split(" ")
            for idx, word in enumerate(words):
                chunk_text = word + (" " if idx < len(words) - 1 else "")
                yield f"event: {ChatStreamEvent.TOKEN.value}\ndata: {json.dumps({'token': chunk_text})}\n\n"
                await asyncio.sleep(0.015)

            # Persist assistant message in DB
            async with AsyncSessionLocal() as db:
                assistant_msg = ChatMessage(
                    id=str(uuid.uuid4()),
                    session_id=session.id,
                    role=MessageRole.ASSISTANT,
                    content=final_generation,
                    citations_json=final_citations,
                    node_steps_json=final_node_steps,
                )
                db.add(assistant_msg)
                await db.commit()
                msg_id = assistant_msg.id
                created_at = assistant_msg.created_at.isoformat()

            # Done Event
            done_payload = {
                "message_id": msg_id,
                "session_id": session.id,
                "created_at": created_at,
                "citations": final_citations,
                "node_steps": final_node_steps,
                "verification": final_verification,
            }
            yield f"event: {ChatStreamEvent.DONE.value}\ndata: {json.dumps(done_payload)}\n\n"

        except Exception as e:
            logger.error(f"Error in SSE stream execution: {str(e)}", exc_info=True)
            try:
                final_state = await crag_graph.ainvoke(initial_state)
                final_generation = final_state.get("generation") or final_state.get("answer") or ""
                final_citations = final_state.get("citations") or []
                final_node_steps = final_state.get("node_steps") or []
                final_verification = final_state.get("verification") or {}
                for step in final_node_steps:
                    yield f"event: {ChatStreamEvent.NODE_UPDATE.value}\ndata: {json.dumps(step, default=str)}\n\n"
                words = str(final_generation).split(" ")
                for idx, word in enumerate(words):
                    chunk_text = word + (" " if idx < len(words) - 1 else "")
                    yield f"event: {ChatStreamEvent.TOKEN.value}\ndata: {json.dumps({'token': chunk_text})}\n\n"
                async with AsyncSessionLocal() as db:
                    assistant_msg = ChatMessage(
                        id=str(uuid.uuid4()),
                        session_id=session.id,
                        role=MessageRole.ASSISTANT,
                        content=final_generation,
                        citations_json=final_citations,
                        node_steps_json=final_node_steps,
                    )
                    db.add(assistant_msg)
                    await db.commit()
                    done_payload = {
                        "message_id": assistant_msg.id,
                        "session_id": session.id,
                        "created_at": assistant_msg.created_at.isoformat(),
                        "citations": final_citations,
                        "node_steps": final_node_steps,
                        "verification": final_verification,
                    }
                yield f"event: {ChatStreamEvent.DONE.value}\ndata: {json.dumps(done_payload, default=str)}\n\n"
            except Exception as fallback_err:
                logger.error(f"Chat ainvoke fallback failed: {fallback_err}", exc_info=True)
                yield f"event: {ChatStreamEvent.ERROR.value}\ndata: {json.dumps({'error': str(e)})}\n\n"

    async def list_sessions(self, db: AsyncSession) -> List[ChatSession]:
        stmt = select(ChatSession).order_by(ChatSession.updated_at.desc())
        res = await db.execute(stmt)
        return list(res.scalars().all())

    async def get_session_messages(self, session_id: str, db: AsyncSession) -> List[ChatMessage]:
        stmt = select(ChatMessage).where(ChatMessage.session_id == session_id).order_by(ChatMessage.created_at.asc())
        res = await db.execute(stmt)
        return list(res.scalars().all())

    async def delete_session(self, session_id: str, db: AsyncSession) -> bool:
        stmt = delete(ChatSession).where(ChatSession.id == session_id)
        await db.execute(stmt)
        await db.commit()
        return True


chat_service = ChatService()
