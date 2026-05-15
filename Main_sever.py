import os
from flask import Flask, redirect, request, flash, jsonify, render_template, send_from_directory
from flask_login import LoginManager, login_user, login_required, logout_user, current_user
from werkzeug.utils import secure_filename
from datetime import datetime, timedelta

from data import db_session
from data.users import User, generate_entity_id
from data.messages import Message
from data.chats import Chat
from forms.user import RegisterForm, LoginForm, SearchForm

UPLOAD_FOLDER = 'avatars'
ALLOWED_EXTENSIONS = {'png', 'jpg', 'jpeg', 'gif'}

app = Flask(__name__)
app.config['SECRET_KEY'] = 'secret_key_12345'
app.config['PERMANENT_SESSION_LIFETIME'] = 30
app.config['UPLOAD_FOLDER'] = UPLOAD_FOLDER

if not os.path.exists(UPLOAD_FOLDER):
    os.makedirs(UPLOAD_FOLDER)
if not os.path.exists('static'):
    os.makedirs('static')
if not os.path.exists('static/css'):
    os.makedirs('static/css')

login_manager = LoginManager()
login_manager.init_app(app)
login_manager.login_view = 'login'

def get_msk_time():
    return datetime.utcnow() + timedelta(hours=3)

@login_manager.user_loader
def load_user(user_id):
    db_sess = db_session.create_session()
    try:
        user = db_sess.query(User).filter(User.id == int(user_id)).first()
        return user
    finally:
        db_session.close_session(db_sess)

def allowed_file(filename):
    return '.' in filename and filename.rsplit('.', 1)[1].lower() in ALLOWED_EXTENSIONS

def get_or_create_chat(user1_id, user2_id):
    db_sess = db_session.create_session()
    try:
        chat = db_sess.query(Chat).filter(
            ((Chat.user1_id == user1_id) & (Chat.user2_id == user2_id)) |
            ((Chat.user1_id == user2_id) & (Chat.user2_id == user1_id))
        ).first()

        if not chat:
            chat = Chat(user1_id=user1_id, user2_id=user2_id)
            db_sess.add(chat)
            db_sess.commit()
            db_sess.refresh(chat)
        return chat
    finally:
        db_session.close_session(db_sess)

def forward_to_chat(message_id, target_user_id):
    db_sess = db_session.create_session()
    try:
        original = db_sess.query(Message).filter(Message.id == message_id).first()
        if not original:
            return False

        target_user = db_sess.query(User).filter(User.entity_id == target_user_id).first()
        if not target_user:
            return False

        forwarded_msg = Message(
            content=original.content,
            sender_id=current_user.id,
            receiver_id=target_user.id,
            forwarded_from_id=original.sender_id,
            created_date=get_msk_time()
        )
        db_sess.add(forwarded_msg)
        db_sess.commit()

        chat = get_or_create_chat(current_user.id, target_user.id)
        db_sess2 = db_session.create_session()
        try:
            chat2 = db_sess2.query(Chat).filter(Chat.id == chat.id).first()
            chat2.last_message_id = forwarded_msg.id
            chat2.updated_date = get_msk_time()
            db_sess2.commit()
        finally:
            db_session.close_session(db_sess2)

        return True
    finally:
        db_session.close_session(db_sess)

@app.route('/register', methods=['GET', 'POST'])
def register():
    form = RegisterForm()
    if form.validate_on_submit():
        if form.password.data != form.password_again.data:
            flash('Пароли не совпадают', 'danger')
            return render_template('register.html', form=form)
        db_sess = db_session.create_session()
        try:
            if db_sess.query(User).filter(User.username == form.username.data).first():
                flash('Пользователь с таким именем уже существует', 'danger')
                return render_template('register.html', form=form)

            entity_id = generate_entity_id()
            while db_sess.query(User).filter(User.entity_id == entity_id).first():
                entity_id = generate_entity_id()

            user = User(username=form.username.data, entity_id=entity_id, avatar='XXX.png')
            user.set_password(form.password.data)
            db_sess.add(user)
            db_sess.commit()

            flash(f'Регистрация прошла успешно! Ваш ID: {entity_id}', 'success')
            return redirect('/login')
        finally:
            db_session.close_session(db_sess)
    return render_template('register.html', form=form)

