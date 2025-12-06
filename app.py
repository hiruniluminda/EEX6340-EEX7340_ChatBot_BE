"""
Flask application factory for E-commerce Customer Support Chatbot.
"""
from flask import Flask, request
from flask_cors import CORS
import os
import logging
import traceback

from core.rag_system import EcommerceRAGSystem
from utils.response_utils import create_error_response
from utils.AuthUtils import AuthUtils
from database.manager import DatabaseManager
from config.settings import RAGConfig, AuthConfig
from api.upload_api import upload_bp

def create_app():
    """Create and configure Flask application."""
    app = Flask(__name__)
    
    # Configure CORS
    CORS(app, origins=['*'])
    
    # Application configuration
    app.config['UPLOAD_FOLDER'] = 'data/uploads'
    app.config['MAX_CONTENT_LENGTH'] = 16 * 1024 * 1024  # 16MB
    app.config['ALLOWED_EXTENSIONS'] = {'pdf'}
    app.config['JSON_SORT_KEYS'] = False
    
    # Create directories
    os.makedirs(app.config['UPLOAD_FOLDER'], exist_ok=True)
    os.makedirs('logs', exist_ok=True)
    
    # Configure logging
    setup_logging()
    
    # Initialize authentication
    auth_utils = AuthUtils(
        secret_key=AuthConfig.SECRET_KEY,
        algorithm=AuthConfig.ALGORITHM
    )
    app.auth_utils = auth_utils
    logging.getLogger(__name__).info("Authentication initialized")
    
    # Initialize database manager
    try:
        db_manager = DatabaseManager()
        app.db_manager = db_manager
        logging.getLogger(__name__).info("Database manager initialized")
    except Exception as e:
        logging.getLogger(__name__).error(f"Failed to initialize database: {e}")
        app.db_manager = None
    
    # Initialize E-commerce RAG system
    app.rag_system = initialize_rag_system()
    
    # Register blueprints
    register_blueprints(app)
    
    # Register error handlers
    register_error_handlers(app)
    
    # Setup request logging
    setup_request_logging(app)
    
    return app


def setup_logging():
    """Configure application logging."""
    logging.basicConfig(
        level=logging.INFO,
        format='%(asctime)s - %(name)s - %(levelname)s - %(message)s',
        handlers=[
            logging.FileHandler('logs/app.log'),
            logging.StreamHandler()
        ]
    )


def initialize_rag_system():
    """Initialize RAG system."""
    logger = logging.getLogger(__name__)
    
    try:
        logger.info("Initializing E-commerce RAG system...")
        rag_system = EcommerceRAGSystem(
            embedding_model='all-MiniLM-L6-v2',
            chunk_size=1000,
            chunk_overlap=150
        )
        logger.info("RAG system initialized successfully")
        
        stats = rag_system.get_system_stats()
        logger.info(f"System stats: {stats}")
        
        return rag_system
        
    except Exception as e:
        logger.error(f"Error initializing RAG system: {str(e)}")
        logger.error(f"Traceback: {traceback.format_exc()}")
        return None


def register_blueprints(app):
    """Register API blueprints."""
    from api.auth_api import auth_bp
    from api.chat_api import chat_bp
    from api.health_api import health_bp
    from api.upload_api import upload_bp
    
    try:
        app.register_blueprint(auth_bp, url_prefix='/api/auth')
        logging.getLogger(__name__).info("Registered auth blueprint")
        
        app.register_blueprint(chat_bp, url_prefix='/api/chat')
        logging.getLogger(__name__).info("Registered chat blueprint")
        
        app.register_blueprint(health_bp, url_prefix='/api')
        logging.getLogger(__name__).info("Registered health blueprint")

        app.register_blueprint(upload_bp, url_prefix='/api')
        
    except Exception as e:
        logging.getLogger(__name__).error(f"Failed to register blueprints: {e}")


def register_error_handlers(app):
    """Register global error handlers."""
    
    @app.errorhandler(404)
    def not_found(error):
        return create_error_response("Endpoint not found", 404)
    
    @app.errorhandler(405)
    def method_not_allowed(error):
        return create_error_response("Method not allowed", 405)
    
    @app.errorhandler(413)
    def too_large(error):
        return create_error_response("File too large. Maximum size is 16MB.", 413)
    
    @app.errorhandler(500)
    def internal_error(error):
        logging.getLogger(__name__).error(f"Internal server error: {str(error)}")
        return create_error_response("Internal server error", 500)


def setup_request_logging(app):
    """Setup request logging middleware."""
    logger = logging.getLogger(__name__)
    
    @app.before_request
    def log_request():
        logger.info(f"{request.method} {request.path} - {request.remote_addr}")


if __name__ == '__main__':
    app = create_app()
    
    print("\n" + "="*60)
    print("E-COMMERCE CUSTOMER SUPPORT CHATBOT")
    print("="*60)
    print("\nRegistered API Routes:")
    print("-"*60)
    
    for rule in app.url_map.iter_rules():
        if rule.endpoint != 'static':
            methods = ','.join(rule.methods - {'HEAD', 'OPTIONS'})
            print(f"{rule.rule:<50} [{methods}]")
    
    print("-"*60)
    print("\nServer starting on http://0.0.0.0:5000")
    print("="*60 + "\n")
    
    app.run(debug=True, host='0.0.0.0', port=5000, use_reloader=True)