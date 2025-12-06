"""
JWT authentication utilities for E-commerce Chatbot.
"""
import jwt
from datetime import datetime, timedelta
from functools import wraps
import logging
from flask import request
import bcrypt

logger = logging.getLogger(__name__)


class AuthUtils:
    """Utilities for handling JWT authentication."""
    
    def __init__(self, secret_key: str, algorithm: str = 'HS256'):
        """
        Initialize authentication utilities.
        
        Args:
            secret_key (str): Secret key for JWT
            algorithm (str): JWT algorithm
        """
        self.secret_key = secret_key
        self.algorithm = algorithm
        logger.info("AuthUtils initialized")
    
    def hash_password(self, password: str) -> str:
        """Hash password using bcrypt."""
        try:
            salt = bcrypt.gensalt(rounds=10)
            hashed = bcrypt.hashpw(password.encode('utf-8'), salt)
            return hashed.decode('utf-8')
        except Exception as e:
            logger.error(f"Error hashing password: {e}")
            raise
    
    def verify_password(self, password: str, hashed: str) -> bool:
        """Verify password against hash."""
        try:
            return bcrypt.checkpw(password.encode('utf-8'), hashed.encode('utf-8'))
        except Exception as e:
            logger.error(f"Error verifying password: {e}")
            return False
    
    def create_access_token(self, user_id: str, email: str, expires_hours: int = 24) -> str:
        """Create JWT access token."""
        try:
            payload = {
                'user_id': user_id,
                'email': email,
                'iat': datetime.utcnow(),
                'exp': datetime.utcnow() + timedelta(hours=expires_hours)
            }
            token = jwt.encode(payload, self.secret_key, algorithm=self.algorithm)
            logger.info(f"Access token created for user: {email}")
            return token
        except Exception as e:
            logger.error(f"Error creating token: {e}")
            raise
    
    def verify_token(self, token: str) -> dict:
        """Verify JWT token and return payload."""
        try:
            if token.startswith('Bearer '):
                token = token[7:]
            
            payload = jwt.decode(token, self.secret_key, algorithms=[self.algorithm])
            return payload
        except jwt.ExpiredSignatureError:
            logger.warning("Token has expired")
            return None
        except jwt.InvalidTokenError as e:
            logger.error(f"Invalid token: {e}")
            return None
    
    def get_current_user(self):
        """Extract user from request headers."""
        auth_header = request.headers.get('Authorization')
        if not auth_header:
            return None
        
        payload = self.verify_token(auth_header)
        if payload:
            return {
                'user_id': payload.get('user_id'),
                'email': payload.get('email')
            }
        return None


def require_auth(f):
    """Authentication decorator for protected routes."""
    @wraps(f)
    def decorated_function(*args, **kwargs):
        from flask import current_app
        from utils.response_utils import create_error_response
        
        if not hasattr(current_app, 'auth_utils'):
            return create_error_response("Authentication not configured", 500)
        
        user = current_app.auth_utils.get_current_user()
        if not user:
            return create_error_response("Authentication required", 401)
        
        logger.info(f"User authenticated: {user['email']}")
        request.current_user = user
        return f(*args, **kwargs)
    
    return decorated_function