from extensions import db
from flask_login import UserMixin as Mixin
from werkzeug.security import generate_password_hash, check_password_hash
from datetime import datetime
import os

class User(Mixin, db.Model):
    id = db.Column(db.Integer, primary_key=True)
    username = db.Column(db.String(20), unique=True, nullable=False)
    full_name = db.Column(db.String(20))
    password_hash = db.Column(db.String(128))
    email = db.Column(db.String(20), unique=True)
    dob = db.Column(db.String(20), nullable=True)
    qualification = db.Column(db.String(20), nullable=True)
    is_admin = db.Column(db.Boolean, default=False)
    scores = db.relationship('Score', backref='user', lazy=True)
    
    def get_id(self):
        # In the serverless demo, row ids differ between instances; use the
        # (unique) username as the session id instead.
        if os.getenv('VERCEL') or os.getenv('QM_DEMO_DB'):
            return self.username
        return str(self.id)

    def set_password(self, password):
        self.password_hash = generate_password_hash(password)
        
    def check_password(self, password):
        return check_password_hash(self.password_hash, password)
        
    def __repr__(self):
        return f'<User {self.username}>'

class Subject(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    name = db.Column(db.String(20), nullable=False)
    description = db.Column(db.Text)
    status = db.Column(db.Boolean, default=True)
    chapters = db.relationship('Chapter', backref='subject', lazy=True)
    created_at = db.Column(db.DateTime, default=datetime.utcnow)

class Chapter(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    name = db.Column(db.String(20), nullable=False)
    description = db.Column(db.Text)
    difficulty_level = db.Column(db.String(20), nullable=True)
    subject_id = db.Column(db.Integer, db.ForeignKey('subject.id'), nullable=False)
    quizzes = db.relationship('Quiz', backref='chapter', lazy=True)
    created_at = db.Column(db.DateTime, default=datetime.utcnow)

class Quiz(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    name = db.Column(db.String(20), nullable=False)
    no_of_question = db.Column(db.Integer, nullable=False)
    marks = db.Column(db.Integer, nullable=False)
    date = db.Column(db.Date, nullable=False)
    time = db.Column(db.Integer, nullable=False)
    remark = db.Column(db.Text)
    chapter_id = db.Column(db.Integer, db.ForeignKey('chapter.id'), nullable=False)
    questions = db.relationship('Question', backref='quiz', lazy=True)
    created_at = db.Column(db.DateTime, default=datetime.utcnow)

class Question(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    question_name = db.Column(db.Text, nullable=False)
    option1 = db.Column(db.String(20), nullable=False)
    option2 = db.Column(db.String(20), nullable=False)
    option3 = db.Column(db.String(20), nullable=False)
    option4 = db.Column(db.String(20), nullable=False)
    correct_option = db.Column(db.String(1), nullable=False)
    quiz_id = db.Column(db.Integer, db.ForeignKey('quiz.id'), nullable=False)
    created_at = db.Column(db.DateTime, default=datetime.utcnow)

class Score(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.Integer, db.ForeignKey('user.id'), nullable=False)
    quiz_id = db.Column(db.Integer, db.ForeignKey('quiz.id'), nullable=False)
    marks = db.Column(db.Float, nullable=False)
    timestamp = db.Column(db.Integer, nullable=False)
    time_taken = db.Column(db.Integer, nullable=True)  # Time taken in seconds
    created_at = db.Column(db.DateTime, default=datetime.utcnow)