@app.route('/login', methods=['GET', 'POST'])
def login():
    form = LoginForm()
    if form.validate_on_submit():
        db_sess = db_session.create_session()
        try:
            user = db_sess.query(User).filter(User.username == form.username.data).first()
            if user and user.check_password(form.password.data):
                login_user(user, remember=True)
                flash(f'Добро пожаловать, {user.username}!', 'success')
                return redirect('/')
            else:
                flash('Неверное имя пользователя или пароль', 'danger')
        finally:
            db_session.close_session(db_sess)
    return render_template('login.html', form=form)

@app.route('/logout')
@login_required
def logout():
    logout_user()
    flash('Вы вышли из аккаунта', 'info')
    return redirect('/login')

@app.route('/')
def index():
    if current_user.is_authenticated:
        db_sess = db_session.create_session()
        try:
            chats = db_sess.query(Chat).filter(
                (Chat.user1_id == current_user.id) | (Chat.user2_id == current_user.id)
            ).order_by(Chat.updated_date.desc()).all()

            chat_list = []
            for chat in chats:
                other_user = chat.user2 if chat.user1_id == current_user.id else chat.user1
                last_msg = chat.last_message
                unread = 0
                if last_msg and last_msg.receiver_id == current_user.id and not last_msg.is_read:
                    unread = 1

                chat_list.append({
                    'user': other_user,
                    'last_message': last_msg,
                    'unread': unread,
                    'updated': chat.updated_date
                })

            return render_template('index.html', chats=chat_list)
        finally:
            db_session.close_session(db_sess)
    return render_template('welcome.html')

@app.route('/profile', methods=['GET', 'POST'])
@login_required
def profile():
    if request.method == 'POST':
        if 'avatar' in request.files:
            file = request.files['avatar']
            if file and allowed_file(file.filename):
                filename = secure_filename(f"user_{current_user.id}_{file.filename}")
                filepath = os.path.join(app.config['UPLOAD_FOLDER'], filename)
                file.save(filepath)

                db_sess = db_session.create_session()
                try:
                    user = db_sess.query(User).filter(User.id == current_user.id).first()
                    if user.avatar and user.avatar != 'XXX.png' and user.avatar.startswith('user_'):
                        old_path = os.path.join(app.config['UPLOAD_FOLDER'], user.avatar)
                        if os.path.exists(old_path):
                            os.remove(old_path)
                    user.avatar = filename
                    db_sess.commit()
                    flash('Аватар обновлен!', 'success')
                finally:
                    db_session.close_session(db_sess)

        new_username = request.form.get('username')
        if new_username and new_username != current_user.username:
            db_sess = db_session.create_session()
            try:
                existing = db_sess.query(User).filter(User.username == new_username).first()
                if not existing or existing.id == current_user.id:
                    user = db_sess.query(User).filter(User.id == current_user.id).first()
                    user.username = new_username
                    db_sess.commit()
                    flash('Имя пользователя изменено!', 'success')
                else:
                    flash('Имя уже занято!', 'danger')
            finally:
                db_session.close_session(db_sess)

        return redirect('/profile')

    return render_template('profile.html')

@app.route('/avatars/<filename>')
def get_avatar(filename):
    if filename == 'XXX.png':
        return send_from_directory('static', 'default_avatar.png')
    if os.path.exists(os.path.join(app.config['UPLOAD_FOLDER'], filename)):
        return send_from_directory(app.config['UPLOAD_FOLDER'], filename)
    return send_from_directory('static', 'default_avatar.png')

@app.route('/search', methods=['GET', 'POST'])
@login_required
def search():
    form = SearchForm()
    search_results = []
    search_query = ''

    if form.validate_on_submit():
        search_query = form.search.data
        db_sess = db_session.create_session()
        try:
            search_results = db_sess.query(User).filter(
                (User.entity_id.contains(search_query)) |
                (User.username.contains(search_query))
            ).filter(User.id != current_user.id).all()
        finally:
            db_session.close_session(db_sess)

    return render_template('search.html', form=form, search_results=search_results, search_query=search_query)

