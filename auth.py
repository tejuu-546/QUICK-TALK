import os
import random
import string
from datetime import datetime, timedelta, timezone
from email.message import EmailMessage
import smtplib

from dotenv import load_dotenv
from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException
from jose import jwt
from passlib.context import CryptContext
from pydantic import BaseModel, EmailStr
from sqlalchemy.orm import Session

from . import database, models, ai, translator, reminders

load_dotenv()
database.init_db()

router = APIRouter()

# Added standard 'bcrypt' fallback to fix the 'Account data corrupted' error
pwd_context = CryptContext(schemes=["bcrypt_sha256", "bcrypt"], deprecated="auto")
SECRET = os.getenv("JWT_SECRET", "QuickTalk@2026#SuperSecretKey")
ALGORITHM = "HS256"

def get_db():
    db = database.SessionLocal()
    try:
        yield db
    finally:
        db.close()

# --- Pydantic Schemas ---
class SignupSchema(BaseModel):
    email: EmailStr
    username: str
    password: str
    full_name: str | None = None

class LoginSchema(BaseModel):
    email: EmailStr
    password: str
    remember: bool = False

class ForgotSchema(BaseModel):
    email: EmailStr

class ResetSchema(BaseModel):
    email: EmailStr
    code: str
    new_password: str

class FeaturePayload(BaseModel):
    chat_id: str | int
    text_content: str | None = None
    target_lang: str | None = "en"

# --- Email Helper ---
def send_email(to_email: str, subject: str, body: str):
    SMTP_USER = os.getenv('SMTP_USER')
    SMTP_PASS = os.getenv('SMTP_PASS')
    if not SMTP_USER or not SMTP_PASS:
        print('SMTP not configured; skipping email')
        return
    msg = EmailMessage()
    msg['Subject'] = subject
    msg['From'] = SMTP_USER
    msg['To'] = to_email
    msg.set_content(body)
    try:
        with smtplib.SMTP_SSL('smtp.gmail.com', 465) as smtp:
            smtp.login(SMTP_USER, SMTP_PASS)
            smtp.send_message(msg)
    except Exception as e:
        print(f"Failed to send email: {e}")

def create_access_token(data: dict, expires_delta: int = 60 * 24):
    to_encode = data.copy()
    expire = datetime.now(timezone.utc) + timedelta(minutes=expires_delta)
    to_encode.update({"exp": expire})
    return jwt.encode(to_encode, SECRET, algorithm=ALGORITHM)

# --- Authentication Endpoints ---
@router.post('/signup')
def signup(payload: SignupSchema, background: BackgroundTasks, db: Session = Depends(get_db)):
    user = db.query(models.User).filter(
        (models.User.email == payload.email) | (models.User.username == payload.username)
    ).first()
    if user:
        raise HTTPException(status_code=400, detail='User already exists')
    
    hashed = pwd_context.hash(payload.password[:72])
    user = models.User(email=payload.email, username=payload.username, hashed_password=hashed, full_name=payload.full_name)
    db.add(user)
    db.commit()
    db.refresh(user)
    
    token = create_access_token({"sub": user.email, "id": user.id})
    background.add_task(send_email, user.email, 'Welcome to Quick Talk', f'Welcome {user.username}!')
    return {"access_token": token, "token_type": "bearer"}

@router.post('/login')
def login(payload: LoginSchema, db: Session = Depends(get_db)):
    user = db.query(models.User).filter(models.User.email == payload.email).first()
    if not user:
        raise HTTPException(status_code=401, detail="Invalid credentials")

    try:
        valid = pwd_context.verify(payload.password[:72], user.hashed_password)
    except Exception:
        raise HTTPException(status_code=401, detail="Account data corrupted")

    if not valid:
        raise HTTPException(status_code=401, detail="Invalid credentials")

    days = 30 if payload.remember else 1
    token = create_access_token({"sub": user.email, "id": user.id}, expires_delta=60 * 24 * days)
    return {"access_token": token, "token_type": "bearer"}

@router.post('/forgot')
def forgot_password(payload: ForgotSchema, background: BackgroundTasks, db: Session = Depends(get_db)):
    user = db.query(models.User).filter(models.User.email == payload.email).first()
    if not user:
        raise HTTPException(status_code=404, detail="User not found")
        
    otp_code = ''.join(random.choices(string.digits, k=6))
    expiration = datetime.now(timezone.utc) + timedelta(minutes=15)
    
    db_otp = models.OTP(email=payload.email, code=otp_code, expires_at=expiration)
    db.add(db_otp)
    db.commit()
    
    background.add_task(send_email, payload.email, "Your Reset Code", f"Your code is: {otp_code}")
    return {"detail": "Verification code sent to email"}

@router.post('/reset')
def reset(payload: ResetSchema, db: Session = Depends(get_db)):
    otp = db.query(models.OTP).filter(models.OTP.email == payload.email, models.OTP.code == payload.code).first()
    if not otp:
        raise HTTPException(status_code=400, detail='Invalid OTP')

    current_time = datetime.now(timezone.utc) if otp.expires_at.tzinfo else datetime.utcnow()
    if otp.expires_at < current_time:
        raise HTTPException(status_code=400, detail='OTP expired')

    user = db.query(models.User).filter(models.User.email == payload.email).first()
    if not user:
        raise HTTPException(status_code=404, detail='User not found')

    user.hashed_password = pwd_context.hash(payload.new_password[:72])
    db.delete(otp)
    db.commit()
    return {"detail": "Password reset successful"}

# --- Integrated Feature Endpoints ---
@router.post('/features/summarize')
def generate_summary(payload: FeaturePayload, db: Session = Depends(get_db)):
    if not payload.text_content:
        raise HTTPException(status_code=400, detail="No conversation history context found to summarize.")
    summary = ai.summarize_text(payload.text_content)
    return {"status": "success", "summary": summary}

@router.post('/features/translate')
def translate_chat(payload: FeaturePayload, db: Session = Depends(get_db)):
    if not payload.text_content:
        raise HTTPException(status_code=400, detail="No content text ready for translation.")
    translated = translator.translate_text(payload.text_content, payload.target_lang)
    return {"status": "success", "translated_text": translated}

@router.post('/features/reminder')
def create_reminder(payload: FeaturePayload, background_tasks: BackgroundTasks, db: Session = Depends(get_db)):
    reminders.schedule_reminder(payload.chat_id, payload.text_content)
    return {"status": "success", "detail": "Reminder successfully processed."}