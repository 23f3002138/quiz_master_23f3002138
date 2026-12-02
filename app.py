from flask import Flask
from extensions import db, login_manager, migrate
from models import User, Subject, Chapter, Quiz, Question, Score
from dotenv import load_dotenv
from werkzeug.security import generate_password_hash
import os
from datetime import datetime

# Load.environment.variables
load_dotenv()

def create_app():
    app = Flask(__name__)
    
    # Configure.the.Flask.application
    app.config['SECRET_KEY'] = os.getenv('SECRET_KEY', 'your-secret-key')
    app.config['SQLALCHEMY_DATABASE_URI'] = os.getenv('DATABASE_URL', 'sqlite:///quiz.db')
    # Live demo on Vercel: the filesystem is read-only except /tmp, so the demo
    # database is built there from seed_demo.py when a server instance starts.
    demo_db = None
    if os.getenv('VERCEL') or os.getenv('QM_DEMO_DB'):
        demo_db = os.getenv('QM_DEMO_DB', '/tmp/quiz_demo.db')
        app.config['SQLALCHEMY_DATABASE_URI'] = f'sqlite:///{demo_db}'
    app.config['SQLALCHEMY_TRACK_MODIFICATIONS'] = False
    
    # Initialize.extensions.with.app
    db.init_app(app)
    login_manager.init_app(app)
    migrate.init_app(app, db)
    
    # Set.up.user.loader
    @login_manager.user_loader
    def load_user(user_id):
        if not demo_db:
            return User.query.get(int(user_id))
        # Demo mode: sessions carry the username (see User.get_id), because each
        # serverless instance has its own /tmp database with its own row ids.
        # A guest created on another instance is recreated here.
        user = User.query.filter_by(username=user_id).first()
        if user is None and user_id.startswith('guest_'):
            from controllers.user_routes import create_guest_student
            user = create_guest_student(user_id)
        return user
    
    # Register.blueprints
    from controllers.admin_routes import admin_bp
    from controllers.user_routes import user_bp
    
    # Register.blueprints
    app.register_blueprint(user_bp)  # Register.user.blueprint.at.root
    app.register_blueprint(admin_bp, url_prefix='/admin')  # Register.admin.blueprint.with./admin prefix
    
    # Create.database.tables.and.initialize.admin.user
    with app.app_context():
        if demo_db and not os.path.exists(demo_db):
            from seed_demo import seed
            seed()

        # Drop all tables first to ensure clean schema
        #db.drop_all()
        # Create all tables
        #db.create_all()
        
        # Check.if.admin.user.exists
        admin = User.query.filter_by(username='admin').first()
        if not admin:
            admin = User(
                username='admin',
                password_hash=generate_password_hash('admin'),
                full_name='Admin User',
                email='admin@example.com',
                is_admin=True
            )
            db.session.add(admin)
            db.session.commit()
    
    @app.template_filter('format_timestamp')
    def format_timestamp(timestamp, format='%d %b %Y, %H:%M'):
        """Convert a Unix timestamp to formatted datetime string"""
        if timestamp:
            return datetime.fromtimestamp(int(timestamp)).strftime(format)
        return ''
    
    return app

app = create_app()

if __name__ == '__main__':
    app.run(debug=True)