@app.route('/get_chats_list')
@login_required
def get_chats_list():
    db_sess = db_session.create_session()
    try:
        chats = db_sess.query(Chat).filter(
            (Chat.user1_id == current_user.id) | (Chat.user2_id == current_user.id)
        ).all()

        result = []
        for chat in chats:
            other_user = chat.user2 if chat.user1_id == current_user.id else chat.user1
            if other_user:
                result.append({
                    'user_id': other_user.entity_id,
                    'username': other_user.username,
                    'avatar': other_user.avatar
                })
        return jsonify(result)
    finally:
        db_session.close_session(db_sess)

@app.route('/forward_to_chat', methods=['POST'])
@login_required
def forward_to_chat_route():
    message_id = request.form.get('message_id')
    target_user_id = request.form.get('target_user_id')

    if not message_id or not target_user_id:
        return jsonify({'success': False, 'error': 'Нет данных'})

    if forward_to_chat(int(message_id), target_user_id):
        return jsonify({'success': True})
    return jsonify({'success': False, 'error': 'Ошибка'})

@app.route('/chat/<string:entity_id>')
@login_required
def chat(entity_id):
    db_sess = db_session.create_session()
    try:
        other_user = db_sess.query(User).filter(User.entity_id == entity_id).first()
        if not other_user:
            flash('Пользователь не найден', 'danger')
            return redirect('/search')

        get_or_create_chat(current_user.id, other_user.id)

        messages = db_sess.query(Message).filter(
            ((Message.sender_id == current_user.id) & (Message.receiver_id == other_user.id)) |
            ((Message.sender_id == other_user.id) & (Message.receiver_id == current_user.id))
        ).order_by(Message.created_date).all()

        for msg in messages:
            if msg.receiver_id == current_user.id and not msg.is_read:
                msg.is_read = True
        db_sess.commit()

        all_chats = db_sess.query(Chat).filter(
            (Chat.user1_id == current_user.id) | (Chat.user2_id == current_user.id)
        ).all()

        all_users = []
        for chat in all_chats:
            u = chat.user2 if chat.user1_id == current_user.id else chat.user1
            if u:
                all_users.append({'user_id': u.entity_id, 'username': u.username, 'avatar': u.avatar})

        return render_template('chat.html', other_user=other_user, messages=messages, all_users=all_users)
    finally:
        db_session.close_session(db_sess)

@app.route('/send_message', methods=['POST'])
@login_required
def send_message():
    receiver_entity_id = request.form.get('receiver_entity_id')
    message_text = request.form.get('message', '').strip()
    reply_to_id = request.form.get('reply_to_id')

    if not message_text:
        return jsonify({'success': False, 'error': 'Пустое сообщение'})
    if not receiver_entity_id:
        return jsonify({'success': False, 'error': 'Нет получателя'})

    db_sess = db_session.create_session()
    try:
        receiver = db_sess.query(User).filter(User.entity_id == receiver_entity_id).first()
        if not receiver:
            return jsonify({'success': False, 'error': 'Получатель не найден'})

        message = Message(
            content=message_text,
            sender_id=current_user.id,
            receiver_id=receiver.id,
            reply_to_id=int(reply_to_id) if reply_to_id and reply_to_id != 'null' else None,
            created_date=get_msk_time()
        )
        db_sess.add(message)
        db_sess.commit()
        db_sess.refresh(message)

        chat = get_or_create_chat(current_user.id, receiver.id)
        db_sess2 = db_session.create_session()
        try:
            chat2 = db_sess2.query(Chat).filter(Chat.id == chat.id).first()
            chat2.last_message_id = message.id
            chat2.updated_date = get_msk_time()
            db_sess2.commit()
        finally:
            db_session.close_session(db_sess2)

        return jsonify({'success': True, 'message_id': message.id})
    finally:
        db_session.close_session(db_sess)

@app.route('/edit_message', methods=['POST'])
@login_required
def edit_message():
    message_id = request.form.get('message_id')
    new_content = request.form.get('content', '').strip()

    if not new_content:
        return jsonify({'success': False, 'error': 'Пустое сообщение'})

    db_sess = db_session.create_session()
    try:
        message = db_sess.query(Message).filter(Message.id == message_id, Message.sender_id == current_user.id).first()
        if not message:
            return jsonify({'success': False, 'error': 'Сообщение не найдено'})

        message.content = new_content
        message.edited_date = get_msk_time()
        db_sess.commit()
        return jsonify({'success': True})
    finally:
        db_session.close_session(db_sess)

