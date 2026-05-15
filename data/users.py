import sqlalchemy as sa
from flask_login import UserMixin
from werkzeug.security import generate_password_hash, check_password_hash
from .db_session import SqlAlchemyBase
import random
import string

def generate_entity_id():
    return ''.join(random.choices(string.digits, k=8))

class User(SqlAlchemyBase, UserMixin):
    __tablename__ = 'users'
    id = sa.Column(sa.Integer, primary_key=True, autoincrement=True)
    entity_id = sa.Column(sa.String, unique=True, nullable=False)
    username = sa.Column(sa.String, unique=True, nullable=False)
    avatar = sa.Column(sa.String, nullable=True)
    hashed_password = sa.Column(sa.String, nullable=False)
    created_date = sa.Column(sa.DateTime, default=sa.func.now())

    def set_password(self, password):
        self.hashed_password = generate_password_hash(password)

    def check_password(self, password):
        return check_password_hash(self.hashed_password, password)