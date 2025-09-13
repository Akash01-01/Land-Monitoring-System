from flask import Flask
from flask_sqlalchemy import SQLAlchemy
from flask_login import LoginManager
from flask_mail import Mail  # ✅ Import Flask-Mail
from config import Config
from flask import render_template

db = SQLAlchemy()
login_manager = LoginManager()
login_manager.login_view = 'auth.login'

mail = Mail()  # ✅ Initialize Flask-Mail

def create_app():
    app = Flask(__name__)
    app.config.from_object(Config)

    db.init_app(app)
    login_manager.init_app(app)
    mail.init_app(app)  # ✅ Initialize Flask-Mail with app

    # Initialize stream manager with app instance
    from .stream_manager import stream_manager
    stream_manager.set_app(app)

    from .routes import auth, dashboard
    app.register_blueprint(auth.bp)
    app.register_blueprint(dashboard.bp, url_prefix='/dashboard')

    from .routes.stream import stream_bp
    app.register_blueprint(stream_bp)

    @app.route('/')
    def landing():
        return render_template('landing.html')

    return app
