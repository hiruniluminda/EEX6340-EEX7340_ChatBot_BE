"""
Authentication API endpoints for E-commerce Chatbot.
"""
from flask import Blueprint, request, current_app
from datetime import datetime
import logging
import re

from utils.response_utils import (
    create_success_response,
    create_error_response,
    log_api_request
)

auth_bp = Blueprint('auth', __name__)
logger = logging.getLogger(__name__)


def validate_email(email: str) -> bool:
    """Validate email format."""
    pattern = r'^[a-zA-Z0-9._%+-]+@[a-zA-Z0-9.-]+\.[a-zA-Z]{2,}$'
    return re.match(pattern, email) is not None


def validate_password(password: str) -> tuple:
    """
    Validate password strength.
    Returns: (is_valid, error_message)
    """
    if len(password) < 8:
        return False, "Password must be at least 8 characters long"
    
    if not any(c.isupper() for c in password):
        return False, "Password must contain at least one uppercase letter"
    
    if not any(c.isdigit() for c in password):
        return False, "Password must contain at least one digit"
    
    if not any(c in '!@#$%^&*()_+-=[]{}|;:,.<>?' for c in password):
        return False, "Password must contain at least one special character"
    
    return True, None


@auth_bp.route('/signup', methods=['POST'])
def signup():
    """Register a new user."""
    log_api_request('/signup', 'POST', request.remote_addr)
    
    try:
        data = request.get_json()
        
        # Validate required fields
        if not data:
            return create_error_response("Request body must be JSON", 400)
        
        email = data.get('email', '').strip()
        username = data.get('username', '').strip()
        password = data.get('password', '').strip()
        full_name = data.get('full_name', '').strip()
        
        if not email or not username or not password:
            return create_error_response("Email, username, and password are required", 400)
        
        # Validate email format
        if not validate_email(email):
            return create_error_response("Invalid email format", 400)
        
        # Validate username length
        if len(username) < 3 or len(username) > 50:
            return create_error_response("Username must be between 3 and 50 characters", 400)
        
        # Validate password strength
        is_valid_password, password_error = validate_password(password)
        if not is_valid_password:
            return create_error_response(password_error, 400)
        
        # Check if user already exists
        existing_user = current_app.db_manager.get_user_by_email(email)
        if existing_user:
            return create_error_response("Email already registered. Please login or use a different email.", 409)
        
        # Hash password
        password_hash = current_app.auth_utils.hash_password(password)
        
        # Create user
        user_id = current_app.db_manager.create_user(
            email=email,
            username=username,
            password_hash=password_hash,
            full_name=full_name or username
        )
        
        if not user_id:
            return create_error_response("Error creating user. Please try again.", 500)
        
        # Create access token
        access_token = current_app.auth_utils.create_access_token(user_id, email)
        
        logger.info(f"New user registered: {email}")
        
        return create_success_response({
            "user_id": user_id,
            "email": email,
            "username": username,
            "full_name": full_name or username,
            "access_token": access_token,
            "token_type": "Bearer"
        }, "User registered successfully", 201)
        
    except Exception as e:
        logger.error(f"Error in signup: {str(e)}")
        return create_error_response(f"Signup failed: {str(e)}", 500)


@auth_bp.route('/login', methods=['POST'])
def login():
    """Authenticate user and return access token."""
    log_api_request('/login', 'POST', request.remote_addr)
    
    try:
        data = request.get_json()
        
        if not data:
            return create_error_response("Request body must be JSON", 400)
        
        email = data.get('email', '').strip()
        password = data.get('password', '').strip()
        
        if not email or not password:
            return create_error_response("Email and password are required", 400)
        
        # Get user by email
        user = current_app.db_manager.get_user_by_email(email)
        
        if not user:
            return create_error_response("Invalid email or password", 401)
        
        # Verify password
        if not current_app.auth_utils.verify_password(password, user['password_hash']):
            return create_error_response("Invalid email or password", 401)
        
        # Check if user is active
        if not user.get('is_active', True):
            return create_error_response("Account is inactive. Please contact support.", 403)
        
        # Create access token
        access_token = current_app.auth_utils.create_access_token(user['id'], email)
        
        logger.info(f"User logged in: {email}")
        
        return create_success_response({
            "user_id": user['id'],
            "email": user['email'],
            "username": user['username'],
            "full_name": user['full_name'],
            "access_token": access_token,
            "token_type": "Bearer"
        }, "Login successful")
        
    except Exception as e:
        logger.error(f"Error in login: {str(e)}")
        return create_error_response(f"Login failed: {str(e)}", 500)


@auth_bp.route('/verify-token', methods=['POST'])
def verify_token():
    """Verify if a token is still valid."""
    log_api_request('/verify-token', 'POST', request.remote_addr)
    
    try:
        auth_header = request.headers.get('Authorization')
        
        if not auth_header:
            return create_error_response("No token provided", 401)
        
        payload = current_app.auth_utils.verify_token(auth_header)
        
        if not payload:
            return create_error_response("Invalid or expired token", 401)
        
        return create_success_response({
            "user_id": payload.get('user_id'),
            "email": payload.get('email'),
            "valid": True
        }, "Token is valid")
        
    except Exception as e:
        logger.error(f"Error verifying token: {str(e)}")
        return create_error_response("Token verification failed", 500)