@app.route('/delete_message', methods=['POST'])
@login_required
def delete_message():
    message_id = request.form.get('message_id')

    db_sess = db_session.create_session()
    try:
        message = db_sess.query(Message).filter(Message.id == message_id, Message.sender_id == current_user.id).first()
        if not message:
            return jsonify({'success': False, 'error': 'Сообщение не найдено'})

        db_sess.delete(message)
        db_sess.commit()
        return jsonify({'success': True})
    finally:
        db_session.close_session(db_sess)

@app.route('/get_messages/<string:entity_id>')
@login_required
def get_messages(entity_id):
    db_sess = db_session.create_session()
    try:
        other_user = db_sess.query(User).filter(User.entity_id == entity_id).first()
        if not other_user:
            return jsonify([])

        messages = db_sess.query(Message).filter(
            ((Message.sender_id == current_user.id) & (Message.receiver_id == other_user.id)) |
            ((Message.sender_id == other_user.id) & (Message.receiver_id == current_user.id))
        ).order_by(Message.created_date).all()

        result = []
        for msg in messages:
            msg_data = {
                'id': msg.id,
                'content': msg.content,
                'sender_id': msg.sender_id,
                'receiver_id': msg.receiver_id,
                'time': msg.created_date.strftime('%H:%M'),
                'is_mine': msg.sender_id == current_user.id,
                'edited': msg.edited_date is not None
            }

            if msg.reply_to_id:
                reply_msg = db_sess.query(Message).filter(Message.id == msg.reply_to_id).first()
                if reply_msg:
                    msg_data['reply_to'] = {
                        'id': reply_msg.id,
                        'content': reply_msg.content[:50],
                        'sender_name': reply_msg.sender.username
                    }

            if msg.forwarded_from_id:
                forward_user = db_sess.query(User).filter(User.id == msg.forwarded_from_id).first()
                if forward_user:
                    msg_data['forwarded_from'] = forward_user.username

            result.append(msg_data)

            if msg.receiver_id == current_user.id and not msg.is_read:
                msg.is_read = True
        db_sess.commit()
        return jsonify(result)
    finally:
        db_session.close_session(db_sess)

@app.route('/get_chats')
@login_required
def get_chats():
    db_sess = db_session.create_session()
    try:
        chats = db_sess.query(Chat).filter(
            (Chat.user1_id == current_user.id) | (Chat.user2_id == current_user.id)
        ).order_by(Chat.updated_date.desc()).all()

        result = []
        for chat in chats:
            other_user = chat.user2 if chat.user1_id == current_user.id else chat.user1
            last_msg = chat.last_message
            unread = 0
            if last_msg and last_msg.receiver_id == current_user.id and not last_msg.is_read:
                unread = 1

            result.append({
                'user_id': other_user.entity_id,
                'username': other_user.username,
                'avatar': other_user.avatar,
                'last_message': last_msg.content[:50] if last_msg else '',
                'last_time': last_msg.created_date.strftime('%H:%M') if last_msg else '',
                'unread': unread
            })

        return jsonify(result)
    finally:
        db_session.close_session(db_sess)

def main():
    if not os.path.exists('db'):
        os.makedirs('db')
    if not os.path.exists('avatars'):
        os.makedirs('avatars')
    if not os.path.exists('static'):
        os.makedirs('static')
    if not os.path.exists('static/css'):
        os.makedirs('static/css')

    default_avatar_path = os.path.join('static', 'default_avatar.png')
    if not os.path.exists(default_avatar_path):
        try:
            from PIL import Image, ImageDraw
            img = Image.new('RGB', (100, 100), color='#667eea')
            draw = ImageDraw.Draw(img)
            draw.text((35, 35), 'XXX', fill='white')
            img.save(default_avatar_path)
        except:
            pass

    db_session.global_init("db/messenger.db")
    app.run(host='127.0.0.1', port=5000, debug=True)

if __name__ == '__main__':
    main()