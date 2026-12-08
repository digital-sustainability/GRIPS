from datetime import datetime
from sqlalchemy import String, Text, DateTime
from sqlalchemy.orm import mapped_column

from app.database import Base


class PromptTemplate(Base):
    __tablename__ = 'prompt_templates'

    id = mapped_column(String(50), primary_key=True)
    name = mapped_column(String(100), nullable=False)
    text = mapped_column(Text, nullable=False)
    created_at = mapped_column(DateTime, default=datetime.utcnow, nullable=False)
    updated_at = mapped_column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow, nullable=False)

    def __repr__(self):
        return f'<PromptTemplate {self.id}>'

    def to_dict(self):
        return {'id': self.id, 'name': self.name, 'text': self.text}
