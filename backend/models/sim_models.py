from datetime import datetime

from sqlalchemy import Boolean, CheckConstraint, Column, DateTime, Float, ForeignKey, Index, Integer, String, Text, JSON, text, true
from sqlalchemy.orm import relationship

from backend.database.sim_db import Base


class SimCreator(Base):
    __tablename__ = "sim_creators"

    id = Column(Integer, primary_key=True)
    handle = Column(String, unique=True, nullable=False, index=True)
    display_name = Column(String, nullable=False)
    login_email = Column(String, unique=True, nullable=True)
    niche = Column(String, nullable=False, index=True)
    platform = Column(String, default="instagram")
    bio = Column(Text, nullable=True)
    avatar_url = Column(String, nullable=True)
    follower_count = Column(Integer, default=0)
    engagement_rate = Column(Float, default=0.0)
    is_demo_creator = Column(Boolean, default=False, index=True)
    is_active = Column(Boolean, nullable=False, default=True, server_default=true())
    spotlight_order = Column(Integer, nullable=True)
    previous_handle = Column(String, nullable=True)
    data_source = Column(String, default="simulated_instagram", nullable=True)
    audience_age = Column(JSON, nullable=True)
    audience_gender_distribution = Column(JSON, nullable=True)
    audience_location = Column(JSON, nullable=True)
    previous_brand_collaborations = Column(JSON, nullable=True)
    created_at = Column(DateTime, default=datetime.utcnow)

    contents = relationship(
        "SimContent",
        back_populates="creator",
        order_by="SimContent.id",
        cascade="all, delete-orphan",
    )


class SimUsername(Base):
    __tablename__ = "sim_usernames"

    username_key = Column(String(30), primary_key=True, nullable=False)
    creator_id = Column(Integer, ForeignKey("sim_creators.id"), nullable=False)
    canonical = Column(Boolean, nullable=False)
    provenance = Column(String, nullable=False)

    __table_args__ = (
        CheckConstraint("length(username_key) BETWEEN 1 AND 30 AND "
                        "username_key NOT GLOB '*[^a-z0-9._]*'", name="sim_username_normalized").ddl_if(dialect="sqlite"),
        CheckConstraint("canonical IN (0, 1)", name="sim_username_designation"),
        CheckConstraint("length(provenance) > 0", name="sim_username_provenance"),
        Index("ix_sim_usernames_creator", "creator_id"),
        Index("uq_sim_usernames_canonical", "creator_id", unique=True,
              sqlite_where=text("canonical = 1"), postgresql_where=text("canonical")),
    )


class SimContent(Base):
    __tablename__ = "sim_content"

    id = Column(Integer, primary_key=True)
    creator_id = Column(Integer, ForeignKey("sim_creators.id"), nullable=False, index=True)
    content_slug = Column(String, unique=True, nullable=False, index=True)
    media_type = Column(String, nullable=False)
    category = Column(String, nullable=True)
    thumbnail_path = Column(String, nullable=False)
    video_path = Column(String, nullable=True)
    caption = Column(Text, nullable=False)
    views = Column(Integer, default=0)
    likes = Column(Integer, default=0)
    comments_count = Column(Integer, default=0)
    posted_at = Column(DateTime, default=datetime.utcnow)

    creator = relationship("SimCreator", back_populates="contents")
    comments = relationship(
        "SimComment",
        back_populates="content",
        order_by="SimComment.id",
        cascade="all, delete-orphan",
    )


class SimComment(Base):
    __tablename__ = "sim_comments"

    id = Column(Integer, primary_key=True)
    content_id = Column(Integer, ForeignKey("sim_content.id"), nullable=False, index=True)
    author_handle = Column(String, nullable=False)
    text = Column(Text, nullable=False)
    intent_label = Column(String, default="general")
    created_at = Column(DateTime, default=datetime.utcnow)

    content = relationship("SimContent", back_populates="comments")


class SimActivityLog(Base):
    __tablename__ = "sim_activity_logs"

    id = Column(Integer, primary_key=True)
    creator_id = Column(Integer, ForeignKey("sim_creators.id"), nullable=True)
    event_type = Column(String, nullable=False)
    description = Column(Text, nullable=False)
    created_at = Column(DateTime, default=datetime.utcnow)
