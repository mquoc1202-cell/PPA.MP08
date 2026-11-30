import enum
from datetime import datetime, timezone

from sqlalchemy import CheckConstraint, Column, DateTime, ForeignKey, Index, Integer, String
from sqlalchemy.orm import relationship

from src.core.database import Base


class PaymentMethod(str, enum.Enum):
    CASH = "CASH"
    BANK_TRANSFER = "BANK_TRANSFER"


class PaymentTransactionStatus(str, enum.Enum):
    POSTED = "POSTED"
    REVERSED = "REVERSED"


class PaymentTransactionType(str, enum.Enum):
    COLLECTION = "COLLECTION"
    REVERSAL = "REVERSAL"


class PaymentTransaction(Base):
    """
    Immutable payment collection ledger record attached to ServiceOrder (PAY-02 / BR-14 / BR-16).
    Canonical constraints cited from specs/034-payment-collection-recording/data-model.md (§1.1):
    - PaymentTransaction.transaction_code: String(30), NOT NULL, UNIQUE, INDEX (PAY-YYYYMMDD-XXXXXX)
    - PaymentTransaction.service_order_id: Integer FK -> service_orders.id (ON DELETE RESTRICT), NOT NULL, INDEX
    - PaymentTransaction.transaction_type: String(20), NOT NULL, DEFAULT 'COLLECTION', CHECK IN ('COLLECTION', 'REVERSAL')
    - PaymentTransaction.status: String(20), NOT NULL, DEFAULT 'POSTED', CHECK IN ('POSTED', 'REVERSED')
    - PaymentTransaction.amount_vnd: Integer, NOT NULL, CHECK (amount_vnd > 0)
    - PaymentTransaction.actual_paid_at: DateTime, NOT NULL, UTC naive, INDEX
    - PaymentTransaction.payment_method: String(20), NOT NULL, CHECK IN ('CASH', 'BANK_TRANSFER')
    - PaymentTransaction.reference_code: String(120), NULLABLE (required when BANK_TRANSFER)
    - PaymentTransaction.normalized_reference_key: String(120), NULLABLE, INDEX
    - PaymentTransaction.notes: String(1000), NULLABLE
    - PaymentTransaction.evidence_orig_name: String(255), NULLABLE
    - PaymentTransaction.evidence_stored_name: String(255), NULLABLE
    - PaymentTransaction.evidence_content_type: String(100), NULLABLE
    - PaymentTransaction.evidence_size_bytes: Integer, NULLABLE, CHECK (NULL OR 1..5242880)
    - PaymentTransaction.recorded_by_user_id: Integer FK -> users.id (ON DELETE SET NULL), NULLABLE
    - PaymentTransaction.recorded_by_username: String(50), NOT NULL
    - PaymentTransaction.recorded_at: DateTime, NOT NULL, UTC naive, INDEX
    - PaymentTransaction.idempotency_key: String(80), NULLABLE, INDEX
    - PaymentTransaction.reversed_transaction_id: Integer FK -> payment_transactions.id (ON DELETE RESTRICT), NULLABLE, UNIQUE, INDEX (specs/035-payment-collection-reversal/data-model.md §1.1)
    - PaymentTransaction.reversed_transaction_code: String(30), NULLABLE
    - PaymentTransaction.reversed_by_transaction_code: String(30), NULLABLE
    - PaymentTransaction.reversal_reason: String(500), NULLABLE
    - PaymentTransaction.created_at: DateTime, NOT NULL, UTC naive
    """

    __tablename__ = "payment_transactions"
    __table_args__ = (
        CheckConstraint("amount_vnd > 0", name="ck_pay_tx_amount_pos"),
        CheckConstraint(
            "transaction_type IN ('COLLECTION', 'REVERSAL')",
            name="ck_pay_tx_type_valid",
        ),
        CheckConstraint(
            "status IN ('POSTED', 'REVERSED')",
            name="ck_pay_tx_status_valid",
        ),
        CheckConstraint(
            "payment_method IN ('CASH', 'BANK_TRANSFER')",
            name="ck_pay_tx_method_valid",
        ),
        CheckConstraint(
            "(payment_method != 'BANK_TRANSFER') OR (reference_code IS NOT NULL AND length(trim(reference_code)) > 0)",
            name="ck_pay_tx_bank_ref_req",
        ),
        CheckConstraint(
            "evidence_size_bytes IS NULL OR (evidence_size_bytes > 0 AND evidence_size_bytes <= 5242880)",
            name="ck_pay_tx_evidence_size",
        ),
        CheckConstraint(
            "(transaction_type != 'REVERSAL') OR (reversed_transaction_id IS NOT NULL AND reversal_reason IS NOT NULL AND length(trim(reversal_reason)) >= 3)",
            name="ck_pay_tx_reversal_req",
        ),
        Index("ix_pay_tx_order_idem", "service_order_id", "idempotency_key"),
        Index("ix_pay_tx_order_bank_ref", "service_order_id", "normalized_reference_key"),
        Index("ix_pay_tx_rev_idem", "reversed_transaction_id", "idempotency_key"),
    )

    id = Column(Integer, primary_key=True, index=True, autoincrement=True)
    transaction_code = Column(String(30), nullable=False, unique=True, index=True)
    service_order_id = Column(
        Integer,
        ForeignKey("service_orders.id", ondelete="RESTRICT"),
        nullable=False,
        index=True,
    )
    transaction_type = Column(
        String(20), nullable=False, default=PaymentTransactionType.COLLECTION.value
    )
    status = Column(
        String(20), nullable=False, default=PaymentTransactionStatus.POSTED.value
    )
    amount_vnd = Column(Integer, nullable=False)
    actual_paid_at = Column(DateTime, nullable=False, index=True)
    payment_method = Column(String(20), nullable=False)
    reference_code = Column(String(120), nullable=True)
    normalized_reference_key = Column(String(120), nullable=True, index=True)
    notes = Column(String(1000), nullable=True)
    evidence_orig_name = Column(String(255), nullable=True)
    evidence_stored_name = Column(String(255), nullable=True)
    evidence_content_type = Column(String(100), nullable=True)
    evidence_size_bytes = Column(Integer, nullable=True)
    recorded_by_user_id = Column(
        Integer, ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )
    recorded_by_username = Column(String(50), nullable=False)
    recorded_at = Column(
        DateTime,
        nullable=False,
        default=lambda: datetime.now(timezone.utc).replace(tzinfo=None),
        index=True,
    )
    idempotency_key = Column(String(80), nullable=True, index=True)
    reversed_transaction_id = Column(
        Integer,
        ForeignKey("payment_transactions.id", ondelete="RESTRICT"),
        nullable=True,
        unique=True,
        index=True,
    )
    reversed_transaction_code = Column(String(30), nullable=True)
    reversed_by_transaction_code = Column(String(30), nullable=True)
    reversal_reason = Column(String(500), nullable=True)
    created_at = Column(
        DateTime,
        nullable=False,
        default=lambda: datetime.now(timezone.utc).replace(tzinfo=None),
    )

    service_order = relationship("ServiceOrder", back_populates="payment_transactions")
