from datetime import datetime
from sqlalchemy import Integer, String, Text, DateTime, ForeignKey, UniqueConstraint
from sqlalchemy.orm import mapped_column, relationship

from app.database import Base


class UserPromptTemplate(Base):
    __tablename__ = 'user_prompt_templates'

    id = mapped_column(Integer, primary_key=True)
    user_id = mapped_column(Integer, ForeignKey('users.id'), nullable=False, index=True)
    template_id = mapped_column(String(50), nullable=False)
    name = mapped_column(String(100), nullable=False)
    text = mapped_column(Text, nullable=False)
    created_at = mapped_column(DateTime, default=datetime.utcnow, nullable=False)
    updated_at = mapped_column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow, nullable=False)

    user = relationship('User', back_populates='prompt_templates')

    __table_args__ = (
        UniqueConstraint('user_id', 'template_id', name='unique_user_template'),
    )

    def __repr__(self):
        return f'<UserPromptTemplate user_id={self.user_id} template_id={self.template_id}>'

    def to_dict(self, include_is_default=False):
        result = {
            'id': self.template_id,
            'name': self.name,
            'text': self.text,
        }
        if include_is_default:
            from app.models.prompt_template import PromptTemplate
            from app.database import SessionLocal
            with SessionLocal() as s:
                result['is_default'] = s.get(PromptTemplate, self.template_id) is not None
        return result

    @staticmethod
    def create_from_default(user_id, default_template):
        return UserPromptTemplate(
            user_id=user_id,
            template_id=default_template.id,
            name=default_template.name,
            text=default_template.text,
        )

    @staticmethod
    def initialize_user_templates(session, user_id, default_templates):
        """Initialize all default templates for a new user (requires explicit session)."""
        user_templates = []
        for template in default_templates:
            existing = (
                session.query(UserPromptTemplate)
                .filter_by(user_id=user_id, template_id=template.id)
                .first()
            )
            if not existing:
                ut = UserPromptTemplate.create_from_default(user_id, template)
                user_templates.append(ut)
        return user_templates
