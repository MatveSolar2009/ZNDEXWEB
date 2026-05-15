import sqlalchemy as sa
from sqlalchemy import orm
from .db_session import SqlAlchemyBase

class Message(SqlAlchemyBase):
    __tablename__ = 'messages'
    id = sa.Column(sa.Integer, primary_key=True, autoincrement=True)
    content = sa.Column(sa.String, nullable=False)
    created_date = sa.Column(sa.DateTime, default=sa.func.now())
    edited_date = sa.Column(sa.DateTime, nullable=True)
    reply_to_id = sa.Column(sa.Integer, sa.ForeignKey("messages.id"), nullable=True)
    forwarded_from_id = sa.Column(sa.Integer, sa.ForeignKey("users.id"), nullable=True)
    sender_id = sa.Column(sa.Integer, sa.ForeignKey("users.id"))
    receiver_id = sa.Column(sa.Integer, sa.ForeignKey("users.id"))
    is_read = sa.Column(sa.Boolean, default=False)

    sender = orm.relationship("User", foreign_keys=[sender_id])
    receiver = orm.relationship("User", foreign_keys=[receiver_id])
    reply_to = orm.relationship("Message", foreign_keys=[reply_to_id], remote_side=[id])