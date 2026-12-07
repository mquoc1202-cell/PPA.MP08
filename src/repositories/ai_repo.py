import json
import secrets
from datetime import datetime, timezone
from typing import List, Optional, Tuple

from sqlalchemy.orm import Session

from src.models.ai_interaction_log import AIInteractionLog
from src.models.duplicate_check_candidate import (
    DuplicateCheckCandidate,
    DuplicateDecisionStatus,
)
from src.models.request_classification import RequestClassificationResult
from src.models.request_extraction import RequestExtractionResult
from src.models.request_clarification_draft import RequestClarificationDraft
from src.models.knowledge_base import (
    KnowledgeChunk,
    KnowledgeDocument,
    KnowledgeQaTurn,
)
from src.models.template_guidance import TemplateGuidanceProfile
from src.models.idp_document import (
    IdpDocumentJob,
    IdpFieldEditHistory,
    IdpIncidentSummary,
    IdpValidationResult,
)
from src.models.request_normalization import RequestNormalizationResult


class AIRepository:
    """Data access layer for AIInteractionLog and RequestNormalizationResult."""

    def __init__(self, db: Session):
        self.db = db

    @staticmethod
    def generate_interaction_code() -> str:
        today_str = datetime.now(timezone.utc).strftime("%Y%m%d")
        suffix = secrets.token_hex(3).upper()
        return f"AI-{today_str}-{suffix}"

    def create_interaction_log(self, log_obj: AIInteractionLog) -> AIInteractionLog:
        self.db.add(log_obj)
        self.db.flush()
        return log_obj

    def get_interaction_by_id(self, interaction_id: int) -> Optional[AIInteractionLog]:
        return (
            self.db.query(AIInteractionLog)
            .filter(AIInteractionLog.id == interaction_id)
            .first()
        )

    def get_latest_interaction_for_entity(
        self, *, use_case_code: str, entity_code: str
    ) -> Optional[AIInteractionLog]:
        return (
            self.db.query(AIInteractionLog)
            .filter(
                AIInteractionLog.use_case_code == use_case_code,
                AIInteractionLog.entity_code == entity_code,
            )
            .order_by(AIInteractionLog.id.desc())
            .first()
        )

    def create_normalization_result(
        self, obj: RequestNormalizationResult
    ) -> RequestNormalizationResult:
        self.db.add(obj)
        self.db.flush()
        return obj

    def get_normalization_by_id(
        self, normalization_id: int
    ) -> Optional[RequestNormalizationResult]:
        return (
            self.db.query(RequestNormalizationResult)
            .filter(RequestNormalizationResult.id == normalization_id)
            .first()
        )

    def get_latest_normalization_for_request(
        self, service_request_id: int
    ) -> Optional[RequestNormalizationResult]:
        return (
            self.db.query(RequestNormalizationResult)
            .filter(RequestNormalizationResult.service_request_id == service_request_id)
            .order_by(RequestNormalizationResult.id.desc())
            .first()
        )

    def update_normalization_review_with_lock(
        self,
        *,
        normalization_id: int,
        expected_version: int,
        review_status: str,
        final_text: Optional[str],
        review_note: Optional[str],
        reviewed_by_user_id: Optional[int],
        reviewed_by_username: str,
        reviewed_at: datetime,
    ) -> Optional[RequestNormalizationResult]:
        updated = (
            self.db.query(RequestNormalizationResult)
            .filter(
                RequestNormalizationResult.id == normalization_id,
                RequestNormalizationResult.version == expected_version,
            )
            .update(
                {
                    "review_status": review_status,
                    "final_text": final_text,
                    "review_note": review_note,
                    "reviewed_by_user_id": reviewed_by_user_id,
                    "reviewed_by_username": reviewed_by_username,
                    "reviewed_at": reviewed_at,
                    "version": expected_version + 1,
                },
                synchronize_session=False,
            )
        )
        if updated != 1:
            return None
        self.db.flush()
        return self.get_normalization_by_id(normalization_id)

    def list_interaction_logs(
        self,
        *,
        use_case_code: Optional[str] = None,
        status: Optional[str] = None,
        entity_code: Optional[str] = None,
        page: int = 1,
        page_size: int = 20,
    ) -> Tuple[List[AIInteractionLog], int]:
        q = self.db.query(AIInteractionLog)
        if use_case_code:
            q = q.filter(AIInteractionLog.use_case_code == use_case_code.strip().upper())
        if status:
            q = q.filter(AIInteractionLog.status == status.strip().upper())
        if entity_code:
            q = q.filter(AIInteractionLog.entity_code.ilike(f"%{entity_code.strip()}%"))
        total = q.count()
        items = (
            q.order_by(AIInteractionLog.id.desc())
            .offset((page - 1) * page_size)
            .limit(page_size)
            .all()
        )
        return items, total

    def create_duplicate_candidates(
        self, rows: List[DuplicateCheckCandidate]
    ) -> List[DuplicateCheckCandidate]:
        for r in rows:
            self.db.add(r)
        self.db.flush()
        return rows

    def list_latest_duplicates_for_request(
        self, source_request_id: int
    ) -> List[DuplicateCheckCandidate]:
        latest = (
            self.db.query(DuplicateCheckCandidate)
            .filter(DuplicateCheckCandidate.source_request_id == source_request_id)
            .order_by(DuplicateCheckCandidate.id.desc())
            .first()
        )
        if not latest or not latest.ai_interaction_id:
            return []
        return (
            self.db.query(DuplicateCheckCandidate)
            .filter(
                DuplicateCheckCandidate.source_request_id == source_request_id,
                DuplicateCheckCandidate.ai_interaction_id == latest.ai_interaction_id,
            )
            .order_by(DuplicateCheckCandidate.similarity_score.desc(), DuplicateCheckCandidate.id.asc())
            .all()
        )

    def get_duplicate_candidate_by_id(
        self, candidate_id: int
    ) -> Optional[DuplicateCheckCandidate]:
        return (
            self.db.query(DuplicateCheckCandidate)
            .filter(DuplicateCheckCandidate.id == candidate_id)
            .first()
        )

    def update_duplicate_decision_with_lock(
        self,
        *,
        candidate_id: int,
        expected_version: int,
        decision_status: str,
        decision_note: Optional[str],
        decided_by_user_id: Optional[int],
        decided_by_username: str,
        decided_at: datetime,
    ) -> Optional[DuplicateCheckCandidate]:
        updated = (
            self.db.query(DuplicateCheckCandidate)
            .filter(
                DuplicateCheckCandidate.id == candidate_id,
                DuplicateCheckCandidate.version == expected_version,
            )
            .update(
                {
                    "decision_status": decision_status,
                    "decision_note": decision_note,
                    "decided_by_user_id": decided_by_user_id,
                    "decided_by_username": decided_by_username,
                    "decided_at": decided_at,
                    "version": expected_version + 1,
                },
                synchronize_session=False,
            )
        )
        if updated != 1:
            return None
        self.db.flush()
        return self.get_duplicate_candidate_by_id(candidate_id)

    def get_sri02_metrics(self) -> dict:
        total_checks = (
            self.db.query(AIInteractionLog)
            .filter(AIInteractionLog.use_case_code == "SRI-02")
            .count()
        )
        total_candidates = self.db.query(DuplicateCheckCandidate).count()
        pending_cnt = (
            self.db.query(DuplicateCheckCandidate)
            .filter(DuplicateCheckCandidate.decision_status == DuplicateDecisionStatus.PENDING.value)
            .count()
        )
        conf_cnt = (
            self.db.query(DuplicateCheckCandidate)
            .filter(
                DuplicateCheckCandidate.decision_status
                == DuplicateDecisionStatus.CONFIRMED_DUPLICATE.value
            )
            .count()
        )
        link_cnt = (
            self.db.query(DuplicateCheckCandidate)
            .filter(
                DuplicateCheckCandidate.decision_status
                == DuplicateDecisionStatus.LINKED_FOLLOWUP.value
            )
            .count()
        )
        not_dup_cnt = (
            self.db.query(DuplicateCheckCandidate)
            .filter(
                DuplicateCheckCandidate.decision_status
                == DuplicateDecisionStatus.NOT_DUPLICATE.value
            )
            .count()
        )
        ignored_rate = round(pending_cnt / total_candidates, 4) if total_candidates > 0 else 0.0
        return {
            "total_checks": total_checks,
            "total_candidates": total_candidates,
            "pending_ignored_count": pending_cnt,
            "confirmed_duplicate_count": conf_cnt,
            "linked_followup_count": link_cnt,
            "not_duplicate_count": not_dup_cnt,
            "ignored_rate": ignored_rate,
        }

    def create_classification_result(
        self, obj: RequestClassificationResult
    ) -> RequestClassificationResult:
        self.db.add(obj)
        self.db.flush()
        return obj

    def get_classification_by_id(
        self, classification_id: int
    ) -> Optional[RequestClassificationResult]:
        return (
            self.db.query(RequestClassificationResult)
            .filter(RequestClassificationResult.id == classification_id)
            .first()
        )

    def get_latest_classification_for_request(
        self, service_request_id: int
    ) -> Optional[RequestClassificationResult]:
        return (
            self.db.query(RequestClassificationResult)
            .filter(RequestClassificationResult.service_request_id == service_request_id)
            .order_by(RequestClassificationResult.id.desc())
            .first()
        )

    def update_classification_review_with_lock(
        self,
        *,
        classification_id: int,
        expected_version: int,
        review_status: str,
        final_service_type: Optional[str],
        final_intent: Optional[str],
        final_priority: Optional[str],
        review_note: Optional[str],
        reviewed_by_user_id: Optional[int],
        reviewed_by_username: str,
        reviewed_at: datetime,
    ) -> Optional[RequestClassificationResult]:
        updated = (
            self.db.query(RequestClassificationResult)
            .filter(
                RequestClassificationResult.id == classification_id,
                RequestClassificationResult.version == expected_version,
            )
            .update(
                {
                    "review_status": review_status,
                    "final_service_type": final_service_type,
                    "final_intent": final_intent,
                    "final_priority": final_priority,
                    "review_note": review_note,
                    "reviewed_by_user_id": reviewed_by_user_id,
                    "reviewed_by_username": reviewed_by_username,
                    "reviewed_at": reviewed_at,
                    "version": expected_version + 1,
                },
                synchronize_session=False,
            )
        )
        if updated != 1:
            return None
        self.db.flush()
        return self.get_classification_by_id(classification_id)

    def get_sri03_metrics(self) -> dict:
        rows = self.db.query(RequestClassificationResult).all()
        total = len(rows)
        acc = sum(1 for r in rows if r.review_status == "ACCEPTED")
        edt = sum(1 for r in rows if r.review_status == "EDITED")
        rej = sum(1 for r in rows if r.review_status == "REJECTED")
        pend = sum(1 for r in rows if r.review_status == "PENDING_REVIEW")

        uh_total = sum(1 for r in rows if r.predicted_priority in ("HIGH", "URGENT"))
        uh_false = sum(
            1
            for r in rows
            if r.predicted_priority in ("HIGH", "URGENT")
            and (
                r.review_status == "REJECTED"
                or (
                    r.review_status == "EDITED"
                    and r.final_priority in ("LOW", "NORMAL")
                )
            )
        )
        false_alarm_rate = round(uh_false / uh_total, 4) if uh_total > 0 else 0.0
        dist: dict = {}
        for r in rows:
            dist[r.predicted_service_type] = dist.get(r.predicted_service_type, 0) + 1
        return {
            "total_classifications": total,
            "accepted_count": acc,
            "edited_count": edt,
            "rejected_count": rej,
            "pending_count": pend,
            "urgent_high_total": uh_total,
            "urgent_high_false_alarm_count": uh_false,
            "false_alarm_rate": false_alarm_rate,
            "service_type_distribution": dist,
        }

    def create_extraction_result(
        self, obj: RequestExtractionResult
    ) -> RequestExtractionResult:
        self.db.add(obj)
        self.db.flush()
        return obj

    def get_extraction_by_id(
        self, extraction_id: int
    ) -> Optional[RequestExtractionResult]:
        return (
            self.db.query(RequestExtractionResult)
            .filter(RequestExtractionResult.id == extraction_id)
            .first()
        )

    def get_latest_extraction_for_request(
        self, service_request_id: int
    ) -> Optional[RequestExtractionResult]:
        return (
            self.db.query(RequestExtractionResult)
            .filter(RequestExtractionResult.service_request_id == service_request_id)
            .order_by(RequestExtractionResult.id.desc())
            .first()
        )

    def update_extraction_review_with_lock(
        self,
        *,
        extraction_id: int,
        expected_version: int,
        review_status: str,
        fields_json: str,
        review_note: Optional[str],
        reviewed_by_user_id: Optional[int],
        reviewed_by_username: str,
        reviewed_at: datetime,
    ) -> Optional[RequestExtractionResult]:
        updated = (
            self.db.query(RequestExtractionResult)
            .filter(
                RequestExtractionResult.id == extraction_id,
                RequestExtractionResult.version == expected_version,
            )
            .update(
                {
                    "review_status": review_status,
                    "fields_json": fields_json,
                    "review_note": review_note,
                    "reviewed_by_user_id": reviewed_by_user_id,
                    "reviewed_by_username": reviewed_by_username,
                    "reviewed_at": reviewed_at,
                    "version": expected_version + 1,
                },
                synchronize_session=False,
            )
        )
        if updated != 1:
            return None
        self.db.flush()
        return self.get_extraction_by_id(extraction_id)

    def get_sri04_metrics(self) -> dict:
        rows = self.db.query(RequestExtractionResult).all()
        total_ext = len(rows)
        total_f = 0
        conf_f = 0
        corr_f = 0
        pend_f = 0
        low_f = 0
        for r in rows:
            fields = json.loads(r.fields_json or "[]")
            for f in fields:
                total_f += 1
                st = f.get("field_status", "EXTRACTED")
                if st == "CONFIRMED":
                    conf_f += 1
                elif st == "CORRECTED":
                    corr_f += 1
                else:
                    pend_f += 1
                if f.get("needs_manual_review"):
                    low_f += 1
        reviewed_f = conf_f + corr_f
        conf_rate = round(conf_f / reviewed_f, 4) if reviewed_f > 0 else 0.0
        return {
            "total_extractions": total_ext,
            "total_fields": total_f,
            "confirmed_fields": conf_f,
            "corrected_fields": corr_f,
            "extracted_pending_fields": pend_f,
            "low_confidence_fields": low_f,
            "confirmation_rate": conf_rate,
        }

    # --- SRI-05: Clarification Questions & Handover Summary ---
    def create_clarification_draft(
        self, draft_obj: RequestClarificationDraft
    ) -> RequestClarificationDraft:
        self.db.add(draft_obj)
        self.db.flush()
        return draft_obj

    def get_clarification_draft_by_id(
        self, draft_id: int
    ) -> Optional[RequestClarificationDraft]:
        return (
            self.db.query(RequestClarificationDraft)
            .filter(RequestClarificationDraft.id == draft_id)
            .first()
        )

    def get_latest_clarification_draft_for_request(
        self, service_request_id: int
    ) -> Optional[RequestClarificationDraft]:
        return (
            self.db.query(RequestClarificationDraft)
            .filter(RequestClarificationDraft.service_request_id == service_request_id)
            .order_by(RequestClarificationDraft.id.desc())
            .first()
        )

    def update_clarification_review_with_lock(
        self,
        *,
        draft_id: int,
        expected_version: int,
        review_status: str,
        final_questions_json: Optional[str],
        final_handover_summary: Optional[str],
        usefulness_rating: Optional[int],
        review_note: Optional[str],
        reviewed_by_user_id: Optional[int],
        reviewed_by_username: str,
        reviewed_at: datetime,
    ) -> Optional[RequestClarificationDraft]:
        updated = (
            self.db.query(RequestClarificationDraft)
            .filter(
                RequestClarificationDraft.id == draft_id,
                RequestClarificationDraft.version == expected_version,
            )
            .update(
                {
                    "review_status": review_status,
                    "final_questions_json": final_questions_json,
                    "final_handover_summary": final_handover_summary,
                    "usefulness_rating": usefulness_rating,
                    "review_note": review_note,
                    "reviewed_by_user_id": reviewed_by_user_id,
                    "reviewed_by_username": reviewed_by_username,
                    "reviewed_at": reviewed_at,
                    "version": expected_version + 1,
                },
                synchronize_session=False,
            )
        )
        if updated != 1:
            return None
        self.db.flush()
        return self.get_clarification_draft_by_id(draft_id)

    def get_sri05_metrics(self) -> dict:
        rows = self.db.query(RequestClarificationDraft).all()
        total_drafts = len(rows)
        accepted = sum(1 for r in rows if r.review_status == "ACCEPTED")
        edited = sum(1 for r in rows if r.review_status == "EDITED")
        rejected = sum(1 for r in rows if r.review_status == "REJECTED")
        pending = sum(1 for r in rows if r.review_status == "DRAFT")
        reviewed = accepted + edited + rejected
        acceptance_rate = (
            round((accepted + edited) / reviewed, 4) if reviewed > 0 else 0.0
        )
        ratings = [r.usefulness_rating for r in rows if r.usefulness_rating is not None]
        avg_rating = round(sum(ratings) / len(ratings), 2) if ratings else None
        return {
            "total_drafts": total_drafts,
            "accepted_count": accepted,
            "edited_count": edited,
            "rejected_count": rejected,
            "draft_pending_count": pending,
            "acceptance_rate": acceptance_rate,
            "avg_usefulness_rating": avg_rating,
            "rated_count": len(ratings),
        }

    # --- OKA-01: Role-Based Knowledge Assistant ---
    def count_knowledge_documents(self) -> int:
        return self.db.query(KnowledgeDocument).count()

    def create_knowledge_document_with_chunks(
        self, doc: KnowledgeDocument, chunks: List[KnowledgeChunk]
    ) -> KnowledgeDocument:
        self.db.add(doc)
        self.db.flush()
        for ch in chunks:
            ch.document_id = doc.id
            self.db.add(ch)
        self.db.flush()
        return doc

    def list_accessible_chunks_for_role(
        self, user_role: str
    ) -> List[Tuple[KnowledgeChunk, KnowledgeDocument]]:
        """
        Pre-filter documents strictly by user_role BEFORE any ranking or LLM prompt assembly.
        """
        rows = (
            self.db.query(KnowledgeChunk, KnowledgeDocument)
            .join(KnowledgeDocument, KnowledgeChunk.document_id == KnowledgeDocument.id)
            .all()
        )
        role_upper = (user_role or "").upper()
        accessible: List[Tuple[KnowledgeChunk, KnowledgeDocument]] = []
        for chunk, doc in rows:
            try:
                allowed = [str(r).upper() for r in json.loads(doc.allowed_roles_json or "[]")]
            except Exception:
                allowed = []
            if role_upper in allowed:
                accessible.append((chunk, doc))
        return accessible

    def get_knowledge_chunk_with_doc(
        self, chunk_id: int
    ) -> Optional[Tuple[KnowledgeChunk, KnowledgeDocument]]:
        return (
            self.db.query(KnowledgeChunk, KnowledgeDocument)
            .join(KnowledgeDocument, KnowledgeChunk.document_id == KnowledgeDocument.id)
            .filter(KnowledgeChunk.id == chunk_id)
            .first()
        )

    def create_knowledge_qa_turn(self, turn: KnowledgeQaTurn) -> KnowledgeQaTurn:
        self.db.add(turn)
        self.db.flush()
        return turn

    def get_knowledge_qa_turn_by_id(self, turn_id: int) -> Optional[KnowledgeQaTurn]:
        return (
            self.db.query(KnowledgeQaTurn)
            .filter(KnowledgeQaTurn.id == turn_id)
            .first()
        )

    def list_recent_qa_turns_for_user(
        self, user_id: Optional[int], limit: int = 10
    ) -> List[KnowledgeQaTurn]:
        q = self.db.query(KnowledgeQaTurn)
        if user_id is not None:
            q = q.filter(KnowledgeQaTurn.user_id == user_id)
        return q.order_by(KnowledgeQaTurn.id.desc()).limit(limit).all()

    def update_knowledge_qa_feedback(
        self,
        *,
        turn_id: int,
        feedback_status: str,
        feedback_note: Optional[str],
        feedback_at: datetime,
    ) -> Optional[KnowledgeQaTurn]:
        turn = self.get_knowledge_qa_turn_by_id(turn_id)
        if not turn:
            return None
        turn.feedback_status = feedback_status
        turn.feedback_note = feedback_note
        turn.feedback_at = feedback_at
        self.db.flush()
        return turn

    def get_oka01_metrics(self) -> dict:
        turns = self.db.query(KnowledgeQaTurn).all()
        total = len(turns)
        insuff = sum(1 for t in turns if t.insufficient_evidence)
        corr = sum(1 for t in turns if t.feedback_status == "CORRECT")
        incorr = sum(1 for t in turns if t.feedback_status == "INCORRECT")
        incomp = sum(1 for t in turns if t.feedback_status == "INCOMPLETE")
        unrated = sum(1 for t in turns if t.feedback_status is None)
        rated = corr + incorr + incomp
        acc_rate = round(corr / rated, 4) if rated > 0 else 0.0
        active_docs = (
            self.db.query(KnowledgeDocument)
            .filter(KnowledgeDocument.status == "ACTIVE")
            .count()
        )
        total_chunks = self.db.query(KnowledgeChunk).count()
        return {
            "total_turns": total,
            "insufficient_evidence_count": insuff,
            "correct_count": corr,
            "incorrect_count": incorr,
            "incomplete_count": incomp,
            "unrated_count": unrated,
            "accuracy_rate": acc_rate,
            "active_document_count": active_docs,
            "total_chunk_count": total_chunks,
        }

    # --- OKA-02: Situation-Based Template & Guidance ---
    def count_template_profiles(self) -> int:
        return self.db.query(TemplateGuidanceProfile).count()

    def create_template_profile(
        self, profile: TemplateGuidanceProfile
    ) -> TemplateGuidanceProfile:
        self.db.add(profile)
        self.db.flush()
        return profile

    def list_active_template_profiles_for_role(
        self, user_role: str
    ) -> List[Tuple[TemplateGuidanceProfile, KnowledgeDocument]]:
        """
        Return ONLY ACTIVE template/guidance profiles accessible to user_role.
        SUPERSEDED documents are strictly excluded from recommendations.
        """
        rows = (
            self.db.query(TemplateGuidanceProfile, KnowledgeDocument)
            .join(
                KnowledgeDocument,
                TemplateGuidanceProfile.document_id == KnowledgeDocument.id,
            )
            .filter(KnowledgeDocument.status == "ACTIVE")
            .all()
        )
        role_upper = (user_role or "").upper()
        out: List[Tuple[TemplateGuidanceProfile, KnowledgeDocument]] = []
        for prof, doc in rows:
            try:
                allowed = [str(r).upper() for r in json.loads(doc.allowed_roles_json or "[]")]
            except Exception:
                allowed = []
            if role_upper in allowed:
                out.append((prof, doc))
        return out

    def get_template_profile_by_document_id(
        self, document_id: int
    ) -> Optional[Tuple[TemplateGuidanceProfile, KnowledgeDocument]]:
        return (
            self.db.query(TemplateGuidanceProfile, KnowledgeDocument)
            .join(
                KnowledgeDocument,
                TemplateGuidanceProfile.document_id == KnowledgeDocument.id,
            )
            .filter(KnowledgeDocument.id == document_id)
            .first()
        )

    def find_active_replacement_document(
        self, doc_code: str
    ) -> Optional[KnowledgeDocument]:
        return (
            self.db.query(KnowledgeDocument)
            .filter(
                KnowledgeDocument.doc_code == doc_code,
                KnowledgeDocument.status == "ACTIVE",
            )
            .order_by(KnowledgeDocument.id.desc())
            .first()
        )

    # --- IDP-01: Intelligent Document Processing ---
    def create_idp_job(self, job: IdpDocumentJob) -> IdpDocumentJob:
        self.db.add(job)
        self.db.flush()
        return job

    def get_idp_job_by_id(self, job_id: int) -> Optional[IdpDocumentJob]:
        return (
            self.db.query(IdpDocumentJob)
            .filter(IdpDocumentJob.id == job_id)
            .first()
        )

    def list_recent_idp_jobs(self, limit: int = 15) -> List[IdpDocumentJob]:
        return (
            self.db.query(IdpDocumentJob)
            .order_by(IdpDocumentJob.id.desc())
            .limit(limit)
            .all()
        )

    def update_idp_review_with_lock(
        self,
        *,
        job_id: int,
        expected_version: int,
        status: str,
        reviewed_fields_json: str,
        reviewed_by_user_id: Optional[int],
        reviewed_by_username: str,
        reviewed_at: datetime,
    ) -> Optional[IdpDocumentJob]:
        updated = (
            self.db.query(IdpDocumentJob)
            .filter(
                IdpDocumentJob.id == job_id,
                IdpDocumentJob.version == expected_version,
            )
            .update(
                {
                    "status": status,
                    "reviewed_fields_json": reviewed_fields_json,
                    "reviewed_by_user_id": reviewed_by_user_id,
                    "reviewed_by_username": reviewed_by_username,
                    "reviewed_at": reviewed_at,
                    "version": expected_version + 1,
                },
                synchronize_session=False,
            )
        )
        if updated != 1:
            return None
        self.db.flush()
        return self.get_idp_job_by_id(job_id)

    def create_idp_edit_histories(
        self, items: List[IdpFieldEditHistory]
    ) -> None:
        for item in items:
            self.db.add(item)
        self.db.flush()

    def list_idp_edit_histories(self, job_id: int) -> List[IdpFieldEditHistory]:
        return (
            self.db.query(IdpFieldEditHistory)
            .filter(IdpFieldEditHistory.job_id == job_id)
            .order_by(IdpFieldEditHistory.id.asc())
            .all()
        )

    def get_idp01_metrics(self) -> dict:
        jobs = self.db.query(IdpDocumentJob).all()
        total = len(jobs)
        ext = sum(1 for j in jobs if j.status == "EXTRACTED")
        conf = sum(1 for j in jobs if j.status == "CONFIRMED")
        corr = sum(1 for j in jobs if j.status == "CORRECTED")
        rej = sum(1 for j in jobs if j.status == "REJECTED")
        fail = sum(1 for j in jobs if j.status == "FAILED")
        man = sum(1 for j in jobs if j.needs_manual_review)
        reviewed = conf + corr + rej
        conf_rate = round(conf / reviewed, 4) if reviewed > 0 else 0.0
        return {
            "total_jobs": total,
            "extracted_count": ext,
            "confirmed_count": conf,
            "corrected_count": corr,
            "rejected_count": rej,
            "failed_count": fail,
            "manual_review_count": man,
            "confirmation_rate": conf_rate,
        }

    # --- IDP-02: Completeness & Consistency Validation ---
    def create_idp_validation_result(
        self, res: IdpValidationResult
    ) -> IdpValidationResult:
        self.db.add(res)
        self.db.flush()
        return res

    def get_latest_idp_validation_for_job(
        self, job_id: int
    ) -> Optional[IdpValidationResult]:
        return (
            self.db.query(IdpValidationResult)
            .filter(IdpValidationResult.job_id == job_id)
            .order_by(IdpValidationResult.id.desc())
            .first()
        )

    def get_idp02_metrics(self) -> dict:
        rows = self.db.query(IdpValidationResult).all()
        return {
            "total_validations": len(rows),
            "passed_count": sum(1 for r in rows if r.overall_status == "PASSED"),
            "warning_count": sum(1 for r in rows if r.overall_status == "WARNING"),
            "blocked_count": sum(1 for r in rows if r.overall_status == "BLOCKED"),
            "total_blocking_findings": sum(int(r.blocking_count or 0) for r in rows),
            "total_warning_findings": sum(int(r.warning_count or 0) for r in rows),
        }

    # --- IDP-04: Document & Incident Summary ---
    def create_idp_summary(self, obj: IdpIncidentSummary) -> IdpIncidentSummary:
        self.db.add(obj)
        self.db.flush()
        return obj

    def get_idp_summary_by_id(self, summary_id: int) -> Optional[IdpIncidentSummary]:
        return (
            self.db.query(IdpIncidentSummary)
            .filter(IdpIncidentSummary.id == summary_id)
            .first()
        )

    def get_latest_idp_summary_for_job(
        self, job_id: int
    ) -> Optional[IdpIncidentSummary]:
        return (
            self.db.query(IdpIncidentSummary)
            .filter(IdpIncidentSummary.job_id == job_id)
            .order_by(IdpIncidentSummary.id.desc())
            .first()
        )

    def save_idp_summary_note_with_lock(
        self,
        *,
        summary_id: int,
        expected_version: int,
        final_summary_text: str,
        saved_by_user_id: Optional[int],
        saved_by_username: str,
        saved_at: datetime,
    ) -> Optional[IdpIncidentSummary]:
        updated = (
            self.db.query(IdpIncidentSummary)
            .filter(
                IdpIncidentSummary.id == summary_id,
                IdpIncidentSummary.version == expected_version,
            )
            .update(
                {
                    "status": "SAVED_NOTE",
                    "final_summary_text": final_summary_text,
                    "saved_by_user_id": saved_by_user_id,
                    "saved_by_username": saved_by_username,
                    "saved_at": saved_at,
                    "version": expected_version + 1,
                },
                synchronize_session=False,
            )
        )
        if updated != 1:
            return None
        self.db.flush()
        return self.get_idp_summary_by_id(summary_id)

    def get_idp04_metrics(self) -> dict:
        rows = self.db.query(IdpIncidentSummary).all()
        total = len(rows)
        drafts = sum(1 for r in rows if r.status == "DRAFT")
        saved = sum(1 for r in rows if r.status == "SAVED_NOTE")
        rate = round(saved / total, 4) if total > 0 else 0.0
        return {
            "total_summaries": total,
            "draft_count": drafts,
            "saved_note_count": saved,
            "save_rate": rate,
        }

    def update_interaction_feedback(
        self,
        *,
        interaction_id: int,
        feedback_status: str,
        feedback_note: Optional[str],
        actor_user_id: Optional[int],
        feedback_at: datetime,
    ) -> Optional[AIInteractionLog]:
        log_obj = (
            self.db.query(AIInteractionLog)
            .filter(AIInteractionLog.id == interaction_id)
            .first()
        )
        if not log_obj:
            return None
        log_obj.feedback_status = feedback_status
        log_obj.feedback_note = feedback_note
        log_obj.reviewed_at = feedback_at
        if actor_user_id is not None:
            log_obj.actor_user_id = actor_user_id
        self.db.flush()
        return log_obj
