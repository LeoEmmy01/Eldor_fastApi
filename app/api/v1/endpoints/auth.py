from datetime import timedelta
from pathlib import Path

from fastapi import (
    APIRouter,
    BackgroundTasks,
    Depends,
    File,
    Form,
    HTTPException,
    UploadFile,
    status,
)
from pydantic import EmailStr
from sqlalchemy.orm import Session

from app.core.config import settings
from app.core.security import (
    create_access_token,
    decode_access_token,
    get_current_user,
    get_password_hash,
    verify_password,
)
from app.database.session import get_db
from app.models.user import User
from app.storage.image_validation import detect_image_extension
from app.storage.local_storage import FileTooLargeError, LocalStorage
from app.schemas.auth import (
    PasswordRecoveryRequest,
    PasswordResetRequest,
    RegistrationResponse,
    Token,
    UserCreate,
    UserLogin,
    UserProfile,
)
from app.core.email import send_password_reset_email

router = APIRouter()
MAX_PROFILE_PICTURE_BYTES = 5 * 1024 * 1024


async def _register_user(
    user_in: UserCreate,
    db: Session,
    profile_picture: UploadFile | None = None,
) -> dict[str, str | None]:
    existing_user = db.query(User).filter(User.email == user_in.email).first()
    if existing_user:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Email already registered.",
        )

    extension = None
    if profile_picture:
        header = await profile_picture.read(12)
        await profile_picture.seek(0)
        extension = detect_image_extension(header)
        if extension is None:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Invalid profile image. Use JPEG, PNG, GIF, or WebP.",
            )

    new_user = User(
        email=user_in.email,
        username=user_in.username or str(user_in.email).split("@", 1)[0][:80],
        hashed_password=get_password_hash(user_in.password),
    )
    storage = LocalStorage()
    stored_path = None
    try:
        db.add(new_user)
        db.flush()
        if profile_picture and extension:
            try:
                stored_path = await storage.save_file(
                    profile_picture,
                    folder=f"profiles/{new_user.id}",
                    extension=extension,
                    max_bytes=MAX_PROFILE_PICTURE_BYTES,
                )
            except FileTooLargeError as exc:
                raise HTTPException(
                    status_code=status.HTTP_413_REQUEST_ENTITY_TOO_LARGE,
                    detail="Profile image must be 5 MB or smaller.",
                ) from exc
            filename = Path(stored_path).name
            new_user.profile_picture_url = (
                f"{settings.API_V1_STR}/files/{filename}?kind=profiles"
            )
        db.commit()
    except Exception:
        db.rollback()
        if stored_path:
            await storage.delete_file(stored_path)
        raise

    db.refresh(new_user)
    return {
        "message": "User registered successfully",
        "email": new_user.email,
        "username": new_user.username,
        "profile_picture_url": new_user.profile_picture_url,
    }


@router.post(
    "/register",
    response_model=RegistrationResponse,
    summary="Register a user with an optional username",
)
async def register_user(user_in: UserCreate, db: Session = Depends(get_db)):
    return await _register_user(user_in, db)


@router.post(
    "/register-with-profile",
    response_model=RegistrationResponse,
    summary="Register a user with a username and optional profile picture",
)
async def register_user_with_profile(
    email: EmailStr = Form(...),
    password: str = Form(...),
    username: str | None = Form(None, min_length=1, max_length=80),
    profile_picture: UploadFile | None = File(None),
    db: Session = Depends(get_db),
):
    if username is not None:
        username = username.strip()
        if not username:
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                detail="Username cannot be empty.",
            )
    user_in = UserCreate(email=email, password=password, username=username)
    return await _register_user(user_in, db, profile_picture)


@router.get("/me", response_model=UserProfile, summary="Get the current user's profile")
def get_my_profile(current_user: User = Depends(get_current_user)):
    return {
        "email": current_user.email,
        "username": current_user.username or current_user.email.split("@", 1)[0],
        "profile_picture_url": current_user.profile_picture_url,
    }


@router.post("/login", response_model=Token, summary="Authenticate User and get JWT access token")
def login_user(form_data: UserLogin, db: Session = Depends(get_db)):
    user = db.query(User).filter(User.email == form_data.email).first()
    if not user or not verify_password(form_data.password, user.hashed_password):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Incorrect email or password",
            headers={"WWW-Authenticate": "Bearer"},
        )
    if not user.is_active:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Inactive user")

    access_token = create_access_token(data={"sub": user.email})
    return {"access_token": access_token, "token_type": "bearer"}


@router.post("/recover-password", summary="Request a password recovery link")
def recover_password(
    payload: PasswordRecoveryRequest,
    background_tasks: BackgroundTasks,
    db: Session = Depends(get_db),
):
    generic = {"message": "If the email exists, password recovery instructions have been sent."}

    user = db.query(User).filter(User.email == payload.email).first()
    if not user or not user.is_active:
        return generic  # same answer either way, to prevent email enumeration

    reset_token = create_access_token(
        data={"sub": user.email, "purpose": "password_reset"},
        expires_delta=timedelta(minutes=15),
    )
    # Delivered only to the account's email address, never in the API response.
    # Sending in the background keeps response time the same for existing and unknown emails.
    background_tasks.add_task(send_password_reset_email, user.email, reset_token)
    return generic


@router.post("/reset-password", summary="Reset password using recovery token")
def reset_password(payload: PasswordResetRequest, db: Session = Depends(get_db)):
    claims = decode_access_token(payload.token)
    if (
        not claims
        or claims.get("purpose") != "password_reset"
        or claims.get("sub") != payload.email
    ):
        raise HTTPException(status_code=400, detail="Invalid or expired token.")

    user = db.query(User).filter(User.email == payload.email).first()
    if not user:
        raise HTTPException(status_code=400, detail="Invalid or expired token.")

    user.hashed_password = get_password_hash(payload.new_password)
    db.commit()
    return {"message": "Password has been successfully reset."}