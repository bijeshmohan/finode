"""Persistence for envelope fills and moves, always filtered by the user's id."""

import builtins
from uuid import UUID

from sqlmodel import Session, or_, select

from ..models.envelope import EnvelopeMove
from .cache import remembered


class EnvelopeRepository:
    def __init__(self, db: Session, uid: UUID):
        self.db = db
        self.uid = uid

    def list(self) -> builtins.list[EnvelopeMove]:
        """Every fill and move, oldest first. One query, remembered for the request."""
        statement = (
            select(EnvelopeMove)
            .where(EnvelopeMove.user_id == self.uid)
            .order_by(EnvelopeMove.date, EnvelopeMove.created)  # pyrefly: ignore[bad-argument-type] (SQLModel column)
        )
        return list(remembered(self.db, ("envelope_moves", self.uid), lambda: self.db.exec(statement).all()))

    def read(self, move_id: UUID) -> EnvelopeMove | None:
        return self.db.exec(
            select(EnvelopeMove).where(EnvelopeMove.user_id == self.uid, EnvelopeMove.id == move_id)
        ).first()

    def add(self, move: EnvelopeMove) -> EnvelopeMove:
        move.user_id = self.uid
        self.db.add(move)
        self.db.flush()
        return move

    def add_many(self, moves: builtins.list[EnvelopeMove]) -> None:
        """Many moves in one flush (a restore)."""
        for move in moves:
            move.user_id = self.uid
            self.db.add(move)
        self.db.flush()

    def delete(self, move: EnvelopeMove) -> None:
        self.db.delete(move)
        self.db.flush()

    def touching(self, category_id: UUID) -> builtins.list[EnvelopeMove]:
        return list(
            self.db.exec(
                select(EnvelopeMove).where(
                    EnvelopeMove.user_id == self.uid,
                    or_(EnvelopeMove.from_category_id == category_id, EnvelopeMove.to_category_id == category_id),
                )
            ).all()
        )

    def uses_category(self, category_id: UUID) -> bool:
        return bool(self.touching(category_id))

    def delete_for_category(self, category_id: UUID) -> None:
        for move in self.touching(category_id):
            self.db.delete(move)
        self.db.flush()

    def merge_category(self, source: UUID, target: UUID) -> int:
        """The source envelope's fills and moves become the target's; a move between the two disappears. Returns how
        many were changed. Nothing is committed."""
        moves = self.touching(source)
        for move in moves:
            if move.from_category_id == source:
                move.from_category_id = target
            if move.to_category_id == source:
                move.to_category_id = target
            if move.from_category_id == move.to_category_id:
                self.db.delete(move)
            else:
                self.db.add(move)
        self.db.flush()
        return len(moves)
