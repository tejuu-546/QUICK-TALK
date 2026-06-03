from fastapi import APIRouter, Depends, UploadFile, File, Form, HTTPException
from sqlalchemy.orm import Session
from datetime import datetime
from . import database, models
import shutil
import os

router = APIRouter()


def get_db():
    db = database.SessionLocal()
    try:
        yield db
    finally:
        db.close()


@router.post("/send")
async def send_message(
    sender_id: int = Form(...),
    receiver_id: int = Form(None),
    group_id: int = Form(None),
    content: str = Form(None),
    file: UploadFile = File(None),
    db: Session = Depends(get_db)
):

    media_path = None

    if file:

        ext = os.path.splitext(
            file.filename
        )[1].lower()

        folder = "uploads/documents"

        if ext in [".png", ".jpg", ".jpeg", ".gif"]:
            folder = "uploads/images"

        elif ext in [".mp4", ".mov"]:
            folder = "uploads/videos"

        elif ext in [".mp3", ".wav"]:
            folder = "uploads/audio"

        os.makedirs(
            folder,
            exist_ok=True
        )

        filename = (
            f"{int(datetime.utcnow().timestamp())}_{file.filename}"
        )

        media_path = os.path.join(
            folder,
            filename
        )

        with open(
            media_path,
            "wb"
        ) as buffer:

            shutil.copyfileobj(
                file.file,
                buffer
            )

    msg = models.Message(
        sender_id=sender_id,
        receiver_id=receiver_id,
        group_id=group_id,
        content=content,
        media=media_path,
        created_at=datetime.utcnow()
    )

    db.add(msg)

    db.commit()

    db.refresh(msg)

    return {
        "success": True,
        "message_id": msg.id,
        "content": msg.content,
        "media": msg.media
    }


@router.get("/history")
def history(
    user1: int,
    user2: int,
    db: Session = Depends(get_db)
):

    messages = db.query(
        models.Message
    ).filter(
        (
            (models.Message.sender_id == user1)
            &
            (models.Message.receiver_id == user2)
        )
        |
        (
            (models.Message.sender_id == user2)
            &
            (models.Message.receiver_id == user1)
        )
    ).order_by(
        models.Message.created_at.asc()
    ).all()

    return {
        "messages": [
            {
                "id": m.id,
                "sender_id": m.sender_id,
                "receiver_id": m.receiver_id,
                "content": m.content,
                "media": m.media,
                "created_at": m.created_at.isoformat(),
                "seen": m.seen,
                "delivered": m.delivered
            }
            for m in messages
        ]
    }