from datetime import datetime
import bcrypt
from sqlalchemy import Integer, String, Boolean, DateTime
from sqlalchemy.orm import mapped_column, relationship

from app.database import Base


class User(Base):
    __tablename__ = 'users'

    id = mapped_column(Integer, primary_key=True)
    username = mapped_column(String(50), unique=True, nullable=False, index=True)
    email = mapped_column(String(100), unique=True, nullable=False, index=True)
    password_hash = mapped_column(String(255), nullable=False)
    is_active = mapped_column(Boolean, default=True, nullable=False)
    is_admin = mapped_column(Boolean, default=False, nullable=False)
    totp_secret = mapped_column(String(32), nullable=True, default=None)
    is_2fa_enabled = mapped_column(Boolean, default=False, nullable=False)
    created_at = mapped_column(DateTime, default=datetime.utcnow, nullable=False)
    updated_at = mapped_column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow, nullable=False)

    analyses = relationship('Analysis', back_populates='user', lazy=True)
    prompt_templates = relationship('UserPromptTemplate', back_populates='user', lazy=True)

    def __repr__(self):
        return f'<User {self.username}>'

    def set_password(self, password):
        from app.config import settings
        salt = bcrypt.gensalt(rounds=settings.BCRYPT_LOG_ROUNDS)
        self.password_hash = bcrypt.hashpw(password.encode('utf-8'), salt).decode('utf-8')

    def check_password(self, password):
        return bcrypt.checkpw(password.encode('utf-8'), self.password_hash.encode('utf-8'))

    def to_dict(self, include_timestamps=False):
        data = {
            'id': self.id,
            'username': self.username,
            'email': self.email,
            'is_active': self.is_active,
            'is_admin': self.is_admin,
            'is_2fa_enabled': self.is_2fa_enabled,
        }
        if include_timestamps:
            data['created_at'] = self.created_at.isoformat() if self.created_at else None
            data['updated_at'] = self.updated_at.isoformat() if self.updated_at else None
        return data
