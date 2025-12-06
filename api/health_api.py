"""
Health check API endpoints.
"""
from flask import Blueprint, current_app
import logging

from utils.response_utils import create_success_response, log_api_request

health_bp = Blueprint('health', __name__)
logger = logging.getLogger(__name__)


@health_bp.route('/health', methods=['GET'])
def health_check():
    """Main health check endpoint."""
    log_api_request('/health', 'GET', None)
    
    # Check RAG system
    rag_status = "healthy" if current_app.rag_system else "unhealthy"
    
    # Check database
    db_status = "healthy" if current_app.db_manager and current_app.db_manager.connection else "unhealthy"
    
    # Get RAG stats if available
    rag_stats = {}
    if current_app.rag_system:
        try:
            rag_stats = current_app.rag_system.get_system_stats()
        except Exception as e:
            logger.error(f"Error getting RAG stats: {e}")
    
    return create_success_response({
        "service": "E-commerce Customer Support Chatbot",
        "status": "operational" if rag_status == "healthy" and db_status == "healthy" else "degraded",
        "timestamp": __import__('datetime').datetime.now().isoformat(),
        "components": {
            "rag_system": rag_status,
            "database": db_status,
            "authentication": "healthy"
        },
        "rag_system_stats": rag_stats
    }, "Service is operational")


@health_bp.route('/info', methods=['GET'])
def service_info():
    """Get service information."""
    log_api_request('/info', 'GET', None)
    
    return create_success_response({
        "service_name": "E-commerce Customer Support Chatbot",
        "version": "1.0.0",
        "description": "AI-powered customer support for e-commerce platforms",
        "features": [
            "Customer query handling",
            "Order status tracking",
            "Return policy guidance",
            "Product recommendations",
            "User authentication",
            "Chat session management"
        ],
        "api_version": "v1",
        "supported_endpoints": {
            "authentication": [
                "POST /api/auth/signup - Register new user",
                "POST /api/auth/login - Login user",
                "POST /api/auth/verify-token - Verify token",
                "POST /api/auth/refresh-token - Refresh token",
                "GET /api/auth/profile - Get user profile",
                "PUT /api/auth/profile - Update profile",
                "POST /api/auth/change-password - Change password",
                "POST /api/auth/logout - Logout user"
            ],
            "chat": [
                "POST /api/chat/chat - Send customer query",
                "GET /api/chat/chats - Get all sessions",
                "POST /api/chat/chats - Create new session",
                "GET /api/chat/chats/<id> - Get session history",
                "DELETE /api/chat/chats/<id> - Delete session",
                "GET /api/chat/chats/<id>/export - Export session",
                "GET /api/chat/stats - Get user statistics"
            ],
            "health": [
                "GET /api/health - Health check",
                "GET /api/info - Service information"
            ]
        }
    }, "Service information retrieved")


@health_bp.route('/system/stats', methods=['GET'])
def system_stats():
    """Get detailed system statistics."""
    log_api_request('/system/stats', 'GET', None)
    
    stats = {
        "timestamp": __import__('datetime').datetime.now().isoformat()
    }
    
    # RAG system stats
    if current_app.rag_system:
        try:
            stats["rag_system"] = current_app.rag_system.get_system_stats()
        except Exception as e:
            logger.error(f"Error getting RAG stats: {e}")
            stats["rag_system"] = {"error": str(e)}
    
    # Database connection status
    if current_app.db_manager:
        stats["database"] = {
            "connected": current_app.db_manager.connection is not None,
            "status": "connected" if current_app.db_manager.connection else "disconnected"
        }
    
    return create_success_response(stats, "System statistics retrieved")