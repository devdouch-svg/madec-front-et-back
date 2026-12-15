from __future__ import annotations

from typing import List

from fastapi import APIRouter, Depends, status
from sqlalchemy.orm import Session

from app.core.dependencies import get_db
from app.core.exceptions import BadRequestException, NotFoundException
from app.core.permissions import require_human_user
from app.models.saved_card import SavedCard
from app.schemas.card import CardCreate, CardResponse
from app.schemas.common import MessageResponse

router = APIRouter(prefix="/cards", tags=["cards"])

MAX_CARDS_PER_USER = 10


def _own_card(db: Session, card_id: int, user_id: int) -> SavedCard:
    card = db.get(SavedCard, card_id)
    # A card of someone else looks exactly like a missing one.
    if not card or card.user_id != user_id:
        raise NotFoundException("Carte introuvable")
    return card


@router.get("", response_model=List[CardResponse])
def list_cards(db: Session = Depends(get_db), user=Depends(require_human_user)):
    return (
        db.query(SavedCard)
        .filter(SavedCard.user_id == user.id)
        .order_by(SavedCard.is_default.desc(), SavedCard.id.desc())
        .all()
    )


@router.post("", response_model=CardResponse, status_code=status.HTTP_201_CREATED)
def create_card(body: CardCreate, db: Session = Depends(get_db), user=Depends(require_human_user)):
    count = db.query(SavedCard).filter(SavedCard.user_id == user.id).count()
    if count >= MAX_CARDS_PER_USER:
        raise BadRequestException(f"Maximum {MAX_CARDS_PER_USER} cartes enregistrées")
    make_default = body.is_default or count == 0
    if make_default:
        db.query(SavedCard).filter(SavedCard.user_id == user.id).update({SavedCard.is_default: False})
    card = SavedCard(
        user_id=user.id,
        label=body.label.strip(),
        last4=body.last4,
        brand=body.brand,
        expiry_month=body.expiry_month,
        expiry_year=body.expiry_year,
        is_default=make_default,
    )
    db.add(card)
    db.commit()
    db.refresh(card)
    return card


@router.put("/{card_id}/default", response_model=CardResponse)
def set_default_card(card_id: int, db: Session = Depends(get_db), user=Depends(require_human_user)):
    card = _own_card(db, card_id, user.id)
    db.query(SavedCard).filter(SavedCard.user_id == user.id).update({SavedCard.is_default: False})
    card.is_default = True
    db.commit()
    db.refresh(card)
    return card


@router.delete("/{card_id}", response_model=MessageResponse)
def delete_card(card_id: int, db: Session = Depends(get_db), user=Depends(require_human_user)):
    card = _own_card(db, card_id, user.id)
    was_default = card.is_default
    db.delete(card)
    db.flush()
    if was_default:
        # Keep one default: the most recent remaining card.
        newest = (
            db.query(SavedCard).filter(SavedCard.user_id == user.id)
            .order_by(SavedCard.id.desc()).first()
        )
        if newest:
            newest.is_default = True
    db.commit()
    return MessageResponse(message="Carte supprimée")
