from datetime import datetime
from sqlalchemy import Integer, String, Text, DateTime, Boolean, ForeignKey, JSON
from sqlalchemy.orm import mapped_column, relationship

from app.database import Base


class Analysis(Base):
    __tablename__ = 'analyses'

    id = mapped_column(Integer, primary_key=True)
    user_id = mapped_column(Integer, ForeignKey('users.id'), nullable=False, index=True)
    name = mapped_column(String(120), nullable=False)
    status = mapped_column(String(50), default='draft', nullable=False)
    notes = mapped_column(Text)
    created_at = mapped_column(DateTime, default=datetime.utcnow, nullable=False)
    updated_at = mapped_column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow, nullable=False)
    started_at = mapped_column(DateTime)
    completed_at = mapped_column(DateTime)

    user = relationship('User', back_populates='analyses')
    input = relationship('AnalysisInput', uselist=False, back_populates='analysis', cascade='all, delete-orphan')
    documents = relationship('AnalysisDocument', back_populates='analysis', cascade='all, delete-orphan')
    outputs = relationship('AnalysisOutput', back_populates='analysis', cascade='all, delete-orphan')
    evaluation_runs = relationship('EvaluationRun', foreign_keys='EvaluationRun.analysis_id', cascade='all, delete-orphan')

    def to_dict(self, include_relations=False):
        data = {
            'id': self.id,
            'user_id': self.user_id,
            'name': self.name,
            'status': self.status,
            'notes': self.notes,
            'created_at': self.created_at.isoformat() if self.created_at else None,
            'updated_at': self.updated_at.isoformat() if self.updated_at else None,
            'started_at': self.started_at.isoformat() if self.started_at else None,
            'completed_at': self.completed_at.isoformat() if self.completed_at else None,
        }
        if include_relations:
            data['input'] = self.input.to_dict() if self.input else None
            data['documents'] = [doc.to_dict() for doc in self.documents]
            data['outputs'] = [out.to_dict(include_rows=False) for out in self.outputs]
        return data


class AnalysisInput(Base):
    __tablename__ = 'analysis_inputs'

    id = mapped_column(Integer, primary_key=True)
    analysis_id = mapped_column(Integer, ForeignKey('analyses.id'), nullable=False, unique=True)
    model_id = mapped_column(String(100))
    sector_id = mapped_column(String(100))
    prompt_template_id = mapped_column(String(50))
    config_json = mapped_column(JSON)
    notes = mapped_column(Text)
    created_at = mapped_column(DateTime, default=datetime.utcnow, nullable=False)
    updated_at = mapped_column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow, nullable=False)

    analysis = relationship('Analysis', back_populates='input')

    def to_dict(self):
        return {
            'analysis_id': self.analysis_id,
            'model_id': self.model_id,
            'sector_id': self.sector_id,
            'prompt_template_id': self.prompt_template_id,
            'config': self.config_json,
            'notes': self.notes,
            'created_at': self.created_at.isoformat() if self.created_at else None,
            'updated_at': self.updated_at.isoformat() if self.updated_at else None,
        }


class AnalysisDocument(Base):
    __tablename__ = 'analysis_documents'

    id = mapped_column(Integer, primary_key=True)
    analysis_id = mapped_column(Integer, ForeignKey('analyses.id'), nullable=False, index=True)
    file_name = mapped_column(String(255), nullable=False)
    file_path = mapped_column(String(500), nullable=False)
    mime_type = mapped_column(String(100))
    size_bytes = mapped_column(Integer)
    source = mapped_column(String(50))
    checksum = mapped_column(String(128))
    uploaded_at = mapped_column(DateTime, default=datetime.utcnow, nullable=False)

    analysis = relationship('Analysis', back_populates='documents')

    def to_dict(self):
        return {
            'id': self.id,
            'analysis_id': self.analysis_id,
            'file_name': self.file_name,
            'file_path': self.file_path,
            'mime_type': self.mime_type,
            'size_bytes': self.size_bytes,
            'source': self.source,
            'checksum': self.checksum,
            'uploaded_at': self.uploaded_at.isoformat() if self.uploaded_at else None,
        }