@auth_bp.route('/refresh-token', methods=['POST'])
def refresh_token():
    """Refresh access token."""
    log_api_request('/refresh-token', 'POST', request.remote_addr)
    
    try:
        auth_header = request.headers.get('Authorization')
        
        if not auth_header:
            return create_error_response("No token provided", 401)
        
        payload = current_app.auth_utils.verify_token(auth_header)
        
        if not payload:
            return create_error_response("Invalid or expired token", 401)
        
        user_id = payload.get('user_id')
        email = payload.get('email')
        
        # Verify user still exists and is active
        user = current_app.db_manager.get_user_by_id(user_id)
        if not user or not user.get('is_active', True):
            return create_error_response("User is no longer available", 401)
        
        # Create new access token
        new_token = current_app.auth_utils.create_access_token(user_id, email)
        
        logger.info(f"Token refreshed for user: {email}")
        
        return create_success_response({
            "access_token": new_token,
            "token_type": "Bearer"
        }, "Token refreshed successfully")
        
    except Exception as e:
        logger.error(f"Error refreshing token: {str(e)}")
        return create_error_response("Token refresh failed", 500)


@auth_bp.route('/profile', methods=['GET'])
def get_profile():
    """Get current user profile."""
    log_api_request('/profile', 'GET', request.remote_addr)
    
    try:
        # Get user from token
        user = current_app.auth_utils.get_current_user()
        if not user:
            return create_error_response("Authentication required", 401)
        
        # Get detailed user info
        user_info = current_app.db_manager.get_user_by_id(user['user_id'])
        
        if not user_info:
            return create_error_response("User not found", 404)
        
        return create_success_response({
            "user_id": user_info['id'],
            "email": user_info['email'],
            "username": user_info['username'],
            "full_name": user_info['full_name'],
            "created_at": user_info['created_at'].isoformat() if user_info.get('created_at') else None
        }, "Profile retrieved successfully")
        
    except Exception as e:
        logger.error(f"Error getting profile: {str(e)}")
        return create_error_response("Failed to get profile", 500)


@auth_bp.route('/profile', methods=['PUT'])
def update_profile():
    """Update user profile."""
    log_api_request('/profile', 'PUT', request.remote_addr)
    
    try:
        # Get user from token
        user = current_app.auth_utils.get_current_user()
        if not user:
            return create_error_response("Authentication required", 401)
        
        data = request.get_json()
        if not data:
            return create_error_response("Request body must be JSON", 400)
        
        # For now, we only allow full_name updates
        # In production, implement proper update logic in DatabaseManager
        full_name = data.get('full_name', '').strip()
        
        if full_name and len(full_name) > 255:
            return create_error_response("Full name too long (max 255 characters)", 400)
        
        # Note: Implement actual update in DatabaseManager.update_user()
        logger.info(f"Profile update requested for user: {user['email']}")
        
        return create_success_response({
            "user_id": user['user_id'],
            "email": user['email'],
            "message": "Profile update functionality coming soon"
        }, "Update profile requested")
        
    except Exception as e:
        logger.error(f"Error updating profile: {str(e)}")
        return create_error_response("Failed to update profile", 500)


@auth_bp.route('/change-password', methods=['POST'])
def change_password():
    """Change user password."""
    log_api_request('/change-password', 'POST', request.remote_addr)
    
    try:
        # Get user from token
        user = current_app.auth_utils.get_current_user()
        if not user:
            return create_error_response("Authentication required", 401)
        
        data = request.get_json()
        if not data:
            return create_error_response("Request body must be JSON", 400)
        
        old_password = data.get('old_password', '').strip()
        new_password = data.get('new_password', '').strip()
        
        if not old_password or not new_password:
            return create_error_response("Old password and new password are required", 400)
        
        # Get user from database
        db_user = current_app.db_manager.get_user_by_email(user['email'])
        if not db_user:
            return create_error_response("User not found", 404)
        
        # Verify old password
        if not current_app.auth_utils.verify_password(old_password, db_user['password_hash']):
            return create_error_response("Current password is incorrect", 401)
        
        # Validate new password
        is_valid_password, password_error = validate_password(new_password)
        if not is_valid_password:
            return create_error_response(password_error, 400)
        
        # Check new password is different from old
        if old_password == new_password:
            return create_error_response("New password must be different from current password", 400)
        
        # Note: Implement actual password update in DatabaseManager.update_password()
        logger.info(f"Password change requested for user: {user['email']}")
        
        return create_success_response({
            "message": "Password change functionality coming soon"
        }, "Password change requested")
        
    except Exception as e:
        logger.error(f"Error changing password: {str(e)}")
        return create_error_response("Failed to change password", 500)


@auth_bp.route('/logout', methods=['POST'])
def logout():
    """Logout user (client-side token deletion)."""
    log_api_request('/logout', 'POST', request.remote_addr)
    
    try:
        user = current_app.auth_utils.get_current_user()
        if not user:
            return create_error_response("Authentication required", 401)
        
        logger.info(f"User logged out: {user['email']}")
        
        return create_success_response({
            "message": "Logout successful. Please delete the token on client side."
        }, "Logout successful")
        
    except Exception as e:
        logger.error(f"Error logging out: {str(e)}")
        return create_error_response("Logout failed", 500)