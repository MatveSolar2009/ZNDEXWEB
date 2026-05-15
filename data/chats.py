import sqlalchemy as sa
from sqlalchemy import orm
from .db_session import SqlAlchemyBase

class Chat(SqlAlchemyBase):
    __tablename__ = 'chats'
    id = sa.Column(sa.Integer, primary_key=True, autoincrement=True)
    user1_id = sa.Column(sa.Integer, sa.ForeignKey("users.id"))
    user2_id = sa.Column(sa.Integer, sa.ForeignKey("users.id"))
    last_message_id = sa.Column(sa.Integer, sa.ForeignKey("messages.id"), nullable=True)
    updated_date = sa.Column(sa.DateTime, default=sa.func.now())

    user1 = orm.relationship("User", foreign_keys=[user1_id])
    user2 = orm.relationship("User", foreign_keys=[user2_id])
    last_message = orm.relationship("Message", foreign_keys=[last_message_id])