class AnalysisOutput(Base):
    __tablename__ = 'analysis_outputs'

    id = mapped_column(Integer, primary_key=True)
    analysis_id = mapped_column(Integer, ForeignKey('analyses.id'), nullable=False, index=True)
    generation_id = mapped_column(String(100), index=True)
    status = mapped_column(String(50), default='pending', nullable=False)
    meta_json = mapped_column(JSON)
    raw_payload_json = mapped_column(JSON)
    is_active = mapped_column(Boolean, default=True, nullable=False)
    generated_at = mapped_column(DateTime, default=datetime.utcnow, nullable=False)

    analysis = relationship('Analysis', back_populates='outputs')
    rows = relationship('AnalysisOutputRow', back_populates='output', cascade='all, delete-orphan')

    def to_dict(self, include_rows=True):
        data = {
            'id': self.id,
            'analysis_id': self.analysis_id,
            'generation_id': self.generation_id,
            'status': self.status,
            'meta': self.meta_json,
            'raw_payload': self.raw_payload_json,
            'is_active': self.is_active,
            'generated_at': self.generated_at.isoformat() if self.generated_at else None,
        }
        if include_rows:
            data['rows'] = [row.to_dict() for row in self.rows]
        return data


class EvaluationRun(Base):
    __tablename__ = 'evaluation_runs'

    id = mapped_column(Integer, primary_key=True)
    analysis_id = mapped_column(Integer, ForeignKey('analyses.id'), nullable=False, index=True)
    output_id = mapped_column(Integer, ForeignKey('analysis_outputs.id'), nullable=False)
    model = mapped_column(String(200))
    result_json = mapped_column(JSON, nullable=False)
    created_at = mapped_column(DateTime, default=datetime.utcnow, nullable=False)

    def to_dict(self):
        raw = self.result_json
        if isinstance(raw, list):
            result = raw
            table_similarity = None
        else:
            result = (raw or {}).get('evaluation_result') or []
            table_similarity = (raw or {}).get('table_similarity')
        return {
            'id': self.id,
            'analysisId': self.analysis_id,
            'outputId': self.output_id,
            'model': self.model,
            'result': result,
            'tableSimilarity': table_similarity,
            'createdAt': self.created_at.isoformat() if self.created_at else None,
        }


class AnalysisOutputRow(Base):
    __tablename__ = 'analysis_output_rows'

    id = mapped_column(Integer, primary_key=True)
    output_id = mapped_column(Integer, ForeignKey('analysis_outputs.id'), nullable=False, index=True)
    handlungsfeld_id = mapped_column(String(100))
    handlungsfeld = mapped_column(String(255))
    kriterium_id = mapped_column(String(100))
    kategorie_kriterium = mapped_column(String(255))
    ausschreibungskriterium = mapped_column(Text)
    ambitionsniveau_basis = mapped_column(Text)
    ambitionsniveau_gute_praxis = mapped_column(Text)
    ambitionsniveau_vorbild = mapped_column(Text)
    quelle = mapped_column(String(255))
    chunk_ids = mapped_column(JSON)
    status = mapped_column(String(50), default='pending', nullable=False)
    order_index = mapped_column(Integer)
    edited_at = mapped_column(DateTime, onupdate=datetime.utcnow)
    edited_by = mapped_column(Integer, ForeignKey('users.id'))

    output = relationship('AnalysisOutput', back_populates='rows')

    def to_dict(self):
        return {
            'id': self.id,
            'output_id': self.output_id,
            'handlungsfeldId': self.handlungsfeld_id,
            'handlungsfeld': self.handlungsfeld,
            'kriteriumId': self.kriterium_id,
            'kategorieKriterium': self.kategorie_kriterium,
            'ausschreibungskriterium': self.ausschreibungskriterium,
            'ambitionsniveauBasis': self.ambitionsniveau_basis,
            'ambitionsniveauGutePraxis': self.ambitionsniveau_gute_praxis,
            'ambitionsniveauVorbild': self.ambitionsniveau_vorbild,
            'quelle': self.quelle,
            'chunkIds': self.chunk_ids or [],
            'status': self.status,
            'order_index': self.order_index,
            'edited_at': self.edited_at.isoformat() if self.edited_at else None,
            'edited_by': self.edited_by,
        }
