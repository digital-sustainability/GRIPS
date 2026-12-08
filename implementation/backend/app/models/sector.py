from datetime import datetime
from sqlalchemy import Integer, String, DateTime, ForeignKey
from sqlalchemy.orm import mapped_column, relationship

from app.database import Base


class Sector(Base):
    __tablename__ = 'sectors'

    id = mapped_column(String(100), primary_key=True)
    name = mapped_column(String(255), nullable=False)
    created_at = mapped_column(DateTime, default=datetime.utcnow, nullable=False)
    updated_at = mapped_column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow, nullable=False)

    documents = relationship('SectorDocument', back_populates='sector', cascade='all, delete-orphan')

    def to_dict(self, include_document_count=False):
        data = {
            'id': self.id,
            'name': self.name,
            'created_at': self.created_at.isoformat() if self.created_at else None,
            'updated_at': self.updated_at.isoformat() if self.updated_at else None,
        }
        if include_document_count:
            data['documentCount'] = len(self.documents)
        return data


class SectorDocument(Base):
    __tablename__ = 'sector_documents'

    id = mapped_column(Integer, primary_key=True)
    sector_id = mapped_column(String(100), ForeignKey('sectors.id'), nullable=False, index=True)
    file_name = mapped_column(String(255), nullable=False)
    file_path = mapped_column(String(500), nullable=False)
    mime_type = mapped_column(String(100))
    size_bytes = mapped_column(Integer)
    uploaded_at = mapped_column(DateTime, default=datetime.utcnow, nullable=False)

    sector = relationship('Sector', back_populates='documents')

    def to_dict(self):
        return {
            'id': self.id,
            'sector_id': self.sector_id,
            'file_name': self.file_name,
            'mime_type': self.mime_type,
            'size_bytes': self.size_bytes,
            'uploaded_at': self.uploaded_at.isoformat() if self.uploaded_at else None,
        }
