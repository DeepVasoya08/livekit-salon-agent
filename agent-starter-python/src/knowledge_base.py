
import logging
import re
from typing import Optional
from uuid import uuid4

from sqlalchemy.orm import Session

from models import KnowledgeEntry, SessionLocal

logger = logging.getLogger("knowledge_base")


def normalize_question(question: str) -> str:
    normalized = question.lower()
    normalized = re.sub(r"[^\w\s]", "", normalized)
    normalized = re.sub(r"\s+", " ", normalized).strip()
    return normalized


def extract_keywords(text: str, max_keywords: int = 5) -> str:
    stop_words = {
        "the", "a", "an", "and", "or", "but", "in", "on", "at", "to", "for",
        "of", "with", "by", "is", "are", "was", "were", "be", "been", "being",
        "have", "has", "had", "do", "does", "did", "what", "where", "when",
        "why", "how", "which", "who", "can", "could", "should", "would",
        "will", "may", "might", "must", "this", "that", "these", "those",
    }
    
    words = re.findall(r"\b\w+\b", text.lower())
    keywords = [w for w in words if w not in stop_words and len(w) > 2]
    unique_keywords = list(dict.fromkeys(keywords))[:max_keywords]
    return ",".join(unique_keywords)


def add_knowledge(
    question: str,
    answer: str,
    context: Optional[str] = None,
    source_request_id: Optional[str] = None,
) -> KnowledgeEntry:
    if not question or not question.strip():
        raise ValueError("Question cannot be empty")
    if not answer or not answer.strip():
        raise ValueError("Answer cannot be empty")
    
    question = question.strip()
    answer = answer.strip()
    if len(question) > 1000:
        logger.warning(f"Question truncated from {len(question)} to 1000 characters")
        question = question[:1000]
    if len(answer) > 5000:
        logger.warning(f"Answer truncated from {len(answer)} to 5000 characters")
        answer = answer[:5000]
    if context and len(context) > 5000:
        logger.warning(f"Context truncated from {len(context)} to 5000 characters")
        context = context[:5000]
    
    db: Session = SessionLocal()
    try:
        normalized = normalize_question(question)
        keywords = extract_keywords(question)
        
        entry = KnowledgeEntry(
            id=str(uuid4()),
            question=question,
            normalized_question=normalized,
            answer=answer,
            context=context,
            source_request_id=source_request_id[:200] if source_request_id else None,
            keywords=keywords[:500] if keywords else None,
        )
        db.add(entry)
        db.commit()
        db.refresh(entry)
        
        logger.info(f"Added knowledge entry: {question[:50]}...")
        return entry
    except Exception as e:
        db.rollback()
        logger.error(f"Error adding knowledge entry: {e}", exc_info=True)
        raise
    finally:
        db.close()


def search_knowledge(question: str, threshold: float = 0.3) -> Optional[KnowledgeEntry]:
    db: Session = SessionLocal()
    try:
        normalized = normalize_question(question)
        question_keywords = set(extract_keywords(question).split(","))
        
        entries = db.query(KnowledgeEntry).all()
        
        best_match = None
        best_score = 0.0
        
        for entry in entries:
            if not entry.keywords:
                continue
            
            entry_keywords = set(entry.keywords.split(","))
            
            intersection = len(question_keywords & entry_keywords)
            union = len(question_keywords | entry_keywords)
            
            if union == 0:
                continue
            
            score = intersection / union
            
            if normalized in entry.normalized_question or entry.normalized_question in normalized:
                score += 0.2
            
            if score > best_score and score >= threshold:
                best_score = score
                best_match = entry
        
        if best_match:
            best_match.usage_count += 1
            db.commit()
            db.refresh(best_match)
            logger.info(f"Found knowledge match: {best_match.question[:50]}... (score: {best_score:.2f})")
        
        return best_match
    finally:
        db.close()


def get_all_knowledge() -> list[KnowledgeEntry]:
    db: Session = SessionLocal()
    try:
        return db.query(KnowledgeEntry).order_by(KnowledgeEntry.created_at.desc()).all()
    finally:
        db.close()


def get_knowledge_entry(entry_id: str) -> Optional[KnowledgeEntry]:
    db: Session = SessionLocal()
    try:
        return db.query(KnowledgeEntry).filter(KnowledgeEntry.id == entry_id).first()
    finally:
        db.close()

